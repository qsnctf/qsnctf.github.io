# 网络流量取证

网络流量取证通过分析数据包、流记录和网络设备日志，还原主机之间发生了什么。它能回答：谁连接了谁、使用了什么协议、传输了哪些文件、是否发生了 DNS 隧道或数据外传、某个进程对应哪条连接。CTF 中的 `.pcap`/`.pcapng` 题，以及企业应急响应中的流量分析，都依赖同一套方法。

## 一、证据来源

| 来源 | 特点 | 常见用途 |
| --- | --- | --- |
| 全流量镜像（SPAN/TAP） | 保留完整数据包，接近原始通信 | 协议还原、文件提取、隐蔽隧道分析 |
| 终端抓包 | 从主机网卡捕获，能看到本机发送/接收的流量 | 进程关联、TLS 密钥日志、故障排查 |
| 防火墙/路由器日志 | 连接元数据，通常不含载荷 | 源/目的 IP、端口、时间、放行/拒绝 |
| NetFlow/IPFIX/sFlow | 流级统计和元数据 | 流量画像、异常连接、横向移动 |
| DNS 日志 | 查询名、类型、响应、客户端 | 域名解析、隧道、C2、DGA |
| 代理/WAF/LB 日志 | HTTP 层元数据和部分载荷 | Web 攻击、下载、API 调用 |
| IDS/IPS 告警 | 基于规则或行为的检测结果 | 线索入口，需回到原始流量验证 |
| 云 VPC 流日志 | 云环境中网卡/子网流量元数据 | 云主机通信和跨网段访问 |

证据采集位置决定了能看到什么：交换机镜像口看不到被交换机丢弃的帧；终端抓包看不到未经过本机的流量；NAT 之后的日志可能只保留转换后的地址。报告中必须说明采集点、网卡、过滤条件、快照长度和丢包情况。

## 二、抓包基础

### 1. 抓包文件格式

- **pcap**：传统格式，结构简单，广泛兼容。
- **pcapng**：支持多接口、注释、块结构和更丰富元数据，Wireshark 默认使用。
- 其他格式：snoop、ERF、NetMon 等，工具可转换。
- 抓包元数据可能包含接口名、时间精度、丢包计数、注释和应用信息。不要只根据扩展名判断内容，使用 `capinfos` 或 `file` 检查。

### 2. 快照长度

`snaplen` 决定每个包保存多少字节。为排障只保存包头可以节省空间，但会丢失 HTTP 载荷、文件内容和长字符串；做取证分析时应尽量使用 `-s 0` 保存完整包，除非明确只需要元数据且记录了截断限制。

### 3. 时间与精度

抓包时间可能来自系统时钟、网卡硬件时间戳或虚拟化环境。记录：

- 抓包主机时区和 UTC 偏移。
- 时钟是否与 NTP 同步。
- 使用的接口和方向（入站/出站/镜像）。
- 抓包开始和结束时间。
- 是否存在丢包、截断或合并。

pcap 的时间戳精度可能是微秒或纳秒，比较不同来源的时间时要先统一。

### 4. 基本采集命令

```bash
# 抓取指定接口全部流量，避免 DNS 反查，保存完整包
sudo tcpdump -i eth0 -nn -s 0 -w capture.pcapng

# 只抓某主机相关流量
sudo tcpdump -i eth0 -nn -s 0 host 192.0.2.10 -w host.pcapng

# 只抓某端口，并限制文件大小和数量（环形文件）
sudo tcpdump -i eth0 -nn -s 0 -C 200 -W 5 tcp port 443 -w tls.pcapng
```

`-i any` 在部分平台和虚拟化环境下会出现重复包或链路层类型不一致，分析前应了解其行为。生产环境抓包要评估隐私、磁盘空间和性能影响。

## 三、Wireshark 分析流程

### 1. 先看全局

打开抓包后，先看：

- **Capture File Properties**：文件、时间范围、包数量、接口、丢包信息。
- **Protocol Hierarchy**：各协议占比，是否有异常协议、隧道或大量广播。
- **Conversations / Endpoints**：通信最多的 IP、端口和会话。
- **Expert Information**：重传、乱序、重复 ACK、RST、零窗口、校验错误等提示。
- **IO Graph**：流量随时间的变化，定位突发、周期性和扫描。

这些视图帮助先确定“哪里值得看”，不要一开始就对整个文件做字符串搜索。

### 2. 常用显示过滤器

