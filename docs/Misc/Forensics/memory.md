# 内存取证

内存取证（Memory Forensics）通过分析物理内存转储、休眠文件、分页文件和崩溃转储，还原系统在某一时刻的运行状态。它能发现磁盘上看不到的内容：已退出或隐藏的进程、网络连接、命令行、加密密钥、剪贴板、注册表 hive、注入代码和被删除的数据。

在 CTF 中，内存题常给 `.raw`、`.mem`、`.dmp`、`.lime`、`.vmem` 等文件，要求找出进程、连接、命令历史、明文密码、flag 或恶意模块。

## 一、为什么内存重要

磁盘是相对稳定的历史记录，内存则是系统运行时的“快照”：

- 进程可能只在内存中运行，磁盘上的可执行文件已被删除。
- 网络连接、端口、DNS 缓存和会话密钥只在内存中存在。
- 注入代码、反射式 DLL 加载、无文件攻击可能不落盘。
- 加密密钥、口令、令牌和剪贴板内容可能以明文或可恢复形式存在。
- 注册表 hive、内核对象、驱动和系统调用表可以反映当前配置。
- 分页文件和休眠文件可能保留已经不在物理内存中的片段。

内存也是易失的：关机、重启、进程退出、内存回收都会改变或销毁证据，因此应优先采集。

## 二、内存采集

### 1. 采集前记录

记录：

- 主机名、操作系统版本、内核版本、系统架构。
- 系统时间和时区、NTP 状态。
- 当前用户、权限、采集工具及版本。
- 采集开始/结束时间、输出路径、文件大小。
- 是否加密、是否压缩、是否为完整物理内存。
- 是否有分页文件、休眠文件、崩溃转储可供补充。

### 2. Windows

常见工具：

- **WinPmem**：开源物理内存采集工具，可生成 raw 或相关格式。
- **Magnet RAM Capture**：图形化采集工具。
- **DumpIt**：简单采集工具。
- **FTK Imager**：可捕获内存并保存为镜像或原始文件。
- **ProcDump**：主要转储进程内存，不是完整物理内存。
- **系统崩溃转储**：`MEMORY.DMP`、`Minidump` 目录，取决于崩溃转储配置。
- **休眠文件** `hiberfil.sys`：包含休眠时的内存压缩内容，不等同于完整物理内存。
- **分页文件** `pagefile.sys`、`swapfile.sys`：可能包含被换出的内存页，需要专用工具解析。

采集时要考虑工具本身对系统的改动（驱动加载、服务创建、日志写入）。工具镜像应与证据一起计算哈希；若使用 U 盘或网络传输，先确保存储空间足够。

### 3. Linux

常见工具：

- **LiME**：通过内核模块采集物理内存，支持 raw/lime 等格式。
- **AVML**：面向 Linux 的内存采集工具，支持压缩输出。
- **/proc/kcore**：不是完整、干净的物理内存镜像，通常不适合作为正式采集来源。
- **VM 快照**：虚拟机暂停后获取的 `.vmem`/`.vmss` 等文件，可能包含完整内存状态。
- **kdump/crash dump**：内核崩溃转储，需安装和配置 kdump。

LiME 示例：

```bash
# 仅作格式示例：模块必须与目标内核匹配，且需 root 权限
sudo insmod lime.ko "path=/evidence/memory.lime format=lime"
```

采集前确认输出介质不会写满；采集后记录哈希并保留原始模块和命令。Linux 内核版本繁多，采集工具与符号表必须匹配目标内核。

### 4. macOS 与虚拟机

macOS 的内存采集受系统完整性和权限限制，常用工具包括 `osxpmem` 等，但在现代 macOS 上可用性取决于版本和安全策略。虚拟机场景下，暂停虚拟机后复制 `.vmem`、`.vmss` 或宿主机快照通常比在客体内部安装工具更干净；同时记录虚拟化平台、快照时间和虚拟机配置。

### 5. 完整性校验

```bash
sha256sum memory.raw | tee memory.raw.sha256
sha256sum -c memory.raw.sha256
```

采集工具的输出格式、压缩和分块方式要记录；不要只保留文件名而丢失采集元数据。

