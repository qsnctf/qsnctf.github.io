# 网络排障与抓包

这是区分初级运维和成熟运维的重要能力。不能只会使用 `ping`，而是要能够定位问题发生在哪一层、哪一段链路、哪一个方向，并用证据验证假设。

网络排障应遵循一个原则：**从近到远、从底层到上层，一次只验证一个变量，而不是一上来就重启服务。**

## 一、排障方法论

### 1. 先定义问题

在登录服务器之前，先收集：

- 谁受影响：单个用户、单个主机、一个网段、一个可用区，还是所有用户？
- 什么时间开始：是否与发布、变更、扩容、证书到期、网络调整同时发生？
- 什么现象：连接超时、连接被拒绝、重置、DNS 失败、TLS 错误、HTTP 502/504、丢包、延迟高？
- 范围：只影响入站、出站，还是双向？只影响 IPv4、IPv6，还是某个端口/域名？
- 已有什么证据：错误信息、`curl -v`、浏览器开发者工具、访问日志、监控曲线。

### 2. 从近到远、从底层到上层

```text
本机网卡/链路
  → 本机 IP/掩码/路由/邻居
  → 默认网关/同网段
  → 目标 IP/端口（TCP/UDP）
  → DNS
  → TLS
  → HTTP/应用
  → 代理/负载均衡/CDN/防火墙/NAT
  → 回程路径
```

每一层都问三个问题：

1. **包发出去了吗？**
2. **到了对方吗？**
3. **响应回来了吗？**

只在客户端抓包看到 SYN 重传，不代表服务端没收到；可能服务端收到了但回程被丢。只有在中间/服务端抓包，或查看防火墙计数，才能定位方向。

### 3. 保存证据

排障过程中记录：

- 命令、时间、在哪个节点执行、输出。
- 问题复现时间点和时区。
- 路由表、监听端口、防火墙规则、相关配置。
- 抓包文件、pcap 文件名和过滤条件。
- 任何修改及修改前后的对比。

不要只保留“重启后好了”的结论，否则根因没有被定位，问题会复发。

## 二、常用命令

| 命令 | 作用 | 关键点 |
| --- | --- | --- |
| `ping` | 测试 ICMP 连通性和 RTT | ICMP 可能被过滤；通不代表 TCP 通，不通不代表业务不通 |
| `traceroute` | 路径追踪 | 默认可能发 UDP 高端口，可改用 `-I`/`-T`；中间 `*` 可能是过滤 |
| `tracepath` | 路径及 MTU 探测 | 可观察 PMTU，部分网络过滤 ICMP |
| `mtr` | 持续路径诊断（ping+traceroute） | 观察每跳丢包/延迟；看两端方向 |
| `ip addr` | 查看 IP/掩码/接口 | 是否 UP、是否有 IPv4/IPv6、是否重复地址 |
| `ip route`、`ip route get` | 查看路由/实际选路 | 默认网关、直连路由、策略路由 |
| `ip neigh` | ARP/邻居表 | 网关 MAC 是否正确、是否有冲突 |
| `ss -tulnp` | 监听端口和进程 | 监听地址是 `127.0.0.1` 还是 `0.0.0.0`/`::` |
| `ss -tanp` | 已建立/半连接 | 状态、PID、队列、对端 |
| `curl -v` | HTTP/TLS 全流程 | 看连接、证书、请求头、状态码、响应 |
| `dig` | DNS 解析排查 | 指定解析器、记录类型、TTL、响应码 |
| `nslookup` | DNS 查询（交互/兼容） | 传统工具，结果与 `dig` 类似 |
| `tcpdump` | 命令行抓包 | 抓包点、过滤、快照长度、写文件 |
| `ethtool`、`ethtool -S` | 网卡状态/驱动统计 | 速率、双工、链路、CRC、丢包、队列 |
| `nft`、`iptables`、`firewall-cmd` | 查看/管理防火墙 | 规则顺序、状态、接口、目标地址 |
| `iperf3` | 吞吐量测试 | 需要服务端/客户端；测带宽不是测应用 |
| Wireshark | 图形化协议分析 | 过滤 TCP/UDP/DNS/HTTP、追踪流、导出对象 |

吞吐量测试示例（两端需互达，且防火墙放行测试端口）：