```text
ip.addr == 192.0.2.10
ip.src == 192.0.2.10 && ip.dst == 198.51.100.20
tcp.port == 443
tcp.flags.syn == 1 && tcp.flags.ack == 0
tcp.analysis.retransmission
tcp.analysis.zero_window
tcp.analysis.reset
http
http.request.method == "POST"
http.host contains "example"
dns
dns.qry.name contains "example.com"
dns.qry.type == 16
tls.handshake.extensions_server_name
tls.handshake.type == 1
icmp
arp
udp.port == 53
frame contains "flag"
```

常用组合：

- `tcp.stream eq 0`：只看某个 TCP 流。
- `http.response.code >= 400`：筛选错误响应。
- `http.content_type contains "octet-stream"`：二进制下载。
- `!(arp || icmp || dns)`：排除常见噪声。
- `ip.addr == 10.0.0.5 && tcp.port == 445`：横向 SMB 线索。

显示过滤器不会改变原始数据包，但会把截断、重传、乱序和分片**隐藏起来**。判断文件是否完整、会话是否异常时，要回到流和原始包，而不是只看过滤器结果。

### 3. 追踪流与导出对象

Wireshark 中常用：

- **Follow → TCP Stream / UDP Stream / HTTP Stream**：查看会话重组后的内容。
- **File → Export Objects**：导出 HTTP、SMB、TFTP、DICOM 等可识别对象。
- **Statistics → Conversations**：排序会话和流量。
- **Analyze → Expert Info**：查看异常提示。
- **Edit → Preferences → Protocols → TLS**：配置 (Pre)-Master-Secret log 文件，解密自己抓取的 TLS 流量。

导出 HTTP 对象：

```bash
tshark -r capture.pcapng --export-objects http,http_objects/
```

导出并不保证文件完整：可能缺少首部、被压缩、分块传输或包含多个响应。导出后要检查文件类型、哈希、长度和关联请求。

### 4. 命令行

`tshark` 适合批量筛选和自动化：

```bash
# 查看文件摘要
capinfos capture.pcapng

# 查看协议层次统计
tshark -r capture.pcapng -q -z io,phs

# 查看 TCP 会话
tshark -r capture.pcapng -q -z conv,tcp

# 查看 HTTP 请求行、主机和 URI
tshark -r capture.pcapng -Y "http.request" \
  -T fields -e frame.number -e frame.time_epoch -e ip.src -e ip.dst \
  -e http.host -e http.request.method -e http.request.uri

# 查看 DNS 查询与响应
tshark -r capture.pcapng -Y "dns" \
  -T fields -e frame.number -e frame.time_epoch -e ip.src -e dns.qry.name -e dns.a

# 查看 TLS ClientHello 中的 SNI
tshark -r capture.pcapng -Y "tls.handshake.extensions_server_name" \
  -T fields -e frame.number -e ip.src -e ip.dst -e tls.handshake.extensions_server_name

# 统计各 IP 的包数和字节数
tshark -r capture.pcapng -q -z endpoints,ip
```

`tcpdump` 适合快速查看：

```bash
tcpdump -nn -r capture.pcap 'tcp port 80'
tcpdump -nn -A -r capture.pcap 'tcp port 80'
tcpdump -nn -X -r capture.pcap 'host 192.0.2.10 and udp port 53'
```

长抓包可以切分：

```bash
editcap -c 10000 capture.pcapng split.pcapng
# 或按绝对时间范围截取
editcap -A "2026-01-01 00:00:00" -B "2026-01-01 01:00:00" capture.pcapng window.pcapng
```

## 四、逐层分析要点

### 1. 链路层与 ARP

关注：

- 源/目的 MAC、EtherType、VLAN 标签。
- ARP 请求/响应：IP 与 MAC 的映射是否反复变化。
- 同一 IP 对应多个 MAC、网关 MAC 被频繁宣告，可能是 ARP 欺骗或网络迁移。
- 大量广播、组播或未知单播，可能提示环路、扫描、配置错误。

### 2. IP 与 ICMP

- 源/目的 IP、TTL、分片标志、IP ID、协议号。
- 大流量、DDoS、地址扫描、ICMP 隧道。
- ICMP 负载可能包含编码数据；不要只把 ICMP 当成 `ping`。
- IP 分片可能被用来绕过检测或隐藏载荷，Wireshark 可重组，但分片丢失时重组会失败。

### 3. TCP 与 UDP

TCP 分析关注：

- 三次握手是否完成（SYN → SYN/ACK → ACK）。
- 谁先发送 RST，RST 是正常拒绝还是中途重置。
- 重传、重复 ACK、乱序、零窗口、窗口满。
- 重传是否来自丢包、链路问题、服务端处理慢或抓包点丢包。
- 会话持续时间、字节数、包方向和应用层响应。
- 端口扫描特征：大量 SYN 无后续 ACK，或对多个端口发送 RST。

