# HTTP、HTTPS 与 Web 通信

对于负责网站和业务系统的运维来说，Web 通信是最高频的排障对象。用户说“网站打不开”，可能是 DNS 解析失败、TCP 被拒、TLS 证书错误、反向代理 502、后端超时、数据库连接失败，甚至只是 CDN/WAF 规则误拦截。要定位问题，必须理解从浏览器到后端服务的完整链路。

## 一、HTTP 请求与响应

### 1. 报文结构

HTTP 是应用层协议，典型请求：

```http
GET /api/users?id=10 HTTP/1.1
Host: api.example.com
User-Agent: Mozilla/5.0
Accept: application/json
Connection: keep-alive
```

典型响应：

```http
HTTP/1.1 200 OK
Date: Wed, 01 Jan 2026 00:00:00 GMT
Content-Type: application/json
Content-Length: 27
Connection: keep-alive

{"id":10,"name":"alice"}
```

报文由起始行、头部、空行和可选的消息体组成。抓包或 `curl -v` 可以看到这些内容；HTTPS 在 HTTP 之下多了 TLS 加密层。

### 2. 请求方法

| 方法 | 语义 | 安全 | 幂等 | 常见用途 |
| --- | --- | --- | --- | --- |
| GET | 获取资源 | 是 | 是 | 查询、页面、API 读取 |
| HEAD | 只取响应头 | 是 | 是 | 检查状态、长度、缓存 |
| POST | 提交/创建/处理 | 否 | 否 | 表单、创建资源、RPC |
| PUT | 替换资源 | 否 | 是 | 整体更新、上传 |
| PATCH | 部分更新 | 否 | 通常不保证 | 局部修改 |
| DELETE | 删除资源 | 否 | 是 | 删除 |
| OPTIONS | 查询能力/跨域预检 | 是 | 是 | CORS、能力发现 |
| TRACE | 回显请求 | 是 | 是 | 调试，生产通常禁用 |

“安全”指不改变服务器状态；“幂等”指重复执行结果相同。实际接口可能不严格遵守语义，排障时应以业务实现为准。

### 3. 状态码

| 类别 | 含义 | 常见状态码 |
| --- | --- | --- |
| 1xx | 信息性 | 100 Continue、101 Switching Protocols（WebSocket） |
| 2xx | 成功 | 200 OK、201 Created、204 No Content、206 Partial Content |
| 3xx | 重定向/缓存 | 301 永久重定向、302 临时重定向、304 Not Modified、307/308 保持方法的临时/永久重定向 |
| 4xx | 客户端错误 | 400 参数错误、401 未认证、403 无权限、404 不存在、405 方法不允许、408 请求超时、409 冲突、413 负载过大、429 限流、499（Nginx 等非标准：客户端关闭连接） |
| 5xx | 服务端错误 | 500 内部错误、502 网关收到无效响应、503 服务不可用、504 网关超时 |

502 和 504 是反向代理/负载均衡场景最常见的一对：

- **502 Bad Gateway**：网关/代理连接到了上游，但上游返回了无效响应、连接被重置/提前关闭，或代理根本连不上上游。常见于后端进程退出、端口错误、协议不匹配、上游崩溃、TLS 配置错误。
- **504 Gateway Timeout**：代理等待上游响应超时。常见于后端处理慢、数据库慢查询、死锁、下游超时、代理 `proxy_read_timeout` 太短、网络丢包。

502 不一定由 Nginx 产生，504 也不一定是“网络慢”；必须看代理错误日志和上游状态。

### 4. 常用请求/响应头

