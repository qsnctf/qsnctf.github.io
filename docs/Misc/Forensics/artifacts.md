# 文件元数据与时间线

很多取证题的突破口不在文件正文，而在元数据：谁创建了文档、何时修改、用什么设备拍摄、文件是否被重命名、压缩包中是否还有隐藏条目、邮件经过哪些服务器、数据库里是否残留已删除记录。把这些痕迹按时间排序，就是取证中最核心的产出之一——**时间线**。

## 一、文件系统时间戳

### 1. 常见时间字段

不同文件系统和工具对时间的命名不完全一致，常见有：

| 字段 | 含义 | 注意事项 |
| --- | --- | --- |
| `atime` | 最后访问时间 | `relatime`/`noatime` 挂载会减少更新；读取镜像也可能改变访问时间 |
| `mtime` | 文件内容最后修改时间 | 最常被修改，也最容易被伪造 |
| `ctime` | inode/元数据最后变更时间 | **不是创建时间**；改权限、所有者、链接数也会更新 |
| `btime` | 创建时间 | 依赖文件系统、内核和采集方式，部分环境不可用 |
| `crtime` | NTFS 等文件系统中的创建时间 | 通过 MFT 解析；与 `$FILE_NAME` 时间可能不同 |
| `dtime` | 删除时间 | 文件系统通常不直接保存，需从日志/元数据推断 |
| `ChangeTime` | Windows 中的 MFT 条目变更时间 | 与 Unix `ctime` 类似，不等于创建时间 |

Linux 示例：

```bash
stat image_file
stat --printf='name=%n\natime=%x\nmtime=%y\nctime=%z\nbtime=%w\n' image_file
```

Windows 上可用 `Get-Item file | Select-Object FullName, CreationTimeUtc, LastWriteTimeUtc, LastAccessTimeUtc` 查看当前系统文件；离线镜像应使用 TSK `istat`、MFTECmd 等解析原始 MFT。

### 2. MACB 时间线

Windows 取证中常把 MFT 的四种时间概括为 **MACB**：

- **M**：Modified，内容修改时间。
- **A**：Accessed，访问时间。
- **C**：Changed，MFT 条目变更时间。
- **B**：Born，创建时间。

不同工具对 `C` 的称呼可能不同。构建时间线时，必须记录使用的是哪个属性、哪个时区、哪个来源。不要把一个文件的四种时间都当成“创建时间”。

### 3. 时间戳篡改

常见痕迹：

- NTFS 的 `$STANDARD_INFORMATION` 与 `$FILE_NAME` 创建时间不一致。
- 文件时间早于操作系统安装时间、文件系统创建时间或所在目录创建时间。
- 时间精度异常（例如大量文件精确到同一秒）。
- 文件系统日志、USN、Prefetch、LNK、事件日志与 MFT 时间矛盾。
- 时间晚于当前采集时间，或落在未来。

工具如 `timestomp` 可以修改时间，但不能同时修改所有 artifact；因此多源比对比单一时间字段更可靠。

## 二、图片与多媒体元数据

### 1. EXIF

JPEG、TIFF、部分 PNG/WebP/HEIC 和视频容器可能包含 EXIF/XMP/IPTC 元数据：

- 相机厂商、型号、镜头、序列号。
- 拍摄时间、数字化时间、时区偏移。
- GPS 经纬度、海拔、方向。
- 软件版本、编辑历史、缩略图。
- 作者、版权、描述、标题。

查看：

```bash
exiftool -a -u -g1 photo.jpg
exiftool -json photo.jpg
exiftool -GPSPosition -DateTimeOriginal photo.jpg
```

提取缩略图或原始嵌入数据：

```bash
exiftool -b -ThumbnailImage photo.jpg > thumbnail.jpg
exiftool -b -JpgFromRaw photo.CR2 > raw_preview.jpg
```

注意：

- EXIF 可以被编辑或删除；不存在 EXIF 不代表照片不是相机拍的。
- GPS 坐标需要转换为十进制度数，并注意 S/W 负号。
- 拍摄时间可能没有时区，跨时区旅行时需结合其他证据。
- 图片可能在文件尾附加数据、在 EXIF 中隐藏文本、把多个图像拼在一起；结合 [磁盘与文件系统取证](disk-filesystem.md) 的文件尾检查。

