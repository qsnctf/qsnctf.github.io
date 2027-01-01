# 取证工具与命令速查

本页按取证场景整理常用工具和命令。不同发行版、工具版本和镜像格式的参数可能不同，执行前先用 `--help` 或 `man` 确认；命令中的路径、设备名和偏移量都是示例，必须替换为实际值。

## 一、开始之前

### 1. 建立工作目录

```bash
mkdir -p case-001/{evidence,working,exports,reports,tools,hashes}
chmod 700 case-001
```

- `evidence/`：原始证据或只读引用，不直接修改。
- `working/`：工作副本。
- `exports/`：提取出的文件、数据库、流量对象。
- `reports/`：时间线、报告和图表。
- `tools/`：便携工具和校验信息。

### 2. 记录环境和版本

```bash
date -u
uname -a
python3 --version
for t in file sha256sum mmls fls istat icat tshark tcpdump vol; do
  command -v "$t" >/dev/null 2>&1 && "$t" --version 2>&1 | head -n 2
done | tee case-001/reports/tool-versions.txt
```

不是所有工具都支持 `--version`，失败不影响继续记录。可将完整命令行、输出和退出码一起保存到分析日志。

## 二、磁盘镜像与文件系统

### 1. 识别与校验

```bash
file evidence.img
ls -lh evidence.img
sha256sum evidence.img | tee evidence.img.sha256
sha256sum -c evidence.img.sha256
```

### 2. 采集

```bash
# 先确认 /dev/sdb 是证据设备，避免写错盘
sudo dcfldd if=/dev/sdb of=evidence.dd hash=sha256 hashlog=evidence.dd.sha256

# 生成 EWF 镜像并校验
ewfacquire -t evidence /dev/sdb
ewfverify evidence.E01

# 使用 dd 时记录进度和错误
sudo dd if=/dev/sdb of=evidence.dd bs=4M status=progress conv=noerror,sync
```

### 3. TSK 命令

| 命令 | 用途 | 示例 |
| --- | --- | --- |
| `mmls` | 查看分区表 | `mmls evidence.img` |
| `fsstat` | 查看文件系统信息 | `fsstat -o 2048 evidence.img` |
| `fls` | 列目录和已删除项 | `fls -r -p -o 2048 evidence.img` |
| `istat` | 查看 inode/MFT 元数据 | `istat -o 2048 evidence.img 12345` |
| `icat` | 按 inode/MFT 提取文件 | `icat -o 2048 evidence.img 12345 > out.bin` |
| `tsk_recover` | 恢复可见文件 | `tsk_recover -o 2048 evidence.img restored/` |
| `blkls` | 提取未分配空间 | `blkls -o 2048 evidence.img > unallocated.bin` |
| `fcat` | 按名称提取文件 | `fcat -o 2048 /path/file.txt evidence.img` |
| `hfind` | 查询已知哈希库 | `hfind hashes.idx <hash>` |

`fls` 的 `*` 常表示已删除项；`istat` 可查看时间戳、大小、块指针等；`icat` 提取结果要用 `file` 和哈希验证。

### 4. 只读挂载

```bash
# 示例：分区从 2048 扇区开始；偏移量 = 2048 × 512 字节
sudo mkdir -p /mnt/evidence
sudo mount -o ro,loop,offset=$((2048 * 512)) evidence.img /mnt/evidence
# 分析完成后卸载
sudo umount /mnt/evidence
```

挂载前确认文件系统类型、偏移量和只读选项。NTFS 可考虑 `-t ntfs-3g -o ro,noload`；不要使用会自动修复或写入日志的选项。对损坏文件系统，优先使用 TSK/Autopsy 等只读解析工具。

### 5. 文件雕刻

```bash
foremost -i evidence.img -o carved/
foremost -t jpg,png,pdf,zip -i evidence.img -o carved/
scalpel -c scalpel.conf -o carved/ evidence.img
binwalk evidence.img
binwalk -e evidence.img
```

`binwalk -e` 会自动展开嵌入内容，应在隔离目录运行，并将结果视为候选文件。

### 6. 压缩包与文件尾

```bash
file suspicious.bin
xxd -l 64 suspicious.bin
binwalk suspicious.bin
7z l suspicious.bin
unzip -l suspicious.bin
zipinfo -v archive.zip
xxd image.png | tail
```

### 7. 图形化工具

- **Autopsy**：镜像浏览、文件分类、关键词搜索、已删除文件、时间线和报告。
- **FTK Imager**：镜像浏览、挂载、内存采集和证据导出。
- **X-Ways / EnCase**：商业取证分析套件。
- **TestDisk**：分区恢复和文件系统修复，操作前备份镜像。
- **PhotoRec**：按签名恢复媒体和文档。

## 三、内存取证

### 1. 采集

```bash
# 校验采集文件
sha256sum memory.raw | tee memory.raw.sha256

# LiME 示例；模块必须与内核匹配
sudo insmod lime.ko "path=/evidence/memory.lime format=lime"
```

