# Linux 取证

Linux 取证的对象包括服务器、虚拟机、云主机、容器和嵌入式设备。Linux 的日志分散、配置透明、发行版差异大，同一个行为可能同时留下认证日志、进程记录、文件时间戳、Shell 历史、审计记录和网络连接痕迹。

Linux 取证的第一步不是敲 `grep`，而是确定：**要调查的是运行中的主机，还是磁盘镜像/云盘快照？**

## 一、采集原则

### 1. 在线主机

对运行中的 Linux 主机，先记录系统状态，再按易失性顺序采集：

```text
时间/时区/主机名/内核/启动时间
→ 内存（条件允许时）
→ 进程、线程、命令行、环境变量
→ 网络连接、套接字、路由、ARP/邻居表
→ 登录会话、用户、权限、定时任务
→ 日志、审计记录、Shell 历史
→ 文件、配置、软件包、容器
```

在线采集会改变系统状态，例如执行命令可能更新 atime、生成 Shell 历史、触发日志写入。应尽量使用可信的只读工具和独立存储介质，并把采集命令本身记录到证据清单。

### 2. 离线镜像

拿到磁盘镜像或云盘快照后：

- 保持原镜像只读，复制工作副本。
- 先识别分区、文件系统和 LVM/RAID/LUKS 结构。
- 以只读方式挂载，或直接使用 TSK 读取。
- 不要从可疑镜像启动系统；启动会写入日志、创建临时文件、触发服务并改变证据。

Linux 磁盘可能使用 LVM、mdraid、LUKS、XFS、Btrfs 等结构。`file`、`mmls`、`fsstat`、`lsblk`、`pvs`、`vgs`、`lvs` 等可帮助识别，但离线激活 LVM/RAID 时要格外小心，避免自动修复或重组写入。

## 二、Linux 日志体系

不同发行版和初始化系统路径可能不同，常见日志如下：

| 日志 | 常见路径 | 用途 |
| --- | --- | --- |
| 认证日志 | `/var/log/auth.log`（Debian/Ubuntu）、`/var/log/secure`（RHEL/CentOS） | SSH、sudo、su、PAM、用户切换 |
| 系统日志 | `/var/log/syslog`、`/var/log/messages` | 服务启停、内核、网络、硬件和系统事件 |
| 内核日志 | `dmesg`、`/var/log/kern.log` | 驱动、文件系统、OOM、网络和硬件错误 |
| 启动日志 | `/var/log/boot.log`、`journalctl -b` | 启动过程、服务失败 |
| 计划任务日志 | `/var/log/cron`、`/var/log/syslog`、`journalctl -u cron` | cron 执行记录 |
| 审计日志 | `/var/log/audit/audit.log` | 系统调用、文件访问、权限变更、命令执行（需配置 auditd） |
| 登录记录 | `/var/log/wtmp`、`/var/log/btmp`、`/var/log/lastlog` | 登录/注销、失败登录、最后登录时间 |
| 软件包日志 | `/var/log/dpkg.log`、`/var/log/apt/history.log`、`/var/log/yum.log`、`dnf` history | 安装、升级、卸载记录 |
| Web 日志 | `/var/log/nginx/`、`/var/log/apache2/`、`/var/log/httpd/` | 访问、错误、请求来源和路径 |
| 数据库日志 | MySQL/MariaDB、PostgreSQL、Redis 各自日志目录 | 查询错误、认证、慢查询、启动停止 |
| 容器日志 | `/var/lib/docker/containers/`、`/var/log/pods/`、journald | 容器启动、标准输出、运行时事件 |

### 1. journald

`journald` 日志通常位于 `/var/log/journal/<machine-id>/` 或 `/run/log/journal/`。离线查看时，可以指定日志目录：

```bash
journalctl -D /mnt/evidence/var/log/journal --no-pager
journalctl -D /mnt/evidence/var/log/journal -u ssh --since "2026-01-01" --until "2026-01-02"
journalctl -D /mnt/evidence/var/log/journal -p err..alert --no-pager
```