### 2. 音视频

- 容器格式（MP4/MOV/MKV/AVI）中的创建时间、设备、GPS、编码参数和轨道信息。
- 音频频谱、声道、采样率、静音段、倒放、变速和 LSB 隐写（结合 Misc 隐写内容）。
- 视频抽帧、关键帧、字幕轨和音轨。
- `ffprobe` 查看容器和流信息，`exiftool` 查看元数据。

## 三、Office 与 PDF 元数据

### 1. Office Open XML

`.docx`、`.xlsx`、`.pptx` 本质是 ZIP 容器。可以解压到目录后检查：

```bash
mkdir docx_unzip
unzip -o document.docx -d docx_unzip
find docx_unzip -maxdepth 3 -type f | sort
```

重点文件：

| 路径 | 内容 |
| --- | --- |
| `docProps/core.xml` | 标题、作者、创建/修改时间、最后修改者、修订号 |
| `docProps/app.xml` | 应用程序、版本、公司、页数等 |
| `docProps/custom.xml` | 自定义属性 |
| `word/document.xml` | 正文、批注引用、修订标记 |
| `word/comments.xml` | 批注内容 |
| `word/settings.xml` | 文档设置、嵌入对象、保护设置 |
| `xl/sharedStrings.xml`、工作表 XML | Excel 共享字符串、单元格和公式 |
| `ppt/slides/`、`ppt/notesSlides/` | 幻灯片和备注 |
| `word/vbaProject.bin`、`xl/vbaProject.bin` | VBA 宏项目（二进制） |
| `customXml/`、`embeddings/` | 自定义 XML 和嵌入对象 |

隐藏线索：批注、修订记录、隐藏工作表、隐藏行/列、白色文字、嵌入对象、外部链接、宏、作者/公司信息、旧版本残留的 `docProps`。

`.doc`、`.xls`、`.ppt` 等旧二进制格式需要专用解析工具（如 `olevba`、`oleid`、LibreOffice、Office 修复/查看工具）；不要只当普通文本搜。

### 2. PDF

```bash
pdfinfo document.pdf
exiftool document.pdf
pdftotext document.pdf - | less
pdfdetach -list document.pdf
qpdf --check document.pdf
```

关注：

- 文档信息字典和 XMP：作者、创建工具、创建/修改时间、标题、关键词。
- 增量更新：同一对象在文件中有多个版本，旧内容可能仍存在。
- 隐藏层、透明度、批注、书签、表单字段、JavaScript、启动动作。
- 嵌入文件、附件、图片和字体。
- 被裁剪或遮挡的文字、白色文字、异常对象流。
- 加密 PDF 的权限标志和加密方式；不要误以为“不能复制”等于“内容加密”。

`qpdf --qdf` 可以把文档展开为更可读的结构，用于分析对象和增量更新；对恶意 PDF 应在隔离环境解析。

### 3. 压缩包元数据

```bash
zipinfo -v archive.zip
unzip -l archive.zip
7z l -slt archive.7z
```

关注文件名编码、时间戳、注释、压缩方法、额外字段、NTFS 时间戳、分卷信息、加密标志和文件顺序。ZIP 的“伪加密”通过修改加密标志位实现，需要结合本地文件头和中央目录判断，不能只看一个字段。

## 四、邮件取证

常见格式：`.eml`（RFC 822 文本）、`.msg`（Outlook 二进制）、`.pst`/`.ost`（Outlook 存储）、mbox、Maildir。

### 1. EML 分析

`.eml` 可以直接查看原始头和 MIME 结构：

```bash
head -n 80 mail.eml
grep -n '^Received:' mail.eml
munpack mail.eml          # 提取 MIME 附件（需安装 mpack）
```

重点关注：

- `From`、`To`、`Cc`、`Reply-To`、`Return-Path`：显示地址可能伪造，不等于真实发件人。
- `Received`：通常从下往上读取，每一行代表一个邮件服务器，可能含 IP、主机名和时间。
- `Message-ID`、`Date`、`Subject`。
- `Authentication-Results`、`SPF`、`DKIM`、`DMARC`：判断发件域认证结果，但结果受接收方配置影响。
- MIME 边界、Content-Type、Content-Transfer-Encoding、附件文件名。
- URL、HTML 隐藏内容、图片和外链。
- 时间戳和时区。