Windows 可用 WinPmem、Magnet RAM Capture、DumpIt、FTK Imager 等；虚拟机可暂停后复制 `.vmem`/`.vmss` 快照文件。

### 2. Volatility 3

```bash
# 查看帮助和镜像信息
vol -h
vol -f memory.raw windows.info

# 进程
vol -f memory.raw windows.pslist
vol -f memory.raw windows.psscan
vol -f memory.raw windows.pstree
vol -f memory.raw windows.cmdline

# 进程详情
vol -f memory.raw windows.dlllist --pid 1234
vol -f memory.raw windows.handles --pid 1234
vol -f memory.raw windows.envars --pid 1234
vol -f memory.raw windows.memmap --pid 1234 --dump

# 网络
vol -f memory.raw windows.netscan
vol -f memory.raw windows.netstat

# 注入与模块
vol -f memory.raw windows.malfind
vol -f memory.raw windows.ldrmodules --pid 1234
vol -f memory.raw windows.svcscan
vol -f memory.raw windows.driverscan

# 注册表与文件缓存
vol -f memory.raw windows.registry.hivelist
vol -f memory.raw windows.filescan

# Linux 镜像（先确认符号表匹配）
vol -f memory.lime banners
vol -f memory.lime linux.pslist
vol -f memory.lime linux.pstree
vol -f memory.lime linux.cmdline
vol -f memory.lime linux.envars
vol -f memory.lime linux.bash
vol -f memory.lime linux.lsmod
vol -f memory.lime linux.sockstat
vol -f memory.lime linux.malfind
```

插件名称随 Volatility 版本变化，使用 `vol --help` 或具体插件的 `--help` 查看参数；Linux 缺少匹配符号表时，先获取内核符号并生成 ISF。

### 3. 字符串与提取

```bash
strings -a -n 6 memory.raw | less
strings -a -el memory.raw | less
bulk_extractor -o mem_extract/ memory.raw
foremost -i memory.raw -o mem_carved/
```

## 四、网络流量取证

### 1. 抓包

```bash
# 抓指定接口全部流量
sudo tcpdump -i eth0 -nn -s 0 -w capture.pcapng

# 抓指定主机 / 端口
sudo tcpdump -i eth0 -nn -s 0 host 192.0.2.10 -w host.pcapng
sudo tcpdump -i eth0 -nn -s 0 tcp port 443 -w tls.pcapng

# 只抓包头的轻量排障（会丢失载荷）
sudo tcpdump -i eth0 -nn -s 96 -c 1000 -w header.pcapng
```

### 2. 文件与统计

```bash
capinfos capture.pcapng
editcap -c 10000 capture.pcapng split.pcapng
tshark -r capture.pcapng -q -z io,phs
tshark -r capture.pcapng -q -z conv,tcp
tshark -r capture.pcapng -q -z endpoints,ip
```

### 3. 过滤与字段

```bash
# HTTP 请求
tshark -r capture.pcapng -Y "http.request" \
  -T fields -e frame.number -e frame.time_epoch -e ip.src -e ip.dst \
  -e http.host -e http.request.method -e http.request.uri

# DNS
tshark -r capture.pcapng -Y "dns" \
  -T fields -e frame.number -e frame.time_epoch -e ip.src -e dns.qry.name -e dns.a

# TLS SNI
tshark -r capture.pcapng -Y "tls.handshake.extensions_server_name" \
  -T fields -e frame.number -e ip.src -e ip.dst -e tls.handshake.extensions_server_name

# TCP 重传/RST/零窗口
tshark -r capture.pcapng -Y "tcp.analysis.retransmission || tcp.analysis.reset || tcp.analysis.zero_window"
```

### 4. 导出对象与文本查看

```bash
mkdir -p http_objects
tshark -r capture.pcapng --export-objects http,http_objects/
tcpdump -nn -A -r capture.pcapng 'tcp port 80'
strings -a -n 6 capture.pcapng | less
```

Wireshark 图形界面中常用：Protocol Hierarchy、Conversations、Endpoints、Expert Information、Follow Stream、Export Objects、TLS 密钥日志设置。

## 五、Windows 取证命令

### 1. 在线采集

```powershell
# 系统信息
Get-ComputerInfo

# 导出事件日志
wevtutil epl Security C:\evidence\Security.evtx
wevtutil epl System C:\evidence\System.evtx
wevtutil epl Application C:\evidence\Application.evtx

# 查询登录和进程事件
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4624,4625,4688} -MaxEvents 200 |
  Format-List TimeCreated, Id, Message

# 注册表查询
reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\RunMRU" /s
reg query "HKLM\SYSTEM\CurrentControlSet\Enum\USBSTOR" /s

# 查看最近文件
Get-ChildItem "$env:APPDATA\Microsoft\Windows\Recent" -Force |
  Sort-Object LastWriteTime -Descending | Select-Object -First 30
```

注意：在线查询会留下访问痕迹；应优先把原始日志/hive 导出到单独存储，再在分析环境中处理。

### 2. 常用分析工具