| 头部 | 作用 | 排障关注点 |
| --- | --- | --- |
| `Host` | 目标虚拟主机 | 同一 IP 多站点时决定路由；缺失/错误会导致 404/400/默认站点 |
| `User-Agent` | 客户端标识 | 是否被 WAF/规则拦截、是否正确 |
| `Accept`、`Content-Type` | 内容协商和媒体类型 | JSON/表单/文件上传格式、字符集 |
| `Content-Length`、`Transfer-Encoding` | 消息体长度/分块 | 长度不匹配、chunked 处理、请求走私风险 |
| `Connection` | 连接管理 | keep-alive/close；HTTP/2 中不再使用该语义 |
| `Authorization` | 认证凭据 | Bearer/Basic；是否被代理剥离或日志泄露 |
| `Cookie` / `Set-Cookie` | 会话状态 | 域、路径、Secure、HttpOnly、SameSite |
| `Location` | 重定向目标 | 301/302/307/308 |
| `Cache-Control`、`ETag`、`Expires` | 缓存控制 | 缓存过期、304、CDN 行为 |
| `X-Forwarded-For`、`X-Real-IP`、`Forwarded` | 代理链客户端信息 | 只信任可信代理，防止伪造；要正确配置重写 |
| `X-Forwarded-Proto` | 原始协议 | 后端生成绝对 URL、重定向和 Cookie 时使用 |
| `Via` | 代理链标识 | 追踪请求经过的代理 |
| `Retry-After` | 建议重试等待 | 429/503 限流和恢复 |
| `Access-Control-Allow-*` | CORS | 浏览器跨域；预检 OPTIONS 和允许源 |
| `Strict-Transport-Security` | HSTS | 强制 HTTPS，部署前确认所有子域都支持 HTTPS |

`X-Forwarded-For` 可以被客户端伪造，只有来自可信代理的追加值才可信；应用如果直接用最左侧 IP 做访问控制，可能被绕过。

## 二、HTTP 版本

| 版本 | 传输 | 特点 | 运维关注点 |
| --- | --- | --- | --- |
| HTTP/1.0 | TCP | 默认短连接 | 老旧客户端/设备，性能较差 |
| HTTP/1.1 | TCP | 持久连接、管线化、Host 头、chunked | 队头阻塞；一个连接通常同时处理一个请求 |
| HTTP/2 | TCP/TLS | 二进制分帧、多路复用、头部压缩、服务器推送（实际使用有限） | 一个 TCP 连接承载多流；TCP 层丢包仍会造成队头阻塞 |
| HTTP/3 | QUIC/UDP | 基于 UDP 的 QUIC，内置 TLS 1.3、多路复用、连接迁移 | 需要放行 UDP 443；UDP 被限制时会回退 HTTP/2 |

HTTP/2 的“多路复用”复用的是 HTTP 流，不是绕过 TCP 的可靠有序传输。HTTP/3 把可靠性放到 QUIC 用户态，减少 TCP 队头阻塞，但 UDP 被防火墙丢弃时会导致连接失败或回退。

### WebSocket

WebSocket 在一个 HTTP 握手后建立全双工长连接：

```http
GET /chat HTTP/1.1
Host: example.com
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Key: <base64-random>
Sec-WebSocket-Version: 13
```

服务端同意时返回 `101 Switching Protocols`，之后双方通过 WebSocket 帧双向通信；`wss://` 是在 TLS 之上运行 WebSocket。运维排障关注：

- 握手是否返回 101，还是被代理/WAF 返回 400、403、404、502。
- 反向代理是否支持 `Upgrade`/`Connection` 头转发，负载均衡是否支持 WebSocket 或长连接。
- 空闲超时、心跳/ ping-pong、代理 `proxy_read_timeout` 是否会导致连接周期性断开。
- 会话保持：WebSocket 连接建立后必须落在一台后端；扩容和后端摘除要考虑连接迁移或重连。
- `wss` 的证书、SNI 和 TLS 终止位置；不要只在明文端口验证。

## 三、HTTPS、TLS 与证书

### 1. HTTPS 是什么

HTTPS = HTTP over TLS。TLS 提供：

- **机密性**：加密应用数据。
- **完整性**：检测传输过程中的篡改。
- **身份认证**：通过证书验证服务器身份（客户端认证为 mTLS 可选）。

HTTPS 不改变 HTTP 语义，但会增加握手、证书验证、加解密和会话复用等环节。

### 2. TLS 握手概览

TLS 1.2 典型握手（简化）：

```text
ClientHello（支持的版本、密码套件、随机数、SNI、ALPN）
  ← ServerHello、Certificate、ServerKeyExchange（视套件）、ServerHelloDone
ClientKeyExchange、ChangeCipherSpec、Finished
  ← ChangeCipherSpec、Finished
应用数据（加密）
```