### 2. OST/PST

Outlook 数据文件需用专用工具解析（如 `readpst`、pst-utils、Outlook 导出、专业取证工具）。关注邮件文件夹、日历、联系人、附件、已删除邮件和归档。

## 五、SQLite 与浏览器数据

### 1. SQLite 基本分析

```bash
sqlite3 app.db ".tables"
sqlite3 app.db ".schema"
sqlite3 app.db "SELECT name, type, sql FROM sqlite_master WHERE type IN ('table','view');"
```

检查：

- 表名、字段名、触发器、视图、索引。
- 时间字段和编码：Unix 秒/毫秒、Chrome/WebKit 时间、Windows FILETIME、ISO 8601。
- BLOB 字段：可能是图片、压缩数据、加密数据或序列化对象。
- 外键关系和软删除标志（`deleted`、`is_deleted`、`status`）。
- 用户表、消息表、附件表、账号表和日志表。

SQLite 文件同时有 `db-wal` 和 `db-shm` 时，应一起复制。WAL 中可能包含尚未 checkpoint 的最新事务；删除记录可能残留在空闲页、未使用空间或旧备份中。

`.recover` 会尝试从损坏或删除页中恢复 SQL，适合 salvage，但输出不一定完全符合原始 schema，需要人工验证：

```bash
sqlite3 app.db ".recover" > recovered.sql
```

也可以导出为 CSV 或 JSON 后分析：

```bash
sqlite3 -header -csv app.db "SELECT * FROM messages;" > messages.csv
```

### 2. 浏览器数据

Chrome/Edge（Chromium）常见文件：

| 文件 | 内容 |
| --- | --- |
| `History` | 访问历史、下载、搜索词 |
| `Login Data` | 保存的登录信息（受系统加密保护） |
| `Cookies` | Cookie（可能加密） |
| `Web Data` | 表单自动填充、关键词 |
| `Bookmarks` | 书签 JSON |
| `Preferences` | 浏览器设置 |
| `Cache/`、`Code Cache/` | 页面、脚本和资源缓存 |
| `Sessions/`、`Current Tabs`、`Last Tabs` | 会话和标签页恢复数据 |

Chromium 时间戳通常是从 `1601-01-01 UTC` 起的微秒数；Firefox 常用 Unix 秒/微秒。导出时先确认字段类型，不要凭感觉除以 1000。

Firefox：`places.sqlite`（历史、书签）、`cookies.sqlite`、`formhistory.sqlite`、`logins.json`（登录信息，可能受主密码保护）、`downloads.sqlite`、`cache2/`。

浏览器取证注意：

- 浏览器运行时会锁定和修改数据库，应在副本上分析。
- Cookie/登录数据常被系统密钥或浏览器主密钥加密；有解密条件时再处理。
- 缓存可包含已删除页面、脚本、图片和 API 响应。
- 无痕模式不等于完全没有痕迹，但记录可能明显减少。

## 六、时间线构建

### 1. 收集时间源

一个完整时间线至少可包括：

- 文件系统 MACB 时间和目录项时间。
- Windows 事件日志、Prefetch、Amcache、UserAssist、LNK、Jump List、注册表最后写入时间。
- Linux `journald`、`auth.log`、`auditd`、Shell 历史、cron 日志、包管理日志。
- 网络流量中的 DNS、TCP、TLS、HTTP 时间。
- 浏览器历史、下载、邮件头和文档元数据。
- 内存镜像中的进程启动时间、连接创建时间。
- 云审计日志、应用日志和备份记录。

### 2. 统一时间

- 统一到 UTC 或明确的本地时区，并保留原始时间。
- 检查时区偏移、夏令时和系统时钟偏差。
- 注意 Chrome 时间、Unix 时间、Windows FILETIME、NTFS 时间和 ISO 8601 的不同纪元。
- 对日志轮转、时钟回拨和重复时间戳做标记。
- 不要把不同主机的本地时间直接比较。

### 3. 记录时间线字段

推荐的表格字段：