```bash
# 服务端（默认 TCP 5201）
iperf3 -s

# 客户端：测试 10 秒上传吞吐；-R 测试下载方向
iperf3 -c SERVER_IP -t 10
iperf3 -c SERVER_IP -t 10 -R

# UDP 测试（需指定目标速率，观察丢包和抖动）
iperf3 -c SERVER_IP -u -b 100M -t 10
```

`iperf3` 测的是两端之间的传输能力，结果会受网卡、CPU、 TCP 参数、虚拟化和中间设备影响；它不能直接解释应用为什么慢。生产环境做压测前应评估对业务的影响。

## 三、一台 Linux 服务器无法访问互联网：最小排查流程

以下命令在客户端执行，接口名、网关和 IP 为示例，请替换为实际值。

### 1. 检查网卡

```bash
ip link
ip addr
ethtool eth0
```

确认：

- 接口是否存在，状态是否 `UP`，是否 `LOWER_UP`。
- 是否有 IPv4 地址、掩码、IPv6 地址。
- 是否有重复地址、`valid_lft` 过期、`tentative`/`dadfailed`。
- 网线/虚拟网卡是否连接，速率和双工是否正常。

### 2. 检查路由和网关

```bash
ip route
ip route get 223.5.5.5
ip neigh
ping -c 4 192.168.1.1
```

确认：

- 默认路由是否存在，下一跳是否正确。
- 目标是否走预期接口。
- 网关是否在本网段，ARP/邻居是否解析成功。
- 网关是否允许该主机访问外网、是否有 ACL/NAT。

注意：网关不响应 ping 也可能正常转发流量；反过来能 ping 通也不代表转发正常，应结合实际 TCP/HTTP 测试。

### 3. 检查公网 IP 连通性

```bash
ping -c 4 223.5.5.5
# 若 ICMP 被过滤，改用 TCP 测试
curl -v --connect-timeout 5 http://223.5.5.5/ 2>&1 | head -n 30
```

`ping` 结果好可以说明一部分 IP 层连通性，但 ICMP 可能被防火墙过滤；DNS 或公网 TCP 失败可能仍然存在。不要只凭 `ping` 下结论。

### 4. 检查 DNS

```bash
cat /etc/resolv.conf
getent hosts www.baidu.com
dig www.baidu.com
dig @223.5.5.5 www.baidu.com
```

判断：

- 是否配置了解析器，解析器是否可达（UDP/TCP 53）。
- 返回的是正确 A/AAAA 记录，还是 NXDOMAIN/SERVFAIL/超时。
- 是 DNS 问题，还是解析到 IP 后连接失败。
- 是否存在内部域名 split-horizon、搜索域或代理配置影响。

### 5. 检查 TCP、TLS 和 HTTP

```bash
curl -v --connect-timeout 5 https://www.baidu.com/ -o /dev/null
```

观察 `curl -v` 输出：

- `Could not resolve host`：DNS。
- `Connection timed out`：路由/防火墙 DROP/目标不可达/回程问题。
- `Connection refused`：目标端口未监听或主动拒绝。
- `SSL certificate problem`：证书、时间、信任库。
- `Empty reply from server`：连接建立但服务端未返回有效 HTTP 响应。
- `Recv failure: Connection reset by peer`：RST，可能是服务、代理、防火墙、NAT 或中间设备。
- HTTP 5xx：应用/代理/后端问题，不一定在客户端网络。

### 6. 检查路径和数据包

```bash
mtr -rwc 50 223.5.5.5
sudo tcpdump -i any -nn -c 100
```

- `mtr` 观察每跳延迟、丢包和路径变化；中间跳丢包不一定是真丢包，重点看目标及上下游是否持续丢包。
- `tcpdump` 可捕获 DNS、TCP 握手、TLS 和 HTTP，验证包是否发出、是否收到、是否重传/RST。抓包时先在客户端、网关/边界、服务端三个点对齐同一时间。

## 四、抓包方法

### 1. 选择抓包点

| 抓包点 | 能看到什么 | 局限 |
| --- | --- | --- |
| 客户端网卡 | 客户端发出/收到的包 | 看不到未经过客户端的流量；本机防火墙前的包取决于位置 |
| 网关/边界 | 跨网段流量 | 可能看不到同网段流量；NAT 前后地址不同 |
| 服务端网卡 | 服务端收到/发出的包 | 看不到被上游丢弃的包；负载均衡后可能是后端视角 |
| 负载均衡/代理 | 客户端到代理、代理到后端 | 需要同时看两侧；TLS 终止后内容不同 |
| 交换机镜像/SPAN | 多主机流量 | 镜像口可能丢包、截断、看不到被交换机丢弃的帧 |