`journalctl -D` 读取离线 journal 目录，`-u` 指定 unit，`-p` 指定优先级，`--since/--until` 过滤时间。实际参数以本机版本为准；先看 `journalctl --help`。

### 2. 登录与认证

```bash
last -f /mnt/evidence/var/log/wtmp
lastb -f /mnt/evidence/var/log/btmp
lastlog -R /mnt/evidence
```

`last` 读取 wtmp，`lastb` 读取失败登录 btmp，`lastlog` 可查看最后登录时间。离线使用时注意对应文件是否存在、是否为空、是否被轮转或清除。

认证日志中重点关注：

- `Accepted`：SSH 登录成功，包含用户、来源 IP、认证方式。
- `Failed password`、`Invalid user`：失败登录和用户名枚举。
- `sudo`：命令执行、提权失败或成功。
- `su`：用户切换。
- `session opened/closed`：会话起止。
- `pam_unix`、`pam_faillock`：认证和锁定策略。
- `CRON`：定时任务执行。

## 三、用户与权限痕迹

### 1. 账号文件

| 文件 | 内容 |
| --- | --- |
| `/etc/passwd` | 用户、UID、GID、主目录、登录 Shell |
| `/etc/shadow` | 密码哈希、有效期、锁定状态（需 root 或离线读取） |
| `/etc/group`、`/etc/gshadow` | 组和成员 |
| `/etc/sudoers`、`/etc/sudoers.d/` | sudo 授权规则 |
| `/etc/ssh/sshd_config`、`/etc/ssh/sshd_config.d/` | SSH 服务配置 |
| `/home/*/.ssh/authorized_keys`、`/root/.ssh/authorized_keys` | 免密登录公钥 |
| `/var/log/faillock/`、`/var/run/faillock/` | 登录失败锁定记录 |

检查异常账号：

```bash
# 在离线挂载目录或只读副本上分析时替换根路径
awk -F: '$3 == 0 {print}' /mnt/evidence/etc/passwd
awk -F: '$2 !~ /^[*!]/ {print $1 ":" $2}' /mnt/evidence/etc/shadow
```

重点看：UID 为 0 的非 root 账号、空密码或可登录账号、新增用户、异常 Shell、重复 UID、sudoers 中的 NOPASSWD、authorized_keys 中不认识的公钥。

### 2. 登录会话

```bash
who -a
w
users
last -F
```

在线系统中，`who`/`w` 读取 utmp，`last` 读取 wtmp。不同发行版可能使用 systemd-logind 或 utmp，记录完整性不一。不要只依赖 `w` 判断是否有人登录。

## 四、Shell 历史与用户活动

### 1. Shell 历史

常见位置：

```text
/home/<user>/.bash_history
/home/<user>/.zsh_history
/home/<user>/.local/share/fish/fish_history
/root/.bash_history
```

注意：

- 历史文件可能被禁用（`HISTFILE=/dev/null`、`HISTCONTROL`、`unset HISTFILE`）或被清理。
- 命令可能跨多行、包含重定向、管道、编码或变量；不能只按行猜测。
- 多个终端会话可能覆盖历史，历史顺序不等于真实时间顺序。
- zsh 可能保存扩展时间戳，bash 历史默认不一定带时间。
- 历史中存在某条命令不等于它一定成功执行，要结合日志、文件时间戳、进程记录和网络流量验证。

### 2. 其他用户痕迹

- `.viminfo`、`.lesshst`、`.python_history`、`.mysql_history`、`.psql_history`、`.sqlite_history`。
- `.ssh/known_hosts`、`.ssh/config`：连接过的目标主机和跳板。
- `.wget-hsts`、`.curlrc`、`.gitconfig`、`.npmrc`、`.docker/config.json`。
- `.config/`、`.local/share/`、`.cache/` 中的浏览器、编辑器、云盘、开发工具和桌面应用数据。
- 桌面环境的最近文件、回收站、缩略图缓存和自动启动项。
- `~/.local/share/systemd/user/`、`~/.config/systemd/user/` 中的用户级 systemd 单元。

