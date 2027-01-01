# 移动设备取证

移动设备取证主要针对 Android 和 iOS。手机保存了账号、通信、位置、照片、应用数据库、浏览器历史和云同步缓存，是企业调查和 CTF 中越来越常见的证据来源。移动设备的最大特点是：**加密强、应用数据分散、远程擦除风险高、操作系统版本差异大**。

## 一、基本原则

1. **先隔离网络**：开启飞行模式、移除 SIM 卡或放入屏蔽袋，防止远程擦除、云同步覆盖和消息继续写入。屏蔽袋使用前确认不会影响采集设备通信。
2. **尽量保持开机状态**：如果设备已解锁且需要在线采集，先采集易失数据；如果设备已锁定且不知道密码，不要反复尝试导致锁定或数据清除。
3. **记录设备状态**：品牌、型号、IMEI/序列号（在授权范围内）、系统版本、锁屏状态、已登录账号、开启的调试功能、电量和时间。
4. **使用副本**：能制作物理/文件系统镜像时优先在副本上分析；使用逻辑备份时记录备份工具和范围。
5. **注意应用加密**：Android 的 app 私有目录、iOS 的 Keychain 和数据保护可能使普通备份无法读取全部内容；不要把“备份失败”误判为“没有数据”。

## 二、Android 取证

### 1. 数据分区

Android 的存储大致分为：

| 区域 | 内容 |
| --- | --- |
| 系统分区 | `/system`、`/vendor`、`/product` 等，通常是只读镜像 |
| 用户数据分区 | `/data`，包含应用私有数据、账号、数据库、缓存 |
| 内部共享存储 | `/sdcard` 或 `/storage/emulated/0`，照片、下载、文档、部分应用数据 |
| 外部存储 | SD 卡、U 盘（OTG） |
| 恢复/引导分区 | recovery、boot、vbmeta 等，与系统完整性和启动有关 |
| 调制解调器/基带 | 基带、EFS 等，含设备标识和网络参数 |

普通应用无法直接读取其他应用的 `/data/data/<package>`，需要 root、调试版本或系统权限。现代 Android 使用文件级加密（FBE）和元数据加密（FBE/FDE 演进），直接提取芯片并不等于能读取明文。

### 2. 采集方式

| 方式 | 获取内容 | 前提 | 局限 |
| --- | --- | --- | --- |
| 手工/逻辑导出 | 可见文件、联系人、短信、照片 | 设备解锁、授权 | 看不到 app 私有目录和删除数据 |
| ADB 备份 | 部分应用数据、共享存储 | 开启 USB 调试、设备授权，应用允许备份 | 新版 Android 对备份限制增加，部分应用返回空数据 |
| `adb pull` | 可访问的文件 | 调试权限；私有目录需要 root/run-as | 依赖权限，可能遗漏数据库 WAL |
| 文件系统提取 | 整个 `/data` 或 userdata 分区 | root、解锁 bootloader、专用工具 | 会改变设备状态；现代设备难度高 |
| 物理提取 | 整个闪存内容 | 芯片拆解、ISP/eMMC/UFS 读取、密钥 | 成本高，全盘加密可能无法解密 |
| 云备份/厂商备份 | 部分应用数据 | 账号和授权 | 取决于备份范围和加密 |

#### ADB 基本命令

```bash
adb devices -l
adb shell getprop ro.build.version.release
adb shell getprop ro.product.model
adb shell pm list packages -3
adb shell dumpsys package com.example.app
```

提取共享存储中的文件：

```bash
adb pull /sdcard/Download ./android_download
```

备份（仅在设备允许备份且已授权时有效）：

```bash
adb backup -apk -shared -all -f backup.ab
```

`adb backup` 在现代 Android 上已不是通用、可靠的全量备份方式；不同系统版本和应用 `android:allowBackup` 设置会影响结果。备份文件可能是压缩的 tar/备份格式，需使用 Android Backup Extractor 等工具转换后分析，并在报告中说明备份范围、是否加密以及是否完整。

对 debuggable 应用，可用 `run-as` 进入其数据目录：

```bash
adb shell run-as com.example.app ls -la
adb exec-out run-as com.example.app cat databases/app.db > app.db
```

这要求应用本身可调试；普通发布版应用通常不可用。

### 3. 常见应用数据位置