UDP 分析关注：

- 无连接，不能仅凭“没有 ACK”判断异常。
- DNS、QUIC、NTP、DHCP、VoIP、游戏和自定义协议都常用 UDP。
- 丢包和乱序在 UDP 上由应用层处理，分析时要看应用语义。
- 固定长度、固定间隔的 UDP 流可能是心跳、隧道或 C2。

### 4. DNS

DNS 既是基础服务，也是常见的取证入口：

- 查询名、查询类型（A、AAAA、TXT、NULL、MX 等）、响应码、TTL、解析结果。
- 高频查询、短间隔随机子域、超长子域名、高熵标签，可能是 DGA 或 DNS 隧道。
- TXT/NULL/CNAME 响应异常大、重复编码数据，可能是数据外传或命令下发。
- 同一域名解析到多个 IP、短 TTL、频繁变化，可能是 Fast-Flux、CDN 或负载均衡。
- NXDOMAIN 比例高，可能是扫描、爆破或 DGA。
- 客户端直接访问外部 DNS、绕过内部解析器，也可能是配置问题或规避。

常用过滤：

```text
dns.flags.response == 0
len(dns.qry.name) > 50
dns.qry.type == 16
dns.resp.len > 200
dns.time > 1
```

### 5. HTTP/HTTPS

HTTP 明文流量可以还原：

- 请求方法、Host、URI、查询参数、User-Agent、Referer。
- 状态码、Content-Type、Content-Length、Location、Set-Cookie。
- 压缩（gzip/deflate/br）和分块传输（chunked）。
- 上传下载文件、表单、JSON、XML、WebSocket 握手。

HTTPS 本身加密，但仍可看到：

- 客户端 IP、服务器 IP、端口、连接时间和流量大小。
- TLS 版本、密码套件、SNI、ALPN、证书链（取决于服务器配置和 TLS 版本）。
- 连接是否复用、证书是否异常、是否有大量握手失败。
- 如果题目提供 `SSLKEYLOGFILE` 或服务器私钥，可在 Wireshark 中解密对应会话；没有密钥时不要声称能直接读出 HTTPS 内容。

### 6. 其他协议

| 协议 | 取证关注点 |
| --- | --- |
| FTP | 控制通道 USER/PASS/RETR/STOR；被动模式的数据连接端口；传输文件 |
| SMTP/POP3/IMAP | 邮件正文、附件、认证信息、发件人/收件人、邮件头 |
| SMB | 共享访问、文件读写、命名管道、认证和横向移动 |
| NTLM/Kerberos | 认证过程、域账号、票据请求和失败 |
| TLS | SNI、证书、版本、告警、密钥日志解密 |
| QUIC/HTTP3 | UDP 上的加密传输，明文元数据更少，关注 SNI（若可见）和流量模式 |
| WebSocket | `Upgrade: websocket`、101 响应、后续帧中的文本/二进制数据 |
| MQTT | 连接、订阅、发布主题和载荷，常见于物联网 |
| Modbus/工控协议 | 功能码、寄存器读写、异常轮询和未授权控制 |
| DHCP | 发现/提供/请求/确认、客户端标识、地址池和异常服务器 |
| NTP | 时间同步、异常频率、放大攻击特征 |

## 五、从流量中提取证据

### 1. HTTP 对象

```bash
mkdir http_objects
tshark -r capture.pcapng --export-objects http,http_objects/
ls -lh http_objects
```

Wireshark 的 **File → Export Objects → HTTP** 也能导出。导出后检查文件头、哈希和是否完整；若文件是压缩或分块传输，可能需要先还原。

### 2. FTP、SMB、TFTP 等

Wireshark 可对部分协议导出对象；否则可以：

- 按 TCP 流重组（Follow TCP Stream）。
- 从流中提取原始字节（Show data as Raw，保存为二进制）。
- 识别协议头、长度字段和文件内容起点。
- 用 `binwalk`、`file`、`foremost` 或对应解析器拆出文件。

### 3. 文本与编码载荷

```bash
# 从 pcap 中提取可打印字符串作为线索
strings -a -n 6 capture.pcapng | less

# 以 ASCII 查看 HTTP 流量
tcpdump -nn -A -r capture.pcapng 'tcp port 80'
```

HTTP 参数、Cookie、User-Agent、DNS 标签、ICMP 负载和 WebSocket 文本帧都可能含有 Base64、Hex、URL 编码或压缩数据。先定位协议字段，再解码，不要对整个文件盲目反复解码。

### 4. TLS 解密

只应对自己控制的客户端/服务端或明确授权的流量进行解密。常见方式：