关键故障应在**两个以上点**抓包，并记录时间同步。

### 2. tcpdump 常用命令

```bash
# 抓指定接口，避免反向 DNS 解析，保存完整包
sudo tcpdump -i eth0 -nn -s 0 -w capture.pcapng

# 抓某主机
sudo tcpdump -i eth0 -nn host 192.0.2.10 -w host.pcapng

# 抓某端口
sudo tcpdump -i eth0 -nn tcp port 443 -w tls.pcapng

# 抓 ICMP/DNS
sudo tcpdump -i eth0 -nn 'icmp or udp port 53'

# 实时查看 TCP 标志
sudo tcpdump -i eth0 -nn 'tcp[tcpflags] & (tcp-syn|tcp-fin|tcp-rst) != 0'

# 限制文件大小和数量，避免写满磁盘
sudo tcpdump -i eth0 -nn -s 0 -C 200 -W 5 -w /tmp/roll.pcapng

# 读取并显示 ASCII（可能包含敏感数据）
tcpdump -nn -A -r capture.pcapng 'tcp port 80'
```

过滤表达式在抓包时生效（BPF 语法）；Wireshark 的显示过滤器语法不同。抓包前确认存储空间、权限和隐私/合规要求。

### 3. Wireshark 分析

常用显示过滤器：

```text
ip.addr == 192.0.2.10
tcp.port == 443
tcp.flags.syn == 1 && tcp.flags.ack == 0
tcp.analysis.retransmission
tcp.analysis.duplicate_ack
tcp.analysis.zero_window
tcp.analysis.reset
dns
http
http.request.method == "POST"
tls.handshake.extensions_server_name
tcp.stream eq 3
```

分析顺序：

1. **Protocol Hierarchy**：协议占比、异常协议。
2. **Conversations/Endpoints**：谁在和谁通信，流量最大/连接最多的是谁。
3. **Expert Information**：重传、重复 ACK、RST、零窗口、乱序、校验错误。
4. **Follow TCP/UDP Stream**：还原应用层会话。
5. **Export Objects**：导出 HTTP/SMB/FTP 等对象。
6. **时间线**：按帧时间对照 DNS、TCP、TLS、HTTP 和应用日志。

TCP 重传多可能是丢包、拥塞、链路错误或抓包点丢包；RST 可能来自服务端拒绝、中间防火墙、NAT 超时或连接清理。必须结合两端抓包和日志判断。

### 4. TLS 解密

只对自有/授权流量解密。客户端可设置 `SSLKEYLOGFILE` 导出密钥，然后在 Wireshark 的 TLS 协议设置中加载。没有密钥日志或可用私钥时，HTTPS 内容不可见，只能分析 IP、端口、SNI、证书（视 TLS 版本）、流量大小和时间。

## 五、八个典型故障场景

### 场景 1：服务器能 Ping 通，但 SSH 无法连接

**判断方向**：ICMP 通说明至少一部分 IP 连通性存在，但 SSH 是 TCP 22，可能被端口/服务/防火墙/认证阻断。

排查：

```bash
# 客户端
ping -c 4 HOST
nc -vz -w 5 HOST 22
ssh -vvv HOST

# 服务端
ss -lntp | grep ':22'
systemctl status sshd
journalctl -u sshd -n 100 --no-pager
tail -n 100 /var/log/auth.log 2>/dev/null
nft list ruleset 2>/dev/null | head -n 80
```

判断：

- `nc` 超时：SYN 未到达或被丢弃；查路由、ACL、安全组、防火墙、sshd 是否监听非 22 端口。
- `nc` 立即拒绝：收到 RST；可能是端口未监听、防火墙 REJECT、TCP Wrapper/上游设备拒绝。
- TCP 建立但 `ssh` 卡在 `banner exchange` 或认证：查 `MaxStartups`、PAM、DNS 反向解析、账号锁定、fail2ban、sshd 日志、客户端密钥。
- 本机 `ss` 看不到 22：sshd 未启动、监听在别的地址/端口，或被 socket 激活/容器网络隔离。
- `ListenAddress 127.0.0.1`：只能本机连接；改为内网地址或 `0.0.0.0` 前先评估暴露面。
- 只允许特定来源：查 `AllowUsers`/`AllowGroups`、`Match Address`、防火墙白名单、云安全组。
- 服务端抓包看到 SYN 但没回 SYN/ACK：查入站防火墙/内核/sshd 队列。
- 服务端回了 SYN/ACK，客户端没收到：查回程路由、NAT、云安全组出站、边界防火墙。

