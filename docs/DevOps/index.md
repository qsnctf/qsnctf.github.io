# 运维/DevOps

运维与 DevOps 关注系统部署、交付、监控、自动化和运行稳定性。对 CTF 与安全学习来说，容器、镜像、网络、日志和编排能力也常用于搭建靶场、复现实验环境和隔离服务。

## 学习路线

1. [Docker 教程](Docker/index.md)
2. [Git 教程](Git/index.md)
3. [Git 工作流程](Git/workflow.md)
4. [Docker 镜像管理与底座](Docker/image-management-and-foundation.md)
5. [容器生命周期与核心操作](Docker/container-lifecycle-and-operations.md)
6. [Dockerfile 进阶与构建艺术](Docker/dockerfile-advanced-builds.md)
7. [数据持久化与网络矩阵](Docker/storage-and-networking.md)
8. [多容器编排与集群生态](Docker/compose-and-cluster.md)
9. [运维网络知识地图](Network/index.md)
10. [网络基础](Network/basics.md)
11. [IP 地址与子网划分](Network/ip-subnet.md)
12. [交换机、路由与 VLAN](Network/switching-routing.md)
13. [TCP 与 UDP](Network/tcp-udp.md)
14. [DNS 与 DHCP](Network/dns-dhcp.md)
15. [网络服务协议](Network/services.md)
16. [HTTP、HTTPS 与 Web 通信](Network/web.md)
17. [NAT、防火墙与 VPN](Network/nat-vpn.md)
18. [网络排障与抓包](Network/troubleshooting.md)
19. [网络安全与网络架构](Network/security-architecture.md)

学习 Docker 时建议同时关注三个层面：命令怎么用、底层机制为什么这样工作、生产环境中哪些默认行为需要显式约束。

## 运维网络知识

只会安装 Linux、部署服务、配置 Nginx 和重启应用还不够。服务器无法访问、接口超时、DNS 解析错误、内网互通异常，最终都可能涉及网络。建议按“基础 → 协议 → 业务链路 → 排障与架构”的顺序学习：

1. **打基础**：OSI/TCP/IP、数据封装、IP/子网/CIDR、网关、IPv6。
2. **理解转发**：交换机 MAC 表、VLAN/Trunk、ARP、路由表、OSPF/BGP、STP。
3. **理解传输**：TCP 三次握手/四次挥手、重传、窗口、队列、TIME_WAIT/CLOSE_WAIT、常用端口。
4. **理解服务**：DNS 递归/迭代、记录类型、DHCP 租约、NTP、SSH、FTP/SFTP、SNMP、LDAP、SMB/NFS。
5. **面向业务**：HTTP/HTTPS、TLS/证书、Cookie/Session、WebSocket、HTTP/2、HTTP/3、反向代理和负载均衡。
6. **边界与安全**：NAT/SNAT/DNAT/PAT、防火墙/ACL、VPN、DDoS/WAF/IPS、零信任。
7. **排障与设计**：`ping`、`mtr`、`ip`、`ss`、`dig`、`curl`、`tcpdump`、Wireshark；从单机到 VPC、容器和双栈架构。

完整学习地图见 [运维网络知识地图](Network/index.md)，排障时可直接查阅 [网络排障与抓包](Network/troubleshooting.md)。