| 路径/数据 | 内容 |
| --- | --- |
| `/data/data/<package>/shared_prefs/*.xml` | 应用设置、令牌、账号、开关和 JSON 字符串 |
| `/data/data/<package>/databases/*.db`、`*.db-wal`、`*-shm` | SQLite 数据库、事务日志和共享内存 |
| `/data/data/<package>/files/` | 应用私有文件、缓存、下载和配置 |
| `/data/data/<package>/cache/` | 临时缓存，可能保留已删除或旧版本数据 |
| `/data/data/<package>/lib/` | 应用原生库 |
| `/data/system/packages.xml`、`packages.list` | 安装包、UID、权限、安装时间等系统记录 |
| `/data/system/users/0/accounts.db`（版本相关） | 账号信息，具体位置随 Android 版本变化 |
| `/data/system/usagestats/` | 应用使用统计 |
| `/data/system/batterystats.bin` | 电池和唤醒统计 |
| `/sdcard/DCIM/`、`Download/`、`Documents/` | 照片、下载、文档 |
| `/sdcard/Android/data/<package>/` | 部分应用的外部数据，受分区存储限制 |
| `/data/misc/wifi/`、`/data/misc/keystore/` | Wi-Fi、密钥相关数据，通常需 root/system 权限 |

Android 版本、厂商定制和 SELinux 策略会改变实际路径；不要硬套某一张表。

### 4. APK 分析

静态分析 APK 常从以下步骤开始：

```bash
# 查看 APK 元数据和签名
aapt2 dump badging app.apk
apksigner verify --print-certs app.apk

# 解包资源，反编译 Manifest 和资源
apktool d app.apk -o app_decoded

# 将 dex 转为 Java 可读代码（按工具版本使用）
jadx-gui app.apk
# 或命令行输出目录
jadx -d jadx_out app.apk

# 查看文件列表和原始字符串
unzip -l app.apk
strings -a app.apk | less
```

分析重点：

- `AndroidManifest.xml`：包名、版本、权限、导出组件、Intent Filter、`allowBackup`、`usesCleartextTraffic`、网络配置。
- `shared_prefs`、`databases`、`assets`、`res/raw`：硬编码配置、密钥、预置数据库、证书、压缩包。
- DEX 中的类、方法、字符串、反射、动态加载、加密/编码逻辑。
- 原生库 `.so`：JNI 接口、加密、反调试、隐藏字符串。
- 证书：签名主体、有效期、指纹，是否与已知应用一致。
- 网络端点：API、WebSocket、上报域名、代理配置。
- 组件暴露：Activity、Service、Receiver、Provider 是否可被外部调用，是否存在路径遍历或权限绕过（仅在有授权的测试环境验证）。

APK 分析不能只看 `strings`。字符串可能被加密、拆分或动态拼接，关键逻辑在 DEX 或 native 层；应结合反编译代码、运行时行为（在授权环境）和网络流量。

### 5. SQLite 应用数据库

`databases` 目录中的 SQLite 数据库是移动取证重点。分析时：

- 同时复制主数据库、`-wal` 和 `-shm` 文件；只拿 `.db` 可能缺失最近提交的数据。
- 检查 `journal` 文件，可能包含未提交事务或旧页。
- 查看表结构、索引、触发器和视图，不要只搜索表名。
- 时间字段可能是 Unix 秒、毫秒、微秒、Chrome 时间或应用自定义格式，需结合代码/字段名判断。
- 已删除记录可能残留在空闲页、WAL 或旧备份中；`sqlite3` 的 `.recover`、数据库浏览器和 carving 工具可辅助，但结果要验证。

常用命令：

```bash
sqlite3 app.db ".tables"
sqlite3 app.db ".schema"
sqlite3 app.db "SELECT * FROM messages ORDER BY timestamp DESC LIMIT 20;"
sqlite3 app.db ".recover" > recovered.sql
```

`strings app.db` 可以快速找关键词，但会遗漏二进制字段和压缩/加密内容，也不能证明记录仍属于当前有效表。

### 6. iOS 取证

#### 备份与采集

- **iTunes/Finder 备份**：通过 USB 连接电脑制作本地备份。备份可以是未加密或加密；加密备份包含更多数据，但需要备份密码。
- **逻辑采集**：使用 `libimobiledevice` 等工具读取设备信息、应用列表和部分文件。
- **文件系统/物理采集**：依赖越狱、bootrom 漏洞或专用硬件，现代 iOS 难度较高。
- **云备份**：需要账号授权和相应凭证，数据范围和加密由 Apple 平台决定。

常用命令（需安装 libimobiledevice）：

```bash
idevice_id -l
ideviceinfo
idevicebackup2 backup --full ./ios_backup
```

iOS 备份目录中通常有：

| 文件/目录 | 用途 |
| --- | --- |
| `Manifest.db` | 备份文件清单：domain、relativePath、文件哈希、标志 |
| `Manifest.plist` | 备份版本、设备信息、加密标志、KeyBag 信息 |
| `Status.plist` | 备份状态和时间 |
| `Info.plist` | 设备名称、系统版本、序列号等 |
| `00`–`ff` 子目录 | 以文件哈希命名的实际备份文件 |

