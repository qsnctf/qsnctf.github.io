# Windows 取证

Windows 是 CTF 取证题和企业应急响应中最常见的系统之一。它的痕迹分散在文件系统、注册表、事件日志、程序执行记录、浏览器和云同步目录中。相比只看文件内容，Windows 取证更强调**把多个 artifact 放在同一条时间线上相互印证**。

## 一、Windows 取证的数据源

| 数据源 | 典型位置 | 能回答的问题 |
| --- | --- | --- |
| 注册表 hive | `C:\Windows\System32\config\`、用户目录 `NTUSER.DAT` | 系统配置、用户活动、USB、服务、启动项、账号信息 |
| 事件日志 | `C:\Windows\System32\winevt\Logs\*.evtx` | 登录、权限变更、服务安装、进程创建、日志清除 |
| Prefetch | `C:\Windows\Prefetch\*.pf` | 程序是否运行、运行次数、最近运行时间 |
| Amcache | `C:\Windows\AppCompat\Programs\Amcache.hve` | 程序安装/执行痕迹、文件信息、部分版本含哈希 |
| AppCompatCache（ShimCache） | `SYSTEM` hive 中 `ControlSet00x\Control\Session Manager\AppCompatCache` | 程序路径、文件修改时间等兼容性缓存 |
| UserAssist | `NTUSER.DAT\...\Explorer\UserAssist` | 图形界面程序运行次数和最近运行时间 |
| BAM/DAM | `SYSTEM` hive 中 `Services\bam\State\UserSettings\<SID>`、`dam` | 后台程序活动、最近执行时间 |
| SRUM | `C:\Windows\System32\sru\SRUDB.dat` | 应用资源使用、网络流量统计、账号 SID |
| LNK / Jump Lists | 用户 `Recent`、`AutomaticDestinations`、`CustomDestinations` | 最近打开的文件、目标路径、卷序列号、时间戳 |
| ShellBags | `UsrClass.dat` 中 `Local Settings\Software\Microsoft\Windows\Shell\Bags` | 资源管理器中浏览过的文件夹 |
| PowerShell 历史 | `%APPDATA%\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt` | 用户输入过的 PowerShell 命令 |
| 浏览器数据 | Chrome/Edge/Firefox 用户配置目录 | 访问历史、下载、书签、Cookie、缓存、表单 |
| 回收站 | `C:\$Recycle.Bin\<SID>\` | 被删除文件的原始路径、删除时间和内容 |
| 任务计划 | `C:\Windows\System32\Tasks\`、注册表 `Schedule` | 持久化任务、触发时间、执行命令 |
| 服务与驱动 | 注册表 `Services`、`drivers`、`System32\drivers` | 服务安装、驱动加载、持久化 |
| 崩溃与转储 | `Windows\Minidump`、`MEMORY.DMP`、WER 目录 | 崩溃进程、异常模块、内存线索 |
| 分页/休眠文件 | `pagefile.sys`、`hiberfil.sys`、`swapfile.sys` | 可能残留内存中的字符串、密钥和进程数据 |

实际取证时应先获取完整磁盘镜像和内存；如果条件不允许，再做定向 triage 采集，并记录采集范围和限制。

## 二、注册表取证

### 1. 离线 hive 文件

常见 hive：

```text
C:\Windows\System32\config\SYSTEM
C:\Windows\System32\config\SOFTWARE
C:\Windows\System32\config\SAM
C:\Windows\System32\config\SECURITY
C:\Users\<user>\NTUSER.DAT
C:\Users\<user>\AppData\Local\Microsoft\Windows\UsrClass.dat
C:\Windows\AppCompat\Programs\Amcache.hve
```

离线分析时还要注意同目录下的事务日志，例如 `*.LOG1`、`*.LOG2`、`*.regtrans-ms`。只复制主 hive 可能丢失最近尚未刷盘的变更；使用 Registry Explorer、FTK Imager 或专业工具时应连同日志一起采集，由工具重放。

### 2. 常用键

| 位置 | 取证价值 |
| --- | --- |
| `NTUSER.DAT\Software\Microsoft\Windows\CurrentVersion\Explorer\RunMRU` | “运行”对话框输入过的命令 |
| `...\Explorer\RecentDocs` | 最近打开的文档及扩展名 |
| `...\Explorer\TypedPaths` | 资源管理器地址栏输入过的路径 |
| `...\Explorer\UserAssist\{GUID}\Count` | 程序运行次数、最后运行时间，名称常用 ROT13 编码 |
| `...\Explorer\ComDlg32\OpenSavePidlMRU`、`LastVisitedPidlMRU` | 打开/保存对话框中的路径历史 |
| `...\Explorer\WordWheelQuery` | 资源管理器搜索词 |
| `UsrClass.dat\...\Shell\Bags`、`BagMRU` | ShellBags，记录浏览过的目录和窗口位置 |
| `SYSTEM\...\Enum\USBSTOR`、`USB` | 连接过的 USB 存储设备和设备实例 |
| `SYSTEM\MountedDevices` | 挂载过的卷、盘符与卷 GUID |
| `SYSTEM\...\Services` | 服务配置、启动类型、ImagePath、失败恢复策略 |
| `SOFTWARE\Microsoft\Windows\CurrentVersion\Run` 等 | 开机启动项 |
| `SAM\Domains\Account\Users`、`Names` | 本地账号、RID、创建时间、最后登录、密码策略相关字段 |

在运行中的系统上可以用 `reg query` 做快速查看：

```powershell
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\RunMRU" /s
reg query "HKLM\SYSTEM\CurrentControlSet\Enum\USBSTOR" /s
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run" /s
```

在离线镜像上，使用 Registry Explorer 或 RegRipper 解析 hive。RegRipper 的插件名称和参数随版本变化，使用前查看帮助；分析报告应记录 hive 路径、事务日志是否重放以及工具版本。

### 3. 注册表时间戳与事务

注册表键有最后写入时间，但它是“键最后一次被修改”的时间，不等同于其中某个值或程序执行的时间。事务日志可以重建最近的变更，但也可能不完整。不要仅凭单个注册表时间戳判断用户行为。

## 三、程序执行痕迹

Windows 没有单一的“程序运行历史”，而是由多个 artifact 互相补充。

### 1. Prefetch

路径：`C:\Windows\Prefetch\*.pf`。

Prefetch 记录可执行文件名、运行次数、最近运行时间（通常保留最近若干次）、加载的文件和卷信息。Windows 10 之后部分版本对 Prefetch 做了压缩，需要专用解析器读取；不同 Windows 版本格式也不同。

注意：

- 服务器、部分 SSD 配置或经过优化的系统可能禁用 Prefetch。
- 文件可能被清理、重建或伪造。
- Prefetch 只能说明系统曾经加载过该程序，不能单独证明是谁运行、运行后做了什么。

### 2. Amcache

Amcache 是应用程序兼容性相关的 hive，包含程序路径、文件大小、版本、安装/首次出现信息和部分版本中的哈希。它更像“程序存在或安装/执行相关痕迹”，不同 Windows 版本字段差异很大。

### 3. ShimCache / AppCompatCache

位于 SYSTEM hive 的 AppCompatCache 数据中。它记录程序路径和文件修改时间等信息，历史上曾被用于推测执行。但在新版本中，**条目存在不等于程序一定执行过**，需要结合 Prefetch、UserAssist、事件日志和网络流量。

### 4. UserAssist

记录通过图形界面启动的程序、运行次数和最近运行时间。注册表值名称通常经过 ROT13 编码，数据为二进制结构，应使用解析工具而不是手工猜字节。

### 5. BAM/DAM

Background Activity Moderator 和 Desktop Activity Moderator 记录部分后台/桌面程序活动。BAM 数据通常与用户 SID 关联，可用于补充“程序什么时候活动过”，但记录不完整，不能替代 Prefetch 或日志。

### 6. SRUM

SRUM 数据库 `SRUDB.dat` 是 ESE 数据库，记录应用资源使用和网络流量统计。分析时需要结合系统时区、用户 SID、应用 ID 和网络接口信息；它适合回答“哪个程序在某个时间段产生了大量网络流量”，而不是精确到每个连接。

### 7. SRUM、WER 与 Windows Timeline

- WER 崩溃报告目录可能保存崩溃应用名称、模块、异常信息和转储文件。
- Windows 10/11 的活动历史数据库可能位于 `%LocalAppData%\ConnectedDevicesPlatform\...\ActivitiesCache.db`，记录应用活动和时间线，但受隐私设置和版本影响。
- Office、PDF 阅读器和浏览器各自维护最近文件记录（MRU），适合补充文件打开行为。

## 四、事件日志

事件日志位于 `C:\Windows\System32\winevt\Logs\`，核心文件包括 `Security.evtx`、`System.evtx`、`Application.evtx` 和各类 `Microsoft-Windows-*/Operational.evtx`。

### 1. 安全日志常用事件 ID

| 事件 ID | 含义 | 取证用法 |
| --- | --- | --- |
| 4624 | 登录成功 | 查看账号、来源 IP、登录类型、认证包、工作站名 |
| 4625 | 登录失败 | 判断暴力破解、密码 spraying、账号枚举 |
| 4634 / 4647 | 注销 | 与 4624 配对计算会话时长 |
| 4648 | 使用显式凭据登录 | 可能涉及 `runas`、横向移动或凭据滥用 |
| 4672 | 分配特殊权限 | 新登录的管理员/系统权限 |
| 4688 | 进程创建 | 需要开启“审核进程创建”和命令行记录 |
| 4689 | 进程退出 | 与 4688 配对 |
| 4697 | 安装服务 | 服务型持久化或合法软件安装 |
| 4698 / 4699 / 4700 / 4701 / 4702 | 计划任务创建/删除/启用/禁用/修改 | 持久化和定时执行 |
| 4720 / 4722 / 4725 / 4726 | 用户创建/启用/禁用/删除 | 账号生命周期 |
| 4723 / 4724 | 密码更改/重置尝试 | 凭据变更 |
| 4732 / 4733 | 加入/移出本地组 | 权限提升、管理员组成员变化 |
| 4740 / 4767 | 账号锁定/解锁 | 暴力破解或异常登录 |
| 4768 / 4769 / 4771 | Kerberos TGT/服务票据/预认证失败 | 域环境认证分析 |
| 4776 | NTLM 凭据验证 | NTLM 认证、Pass-the-Hash 相关线索 |
| 1102 | 安全日志被清除 | 高度可疑，但也要排查合法运维和安装程序 |

### 2. 登录类型

`4624` 的登录类型字段非常关键：

| 类型 | 含义 | 常见场景 |
| --- | --- | --- |
| 2 | 交互式登录 | 本机控制台登录 |
| 3 | 网络登录 | SMB、共享访问、远程服务调用 |
| 4 | 批处理登录 | 计划任务等 |
| 5 | 服务登录 | 服务账号启动服务 |
| 7 | 解锁 | 锁屏后解锁 |
| 8 | 网络明文登录 | IIS 基本认证等，存在凭据暴露风险 |
| 9 | 新凭据登录 | `runas /netonly` 等 |
| 10 | 远程交互登录 | RDP 图形会话 |
| 11 | 缓存交互登录 | 域账号在脱机状态登录 |

### 3. 系统日志与 PowerShell

- `System.evtx`：服务安装（7045）、服务状态变化（7036）、启动类型变化（7040）、关机/重启（1074）、日志服务启停（6005/6006）。
- `PowerShell/Operational`：脚本块日志（4104）、模块日志（4103）、引擎启停等。脚本块日志需要事先启用；没有 4104 不代表没运行过 PowerShell。
- `TerminalServices-LocalSessionManager/Operational`：RDP 会话登录、断开、重连等；需要与 Security 4624/4625 和 `RemoteConnectionManager` 日志关联。
- Sysmon：若已部署，可提供进程创建（1）、网络连接（3）、驱动加载（6）、映像加载（7）、远程线程（8）、进程访问（10）、文件创建（11）、注册表修改（12/13/14）、命名管道（17/18）、WMI 活动（19/20/21）、DNS 查询（22）、文件删除（23）等更细粒度事件。

### 4. 查看与导出

在运行中的 Windows 上：

```powershell
# 按事件 ID 查看安全日志
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624,4625,4688} -MaxEvents 200 |
  Format-List TimeCreated, Id, Message