TLS 1.3 简化：

```text
ClientHello（key share、支持的版本/套件、SNI、ALPN）
  ← ServerHello（key share）、EncryptedExtensions、Certificate、
    CertificateVerify、Finished
Finished
应用数据（加密）
```

TLS 1.3 通常 1-RTT 完成握手，支持会话恢复；0-RTT 可减少延迟，但存在重放风险，是否启用要看业务。

### 3. 证书链

- **叶子证书**：服务器证书，包含域名（SAN）、公钥、有效期、签发者。
- **中间证书**：由根 CA 签发，用来签发服务器证书；服务器通常应发送“叶子 + 中间证书”，客户端信任根证书。
- **根证书**：预置在客户端/操作系统信任库中的 CA 证书。
- **SAN（Subject Alternative Name）**：现代浏览器和客户端用它匹配域名，不再只依赖 CN。
- **证书链不完整**：浏览器可能补全，但 `curl`、Java、Python、移动端可能报错；服务器应配置完整链。
- **有效期与时钟**：过期、尚未生效或客户端时间错误都会导致验证失败。
- **吊销**：CRL、OCSP、OCSP Stapling；客户端如何处理取决于实现和隐私/可用性策略。
- **SNI**：客户端在 ClientHello 中告诉服务器要访问的域名，用于同一 IP 托管多个 TLS 站点；TLS 1.3 中 SNI 默认仍可见（ECH 是另一项技术）。
- **ALPN**：协商 HTTP/2、HTTP/1.1 等应用协议。
- **mTLS**：服务端要求客户端证书，常见于服务间通信、零信任、API 网关；客户端证书过期/链不完整会导致握手失败。

### 4. 证书排查

```bash
# 查看服务器返回的证书链和握手信息
openssl s_client -connect example.com:443 -servername example.com -showcerts </dev/null

# 查看指定证书
openssl x509 -in cert.pem -noout -subject -issuer -dates -ext subjectAltName

# 用 curl 查看 TLS/HTTP 详情
curl -vI https://example.com
curl --tlsv1.2 -vI https://example.com
```

常见错误：

- `certificate has expired` / `not yet valid`：证书有效期或系统时钟。
- `hostname mismatch`：SAN 不包含访问域名，或使用了 IP 访问。
- `unable to get local issuer certificate`：中间证书未发送、客户端信任库缺失或链配置错误。
- `self signed certificate`：自签证书不在信任库；内部服务可以使用私有 CA 并分发根证书。
- `SSL handshake failure`：协议/套件不匹配、SNI 缺失、客户端证书要求、中间设备干扰。
- `connection reset during TLS handshake`：中间设备、MTU、代理、防火墙、后端证书配置或协议不匹配。

不要通过关闭证书验证来“解决”生产问题；这会破坏身份认证并引入中间人风险。内部测试可以临时使用私有 CA 或测试信任库，但要在报告中说明。

## 四、Cookie、Session 与跨域

### 1. Cookie

服务器通过 `Set-Cookie` 下发，浏览器后续请求自动携带：

```http
Set-Cookie: sessionid=abc123; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=3600
```

常见属性：

- `Domain`、`Path`：Cookie 的作用域。
- `Secure`：只通过 HTTPS 发送。
- `HttpOnly`：禁止 JavaScript 读取，降低 XSS 窃取会话的风险。
- `SameSite=Strict/Lax/None`：控制跨站请求是否携带 Cookie；`None` 通常要求 `Secure`。
- `Max-Age`/`Expires`：有效期。

### 2. Session 与 Token

- **服务端 Session**：Cookie 只保存会话 ID，状态保存在内存、Redis、数据库或文件；负载均衡多后端需要会话共享/粘性。
- **Token/JWT**：客户端保存令牌，服务端按签名/加密验证；令牌无状态但撤销、轮换、过期和泄露处理更复杂。
- **会话保持**：基于源 IP、Cookie、URL 参数或一致性哈希；应用无状态化是更好的扩展方式。
- 常见问题：多后端 Session 不一致、Cookie 域/路径错误、HTTPS 下 Cookie 未设置 Secure、反向代理未传 Host/协议、跨域未配置 CORS、负载均衡粘性失效。

