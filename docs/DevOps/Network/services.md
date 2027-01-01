# 网络服务协议

运维每天打交道的服务不只是 Web：时间同步、远程管理、文件传输、设备监控、目录服务和文件共享，都有自己的端口、认证方式、排查方法和安全注意事项。理解这些协议，才能判断“端口通但服务不可用”“认证失败”“被动模式数据连接不通”等问题。

## 一、服务与端口速查

| 服务 | 常用端口/协议 | 主要用途 | 关键排障点 |
| --- | --- | --- | --- |
| NTP | UDP 123 | 时间同步 | 上游可达、时钟偏差、访问控制、虚拟化时钟漂移 |
| SSH | TCP 22 | 远程登录、命令执行、SFTP/SCP、端口转发 | 服务监听、防火墙、认证、主机密钥、连接限制 |
| FTP | TCP 21 控制；主动模式数据从 TCP 20 发出；被动模式使用临时端口 | 文件传输 | 控制通道与数据通道分离、被动端口范围、NAT/ALG |
| FTPS | FTP + TLS（显式/隐式） | 加密 FTP | 证书、协议版本、数据通道 TLS、防火墙 |
| SFTP | TCP 22（SSH 子系统） | 加密文件传输 | 与 FTPS 不同；依赖 SSH 认证和子系统配置 |
| SNMP | UDP 161 查询、162 Trap | 网络设备/服务器监控 | community/用户、ACL、MIB、UDP 可达 |
| LDAP/LDAPS | TCP 389 / 636，或 StartTLS | 目录服务、认证、用户/组查询 | Bind DN、Base DN、TLS、网络、时间同步 |
| SMB | TCP 445（历史版本涉及 137–139） | Windows 文件共享、打印、命名管道 | 认证、签名/加密、共享权限、版本、445 可达 |
| NFS | TCP/UDP 2049（NFSv4 通常 TCP）；旧版还涉及 rpcbind/mountd 等 | Unix/Linux 文件共享 | 导出权限、RPC 端口、防火墙、UID/GID、版本 |

端口是约定不是强制，实际以 `ss -tulpn`、服务配置和设备规则为准。

## 二、NTP

NTP 用于时间同步，UDP 123。时间准确是许多系统正常工作的前提：

- Kerberos 通常要求客户端与 KDC 时间偏差在几分钟内。
- TLS 证书验证依赖系统时间。
- 日志、审计、分布式追踪和取证时间线需要可比性。
- 数据库、分布式锁、定时任务和消息队列可能依赖时钟。

部署要点：

- 使用可靠的上游时间源，企业内可部署内部 NTP 服务器，避免所有主机直接访问外部。
- 配置多台上游并监控同步状态。
- 虚拟化环境注意宿主机时间、时钟漂移和 VM 挂起。
- 网络隔离环境需要内部时间源或明确的时间策略。
- Chrony 常用命令：

```bash
chronyc tracking
chronyc sources -v
timedatectl status
```

排查时先看本机是否同步、偏差多大、上游是否可达，再查防火墙/ACL 是否允许 UDP 123。不要用“手动改时间”掩盖持续漂移问题。

## 三、SSH

- TCP 22，远程登录、命令执行、SFTP、SCP、端口转发。
- 使用主机密钥验证服务器身份，客户端保存到 `known_hosts`；首次连接应核对指纹，不能无脑接受。
- 建议禁用密码登录、使用密钥、限制来源、关闭 root 密码登录、配置失败次数限制、审计登录日志。
- 端口转发分为本地、远程和动态（SOCKS）；排查时注意 `sshd_config` 的 `AllowTcpForwarding`、`GatewayPorts` 等。
- SSH 连接超时/拒绝要区分：网络不可达、TCP 被防火墙拒绝/丢弃、sshd 未监听、认证失败、`MaxStartups`/连接数限制、fail2ban/访问控制。

```bash
ss -lntp | grep ':22'
sshd -T | grep -E 'port|listenaddress|permitrootlogin|passwordauthentication|pubkeyauthentication'
journalctl -u ssh -n 100 --no-pager
```