# 导出原始日志，后续离线分析
wevtutil epl Security C:\evidence\Security.evtx
wevtutil epl System C:\evidence\System.evtx
```

离线分析常用 EvtxECmd、Chainsaw、Hayabusa、Event Log Explorer、Eric Zimmerman 的 Timeline Explorer 等。导出后先核对文件哈希、时区、日志范围和是否有日志缺失。

## 五、文件与用户活动痕迹

### 1. LNK 与 Jump Lists

- LNK 文件通常在 `Recent`、桌面、开始菜单和自动启动目录中，记录目标路径、目标卷序列号、文件大小、MAC 时间及 LNK 自身时间。
- Jump Lists 位于：

```text
%APPDATA%\Microsoft\Windows\Recent\AutomaticDestinations\
%APPDATA%\Microsoft\Windows\Recent\CustomDestinations\
```

它们能反映通过任务栏或开始菜单最近访问的程序/文件。解析时用 LNK Explorer（LECmd）、JLECmd 等工具，并注意目标可能已删除或位于移动介质。

### 2. 回收站

回收站中的删除文件通常由 `$I` 和 `$R` 文件组成：

- `$I`：保存原始路径、删除时间、文件大小等元数据。
- `$R`：保存被删除文件的实际内容（重命名后）。

它们位于 `C:\$Recycle.Bin\<SID>\`。删除时间使用 UTC 存储的情况需要换算；若 `$I` 与 `$R` 不匹配，检查是否被部分恢复、覆盖或伪造。

### 3. 浏览器痕迹

Chrome/Edge 的 `History` 是 SQLite 数据库，常见表：

- `urls`：URL、标题、访问次数、最后访问时间。
- `visits`：每次访问时间、来源、过渡类型。
- `downloads`、`downloads_url_chains`：下载记录、保存路径、文件大小和状态。

Firefox 使用 `places.sqlite`、`downloads.sqlite` 等。浏览器缓存和 Cookie 可能包含会话令牌、表单数据、已删除页面副本；分析时要在副本上打开，避免浏览器启动后改写数据库。某些时间字段是 WebKit/Chrome 时间戳（从 1601-01-01 起的微秒数），需要正确转换。

### 4. 其他用户痕迹

- Office MRU、PDF 阅读器最近文件、资源管理器 `Quick Access`。
- 输入法词库、剪贴板历史、截图工具、Teams/Slack/微信等应用的本地数据库。
- OneDrive、Dropbox 等同步目录中的冲突副本和旧版本。
- 打印队列、事件日志和打印机驱动残留，可反映文档打印行为。
- Windows Search 数据库和缩略图缓存可能保存文件路径、内容片段和图片预览。

## 六、持久化位置

攻击者常利用以下位置实现重启后继续执行，取证时应逐项检查：

- `Run`、`RunOnce` 键，以及 `WOW6432Node` 对应位置。
- 启动文件夹和 `Winlogon` 的 `Shell`、`Userinit` 值。
- 服务、驱动、内核模块。
- 计划任务（任务 XML 和注册表任务缓存）。
- WMI 事件订阅：事件过滤器、消费者、绑定。
- `Image File Execution Options` 调试器劫持。
- `AppInit_DLLs`、`AppCertDlls`、`LSA` 安全包、打印监视器、网络提供程序。
- COM 劫持、DLL 搜索顺序劫持、`NetSh` helper DLL。
- 浏览器扩展、启动页、计划任务触发的脚本。
- BITS 后台传输任务。

判断持久化不能只看键名，要核对对应的 DLL/脚本是否存在、文件签名、创建时间、父目录和执行日志。

## 七、账号与凭据痕迹

- SAM 中的本地用户记录包含 RID、创建时间、最后登录、密码最后设置时间、账号标志等；密码以哈希形式存储，不能从 SAM 直接读出明文。
- 域环境还需分析域控的安全日志、Kerberos/NTLM 认证、组策略和目录服务日志。
- LSASS 内存、内存转储、分页文件和凭据管理器可能保存明文口令、哈希、Kerberos 票据或 DPAPI 相关材料。此类数据高度敏感，只在授权调查范围内采集和分析。
- DPAPI 保护的数据需要用户密码、域备份密钥或系统上下文才能解密；内存中可能找到主密钥。
- RDP 客户端历史、`Default.rdp`、凭据管理器、SSH 密钥、浏览器保存的密码和云 CLI 配置文件也是常见的凭据位置。

## 八、工具与流程

### 1. 采集阶段

- 需要完整调查时：磁盘镜像 + 内存转储 + 事件日志 + 关键注册表 hive + 浏览器/应用数据。
- 需要快速 triage 时：使用 KAPE、Velociraptor、PowerShell 脚本等采集关键 artifact，并记录授权和采集范围。
- 采集前记录系统时间、时区、主机名、当前登录用户、运行进程和网络连接；先内存、后磁盘。
- 对运行中的系统，导出事件日志、注册表 hive 和用户文件时注意文件锁定；使用卷影副本或专用采集工具时说明其影响。

### 2. 分析阶段

推荐工作顺序：

```text
镜像识别与哈希
→ 账号、系统和事件日志概览
→ 进程执行痕迹（Prefetch/Amcache/UserAssist/4688/Sysmon）
→ 文件访问（LNK/Jump List/ShellBags/MRU/浏览器）
→ 持久化位置
→ 网络与横向移动（4624/4648/5140/5145/防火墙/Sysmon 3/22）
→ 账号与凭据变化
→ 建立时间线并回查输入/输出文件
```

常用工具：

| 工具 | 用途 |
| --- | --- |
| Autopsy / FTK Imager | 浏览镜像、恢复文件、生成时间线 |
| Registry Explorer / RegRipper | 解析注册表 hive 和事务日志 |
| PECmd | 解析 Prefetch |
| AmcacheParser | 解析 Amcache |
| AppCompatCacheParser | 解析 ShimCache |
| LECmd / JLECmd | 解析 LNK 和 Jump Lists |
| MFTECmd | 解析 MFT 和 USN 日志 |
| RECmd | 批量查询注册表 |
| EvtxECmd / Chainsaw / Hayabusa | 解析和检测 EVTX |
| Timeline Explorer | 汇总和筛选时间线 |
| Sysinternals / Velociraptor | 在线采集、进程和系统调查 |
| SQLite 浏览器 | 查看浏览器、应用数据库 |

## 九、CTF 常见切入点

1. 先找 `Users` 目录，确定目标用户名、桌面、下载、文档和 `AppData`。
2. 检查 `NTUSER.DAT`、`UsrClass.dat`、回收站、Prefetch、Amcache 和事件日志。
3. 搜索最近修改的文件、隐藏文件、ADS、压缩包和截图。
4. 查浏览器历史、下载记录、Cookie、登录数据和搜索词。
5. 查 PowerShell 历史、运行对话框、最近文档和 Office MRU。
6. 查计划任务、服务、Run 键和启动文件夹，寻找持久化或 flag 路径。
7. 如果题目给内存镜像，结合 [内存取证](memory.md) 查进程、连接、剪贴板和注册表。
8. 如果题目给流量包，结合 [网络流量取证](network.md) 关联源进程、域名和下载文件。

## 十、常见坑点

- **只查 Security.evtx**：很多行为在 PowerShell、TerminalServices、Sysmon、系统日志和应用日志中。
- **把 Prefetch 当成唯一执行证据**：要看审计策略、Prefetch 是否启用，以及其他 artifact 是否一致。
- **忽略登录类型**：类型 3 的网络登录不等于有人在控制台操作；类型 10 才更接近远程桌面交互。
- **忽略时区**：事件日志通常以 UTC 存储、按查看器时区显示，文件时间和浏览器时间可能使用不同纪元。
- **忽略日志清除**：1102 只说明安全日志被清除，仍应检查其他日志、内存、磁盘和备份。
- **只恢复删除文件，不看元数据**：文件路径、ADS、LNK、USN 日志可能比文件内容更有价值。
- **在原始镜像上启动系统**：可能触发自动更新、日志写入、Prefetch 生成和注册表变更，破坏证据。