### 3. CORS

浏览器同源策略限制跨域读取响应。CORS 通过响应头授权：

```http
Access-Control-Allow-Origin: https://app.example.com
Access-Control-Allow-Methods: GET, POST, OPTIONS
Access-Control-Allow-Headers: Content-Type, Authorization
Access-Control-Allow-Credentials: true
```

带凭证的跨域请求不能使用 `*` 作为允许源。预检请求是 `OPTIONS`，如果代理/WAF 拦截 OPTIONS 或未返回正确头，会出现“接口在 curl 正常、浏览器失败”。这不是网络层不通，而是浏览器安全策略。

## 五、反向代理与负载均衡

### 1. 正向代理与反向代理

- **正向代理**：代表客户端访问外部资源，客户端知道代理；用于出口控制、缓存、审计。
- **反向代理**：代表服务器接收客户端请求，客户端通常不知道后端；用于 TLS 终止、路由、缓存、压缩、限流、安全防护。
- **负载均衡**：把请求分发到多个后端；可以是四层（TCP/UDP）或七层（HTTP/HTTPS）。

### 2. 四层与七层负载均衡

| 维度 | 四层 | 七层 |
| --- | --- | --- |
| 转发依据 | IP、端口、协议 | URL、Host、Header、Cookie、方法 |
| 性能 | 通常更高、更透明 | 解析更多，开销更高 |
| TLS | 透传或终止 | 常终止并重新加密到后端 |
| 会话保持 | 源 IP/五元组哈希 | Cookie/Header/URL |
| 常见产品 | LVS、HAProxy TCP、F5、云 NLB | Nginx、HAProxy HTTP、Envoy、云 ALB/CLB |

### 3. 常见算法

- 轮询（Round Robin）：依次分发，适合同构后端。
- 加权轮询：按权重分发，适合不同规格后端。
- 最少连接（Least Connections）：发给当前连接数最少的后端，适合长连接/处理时间差异大。
- 最少响应时间：结合延迟指标。
- 源 IP 哈希：同一客户端大致落到同一后端，但 NAT 后大量客户端共享出口 IP，可能不均。
- 一致性哈希：后端变动时影响范围小，适合缓存场景。
- 会话保持/粘性：需要谨慎评估故障切换和负载均衡。

### 4. 健康检查

- **被动健康检查**：根据真实请求的失败/超时/5xx 摘除后端。
- **主动健康检查**：定期探测指定路径/端口，失败则摘除。
- 检查应区分“端口活着”和“业务健康”；健康检查路径应轻量、无副作用、不依赖易变外部服务。
- 摘除/恢复阈值、健康检查间隔和超时要与业务容忍度匹配，避免抖动导致雪崩或恢复慢。
- 云负载均衡、Kubernetes readiness/liveness、Nginx upstream 各有不同机制；不要混淆“进程活着”和“可接收流量”。

### 5. Nginx 反向代理要点

```nginx
upstream app_backend {
    server 10.0.20.11:8080;
    server 10.0.20.12:8080;
}

server {
    listen 443 ssl http2;
    server_name example.com;

    ssl_certificate     /etc/nginx/tls/fullchain.pem;
    ssl_certificate_key /etc/nginx/tls/privkey.pem;

    location / {
        proxy_pass http://app_backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_connect_timeout 5s;
        proxy_read_timeout 60s;
    }
}
```

关注：

- `proxy_pass` 地址、端口、协议（http/https）是否与后端一致；`proxy_pass` 带 URI 路径时可能重写路径。
- `Host`、`X-Forwarded-*` 是否传递正确。
- `proxy_connect_timeout`（连接上游超时）、`proxy_read_timeout`（等待响应）、`proxy_send_timeout`（发送请求）。
- 请求体大小限制（`client_max_body_size`）、缓冲区、gzip。
- TLS 证书链是否完整，后端是否也要求 HTTPS。
- 错误日志中的 `connect() failed`、`upstream timed out`、`no live upstreams`、`SSL_do_handshake() failed` 等关键词。
- 代理到自身的循环、DNS 解析缓存（`resolver`）和上游域名变更问题。