| 工具 | 用途 |
| --- | --- |
| Registry Explorer / RegRipper | 注册表 hive 与事务日志 |
| PECmd | Prefetch |
| AmcacheParser | Amcache |
| AppCompatCacheParser | ShimCache |
| LECmd / JLECmd | LNK / Jump Lists |
| MFTECmd | MFT、USN 日志 |
| RECmd | 批量注册表查询 |
| EvtxECmd | 批量 EVTX 解析 |
| Chainsaw / Hayabusa | 基于 Sigma 的事件筛选 |
| Timeline Explorer | 时间线浏览 |
| KAPE / Velociraptor | 采集和 triage |
| SQLite 浏览器 | 浏览器和应用数据库 |

不同工具的命令行参数不同，使用前查看帮助并把版本和参数写入报告。

## 六、Linux 取证命令

```bash
# 系统与时间
cat /etc/os-release
uname -a
uptime -s
timedatectl

# 用户与权限
cat /etc/passwd
cat /etc/group
cat /etc/sudoers
find /evidence -xdev -perm -4000 -type f 2>/dev/null
getcap -r /evidence 2>/dev/null

# 日志
journalctl -D /mnt/evidence/var/log/journal --no-pager
last -f /mnt/evidence/var/log/wtmp
lastb -f /mnt/evidence/var/log/btmp

# 进程与网络（在线主机）
ps auxwwf
ss -tulpn
ls -l /proc/<PID>/exe /proc/<PID>/cwd
tr '\0' ' ' < /proc/<PID>/cmdline; echo
tr '\0' '\n' < /proc/<PID>/environ

# 持久化
cat /etc/crontab
ls -la /etc/cron.d/ /var/spool/cron/crontabs/ 2>/dev/null
systemctl list-unit-files --state=enabled
cat /etc/ld.so.preload 2>/dev/null
ls -la /etc/systemd/system/
```

离线分析时把所有绝对路径改为证据挂载根目录下的对应路径；不要直接执行证据中的脚本或二进制。

## 七、移动设备

```bash
# Android
adb devices -l
adb shell pm list packages -3
adb shell dumpsys package com.example.app
adb pull /sdcard/Download ./android_download
adb backup -apk -shared -all -f backup.ab

# 解密/解包 ADB 备份（工具名和参数以实际版本为准）
abe unpack backup.ab backup.tar
tar -xf backup.tar -C backup_extracted/

# APK 静态分析
aapt2 dump badging app.apk
apksigner verify --print-certs app.apk
apktool d app.apk -o app_decoded
jadx -d jadx_out app.apk

# iOS 备份（需 libimobiledevice）
idevice_id -l
ideviceinfo
idevicebackup2 backup --full ./ios_backup
```

Android 备份是否可用取决于系统版本、设备授权和应用 `allowBackup`；不要假设所有应用数据都会被备份。iOS 加密备份需要密码，`Manifest.db` 记录备份文件的逻辑路径和哈希映射。

## 八、元数据与数据库

```bash
# 媒体元数据
exiftool -a -u -g1 photo.jpg
exiftool -json photo.jpg
exiftool -b -ThumbnailImage photo.jpg > thumbnail.jpg

# Office 容器
unzip -l document.docx
unzip -o document.docx -d docx_unzip
grep -R "flag\|password\|author" docx_unzip 2>/dev/null

# PDF
pdfinfo document.pdf
pdftotext document.pdf -
pdfdetach -list document.pdf
qpdf --check document.pdf

# SQLite
sqlite3 app.db ".tables"
sqlite3 app.db ".schema"
sqlite3 app.db "SELECT * FROM messages ORDER BY timestamp DESC LIMIT 20;"
sqlite3 app.db ".recover" > recovered.sql
```

SQLite 数据库应与 `-wal`、`-shm` 和 `journal` 文件一起复制。浏览器数据库应先复制再打开，避免浏览器锁定或改写。

## 九、时间线工具

```bash
# plaso 示例（参数随版本可能变化）
log2timeline.py --storage-file case.plaso evidence/
psort.py -o l2tcsv case.plaso -w timeline.csv
```

时间线工具会自动提取大量来源，但字段解释、时区和重复记录需要人工核查。最终结论应能回到原始证据中的具体行、事件 ID、包号或文件偏移。

## 十、工具使用原则

1. **先校验再分析**：原始证据和工作副本分开，哈希与工具版本先记录。
2. **先只读再写入**：能解析就不挂载，能挂载就只读，能离线就不在线。
3. **先小范围再全量**：先用 `file`、`fsstat`、协议统计和时间范围缩小范围。
4. **先多源验证再定论**：单一字符串、单一时间戳或单一工具告警不是结论。
5. **保留原始输出**：不要只保留截图或整理后的结论。
6. **不要把工具报错当“无证据”**：版本不匹配、符号缺失、加密、截断都可能让工具失败。
7. **在隔离环境处理不可信样本**：恶意文档、APK、内存镜像和流量包都可能触发解析器漏洞。
