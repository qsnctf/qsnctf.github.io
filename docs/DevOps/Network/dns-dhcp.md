# DNS 与 DHCP

运维不能只知道服务怎么启动，还要理解服务的工作原理。DNS 决定“域名解析到哪里”，DHCP 决定“主机拿到什么地址”，NTP、SSH、FTP/SFTP、SNMP、LDAP、SMB/NFS 则构成了日常运维的基础服务。它们的配置错误、缓存异常和协议细节，往往是业务故障的根因。

## 一、DNS 基础

### 1. 域名解析过程

以浏览器访问 `www.example.com` 为例：

```text
浏览器/应用
  → 查本机 hosts、缓存、系统解析器（nsswitch.conf 等）
  → 向配置的递归解析器（resolver）发查询
  → 递归解析器查自身缓存
  → 若无缓存，从根服务器开始迭代查询
     根 → .com TLD → example.com 权威服务器
  → 递归解析器获得 A/AAAA 记录并返回客户端
  → 客户端缓存结果，按 TTL 过期
```

- **递归查询**：客户端把“请给我最终答案”交给递归解析器；解析器负责完成后续查询。
- **迭代查询**：解析器向根、TLD、权威服务器逐级查询，通常由递归解析器对上游执行。
- **权威服务器**：保存某个域的实际记录并回答查询。
- **TTL**：记录缓存时间，单位秒。TTL 短有利于快速切换，但会增加查询量和解析器压力；TTL 长减少查询，但变更生效慢。
- **负缓存**：查询不到记录（NXDOMAIN/NODATA）也可能被缓存，影响故障恢复速度。

### 2. 常见记录类型

| 类型 | 含义 | 示例/用途 |
| --- | --- | --- |
| A | IPv4 地址 | `www.example.com. 300 IN A 192.0.2.10` |
| AAAA | IPv6 地址 | `www.example.com. 300 IN AAAA 2001:db8::10` |
| CNAME | 别名，指向另一个域名 | `www → example.com`；注意 CNAME 不能与其他记录在同一名称上共存（DNSSEC 等特殊场景除外） |
| MX | 邮件交换服务器 | 带优先级，数值越小优先级越高 |
| TXT | 文本记录 | SPF、DKIM、DMARC、验证信息等 |
| NS | 域的权威名称服务器 | 委派信息 |
| PTR | 反向解析，IP → 域名 | 常用于邮件和日志 |
| SOA | 区域的起始授权记录 | 主服务器、刷新/重试/过期/负缓存 TTL |
| SRV | 服务位置 | 服务、协议、端口、目标主机 |
| CAA | 证书颁发机构授权 | 限制哪些 CA 可为域签发证书 |

### 3. 正向解析与反向解析

- **正向解析**：域名 → IP（A/AAAA）。
- **反向解析**：IP → 域名（`in-addr.arpa` 或 `ip6.arpa` 下的 PTR）。需要专门配置 PTR 区域，不能指望 A 记录自动生成反向记录。邮件、日志和某些安全策略会检查 PTR/FCrDNS。

### 4. 公共 DNS 与内部 DNS

- **公共 DNS**：面向互联网提供域名解析，如运营商 DNS、公共递归解析服务。
- **内部 DNS**：企业内网解析内部域名、AD 域、服务发现记录。常见通过 `view`/分流、条件转发、私有区域实现内外解析差异。
- **Split-Horizon（分裂视图）**：同一个域名在内网解析到内网地址，外网解析到公网地址；排查时必须确认查询来源和使用的解析器，否则会看到“同一域名在不同机器结果不同”。

### 5. DNS 排查命令

```bash
# 查看系统配置的解析器
cat /etc/resolv.conf
resolvectl status 2>/dev/null

# 查询 A/AAAA/MX/TXT 等
dig www.example.com A
dig www.example.com AAAA
dig example.com MX
dig example.com TXT

# 指定解析器
dig @223.5.5.5 www.example.com

# 跟踪解析路径（需递归解析器或网络允许）
dig +trace www.example.com

# 查看完整响应（含 authority/additional）
dig www.example.com +noall +answer +authority +additional

# 反向查询
dig -x 192.0.2.10

# 检查系统实际解析（受 nsswitch 影响）
getent hosts www.example.com

nslookup www.example.com
```

注意：

- `dig` 默认可能读取 `/etc/resolv.conf` 或使用配置的解析器；`@server` 明确指定服务器。
- `dig` 、`nslookup` 的结果可能受本机缓存、解析器缓存和分流策略影响。
- `getent hosts`/`getent ahosts` 更接近应用程序通过 NSS 实际获得的解析结果，但不同程序可能使用自己的 DoH/DoT 或解析库。
- DNS 使用 UDP 53 时，响应超过限制会设置 TC（Truncated）标志，客户端通常改用 TCP 53 重试；抓包时不要只观察 UDP。

## 二、DNS 常见故障与安全

### 1. 故障排查