未加密备份中的 `Manifest.db` 可直接用 SQLite 查看；加密备份需要先输入备份密码解密。备份文件按 SHA-1 哈希分目录存储，不是按原始路径存放，需要查 `Manifest.db` 映射回逻辑路径。

#### iOS 数据位置

- 应用沙盒：`AppDomain-<bundle id>`、`AppDomainGroup-<group>`、`AppDomainPlugin-<bundle id>`。
- `HomeDomain`：用户媒体、设置、部分系统数据。
- `CameraRollDomain`：照片和视频。
- Keychain：受系统密钥链保护，普通逻辑备份不一定包含全部条目；越狱/物理提取时另论。
- `Library/Preferences/*.plist`：应用偏好。
- `Documents/`、`Library/Application Support/`：应用文件、数据库、缓存。
- Safari、邮件、信息、通讯录、日历、健康等系统应用数据，部分位于备份域中。

常用工具：iLEAPP、iBackup Viewer、Magnet AXIOM、Cellebrite UFED、BlackLight、libimobiledevice、plist 解析器和 SQLite 浏览器。工具结果必须回到原始备份文件验证。

## 三、移动设备中的常见痕迹

### 1. 通信与社交

- 短信/MMS、通话记录、联系人、邮箱、即时通信数据库。
- 聊天附件、语音、图片、视频、撤回消息残留。
- 群成员、频道、已读状态、草稿和通知历史。
- 企业应用中的账号、会话、文件缓存和日志。

不同应用的数据库结构差异很大，可能使用 SQL 加密、自定义二进制格式或仅保存在内存/服务器端。没有本地数据时，应转而分析云端导出、流量抓包或应用日志。

### 2. 浏览器与网络

- 浏览器历史、下载、书签、Cookie、缓存、表单自动填充。
- 应用内 WebView 缓存、HTTP 缓存、证书固定和代理配置。
- VPN 配置、Wi-Fi 连接历史、DNS 和代理设置。
- 应用内 API 域名、Token、设备标识、推送服务配置。
- 流量抓包中的 SNI、Host、User-Agent 和 TLS 证书。

移动端 TLS 常使用证书固定（pinning），普通代理可能无法解密。只有在授权的测试环境并具备相应配置时，才可以分析绕过固定后的流量；不要把“无法代理”当作应用没有网络行为。

### 3. 位置与设备状态

- 照片 EXIF GPS、应用位置缓存、地图搜索历史。
- 系统位置记录、Wi-Fi 扫描、基站信息、传感器数据。
- 电池使用、唤醒锁、已安装应用、使用时长、通知记录。
- 锁屏、解锁次数、SIM 状态、网络切换、蓝牙配对。

### 4. 恶意应用与异常行为

- 申请与功能不匹配的权限：短信、通讯录、通话记录、无障碍、设备管理员、悬浮窗、后台定位、读取通知。
- 动态加载（DEX/APK/so）、反射调用隐藏 API、混淆和反调试。
- 后台常驻、自启动、隐藏图标、伪造系统更新或安全提示。
- 向陌生域名上传联系人、短信、位置、设备信息。
- 诱导开启无障碍服务、设备管理员、安装未知来源应用。
- 使用 WebView 加载远程页面并执行 JS 接口。
- 证书固定、证书校验异常、代理检测等，需要结合授权和安全测试方法判断。

## 四、CTF 常见题材

1. 给一个 Android 备份，要求解包并找到聊天记录、账号或 flag。
2. 给一个 APK，要求反编译 Manifest、找到硬编码密钥、API 或隐藏页面。
3. 给一个 SQLite 数据库，要求查表、恢复删除记录或解码时间字段。
4. 给一个 iOS 备份，要求根据 `Manifest.db` 找文件、查看 plist 或聊天数据库。
5. 给手机抓包或应用日志，要求还原登录、上传和外联过程。
6. 给一个恶意 APK，要求分析权限、组件、动态加载和 C2 域名。
7. 给图片/聊天文件，要求结合 EXIF、数据库和文件哈希找线索。

## 五、注意事项

- 不要在没有授权的情况下提取他人手机数据、绕过锁屏或安装监控软件。
- 不要反复尝试锁屏密码，避免设备锁定、数据清除或触发安全机制。
- 对 Android 设备，解锁 bootloader、root 或刷机会改变设备状态和完整性，真实调查前应评估影响。
- 对 iOS 设备，升级/恢复系统可能覆盖证据；连接电脑时注意是否会自动同步或备份。
- 记录设备时间、时区、网络状态、系统版本和应用版本；应用升级可能改变数据格式。
- 对备份文件计算哈希，保留原始备份，分析使用副本。
- 移动取证工具输出的“已恢复”数据要检查来源和可靠性，尤其是已删除记录和碎片化媒体。