## 三、Volatility 3 基础

Volatility 3 是常用的开源内存分析框架，支持 Windows、Linux、macOS 的部分插件。不同版本的插件名称和参数可能变化，使用前先查看帮助。

```bash
vol -h
vol -f memory.raw windows.info
vol -f memory.raw windows.pslist
```

### 1. 确定镜像类型

Windows：

```bash
vol -f memory.raw windows.info
vol -f memory.raw windows.verinfo
vol -f memory.raw windows.sessions
```

`windows.info` 可显示内核版本、构建号、系统时间、处理器架构等。若插件无法识别镜像，检查：

- 是否是完整物理内存，而不是进程转储或休眠文件。
- 文件是否分块、压缩、加密或损坏。
- 镜像头部/元数据是否被裁剪。
- 工具版本和符号表是否匹配。
- 是否应使用其他插件集或先转换为兼容格式。

Linux：

```bash
vol -f memory.lime banners
vol -f memory.lime linux.pslist
```

Linux 通常需要与目标内核匹配的符号表（ISF）。可用 `dwarf2json` 从 `vmlinux` 或调试符号生成，或使用发行版提供的符号文件。符号不匹配时，进程、模块、网络等插件可能失败或给出错误结果。

## 四、Windows 内存分析流程

### 1. 进程枚举与交叉验证

```bash
vol -f memory.raw windows.pslist
vol -f memory.raw windows.psscan
vol -f memory.raw windows.pstree
vol -f memory.raw windows.cmdline
```

- `pslist`：遍历活动进程链表，通常只显示系统当前知道的进程。
- `psscan`：扫描内存池中的进程对象，可能发现已退出、隐藏或从链表断开的进程。
- `pstree`：还原父子关系，适合发现异常父子组合（如 Word 启动 PowerShell）。
- `cmdline`：显示进程命令行和参数，查找脚本、URL、编码命令、临时路径。

对比 `pslist` 与 `psscan`：只在 `psscan` 中出现的进程需要重点核查，但也可能是已退出残留或池扫描误报。对比 PID、PPID、启动时间和路径，避免只凭一个列表下结论。

### 2. 进程细节

```bash
vol -f memory.raw windows.dlllist --pid <PID>
vol -f memory.raw windows.handles --pid <PID>
vol -f memory.raw windows.envars --pid <PID>
vol -f memory.raw windows.vadinfo --pid <PID>
vol -f memory.raw windows.memmap --pid <PID> --dump
```

- `dlllist`：加载的 DLL 和路径，发现异常路径、无签名模块、未加载模块。
- `handles`：文件、注册表键、互斥体、事件、套接字等句柄。
- `envars`：环境变量，可能含路径、代理、令牌和配置。
- `vadinfo`：虚拟地址描述符，查看内存区间、保护属性和映射文件。
- `memmap`：转储进程内存页。

对可疑进程可导出可执行文件、DLL 和内存区域，再结合 `strings`、PE 解析、YARA、反汇编和沙箱分析。注意 dump 出来的文件可能不完整，需要修复 PE 头或按内存布局解释。

### 3. 代码注入与恶意内存

```bash
vol -f memory.raw windows.malfind
vol -f memory.raw windows.ldrmodules
vol -f memory.raw windows.ldrmodules --pid <PID>
```

`malfind` 会查找具有可执行权限、私有、可能包含 shellcode 的内存区域，并给出十六进制和反汇编片段。它常有误报，不能单独定案。`ldrmodules` 可检查 DLL 是否同时出现在加载列表、初始化列表和内存映射列表中，缺失或不一致可能提示反射式加载、DLL 注入或卸载。

进一步检查：

- 内存区间是否为 `PAGE_EXECUTE_READWRITE` 或 `PAGE_EXECUTE_READ`、且没有对应磁盘文件。
- 是否存在异常的 `MZ`/`PE` 头、shellcode、编码字符串。
- 是否有进程间 `CreateRemoteThread`、`WriteProcessMemory` 痕迹（内存中不一定保留）。
- 进程是否有异常父进程、异常签名、异常路径或双扩展名。