### 场景 2：IP 可以访问，域名无法访问

这是典型的 DNS、虚拟主机或 SNI 问题，不一定是“网络不通”。

排查：

```bash
# 解析测试
dig example.com
dig @223.5.5.5 example.com
getent ahosts example.com
cat /etc/resolv.conf
cat /etc/hosts

# 绕过 DNS 直接验证 IP + Host/SNI
curl -v --resolve example.com:443:203.0.113.10 https://example.com/
curl -v -H 'Host: example.com' http://203.0.113.10/
```

判断：

- `dig` 无结果/超时：DNS 服务器不可达、53 端口被拦、域名无记录或解析器配置错误。
- `dig` 返回错误 IP：查 AAAA/A 记录、TTL 缓存、split-horizon、CDN、 hosts。
- 直接 IP 能访问但 Host 不匹配：Nginx/网关虚拟主机配置、SNI 证书、CDN 回源 Host。
- 只有某台机器异常：该机 `resolv.conf`、NSS、DNS 缓存、代理/DoH、IPv6 优先级。
- 域名解析到 IPv6，但 IPv6 不通：客户端可能等待 AAAA 连接超时；检查双栈和 Happy Eyeballs。
- 浏览器使用代理/DoH：`dig` 与浏览器实际解析结果可能不同。

### 场景 3：本机能访问网站，其他机器无法访问

优先怀疑服务监听地址、入站防火墙/安全组、网络范围和上游负载均衡。

排查：

```bash
# 服务端
ss -tulnp | grep ':443'
ip addr
nft list ruleset 2>/dev/null
# 云环境查看安全组、NACL、防火墙、负载均衡后端健康

# 客户端
curl -v http://SERVER_IP:PORT/
traceroute -T -p PORT SERVER_IP
```

判断：

- 服务端监听 `127.0.0.1:8080`：本机可访问，其他机器不行；改为监听内网/全部接口或通过反向代理转发。
- 监听 `10.0.0.5:8080`，但客户端访问的是另一网段/公网 IP：检查 NAT/端口映射。
- 本机防火墙/云安全组只允许 `127.0.0.1` 或管理网段：按最小权限放行真实客户端网段。
- 本机能访问是因为本机走了代理/ hosts/不同 DNS：对比两端解析与路由。
- 负载均衡后端健康检查失败：客户端访问的是 VIP，本机直连后端正常但 VIP 不可用。
- 只允许内网来源的 ACL/WAF：外部客户端被拒。
- 回程路由：服务端收到请求但响应没有回到客户端网段。

### 场景 4：TCP 连接成功，但 HTTP 返回 502

502 表示代理/网关与上游之间的 HTTP 交互失败，不代表客户端到代理的 TCP 有问题。排查重点是代理到后端的连接、后端进程和响应。

```bash
# 在 Nginx/代理主机
nginx -T 2>/dev/null | grep -n -E 'upstream|proxy_pass|server ' | head -n 80
tail -n 100 /var/log/nginx/error.log
journalctl -u nginx -n 50 --no-pager

# 直接访问后端，验证业务本身
curl -v http://10.0.20.11:8080/health
curl -v -H 'Host: example.com' http://10.0.20.11:8080/
ss -lntp | grep ':8080'

# 后端主机
systemctl status app
journalctl -u app -n 100 --no-pager
```

常见原因：

- 后端进程崩溃、未启动、监听地址/端口与 `proxy_pass` 不一致。
- 后端返回了非 HTTP 响应（例如直接关闭连接、TLS 连到明文端口、HTTP/2 到只支持 HTTP/1.1 的服务）。
- 上游 DNS 解析失败/解析到错误 IP，或后端主机不可达。
- 后端响应头过长、响应格式错误、连接被提前重置。
- 代理到后端的 TLS 证书验证失败（如 `proxy_ssl_verify on`）。
- 后端线程池/连接池耗尽，连接被拒绝或重置。
- WAF/网关规则拦截后端响应，返回 502（需查看对应设备日志）。