| 字段 | 说明 |
| --- | --- |
| 时间（UTC） | 统一后的时间 |
| 原始时间/来源时区 | 原始值与解释 |
| 主机/设备 | 证据来自哪台机器 |
| 来源/Artifact | 文件系统、事件 ID、日志行、pcap 帧号等 |
| 主体 | 用户、进程、IP、账号 |
| 动作 | 登录、创建、修改、删除、连接、下载、执行 |
| 对象 | 文件、路径、域名、URL、服务、注册表键 |
| 结果 | 成功/失败、状态码、退出码 |
| 证据位置 | 文件路径、行号、事件记录 ID、包号、内存地址 |
| 置信度 | 高/中/低，以及原因 |

### 4. 工具

- **plaso / log2timeline**：从磁盘镜像、事件日志、浏览器等自动提取时间线。
- **Timesketch**：协作式时间线分析平台。
- **MFTECmd + Timeline Explorer**：Windows MFT/USN 和事件日志时间线。
- **EvtxECmd**：批量解析 EVTX。
- **Chainsaw / Hayabusa**：基于 Sigma 的事件日志筛选和时间线辅助。
- **Autopsy**：图形化时间线和关键词搜索。
- 自定义脚本：把 CSV/JSON 日志统一为同一时间格式，按时间排序并保留来源字段。

plaso 示例（参数随版本可能变化，使用前查看帮助）：

```bash
log2timeline.py --storage-file case.plaso evidence/
psort.py -o l2tcsv case.plaso -w timeline.csv
```

自动时间线会产生大量噪声和重复记录，不能替代人工判断。它适合发现时间聚集、异常先后关系和遗漏的证据源，最终结论仍要回到原始记录。

### 5. 关联示例

假设 Web 服务器出现可疑文件：

1. 从 Nginx 访问日志找到异常请求时间和来源 IP。
2. 在应用日志中确认请求对应的上传/执行行为。
3. 在文件系统时间线中查看文件创建/修改时间。
4. 在进程列表、内存或 EDR 日志中确认是否执行。
5. 在流量包中查看同一时间是否有回连或下载。
6. 查认证日志、Shell 历史、cron/systemd 和账号变更，判断入口和持久化。
7. 检查日志是否被清除、时间戳是否被篡改，评估证据完整性。

多条独立来源在同一时间指向同一行为，结论的可信度才更高。

## 七、反取证与异常迹象

| 手法 | 可能留下的痕迹 |
| --- | --- |
| 修改时间戳 | MFT SI/FN 不一致、时间早于安装时间、日志与文件时间矛盾 |
| 清除日志 | 事件 1102、日志空缺、journal 文件缺失、审计服务停止 |
| 安全删除/覆写 | 擦除工具痕迹、磁盘空间大量随机数据、恢复文件不完整 |
| 加密/打包 | 高熵文件、加密头、密钥文件、解密工具记录 |
| 隐写 | 图片/音频异常、LSB 变化、文件尾附加数据、元数据异常 |
| 伪造扩展名 | 文件头与扩展名不符、容器内部结构不匹配 |
| 删除应用数据 | 数据库空闲页、WAL、备份、缓存、系统安装记录仍可能保留 |
| 使用无痕/清理工具 | 浏览器缓存减少，但下载记录、网络日志、DNS、EDR 和文件系统痕迹可能仍在 |

## 八、常见坑点

- **把修改时间当创建时间**：先确认时间字段定义和文件系统行为。
- **忽略时区**：UTC、本地时间、浏览器时间和日志显示时间容易混在一起。
- **只看正文，不看容器**：Office 是 ZIP，PDF 有对象流，图片有 EXIF，压缩包有中央目录。
- **不复制 WAL/journal**：SQLite 最新数据和删除痕迹可能不在主文件中。
- **直接在当前用户环境中打开证据**：浏览器、Office 和图片查看器可能改写缓存、缩略图、最近文件和时间戳。
- **把自动时间线当最终结论**：自动提取会重复、误识别时间字段并产生噪声。
- **忽略时钟偏差**：NTP 异常、虚拟机挂起、跨时区设备会让时间顺序看起来矛盾。
- **忽略日志轮转和截断**：缺失的记录可能是正常轮转，也可能被清理，需要核查。