## 六、用户访问网站到底经过哪些环节

```text
用户浏览器
    |
    v
DNS 域名解析
    |
    v
CDN / WAF
    |
    v
防火墙 / 云安全组
    |
    v
负载均衡
    |
    v
Nginx 反向代理
    |
    v
后端应用服务
    |
    v
数据库 / Redis / 外部依赖
```

每一层的典型失败表现：

| 环节 | 常见故障 | 典型现象 |
| --- | --- | --- |
| DNS | 解析失败、错误记录、TTL/缓存、分流异常 | 域名打不开，IP 可访问；部分机器异常 |
| TCP | 路由、安全组、防火墙、端口未监听 | 连接超时/拒绝；`curl` 卡在连接阶段 |
| TLS | 证书过期/域名不匹配/链不完整/协议套件 | 证书错误、握手失败；HTTP 可、HTTPS 不可 |
| CDN/WAF | 回源配置、缓存、规则拦截、回源超时 | 403/502/504、页面异常、特定请求被拦 |
| 负载均衡 | 健康检查失败、后端池空、算法/粘性 | 502/503/504、部分请求失败 |
| 反向代理 | 上游地址、超时、请求头、缓冲区、TLS 到后端 | 502/504、413、404、重定向错误 |
| 应用 | 进程崩溃、线程池耗尽、慢查询、依赖超时 | 500、响应慢、502/504、日志异常 |
| 数据库/Redis | 连接数满、慢查询、主从延迟、认证/网络 | 应用超时、500、连接拒绝 |
| 客户端 | 代理、DNS、MTU、防火墙、缓存、时钟 | 仅特定用户/网络异常 |

## 七、HTTP 排障命令

```bash
# 查看 DNS
dig example.com
getent ahosts example.com

# 查看 TCP/TLS/HTTP 全过程
curl -v https://example.com/
curl -vI https://example.com/

# 指定解析到某 IP，验证虚拟主机/证书
curl -v --resolve example.com:443:203.0.113.10 https://example.com/

# 忽略证书验证仅用于隔离排查（不要在生产中作为解决方案）
curl -k -v https://example.com/

# 查看连接时间、TLS 时间、首字节时间
curl -w 'dns=%{time_namelookup} connect=%{time_connect} appconnect=%{time_appconnect} starttransfer=%{time_starttransfer} total=%{time_total}\n' -o /dev/null -s https://example.com/

# 查看响应头
curl -sSI https://example.com/
```

`curl -w` 的各阶段：

- `time_namelookup`：DNS 解析耗时。
- `time_connect`：TCP 连接耗时。
- `time_appconnect`：TLS 握手/应用层连接耗时。
- `time_starttransfer`：收到第一个字节的耗时（包含服务端处理）。
- `time_total`：总耗时流量等。

如果 `time_namelookup` 高，查 DNS；`time_connect` 高或失败，查路由/防火墙/端口；`time_appconnect` 高，查 TLS/证书/中间设备；`time_starttransfer` 高而连接很快，查应用/后端/数据库。

## 八、常见误区

- **把 502/504 都归因于 Nginx**：Nginx 只是代理，根因可能在后端、数据库、网络或代理超时。
- **只检查端口，不检查 Host/SNI**：同一 IP 多站点时，Host 头或 SNI 错误会访问到错误站点。
- **认为 `curl` 正常就代表浏览器正常**：浏览器还涉及 CORS、Cookie、缓存、代理、DNS、证书信任和前端资源。
- **用 `-k` 关闭证书验证当修复**：只是绕过验证，问题仍在。
- **忽略代理头**：后端看到的是代理 IP/协议，访问日志、重定向、限流和 Cookie 可能因此异常。
- **只看状态码，不看响应体和日志**：502/504/500 的具体原因需要结合上游错误日志和应用日志。
- **把 CDN 缓存当成实时内容**：修改源站后要检查 CDN 缓存 TTL 和刷新状态。