区分 502 与 504：502 更偏“连上但响应无效/连不上”，504 更偏“连上但没在超时时间内响应”。如果直接访问后端正常，而通过代理 502，继续查代理配置、网络、Host/SNI、TLS 和后端健康检查。

### 场景 5：服务器网络时通时断

间歇性故障需要**长期观测 + 多点抓包**，不能只看一次 `ping`。

```bash
# 网卡和链路错误
ip -s link
ethtool eth0
ethtool -S eth0 | grep -iE 'err|drop|crc|miss|reset'

# 路径延迟/丢包（持续采样）
mtr -rwc 100 223.5.5.5
mtr -rwc 100 -T -P 443 203.0.113.10

# 环形抓包，保留问题发生时的包
sudo tcpdump -i eth0 -nn -s 0 -C 200 -W 10 -w /tmp/roll.pcapng

# 系统日志
journalctl -k --since '1 hour ago' --no-pager
```

排查维度：

- **物理/链路**：网线、光模块、交换机端口、CRC/丢包、双工、速率、链路 flap。
- **二层**：STP 拓扑变化、MAC 漂移、广播风暴、ARP 冲突、VLAN 配置不一致。
- **三层**：路由抖动、主备切换、非对称路由、TTL、MTU、策略路由。
- **传输层**：重传、乱序、零窗口、连接队列满、NAT/conntrack 超时。
- **应用层**：健康检查间隔、超时、重试、连接池、GC/线程池耗尽。
- **负载均衡/HA**：主备切换、后端摘除/恢复抖动、会话同步。
- **无线/虚拟化**：WiFi 干扰、宿主网络拥塞、虚拟交换机丢包、宿主机迁移。

判断丢包要看**持续性和方向**：源端到目标端都丢，还是只有回程；是某个中间跳丢还是目标丢；是否与业务高峰、备份、监控、邻居流量相关。中间路由器对 ICMP 限速会造成“假丢包”，应以端到端 TCP 重传、应用超时和两端抓包为准。

### 场景 6：服务器能访问外网，但外网无法访问服务器

这是“出站正常、入站不通”的典型架构问题。服务器主动发起连接时，NAT/防火墙会建立状态；外部主动连接服务器则必须有明确的入站路径。

排查清单：

1. 服务器是否有公网 IP，还是只有私网 IP；公网入口是 EIP、SLB、NAT 网关还是端口映射。
2. 是否有 DNAT/端口映射规则，映射到正确的内网 IP 和端口。
3. 云安全组/网络 ACL/边界防火墙是否允许入站；IPv4/IPv6 是否都配置。
4. 负载均衡是否监听、后端池是否健康、是否有 HTTPS/TCP 监听。
5. 服务是否监听 `0.0.0.0`/`::`/内网 IP，而不是 `127.0.0.1`；本机防火墙是否放行。
6. 回程路由是否存在；NAT 设备是否正确处理返回流量。
7. 运营商/上游是否封锁端口（如 80/443 的备案/策略限制、云厂商端口限制），或公网 IP 被安全策略封禁。
8. 是否被 DDoS/防火墙/WAF 封禁了来源 IP。

验证要从外部独立网络（手机热点/另一云主机/拨测点）访问，避免在服务器本机用公网 IP 做“回环访问”误判。服务器本机访问公网 IP 成功，可能走的是本机路由或 Hairpin NAT，不代表外部可达。

### 场景 7：大量 TIME_WAIT 或 CLOSE_WAIT

先确认是哪种状态、属于哪个进程、连接方向如何：

```bash
ss -tan state time-wait | wc -l
ss -tan state close-wait | wc -l
ss -tanp state close-wait
ss -tanp state time-wait | head -n 50
ss -s
```

**TIME_WAIT**：

- 本机作为主动关闭方，等待 2MSL，属于正常 TCP 行为。
- 高并发短连接（短 HTTP 请求、短数据库连接、未复用连接）会积累大量 TIME_WAIT。
- 如果本机是客户端，可评估使用连接池、keep-alive、长连接；如果本机是服务端，检查是谁先关闭连接、是否因响应头/协议导致短连接。
- 不要盲目缩短 TIME_WAIT 或开启激进的 `tcp_tw_reuse`；可能影响连接可靠性和旧报文隔离，需结合内核版本、业务和压测验证。