| 现象 | 排查方向 |
| --- | --- |
| 域名完全无法解析 | 解析器不可达、53 端口被防火墙阻断、本机 `resolv.conf` 错误、上游无响应 |
| 解析到错误 IP | 缓存 TTL、内部/外部视图、DNS 劫持/污染、 hosts 文件、CDN/负载均衡 |
| 部分机器正常、部分异常 | 不同解析器、不同网段 ACL、DNS 缓存、split-horizon、IPv6/IPv4 差异 |
| 修改记录后不生效 | 旧 TTL 缓存、负缓存、权威服务器未更新、递归解析器/客户端缓存 |
| 解析慢 | 上游服务器慢、超时重试、DNSSEC 验证失败、IPv6 优先但不可达、网络丢包 |
| 解析记录过多/响应大 | 循环 DNS 过多、ANY 查询、DNSSEC 响应、UDP 截断后 TCP 重试 |
| 反向解析失败 | 未配置 PTR 区域、PTR 与 A 不一致、上游拒绝 |

### 2. DNS 安全

- **DNS 缓存投毒/欺骗**：攻击者伪造响应，把域名指向恶意 IP。防御包括 DNSSEC 验证、可信解析器、源端口随机化（现代解析器默认）、EHOST 防护和网络隔离。
- **DNS 劫持**：修改路由器、主机、解析器配置或中间人篡改响应。检查 `resolv.conf`、DHCP 下发的 DNS、路由器配置和证书。
- **DNS 隧道/外传**：通过长子域、TXT/NULL 记录、高频查询把数据编码进出内网。检测特征：超长标签、高熵子域、固定周期、异常记录类型、大量 NXDOMAIN；防御包括受控递归解析器、出站 DNS 限制、日志和检测规则。
- **Dangling CNAME / 子域接管**：CNAME 指向已释放的云资源，攻击者可接管域名。应清理失效解析、监控外部资源释放。
- **DNS 放大/拒绝服务**：开放解析器被利用，限制递归查询来源、启用响应速率限制和上游防护。
- **DNSSEC**：通过签名链验证记录完整性和来源，但不能保密内容；配置错误会导致验证失败，需要在权威和递归两侧都正确部署。

## 三、DHCP

DHCP 用于向主机自动分配 IP、掩码、默认网关、DNS、域名、NTP、PXE 等配置。IPv4 常用端口：服务器 UDP 67，客户端 UDP 68。

### 1. DORA 过程

```text
客户端                                      DHCP 服务器
  |---- Discover（广播） -------------------->|
  |<--- Offer（提议地址/配置） ---------------|
  |---- Request（请求该地址） --------------->|
  |<--- ACK（确认租约） ----------------------|
```

1. **Discover**：客户端寻找 DHCP 服务器，源地址 `0.0.0.0`，目的 `255.255.255.255`（或受限广播）。
2. **Offer**：服务器提供可用地址、掩码、网关、DNS、租约时间等。
3. **Request**：客户端选择一个 Offer，广播请求该地址（确保其他服务器知道未被选中）。
4. **ACK**：服务器确认分配，客户端获得租约；如果地址不可用，可能返回 NAK。

DHCP 中继（Relay）用于跨网段分配地址，会把客户端请求转发给 DHCP 服务器并携带 `giaddr`、Option 82 等信息，服务器据此选择地址池。

### 2. 租约

- 租约时间由服务器配置。
- 客户端通常在租约过半（T1，约 50%）尝试续租（向原服务器 unicast 请求）。
- 若 T1 失败，在 T2（约 87.5%）进入重绑定，广播寻找任何可用服务器。
- 租约到期后地址被回收；客户端重新走 DORA。
- 静态保留（reservation）通过 MAC、客户端标识等方式固定分配地址，适合打印机、服务器和需要稳定地址的设备。

### 3. DHCP 排查

```bash
# 查看租约和客户端状态（命令因发行版/NetworkManager 而异）
ip addr show
ip route show
cat /etc/resolv.conf
journalctl -u NetworkManager --no-pager | tail -n 100
# 或查看 dhclient/dhcpcd/systemd-networkd 日志
```

常见问题：

- 地址池耗尽：服务器无地址可分配，新客户端拿不到地址。
- 中继配置错误：`giaddr` 或路由不对，服务器找不到对应地址池。
- 多个 DHCP 服务器（Rogue DHCP）：分配错误网关/DNS，造成断网或中间人。
- 网关/DNS 未通过 DHCP 下发，主机拿到地址却无法访问外部。
- MAC 随机化或客户端标识变化导致保留地址不生效。
- 租约时间过短：地址频繁续租和变更；过长：地址回收慢，不适合高流动网络。
- 防火墙拦截 UDP 67/68、中继链路、VRRP/HA 切换后的 DHCP 服务。

安全措施：交换机 DHCP Snooping、端口信任、限制 DHCP 服务器接入、记录租约日志、监控地址池使用率、对关键设备使用静态地址或保留。

DNS 解析和 DHCP 地址分配解决的是“找到谁、拿到什么地址”；NTP、SSH、FTP/SFTP、SNMP、LDAP、SMB/NFS 等服务的端口、配置和排查见 [网络服务协议](services.md)。