### 4. 网络连接

```bash
vol -f memory.raw windows.netscan
vol -f memory.raw windows.netstat
```

关注：

- 本地/外部地址、端口、协议、状态和所属 PID。
- 非标准端口、长期保持的连接、周期性 C2 连接。
- 连接所属进程是否可疑，是否与命令行和注入痕迹对应。
- DNS 缓存、监听端口和 UDP 会话。

`netscan` 基于内存池扫描，`netstat` 基于连接表，两者结果可能有差异；差异可能是时间差、已关闭连接或隐藏技术造成。

### 5. 服务、驱动与内核模块

```bash
vol -f memory.raw windows.svcscan
vol -f memory.raw windows.driverscan
vol -f memory.raw windows.modules
vol -f memory.raw windows.modscan
```

检查异常服务名称、二进制路径、启动类型、异常驱动、未签名模块、路径位于临时目录或已被删除的二进制。注意合法驱动也可能以临时路径运行。

### 6. 注册表与文件对象

```bash
vol -f memory.raw windows.registry.hivelist
vol -f memory.raw windows.filescan
```

- `hivelist`：列出内存中的注册表 hive，可定位 SYSTEM、SOFTWARE、SAM、NTUSER.DAT 等。
- `filescan`：扫描文件对象，找出内存中打开或缓存的文件路径。
- 进一步可用 `windows.dumpfiles` 按物理地址或 PID 导出文件缓存；参数和可用性随版本变化。

内存中的注册表可能包含磁盘 hive 尚未刷盘的最新修改，例如新写入的 Run 键、服务配置或用户活动记录。

### 7. 凭据与敏感数据

```bash
vol -f memory.raw windows.hashdump
vol -f memory.raw windows.lsadump
vol -f memory.raw windows.cachedump
```

这些插件可能从内存中的 hive、LSASS 相关结构或缓存中恢复口令哈希、LSA secrets、缓存域凭据。可用性取决于系统版本、内存状态、进程是否仍在运行和安全配置，结果也不一定完整。此类信息仅应在授权的调查或 CTF 环境中使用。

其他位置：

- 进程内存中的明文口令、令牌、连接串。
- 剪贴板数据。
- 浏览器和应用程序进程内存。
- 已解锁的加密容器或文件加密密钥。
- RDP、SSH、VPN 客户端会话和配置。

### 8. 命令历史与交互记录

Windows 中可关注：

- PowerShell 控制台历史、ConHost 缓冲区。
- `cmd.exe` 控制台输入输出。
- 剪贴板、运行对话框和已打开的文件。
- 进程命令行中的脚本块和编码命令。

Volatility 3 的插件名称和可用性随版本变化，可先列出所有插件再筛选，例如：

```bash
vol --help
vol -f memory.raw windows.pslist --help
```

不要依赖记忆中的旧版插件名称；以当前版本的插件列表和 `--help` 为准。

## 五、Linux 内存分析流程

Linux 内存分析首先需要正确的内核符号表。获取步骤：

1. 从内存镜像或系统信息中确认内核版本和架构。
2. 找到匹配的 `vmlinux`（可来自 `/usr/lib/debug`、发行版 debuginfo 包或内核构建产物）。
3. 使用 `dwarf2json` 生成 Volatility 3 的 ISF JSON。
4. 使用 `--symbol-dirs` 指向符号文件目录，或放入 Volatility 的符号目录。

常见插件（不同版本可能不同）：

```bash
vol -f memory.lime banners
vol -f memory.lime linux.pslist
vol -f memory.lime linux.pstree
vol -f memory.lime linux.cmdline
vol -f memory.lime linux.envars
vol -f memory.lime linux.bash
vol -f memory.lime linux.lsmod
vol -f memory.lime linux.lsof
vol -f memory.lime linux.sockstat
vol -f memory.lime linux.malfind
```

分析重点：

- 进程列表与 `/proc`、磁盘上的可执行文件对比。
- 内核模块、加载地址和隐藏模块。
- 打开文件、套接字、网络连接和进程环境。
- Bash 历史、环境变量、命令行中的路径和密钥。
- 内核函数、系统调用表、网络协议钩子是否被篡改。
- 内核日志环形缓冲区、挂载信息和用户空间进程。