## 四、FTP / FTPS / SFTP

- **FTP**：控制连接 TCP 21；主动模式下服务器从 TCP 20 连接客户端的数据端口；被动模式下服务器开放一个临时高端口，客户端连接它。大量防火墙问题来自“控制通道能连，数据通道被拦截”。
- **FTPS**：在 FTP 上叠加 TLS（显式/隐式），与 SFTP 不是同一个协议。
- **SFTP**：基于 SSH（通常 TCP 22），不是 FTP over SSH 的简单包装，而是 SSH 文件传输子系统。
- 排查 FTP 要同时检查控制通道、被动端口范围、防火墙/NAT、ALG 和 TLS 配置。

典型现象：`ftp` 能登录、能 `ls`，但 `get/put` 卡住。优先检查被动模式端口范围是否在防火墙放行、NAT 是否修改了载荷中的地址、客户端是否使用被动模式，以及 FTP ALG 是否正常。

## 五、SNMP

- 常用于监控网络设备、服务器和打印机，UDP 161（查询）和 162（Trap）。
- SNMPv1/v2c 使用 community string，明文传输，安全性弱；应尽量使用 SNMPv3（认证和加密），限制访问来源，只读账号最小化权限。
- 关注 MIB/OID、接口计数器、CPU/内存、邻居、设备温度和告警 Trap。
- 排查：`snmpwalk -v3 ...`（需安装 net-snmp 工具）、检查 UDP 161、ACL、community/用户、MIB 是否加载、设备是否启用 SNMP。

## 六、LDAP

- TCP 389（LDAP）、636（LDAPS），也可通过 StartTLS 升级加密。
- 用于目录服务、用户认证、组信息和单点登录后端。
- 排查关注绑定 DN、Base DN、过滤器、TLS 证书、网络连通、防火墙、时间同步（Kerberos 相关认证）和目录服务器日志。
- `ldapsearch -x -H ldap://HOST -b "dc=example,dc=com"` 可做基础查询（参数和认证方式按环境调整）；`ldaps://` 或 `-ZZ`（StartTLS）用于验证加密路径。

## 七、SMB / NFS

- **SMB**：TCP 445（现代 SMB），Windows 文件共享、打印、命名管道和域相关功能；历史版本使用 137–139。关注认证、签名、加密、共享权限、SMB 版本和横向访问。
- **NFS**：Linux/Unix 文件共享，NFSv4 主要使用 TCP 2049；NFSv3 还涉及 rpcbind、mountd、nlockmgr 等动态/固定端口。关注导出权限、root squash、Kerberos/安全选项、防火墙和版本兼容。
- 文件共享排障要同时检查网络端口、RPC 注册、NFS export/共享配置、防火墙、挂载参数、DNS/主机名解析和权限（UID/GID 映射）。

常用检查：

```bash
# SMB 端口与共享枚举（工具需安装，仅限授权环境）
ss -lntp | grep ':445'
smbclient -L //HOST -N

# NFS 导出与挂载（工具需安装）
showmount -e HOST
mount -t nfs4 HOST:/export /mnt/test
```

## 八、服务排查的统一方法

1. **确认服务端状态**：进程是否运行、监听地址/端口、配置语法、日志。
2. **确认客户端到服务端的路径**：DNS、路由、防火墙、NAT、负载均衡、ACL。
3. **确认协议交互**：TCP 是否握手、TLS 是否成功、请求/响应是否匹配。
4. **确认配置语义**：服务端返回的错误是认证、权限、配额、超时还是后端错误。
5. **确认回程**：响应是否能回到客户端，是否被非对称路由或中间设备丢弃。
6. **确认时间与依赖**：NTP、DNS、证书、数据库、缓存等依赖是否正常。

> 服务“启动成功”不等于“对外可用”。监听地址、端口、防火墙、DNS、负载均衡健康检查和客户端网络路径，必须一起验证。