**CLOSE_WAIT**：

- 本端收到了对端 FIN，但本地应用没有关闭套接字。
- 大量 CLOSE_WAIT 通常说明连接泄漏、应用阻塞、线程池耗尽或代码路径未 `close()`。
- 排查进程 FD 数量、线程栈、应用日志、连接池和上游行为，而不是只调内核参数。
- 进程重启可暂时释放，但必须找到泄漏根因。

补充看：

```bash
ulimit -n
cat /proc/<PID>/limits
ls /proc/<PID>/fd | wc -l
netstat -s | grep -iE 'listen|overflow|retrans|reset'
nstat -az | grep -iE 'ListenOverflows|ListenDrops|TCPAbort'
```

### 场景 8：网卡流量很高，是正常业务还是异常流量

先建立“正常基线”，再看方向、协议、进程和时间模式。

```bash
# 接口速率/错误
ip -s link
ethtool eth0

# 每秒收发、错误和丢包（sysstat）
sar -n DEV 1 30
sar -n EDEV 1 30

# 实时按进程/连接查看（工具需安装）
iftop -i eth0
nload eth0
nethogs eth0

# 套接字/ESTABLISHED 统计
ss -s
ss -tn state established | wc -l
```

抓包采样：

```bash
# 只抓包头，限制数量，降低对生产的影响
sudo tcpdump -i eth0 -nn -s 96 -c 10000 -w /tmp/sample.pcapng
```

判断：

- **方向**：入站高还是出站高？出站高可能是备份、同步、日志上传、数据外传、DDoS 反射或攻击。
- **协议/端口**：是否是业务端口、DNS、SMB、备份、视频、BT/下载、扫描、UDP 放大？
- **对端**：是正常上游/CDN/对象存储，还是陌生 IP/大量随机目标？
- **连接数**：少量大流量连接（备份/视频）还是大量短连接（扫描/DDoS/爬虫）？
- **时间模式**：与业务高峰/定时任务一致，还是持续异常、周期性心跳、突然尖峰？
- **错误计数**：CRC、dropped、overrun、FIFO 升高提示链路/队列/驱动问题。
- **应用指标**：QPS、响应时间、错误率、线程数是否同步变化。
- **安全设备**：WAF/IPS/DDoS/防火墙日志是否告警。

不要只凭 `iftop` 的一个峰值判断攻击。应结合基线、业务日历、连接分布、进程和日志；必要时用 NetFlow/流量镜像做长时间分析。

## 六、按阶段定位的速查表

| 阶段 | 典型表现 | 检查 |
| --- | --- | --- |
| 物理/链路 | 接口 DOWN、CRC 错误、速率异常 | `ip link`、`ethtool`、`ip -s link`、交换机端口 |
| 二层 | 同网段不通、ARP 失败、VLAN 不通 | `ip neigh`、`bridge vlan`、MAC 表、STP |
| 三层 | 网关不可达、跨网段不通、丢包 | `ip route get`、`traceroute`、`mtr`、防火墙计数 |
| 传输层 | 连接超时/拒绝、重传、队列满 | `ss`、`nstat`、`tcpdump`、conntrack |
| DNS | 域名无法解析/解析错 | `dig`、`getent`、`resolv.conf`、DNS 日志 |
| TLS | 证书错误、握手失败 | `openssl s_client`、`curl -v`、系统时间、信任库 |
| HTTP | 4xx/5xx、重定向、超时 | `curl -v`、代理/应用日志、上游健康检查 |
| 应用 | 响应慢、业务报错 | 应用日志、线程/连接池、数据库、依赖服务 |

## 七、最后的建议

- 排障前先保存证据，尤其是可以复现问题的抓包和日志。
- 生产环境不要随意使用 `tcpdump -i any` 长时间全量抓包，可能写满磁盘、暴露敏感数据和影响性能。
- 修改防火墙/路由/VLAN 前准备好回滚和带外管理，避免把自己锁在系统外。
- 用“假设—验证—结论”的方式记录过程：先写下你认为问题在哪一层，再用什么命令验证，结果支持还是推翻假设。
- 问题解决后补充监控、日志、告警、容量和自动化检查；真正的运维能力体现在让同类问题不再重复发生。