## 五、进程、内核与内存态痕迹

### 1. 进程信息

在线系统中：

```bash
ps auxwwf
ps -eo pid,ppid,user,lstart,etime,stat,cmd --sort=start_time
```

重点字段：

- `PID`、`PPID`：进程和父进程，用于还原进程树。
- `USER`、`UID`：运行账号，是否异常以 root 运行。
- `START`/`lstart`：启动时间，是否晚于入侵时间。
- `STAT`：僵尸、停止、睡眠、运行等状态。
- `CMD`：完整命令行，注意参数中可能包含路径、URL、编码数据。

`/proc` 提供更细粒度的运行时信息：

```bash
ls -l /proc/<PID>/exe /proc/<PID>/cwd
tr '\0' ' ' < /proc/<PID>/cmdline; echo
tr '\0' '\n' < /proc/<PID>/environ
cat /proc/<PID>/maps
ls -l /proc/<PID>/fd
cat /proc/<PID>/mountinfo
```

- `exe` 指向可执行文件，可能显示 `(deleted)`，表示原文件已被删除但进程仍运行。
- `cwd` 是当前工作目录。
- `cmdline`、`environ` 以 NUL 分隔，直接 `cat` 不可读。
- `maps` 显示内存映射，可用于发现匿名可执行映射、异常共享库。
- `fd` 显示打开的文件、套接字和管道。
- 如果 `/proc/<PID>/exe` 已被删除，可以尝试从 `/proc/<PID>/exe` 复制或通过内存取证恢复。

### 2. 内核模块与 rootkit 迹象

```bash
lsmod
cat /proc/modules
cat /proc/sys/kernel/tainted
```

可疑迹象：

- 模块名、路径与已安装包不匹配。
- `lsmod` 与 `/proc/modules`、`/sys/module` 不一致。
- 进程在 `ps` 中不可见，但 `/proc` 中存在。
- `/proc/net`、`ss`、`lsof` 与抓包或防火墙计数器不一致。
- `dmesg` 中出现异常模块、Oops、taint 标记。
- `/etc/ld.so.preload` 或 `LD_PRELOAD` 指向未知共享库。
- 系统调用表、网络协议钩子或中断表被修改。

不要只凭某一个“rootkit 检测工具”的告警下结论。rootkit 检测应结合离线内核模块分析、内存镜像、文件完整性和启动项。

### 3. 挂载与容器

```bash
cat /proc/mounts
findmnt -R /
df -hT
lsblk -f
```

关注异常挂载：只读系统被重新挂载为可写、隐藏目录挂载到 `/tmp` 或其他位置、bind mount 覆盖系统文件、容器挂载宿主机敏感目录。

容器场景还需检查：

- Docker/Podman 容器列表、镜像、启动参数、挂载和环境变量。
- Kubernetes Pod、Deployment、ServiceAccount、Secret、NetworkPolicy、RBAC。
- 容器逃逸线索：`privileged`、`hostPID`、`hostNetwork`、挂载 `docker.sock`、宿主机路径挂载、危险 capability。
- 容器镜像层中的脚本、后门、异常二进制和启动命令。

## 六、网络状态

在线主机上：

```bash
ss -tulpn
ss -tnp
ip addr
ip route
ip neigh
cat /etc/resolv.conf
```

- `ss -tulpn`：TCP/UDP 监听端口、进程和用户。
- `ss -tnp`：已建立的 TCP 连接及进程。
- `ip route`：路由表，检查异常路由、默认网关和多网卡策略路由。
- `ip neigh`：ARP/邻居表，检查重复 IP、异常 MAC。
- `/etc/resolv.conf`：DNS 配置，是否被篡改成恶意解析器。