1. 客户端设置 `SSLKEYLOGFILE`，让浏览器或支持该变量的客户端导出预主密钥/会话密钥。
2. 在 Wireshark 的 TLS 协议设置中指定该文件。
3. 若掌握服务器私钥且密码套件支持，也可导入私钥；前向保密套件通常不能仅凭私钥解密历史会话。
4. 导出 HTTP 对象后仍要按普通流量检查完整性。

密钥日志本身是高度敏感的证据，应限制访问并记录来源。

## 六、流量取证的时间线

把流量事件放到时间线上：

```bash
tshark -r capture.pcapng -T fields \
  -e frame.number -e frame.time_epoch -e ip.src -e ip.dst \
  -e _ws.col.Protocol -e _ws.col.Info > packets.tsv
```

关注：

- 首次外联时间、周期性间隔、持续时长。
- DNS 查询与后续 TCP/UDP 连接的时间关系。
- HTTP 下载/上传与文件系统时间、进程启动、登录事件的对应。
- 握手失败、RST、重传和流量峰值。
- 同一会话中多协议交互（DNS → TCP → TLS → HTTP）。

时间线要标注时区、时间来源、抓包点和时钟偏差，不要只按 `frame.number` 排序当作真实时间顺序。

## 七、常见异常与攻击模式

| 现象 | 可能原因 | 验证方式 |
| --- | --- | --- |
| 大量 SYN 无 ACK | 端口扫描、SYN Flood、抓包点丢包 | 查看目标端口分布、RST/ACK 响应、源数量 |
| 高频 DNS 子域 | DNS 隧道、DGA、CDN 分片 | 看域名长度、熵、TXT/NULL 响应、周期 |
| 长连接低频加密外联 | C2 心跳、云服务、远程管理 | 看间隔、字节数、SNI、进程和主机日志 |
| HTTP 大量 404/401 | 目录扫描、爆破、爬虫 | 看路径分布、User-Agent、状态码和速率 |
| 上传大文件到陌生域名 | 数据外传、备份、云同步 | 看进程、URL、Content-Type、目标信誉 |
| SMB 横向访问 | 内网移动、勒索软件 | 看 445 连接、账号、命名管道、登录事件 |
| ARP 映射频繁变化 | ARP 欺骗、HA 切换 | 对比网关 MAC、主机邻居表、交换机日志 |
| UDP 固定长度心跳 | 自定义协议、VPN、隧道 | 看端口、方向、间隔、载荷特征和进程 |
| TLS 握手异常/证书不匹配 | 中间人、代理、错误配置 | 看证书链、SNI、ALPN、客户端信任库 |

这些模式都不是单独定案的证据。例如 DNS 查询量大可能是正常的软件更新或 CDN，必须结合主机进程、域名信誉、响应内容和时间线。

## 八、CTF 常见题型

1. **HTTP 题**：导出对象、Follow TCP Stream、找 POST 参数、Cookie、下载文件、404 路径中的 flag。
2. **DNS 题**：筛选 `dns.qry.name`，按查询顺序拼接子域，解码 Base64/Hex，或查看 TXT 响应。
3. **ICMP 题**：查看 `data` 字段、请求/响应配对、按顺序提取载荷。
4. **TCP 流题**：Follow TCP Stream，导出 Raw，识别文件头和压缩/编码。
5. **TLS 题**：题目可能提供 `key.log` 或私钥；导入 Wireshark 后导出 HTTP 对象。
6. **FTP/SMB 题**：找认证信息、文件传输、共享目录、压缩包和删除文件。
7. **USB/协议题**：若抓包来自 USB、蓝牙或串行协议，需按对应协议解析；不要把它误当成普通 Ethernet 流量。
8. **恶意流量题**：查可疑域名、User-Agent、周期性连接、下载的二进制和后续外传。

## 九、常见坑点

- **只会用 `strings capture.pcap`**：会漏掉压缩、编码、分片和协议结构，且产生大量噪声。
- **忽略截断**：`snaplen` 太小时应用层数据不完整，导出的文件可能损坏。
- **把显示过滤当原始数据**：过滤器只决定显示，不决定证据是否存在；要回看会话和原始包。
- **把所有 TLS 都当明文**：没有密钥日志或私钥，无法恢复应用层内容；只能分析元数据。
- **把大流量等同于攻击**：备份、更新、视频和 CDN 都可能产生大流量；要看进程、目标和时间模式。
- **忽略抓包点**：不同位置看到的流量可能因 NAT、路由、镜像配置和丢包而不同。
- **不看时间**：抓包时间、主机时间、日志时间可能不同步；应先校准再建立时间线。
- **不记录工具和过滤器**：报告要能让他人复现同样的筛选和提取结果。