Linux 内存取证更依赖内核版本和符号正确性；符号不匹配会导致插件报错或结果不可信。对容器和云主机，还要考虑宿主机内存、容器运行时和进程命名空间的差异。

## 六、字符串、文件雕刻与熵分析

内存中大量内容不是完整文件，而是缓存、碎片和进程私有页。常用辅助方法：

```bash
strings -a -n 6 memory.raw | less
strings -a -el memory.raw | less          # UTF-16LE
strings -a -eb memory.raw | less          # 16-bit 大端
bulk_extractor -o extracted/ memory.raw
foremost -i memory.raw -o carved/
```

适合寻找：

- URL、域名、IP、邮箱、路径、命令行。
- 文件头、图片、ZIP、PE/ELF、SQLite 数据库片段。
- 编码字符串、Base64、Hex、密钥和令牌。
- 进程名、模块名、注册表路径。
- `flag{`、`ctf{`、`CTF{` 等题目标识，但不要只依赖单一关键字。

`strings` 的局限：

- 只提取可打印字符，二进制、压缩、加密数据无法直接看到。
- 字符集、对齐方式和编码会影响结果。
- 同一字符串可能来自缓存、日志、已退出进程或无关软件。
- 字符串命中不等于当前进程正在使用它，必须结合内存地址、进程和上下文。

## 七、综合分析与时间线

内存分析不应孤立进行。建议把以下信息合并：

| 信息 | 来源 |
| --- | --- |
| 进程启动/退出时间 | `pslist`、`pstree`、`cmdline` |
| 父进程和子进程 | `pstree`、进程对象 |
| 可执行文件路径与哈希 | `dlllist`、`filescan`、导出文件 |
| 网络连接 | `netscan`、`netstat`、`sockstat` |
| 注入内存 | `malfind`、`ldrmodules`、VAD |
| 服务和驱动 | `svcscan`、`driverscan`、`modscan` |
| 注册表变更 | `hivelist`、`printkey`、离线 hive 对比 |
| 磁盘痕迹 | Prefetch、Amcache、事件日志、MFT、LNK |
| 网络流量 | pcap、DNS、代理、防火墙日志 |

## 八、CTF 中常见套路

1. **先看镜像信息**：`windows.info`/`banners`，确认系统和插件是否正常。
2. **进程树**：找 `powershell`、`cmd`、`wscript`、`mshta`、`rundll32`、临时目录路径、父进程异常。
3. **命令行**：找编码命令、下载 URL、脚本路径、flag。
4. **网络连接**：看 PID 对应的外联地址和端口，查找域名或上传数据。
5. **malfind**：找可执行私有内存，导出后 `strings` 或反汇编。
6. **文件缓存**：`filescan` 找临时文件、压缩包、图片、文本，`dumpfiles` 导出。
7. **注册表**：查 Run、服务、用户活动、RDP 历史、USB。
8. **剪贴板/控制台**：flag 可能被复制或打印过。
9. **凭据**：hashdump、lsadump、进程内存中的明文。
10. **分页/休眠文件**：如果题目提供，结合主内存镜像一起搜索。

## 九、常见坑点

- **镜像不完整或被裁剪**：导致插件解析失败或结果缺失。
- **把 `pslist` 当作全部进程**：必须与 `psscan`、`pstree`、磁盘和网络证据交叉验证。
- **把 `malfind` 命中当成恶意**：JIT、.NET、浏览器和加密库也可能产生可执行私有内存。
- **忽略已退出进程**：进程对象和内存池可能仍保留退出进程，但命令行、连接和文件可能已失效。
- **不匹配符号表**：Linux 内核符号错误会让结果完全失真。
- **只搜字符串**：内存中的数据可能是压缩、加密、分片或 UTF-16 编码。
- **忘记采集时间和哈希**：内存镜像会快速变化，没有时间信息就无法与其他证据对齐。
- **在运行中的系统上反复执行采集工具**：工具本身会改变进程、驱动和内存状态；需要记录采集顺序和影响。