离线镜像中可以查看：

- `/etc/hosts`、`/etc/resolv.conf`、`/etc/nsswitch.conf`。
- `/etc/network/interfaces`、`/etc/netplan/`、NetworkManager 配置。
- `iptables-save`、`nft list ruleset` 的保存文件或配置。
- NetworkManager、systemd-networkd、dhcpcd、cloud-init 日志。
- 应用配置文件中的代理、上游地址、连接串和证书路径。

## 七、持久化机制

Linux 持久化位置多且分散，常见包括：

| 机制 | 位置/检查点 |
| --- | --- |
| cron | `/etc/crontab`、`/etc/cron.d/`、`/etc/cron.{hourly,daily,weekly,monthly}/`、`/var/spool/cron/`、用户 crontab |
| systemd | `/etc/systemd/system/`、`/lib/systemd/system/`、`/usr/lib/systemd/system/`、用户级 `~/.config/systemd/user/`、timer |
| init 脚本 | `/etc/init.d/`、`/etc/rc.local`、SysV/Upstart 配置 |
| Shell 启动脚本 | `/etc/profile`、`/etc/profile.d/`、`/etc/bash.bashrc`、用户 `.bashrc`、`.profile`、`.zshrc` |
| SSH | `authorized_keys`、`sshd_config` 中的 `AuthorizedKeysCommand`、`ForceCommand`、`PermitRootLogin`、端口转发配置 |
| 动态链接 | `/etc/ld.so.preload`、`LD_PRELOAD`、`/etc/ld.so.conf.d/` |
| PAM | `/etc/pam.d/` 中的自定义模块、`pam_exec` |
| 定时/异步任务 | `at`、`batch`、`anacron`、`systemd-run`、`cron` |
| 服务与守护进程 | 新增服务、修改 `ExecStart`、`Restart=`、`User=` |
| 内核 | 内核模块、eBPF、netfilter 钩子、内核参数 |
| Web/应用 | WebShell、计划任务插件、数据库存储过程、应用启动钩子、容器 entrypoint |
| 云/容器 | cloud-init、user-data、Kubernetes admission webhook、DaemonSet、initContainer |

排查持久化时，先枚举最近修改或新增的配置，再逐个核对文件内容、权限、时间戳、哈希和对应进程/日志。

## 八、软件包、文件完整性与时间线

### 1. 软件包记录

Debian/Ubuntu：

```bash
cat /mnt/evidence/var/log/dpkg.log
cat /mnt/evidence/var/log/apt/history.log
```

RHEL/CentOS/Fedora：

```bash
cat /mnt/evidence/var/log/yum.log
dnf --installroot=/mnt/evidence history
```

软件包装记录可以说明某个服务、工具或恶意包是否被安装/卸载。注意日志可能被轮转；较老的记录在 `.gz` 文件中。

### 2. 文件完整性

- 对比包管理器数据库中的文件清单和哈希（`dpkg -V`、`rpm -Va` 等，离线使用需指向正确根目录）。
- 检查 SUID/SGID、文件 capabilities、世界可写目录、异常所有者。
- 查找最近修改的二进制、脚本、配置和 Web 目录文件。
- 检查 `/tmp`、`/dev/shm`、`/var/tmp`、`/run` 中的可执行文件和隐藏目录。
- 检查可疑文件的时间戳是否早于系统安装时间，或与文件系统日志矛盾。

### 3. 时间线

Linux 时间线不要只看 `mtime`。至少结合：

- 文件 `atime`、`mtime`、`ctime`、`btime`（文件系统支持时）。
- 认证日志、Shell 历史、cron 日志、Web 日志。
- 软件包安装时间、systemd 单元启用时间。
- 进程启动时间和网络连接建立时间。
- 内存镜像中的时间信息（如可获得）。

文件系统时间可通过 `stat`、`debugfs`、`istat`、plaso 等获取。`ctime` 是 inode 变更时间，不是创建时间；`btime` 在部分文件系统和挂载方式下不可用。不要把 `mtime` 当作“文件创建时间”。

## 九、常用检查流程

```text
1. 识别系统与时间
   cat /etc/os-release; uname -a; timedatectl; uptime

2. 记录运行状态
   ps auxwwf; ss -tulpn; ip addr; ip route; last -F; w

3. 查用户与登录
   /etc/passwd; /etc/shadow; sudoers; authorized_keys
   auth.log/secure; last/lastb/lastlog; auditd

4. 查进程与网络
   /proc/<PID>; lsmod; lsof; ss; 抓包/连接表

5. 查持久化
   cron; systemd; rc.local; profile; ld.so.preload; services

6. 查文件与软件
   最近修改文件; SUID/SGID; capabilities; 包日志; Web 目录; /tmp

7. 查应用
   Nginx/Apache 日志; 数据库; 容器; 云元数据/init 配置

8. 关联时间线并记录结论
```

常用命令：

```bash
# 查看系统与启动时间
cat /etc/os-release
uname -a
uptime -s

# 列出监听端口和进程
ss -tulpn

# 列出最近修改的文件（在离线挂载目录上分析时替换起始路径）
find /mnt/evidence -xdev -type f -mtime -7 -printf '%TY-%Tm-%Td %TH:%TM:%TS %p\n' 2>/dev/null | sort

# 查找 SUID 文件（离线时限定挂载目录）
find /mnt/evidence -xdev -perm -4000 -type f 2>/dev/null

# 查看文件 capabilities
getcap -r /mnt/evidence 2>/dev/null

# 查看用户 crontab
ls -la /mnt/evidence/var/spool/cron/crontabs/ 2>/dev/null
cat /mnt/evidence/etc/crontab 2>/dev/null

# 查看 ld.so.preload
cat /mnt/evidence/etc/ld.so.preload 2>/dev/null
```

在离线根目录上运行 `find` 时，`-xdev` 可以避免跨越到已挂载的其他文件系统；路径、权限和伪文件系统可能造成大量错误，应先确认挂载结构再分析。

## 十、CTF 常见套路

- **隐藏文件与目录**：`ls -la`、`find`、`tree`，关注 `.` 开头目录、双层扩展名、空格和 Unicode 文件名。
- **Shell 历史**：flag 可能藏在命令参数、环境变量、base64 字符串或被删除的命令中。
- **日志关键字**：Web 访问日志中的特殊 URL、认证日志中的来源 IP、cron 日志中的脚本路径。
- **持久化文件**：cron、systemd service/timer、`.bashrc`、`/etc/ld.so.preload`。
- **用户与权限**：新增 UID 0 用户、authorized_keys、sudoers、SUID 二进制。
- **进程与 `/proc`**：从 cmdline、environ、maps、fd 找路径、密钥和网络连接。
- **容器**：镜像层、环境变量、挂载卷、entrypoint、Dockerfile 和构建历史。
- **时间线**：把日志时间换算为 UTC，再与文件 mtime、进程启动时间和流量时间比较。

## 十一、常见坑点

1. **直接把镜像挂载为可写**：可能触发日志重放、文件系统检查或 atime 更新。
2. **只看 `/var/log`**：journald、auditd、容器日志、应用日志和云审计同样重要。
3. **把 `.bash_history` 当完整历史**：历史可能被禁用、覆盖或清理。
4. **只看 `ps`**：短生命周期进程、内核线程、容器内进程和 rootkit 可能不完整显示。
5. **只看 mtime**：`ctime`、`btime`、日志时间和事件顺序需要一起看。
6. **把文件名、用户名当成结论**：名称可以伪造，必须看 UID、权限、内容和行为。
7. **忽略时区和时钟漂移**：不同主机和日志的时钟可能相差数分钟甚至更多。
8. **在证据系统上安装工具或运行清理脚本**：会改变系统状态；应在副本或专用分析环境中进行。
