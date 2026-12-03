<div align="center">

<img src="static/logo.svg" alt="Domain Manager 项目图标" width="96" height="96">

# Domain Manager · 域名资产台

简体中文 · [English](README.en.md)

**自托管优先、零第三方依赖的域名资产管理台账。**

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-green.svg)](#八技术栈)
[![Docker](https://img.shields.io/badge/Docker-ready-blue.svg)](#二docker-部署推荐)
[![Docker Publish](https://github.com/crayonxiaoxin/Domain-Manager/actions/workflows/docker-publish.yml/badge.svg)](https://github.com/crayonxiaoxin/Domain-Manager/actions/workflows/docker-publish.yml)
[![i18n](https://img.shields.io/badge/i18n-简中%20%2F%20繁中%20%2F%20EN-purple.svg)](#功能一览)

</div>

集中管理散落在各注册商 / 托管平台的域名，自动采集到期日、SSL 证书与 DNS 状态，按节点发送续费提醒，并记录关键字段的变更历史。**数据始终存放在你自己的机器或服务器上，不经过任何第三方服务。**

后端是 Python 标准库写的 HTTP 服务 + SQLite，前端是原生 HTML / CSS / JS，**不需要 `pip install` 任何包**，Python 3.10+ 即可运行。

---

## 📸 界面预览

> 以下截图使用**完全虚构的脱敏数据**（IANA 保留的 `example.*` 域名与示例注册商），不含任何真实域名信息。

| 总览面板（浅色） | 域名列表（含双币种价格） |
| :---: | :---: |
| ![总览面板](docs/screenshots/dashboard.png) | ![域名列表](docs/screenshots/domains.png) |

| 设置 · 汇率换算 | 总览面板（暗色） |
| :---: | :---: |
| ![汇率换算设置](docs/screenshots/settings-fx.png) | ![暗色主题](docs/screenshots/dashboard-dark.png) |

---

## ✨ 为什么选择本项目

- **零依赖、可审计**：后端只用 Python 标准库，TOTP、二维码、汇率换算、WebAuthn/Passkey 验签全部自实现。代码量可控，安全边界清晰，不引入供应链风险。
- **数据真正属于你**：域名与凭证都落在本地 SQLite 与 JSON 文件里，默认不联网；联网采集、汇率、通知都是可关闭的可选项。
- **提醒精准不打扰**：到期只在 30/15/7/3/1 天节点提醒一次，过期只提醒一次，已放弃与仅 SSL 域名自动静默，避免每日轰炸。
- **安全不靠"用户名"**：PBKDF2 密码 + 登录限流 + HttpOnly Cookie + Origin 校验，并可选 TOTP 两步验证与 Passkey 无密码登录（纯标准库实现）。
- **开箱即用的运维体验**：响应式布局、三语切换、亮暗主题、UTC+8 默认、完整 JSON 备份恢复、Docker 一键部署。

---

## 📑 目录

- [功能一览](#功能一览)
- [一、本地快速开始](#一本地快速开始)
- [二、Docker 部署（推荐）](#二docker-部署推荐)
- [三、公网部署（HTTPS 反向代理）](#三公网部署https-反向代理)
- [四、配置说明](#四配置说明)
- [五、备份与恢复](#五备份与恢复)
- [六、常见问题](#六常见问题)
- [七、数据来源与版权说明](#七数据来源与版权说明)
- [八、技术栈](#八技术栈)
- [九、目录结构](#九目录结构)
- [十、贡献](#十贡献)
- [十一、许可证](#十一许可证)

---

## 功能一览

| 模块 | 能力 |
| --- | --- |
| 总览 | 域名总数、即将到期、已过期、SSL 告警、年度成本（可选按基准币种估算，并保留原币明细）、分组 / 注册商分布、即将到期列表、最近异动与通知 |
| 域名列表 | 多条件筛选、高级筛选、自定义视图、批量编辑 / 删除、到期 / SSL 到期 / 价格 / 域名排序；点击域名复制、点击图标新窗口打开 |
| 采集 | RDAP → WHOIS 自动降级，SSL 证书、DNS / HTTP 健康检查；支持 doma.in（cctld）专用 RDAP 与 FurryBox 专用 WHOIS |
| 提醒 | 到期 30/15/7/3/1 节点提醒，SSL 同节点，过期只提醒一次；支持域名级自定义提醒天数；邮件 / Telegram / Webhook |
| 导入导出 | CSV 导入（中英文表头、UTF-8/GBK、带币种符号）、导出全部字段；Cloudflare / DNSHE 注册商 API 同步 |
| 成本 | 支持 CNY / USD / EUR / GBP / HKD / JPY 等，原币按合同价保存；可选设置基准币种，列表并列展示「原币 + 估算值」 |
| 数据 | 注册日期换算「持有 X 年 X 个月」、快照对比、变更历史、审计日志；CSV 导出 16 列（含币种、提醒天数、监控范围）|
| 安全 | 密码登录（PBKDF2）、可选 TOTP 两步验证与一次性恢复码、可选 Passkey 无密码登录（WebAuthn）、HttpOnly/SameSite Cookie、登录限流、Origin 校验、安全响应头 |
| 体验 | 简中 / 繁中 / 英文三语、亮色 / 暗色主题、响应式布局、配置时区（默认 UTC+8）、手机端固定头部 |
| 运维 | 完整备份 / 恢复（配置 + 全部数据表）、Docker 与健康检查 |

---

## 一、本地快速开始

### 前提

- Python 3.10 或更高版本（仅标准库，无需 `pip install`）
- 能访问互联网（用于 WHOIS / RDAP / SSL 采集；不联网也能用台账，只是采集不到数据）

### 启动

```bash
git clone <你的仓库地址> domain-manager
cd domain-manager
python3 server.py
```

默认监听 `127.0.0.1:8765`，浏览器打开：

```
http://127.0.0.1:8765
```

按 `Ctrl+C` 停止。数据保存在 `data/` 目录，重启不会丢失。

如需改监听地址或端口：

```bash
HOST=0.0.0.0 PORT=9000 python3 server.py
```

### 首次登录

首次启动时，终端会打印一个**一次性设置令牌**：

```
首次设置密码需要令牌：xxxxxxxxxxxx
```

在登录页输入该令牌设置密码即可。令牌同时写入 `data/setup_token`（权限 600），设置密码成功后自动删除。

想用自定义令牌，启动前设环境变量：

```bash
export SETUP_TOKEN="your-one-time-token"
python3 server.py
```

---

## 二、Docker 部署（推荐）

项目自带 `Dockerfile` 与 `docker-compose.yml`，镜像基于 `python:3.13-slim`。启动时会自动修正挂载目录权限，再降权到非 root 用户运行。同时通过 GitHub Actions 自动构建并发布镜像到 GitHub Container Registry（GHCR），支持 `linux/amd64` 与 `linux/arm64`。

### 使用已发布镜像（最快，无需克隆仓库）

镜像地址：`ghcr.io/crayonxiaoxin/domain-manager:latest`

```bash
mkdir domain-manager && cd domain-manager
docker run -d --name domain-manager \
  -p 8765:8765 \
  -v "$(pwd)/data:/app/data" \
  -e HOST=0.0.0.0 \
  --restart unless-stopped \
  ghcr.io/crayonxiaoxin/domain-manager:latest
```

或使用仓库里的 compose 文件：

```bash
curl -O https://raw.githubusercontent.com/crayonxiaoxin/Domain-Manager/main/docker-compose.ghcr.yml
docker compose -f docker-compose.ghcr.yml up -d
```

首次设置令牌用 `docker logs domain-manager` 查看。若 GHCR 包仍显示为私有，进入包页面 `Settings → Change visibility → Public`（公开仓库推送的包默认应为公开）。

### 本地构建 / docker compose

```bash
cd domain-manager
docker compose up -d --build
```

访问 `http://服务器IP:8765`。首次设置令牌用 `docker logs domain-manager` 查看。

查看日志 / 停止：

```bash
docker logs -f domain-manager
docker compose down
```

### 数据持久化

`docker-compose.yml` 把宿主机 `./data` 挂载到容器 `/app/data`，数据库、配置、登录状态都在这里。升级或重建容器不会丢数据；重建前记得备份这个目录。

### 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | 监听地址。Docker 内需设为 `0.0.0.0`（compose 已设） |
| `PORT` | `8765` | 监听端口 |
| `SETUP_TOKEN` | 自动生成 | 自定义首次设置令牌，便于自动化部署 |
| `COOKIE_SECURE` | 关闭 | 走 HTTPS 时设为 `1`，否则登录 Cookie 不会发送 |
| `TRUST_PROXY` | 关闭 | 反代后设为 `1`，从 `X-Forwarded-For` 取真实 IP（限流用） |
| `ALLOWED_ORIGINS` | 同源 | 额外 Origin 白名单，逗号分隔，如 `https://dm.example.com` |

### 纯 docker run（本地构建）

```bash
docker build -t domain-manager:latest .
docker run -d --name domain-manager \
  -p 8765:8765 \
  -v "$(pwd)/data:/app/data" \
  -e HOST=0.0.0.0 \
  --restart unless-stopped \
  domain-manager:latest
```

---

## 三、公网部署（HTTPS 反向代理）

系统默认按本地使用设计，暴露到公网**必须**加 HTTPS 反代并启用相应环境变量，否则登录 Cookie 与限流不能正常工作。

以 Nginx + Let's Encrypt 为例，把 `https://dm.example.com` 转发到本地 8765：

```nginx
server {
    listen 443 ssl http2;
    server_name dm.example.com;

    ssl_certificate     /etc/letsencrypt/live/dm.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/dm.example.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8765;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

同时在 `docker-compose.yml` 的 `environment` 中打开：

```yaml
COOKIE_SECURE: "1"
TRUST_PROXY: "1"
ALLOWED_ORIGINS: "https://dm.example.com"
```

然后 `docker compose up -d` 重建。

> **宝塔面板用户**：在「网站 → 设置 → 反向代理」里确认目标 URL 是 `http://127.0.0.1:8765`。宝塔默认模板常写死 `proxy_set_header Host 127.0.0.1;`，这一行必须改成 `proxy_set_header Host $host;`，并补上 `proxy_set_header X-Forwarded-Host $host;` 与 `proxy_set_header X-Forwarded-Proto $scheme;`。否则后端看到的 Host 会是 `127.0.0.1`，首次 setup 会报「请求来源不被允许（CSRF 校验失败）」。若暂时无法修改反代，也可先在环境变量里加 `ALLOWED_ORIGINS: "https://你的域名"` 作为临时方案。

**安全提醒**

- 不要把 8765 裸奔在公网，务必只让反代访问（监听 `127.0.0.1` 或用防火墙限制）。
- 首设令牌只用于设置密码，设置完应立即改强密码并妥善保管。
- `data/` 目录含密码哈希、会话、TOTP 密钥、通知密钥，权限设为仅运行用户可读，不要提交到 Git。
- 公网部署建议在「设置 → 两步验证」启用 TOTP。这是纯密码之外唯一能真正挡住爆破的措施；用户名并不能提供同等保护。

### 启用两步验证（TOTP）

在「设置 → 两步验证 → 开始设置」生成密钥后，用验证器 App（Google Authenticator、Microsoft Authenticator、1Password、Authy 等）**扫描页面上的二维码**添加账号；无法扫码时可复制「验证器链接」或手动输入密钥，再填入 6 位动态码完成启用。

- 二维码由内置 `qrcode.py` 用纯标准库生成（byte mode / 纠错级别 M / 版本 1-10），不依赖任何第三方服务，密钥不会外泄。
- 标准 RFC 6238：HMAC-SHA1 / 30 秒 / 6 位，允许前后各一个时间窗的时钟偏差。
- 启用后登录必须同时输入密码和动态码；`data/auth.json` 只存 TOTP 密钥，恢复码只存哈希。
- 启用时会生成 **8 个一次性恢复码**，只在屏幕上显示一次，请离线保存。手机丢失时可用恢复码登录，用掉一个即失效。
- 重新生成恢复码、关闭两步验证都需要「访问密码 + 当前动态码或恢复码」，相关操作会记入操作日志。
- 密钥与恢复码保存在 `data/auth.json`，**不在 JSON 备份中**（备份只含配置与业务数据）。迁移服务器时请同时备份整个 `data/` 目录，并在新环境重新验证 TOTP；若填充了恢复码则登录后可重新生成。

### 启用 Passkey（无密码登录）

在「设置 → Passkey」中，填写可选名称并输入访问密码后点击「添加 Passkey」，按浏览器提示用指纹、面容或设备 PIN 完成验证即可注册。注册后登录页会多出「使用 Passkey 登录」按钮，点击后由系统验证身份，无需输入密码。

- 采用标准 WebAuthn 流程：服务端按当前 Host 计算 RP ID 与 Origin，生成一次性、5 分钟有效的挑战值；客户端返回的挑战值、来源、RP ID 哈希都必须校验通过。
- 支持 ES256（P-256 椭圆曲线）与 RS256 两种签名算法，签名验算由内置 `webauthn.py` 用纯标准库完成（含最小 CBOR 解码），**无第三方依赖、不联网、不调用任何外部服务**。
- 私钥只保存在你的设备或硬件密钥中，服务端 `data/auth.json` 仅保存**公钥**，泄露也无法反推私钥。
- 注册（添加 Passkey）与删除都需要**复核访问密码**，防止已登录会话被他人操作；相关操作记入审计日志。
- 校验签名计数器：若认证器返回的计数倒退，视为可能的密钥克隆并拒绝登录。
- Passkey 凭据与 TOTP 密钥一样保存在 `data/auth.json`，**不在 JSON 备份中**。迁移服务器需备份整个 `data/` 目录；换域名 / 换 RP ID 后原 Passkey 会失效，需重新注册。
- **兼容性**：需要浏览器与设备支持 WebAuthn（Chrome / Edge / Safari / Firefox 新版，以及 macOS Touch ID、Windows Hello、Android 生物识别、YubiKey 等）。不支持时按钮自动隐藏，仍可用密码登录。
- **建议**：Passkey 与 TOTP 各有侧重——Passkey 便捷且抗钓鱼，TOTP 跨设备通用。可同时启用；也建议至少保留强密码作为最终备用。

---

## 四、配置说明

所有配置在「设置」页面修改，保存在 `data/config.json`（权限 600）。主要项：

| 配置项 | 默认值 | 说明 |
| --- | --- | --- |
| `timezone` | `+08:00` | 展示时区，UTC 存储、按配置展示。支持 `+08:00` / `-05:00` 等固定偏移（不支持夏令时） |
| `warning_days` | `30,15,7,3,1` | 到期提醒节点，只在节点当天提醒一次 |
| `ssl_warning_days` | `30` | SSL 证书告警窗口 |
| `check_interval_hours` | `6` | 后台自动检查间隔 |
| `notify_on_check` | 开 | **检查后自动发送提醒总开关**。关掉后检查照常、数据照常更新，但不推送任何到期/SSL/异常提醒 |
| `change_alerts_enabled` | 开 | 检测到关键字段异动时告警（独立于上面的总开关） |
| `email` / `telegram` / `webhook` | 关 | 通知渠道，至少启用一个才能收到提醒 |
| `registrars` | 关 | Cloudflare（API Token）、DNSHE（API Key/Secret）同步 |
| `advanced` | 全开 | WHOIS / SSL / DNS 采集开关 |
| `fx` | CNY / 关 | 汇率换算：`base_currency` 基准币种、`auto_convert` 每日联网拉取、`manual_rates` 手动汇率 |

**提醒规则要点**

- 到期提醒只在 30/15/7/3/1 天各一次，不是每天。
- SSL 证用到期同一批节点；域名过期、SSL 过期都只提醒一次。
- 单个域名可设「提醒天数」覆盖全局（如 `180` 表示提前半年提醒）。
- 状态为「已放弃」、监控范围为「仅 SSL」的域名不参与到期提醒；到期日已过的域名自动停止采集（手动点检查仍可强制查）。

**汇率换算边界**

- 原币价格与 `currency` 始终是事实来源，换算值只用于展示与横向比较，**不会写回台账**。
- 默认关闭。开启「每日自动更新汇率」后，每天首次打开时联网拉取一次并缓存到 `data/fx.json`；拉取失败沿用上次缓存，不阻断任何功能。
- 手动汇率按「1 单位外币 = X 基准币种」填写，优先级高于自动缓存；完全离线时只填手动汇率即可。
- 列表价格列同时显示原币与 `≈ 基准币种` 估算值（估算值以弱化样式区分），dashboard 显示换算总额并在提示中标明汇率日期；原币分项明细始终保留。

---

## 五、备份与恢复

「导入 / 导出」页有完整的备份 / 恢复能力，备份是一个 JSON 文件，包含：

- 全部数据表：域名、通知日志、检查日志、快照、变更事件、一次性提醒标记
- 完整配置（含通知渠道、注册商凭证）
- 导出时间、格式版本

**建议**：升级、迁移、重建容器前都先导出一份备份。恢复会覆盖当前数据，请先确认备份文件内容无误。

CSV 导出是纯数据（域名、分组、注册商、托管、日期、价格、币种、监控范围等），适合换系统或表格处理；JSON 备份才有配置和完整状态。

注意：登录凭证（密码哈希、TOTP 密钥、恢复码、会话）属于安全数据，不在 JSON 备份内，迁移时需要备份整个 `data/` 目录。

---

## 六、常见问题

**Q：检查很快结束，但列表没有数据？**
先确认「设置 → 高级采集」里 WHOIS / SSL / DNS 开关都打开；本机能访问外网。RDAP 查不到会自动降级 WHOIS，属于正常。

**Q：收不到提醒？**
依次确认：①「检查后自动发送提醒」已勾选；②至少启用了一个通知渠道且配置正确，可用设置页的「测试通知」验证；③提醒节点是精确命中（如第 30 天），不是每天。

**Q：日期对不上 / 差一天？**
系统统一 UTC 存储、按配置时区展示。在「设置 → 时区」确认为 `+08:00`。固定偏移不支持夏令时，如需跟随夏令时请按当前偏移手动调整。

**Q：部署到服务器后还算「本地」吗？**
算。「自托管 / 本地优先」指的是数据归你自己掌控、不依赖第三方 SaaS，与运行位置无关。跑在自己电脑上叫本地运行，跑在自己的 VPS 上叫自托管，两者都在同一范畴内；只有把数据托管到别人的平台才脱离这个范畴。文中的「本地快速开始」仅指最短路径的启动方式（第一章），第三章的公网部署是同一套系统的另一种运行方式。

**Q：启用两步验证后登录页没有验证码输入框？**
刷新页面（后端 `/api/auth/status` 会返回 `totp_enabled`），输入框会自动出现。验证码填 6 位动态码；手机不在身边时填任意一枚未使用过的恢复码（`XXXXX-XXXXX`）。

**Q：验证器生成的码总是不对？**
确认验证器里选的是 TOTP / 基于时间、算法 SHA1、6 位、30 秒；并检查服务器与手机时间是否同步（允许前后约 30 秒偏差）。若仍失败，用恢复码登录后在设置页重新生成密钥。

**Q：登录页没有「使用 Passkey 登录」按钮？**
该按钮只在「已注册至少一枚 Passkey」且「浏览器支持 WebAuthn」时显示。若还没注册，请先在「设置 → Passkey」添加；若已注册仍不显示，检查当前浏览器是否支持（Chrome / Edge / Safari / Firefox 新版）。

**Q：注册 Passkey 时提示 RP ID / 来源错误？**
WebAuthn 要求访问域名稳定：RP ID 取自当前访问的 Host。请始终用**同一个域名或 IP**访问，不要在 `127.0.0.1`、`localhost`、局域网 IP 之间来回切换——更换访问地址后原有 Passkey 会失效，需要在新地址重新注册。

**Q：Passkey 和 TOTP 可以同时用吗？**
可以。两者独立：Passkey 用于无密码登录，TOTP 是密码之上的第二因子。启用 Passkey 后登录时二选一（Passkey 或 密码+TOTP），不必同时输入。

**Q：汇率换算会把联网数据写进域名价格吗？**
不会。它只在展示层生成估算值，原币价格与币种不变。默认不联网；开启后缓存写在本地 `data/fx.json`，失败时回退旧缓存。想完全离线可只填手动汇率。

**Q：为什么同一价格有两个数字？**
列表里第一个是合同原币价，第二个是 `≈` 开头的基准币种估算值，用弱化样式区分。汇率浮动只影响估算值，不会改动台账，也不会用今天的汇率重算历史。

**Q：Docker 里登录后马上掉线？**
走 HTTPS 反代时没开 `COOKIE_SECURE=1` 会导致 Cookie 不发送；同时确认 `TRUST_PROXY=1` 已开。

**Q：反代后首次 setup 报「请求来源不被允许（CSRF 校验失败）」？**
浏览器发来的 `Origin` 是 `https://你的域名`，但反代把后端看到的 `Host` 改成了 `127.0.0.1:8765`，服务端判定为不同源。请在反代里透传 `Host $host`、`X-Forwarded-Host $host` 和 `X-Forwarded-Proto $scheme`；新版在 `TRUST_PROXY=1` 时会读取 `X-Forwarded-Host`。临时方案是设置 `ALLOWED_ORIGINS: "https://你的域名"`。被拒绝时容器日志会打印 `Origin` 与对外 `Host`，方便核对。

**Q：有现成的 Docker 镜像吗？**
有。GitHub Actions 在推送到 `main` 或打 `v*` 标签后会自动构建 `linux/amd64` / `linux/arm64` 镜像并发布到 GHCR：`ghcr.io/crayonxiaoxin/domain-manager:latest`。用上面的 `docker-compose.ghcr.yml` 或 `docker run` 即可直接启动，无需克隆仓库。若包显示为私有，在 GHCR 包设置里改为 Public。

**Q：容器启动报 `sqlite3.OperationalError: unable to open database file`？**
宿主机挂载的 `./data` 目录属主不对，容器内非 root 用户无法写入。新版镜像启动时会尝试把 `/app/data` 自动 `chown` 给 UID/GID `10001`；若宿主机文件系统（部分 NAS / 面板挂载）不允许容器内 `chown`，请先在宿主机执行：

```bash
mkdir -p data
chown -R 10001:10001 data
```

再重新启动容器。不要把 `data` 放在只读挂载或不支持权限的分区上。

**Q：部署几天后网页又变成「首次访问设置密码」，且 `/api/health` 返回 500 / `PermissionError`？**
这几乎一定是 `data/` 目录或其中文件的属主被改回 root（常见于宝塔文件管理、宿主机定时任务、用旧镜像重建容器）。**先不要重新设置密码**，否则可能覆盖原来的 `auth.json`。在宿主机执行：

```bash
cd <你的 compose 目录>
chown -R 10001:10001 data
chmod -R u+rwX data
docker pull ghcr.io/crayonxiaoxin/domain-manager:latest
docker compose -f docker-compose.ghcr.yml up -d --force-recreate
```

再用应用用户核对权限：

```bash
docker exec -u 10001 domain-manager sh -c 'id; ls -lan /app/data'
docker exec -u 10001 domain-manager python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8765/api/health').read().decode())"
```

新版健康检查已不依赖 `data/config.json`，不会再因权限异常返回 500；读取 `auth.json` 失败时日志会打印明确原因，登录页也会提示权限异常，而不是静默变成首次设置页。

**Q：更新代码后没生效？**
后端 `.py` 改动需重启服务 / 容器。前端 `style.css` / `i18n.js` / `app.js` 已做内容 hash 版本化：服务端会把它们的 URL 自动改写为 `/static/app.js?v=<内容hash>`，文件改动后 hash 变化、URL 随之变化，浏览器与反代会重新拉取，**普通刷新即可生效，无需强制刷新或清缓存**。带 `?v=` 的资源可长缓存，不带版本号的资源仍禁止缓存。

**Q：支持哪些域名后缀的查询？**
走 rdap.org / IANA 引导的通用 RDAP；doma.in 运营的后缀走专用 `rdap.cctld.com`；FurryBox 域名走 `whois.furry.box`。个别后缀 RDAP 返回 404 时自动降级传统 WHOIS。

---

## 七、数据来源与版权说明

本系统本身不内置、不分发任何第三方域名数据库或收费数据，所有信息都在你自己的实例上按需查询、仅存储查询结果。下面逐项列出程序实际访问的外部来源，便于你评估条款合规性与数据可信度。

### 7.1 域名注册信息（WHOIS / RDAP）

| 来源 | 用途 | 说明 |
| --- | --- | --- |
| `rdap.org` | 通用后缀的 RDAP 查询入口 | RDAP 是 IETF 标准化的 WHOIS 替代协议，rdap.org 提供公共引导服务；返回内容由各注册局 / 注册商提供 |
| `rdap.cctld.com` | doma.in 运营后缀的专用 RDAP | 这些后缀未被通用 RDAP 引导收录，因此直连其运营方提供的 RDAP 服务 |
| `whois.iana.org` | 传统 WHOIS 的服务器引导 | 先向 IANA 查询该后缀的权威 WHOIS 服务器，再向该服务器发起 43 端口查询；仅作 RDAP 失败时的兜底 |
| 各注册局 / 注册商的 WHOIS 服务器 | 注册人、到期日等字段兜底 | 由 IANA 引导结果决定，非本项目自有数据 |
| `whois.furry.box` | FurryBox 域名查询 | 直连 FurryBox 自己提供的 WHOIS 服务（HTML 页面解析） |

- 这些接口返回的注册信息（含注册人、注册商、日期等）**所有权归各自的注册局 / 注册商**，本项目只做读取与本地展示，不转售、不二次分发、不主张任何权利。
- 查询频率受各服务限流约束；程序仅在手动点击「检查」或定时任务触发时请求，不做批量爬取。若对方限制访问，相应字段会留空或标注「未知」。
- 数据的准确性与时效性以**注册商 / 注册局后台为准**；本系统展示的是查询时刻的快照，仅供管理参考，不作为法律或交易凭证。

### 7.2 SSL 证书信息

证书有效期与颁发者不是来自第三方接口，而是程序直接对你的域名发起 TLS 握手（`443` 端口）读取证书字段。数据来自目标站点自身，不经过任何中间数据商。

### 7.3 DNS 解析状态

通过本机系统的 DNS 解析（`getaddrinfo`）判断域名是否已解析，不依赖外部 DNS 查询服务。

### 7.4 注册商平台同步（需你自己的凭据）

| 平台 | 接口 | 说明 |
| --- | --- | --- |
| Cloudflare | `api.cloudflare.com/client/v4/zones` | 使用你填写的 API Token 拉取账号下的域名区域列表 |
| DNSHE | `api005.dnshe.com`（`domain_hub` 接口） | 使用你填写的 API Key / Secret 拉取免费域名列表 |

- 这些凭据只保存在你自己的 `data/config.json` 中，仅用于向对应平台发起经授权的请求；本项目不上传、不中转你的凭据。
- 接口可用性、返回字段与调用配额由对应平台决定，项目与这些平台无隶属关系。

### 7.5 汇率数据

| 来源 | 用途 | 许可 / 说明 |
| --- | --- | --- |
| `api.frankfurter.app` | 主数据源 | 开源项目，汇率基于欧洲央行（ECB）公布的参考汇率；按日更新 |
| `open.er-api.com` | 备用数据源 | 主源失败时回退使用 |

- 汇率默认不联网；开启后每天首次使用拉取一次并缓存到 `data/fx.json`，失败沿用上次缓存。
- 汇率只是**展示层估算**，合同原币价格始终不被改写；历史数据不会用今天的汇率重算。
- 汇率仅供参考，不构成任何金融报价或结算依据。

### 7.6 通知渠道

邮件走你配置的 SMTP 服务器；Telegram 走 `api.telegram.org` 的 Bot API；Webhook 走你填写的自定义地址。消息内容由你自己产生，本项目不向第三方发送你的域名数据，除非你主动配置了对应渠道。

### 7.7 字体与图标

- **字体**：界面使用 [Space Grotesk](https://fonts.google.com/specimen/Space+Grotesk)，通过 Google Fonts CDN 加载，采用 **SIL Open Font License 1.1** 授权，可自由使用与再分发。若你处于无法访问 Google Fonts 的网络环境，页面会自动回退到系统字体，不影响功能。
- **品牌图标**：`static/logo.svg` 及界面内嵌的几何 D 字标识为本项目原创设计，随项目一同使用。
- **图标绘制方式**：界面功能图标均为内联 SVG 路径手绘，未引入第三方图标库或图标字体，因此不涉及相应授权。

### 7.8 使用边界

- 本系统为个人 / 自托管的域名资产管理工具，查询结果仅存储在你自己的实例中。
- 请遵守各数据源的服务条款与速率限制；不要将其用于大规模商业数据转售或绕过对方的访问限制。
- 本项目对这些外部服务的可用性、准确性或条款变更不承担责任；相关服务调整时，对应功能可能失效，需自行跟进。

---

## 八、技术栈

- **后端**：Python 3.10+ 标准库（`http.server`、`sqlite3`、`urllib`、`ssl`、`socket`、`smtplib`、`hashlib`、`hmac`），无第三方依赖；TOTP、二维码（`qrcode.py`）、汇率换算（`fx.py`）与 WebAuthn/Passkey（`webauthn.py`，含 P-256 验签与最小 CBOR 解码）均自实现
- **前端**：原生 HTML / CSS / JS，无构建步骤；hash 路由、localStorage、CSS 变量主题
- **存储**：SQLite（`data/domains.db`），配置与会话为 JSON（`data/config.json`、`data/auth.json`）
- **部署**：Docker / Docker Compose，Python 3.13-slim 基础镜像，非 root 运行，带健康检查

---

## 九、目录结构

```
domain-manager/
├── server.py          # HTTP 服务与 API 路由
├── storage.py         # SQLite 表结构、CRUD、备份恢复、审计
├── scheduler.py       # 定时任务、检查流程、提醒评估
├── collectors.py      # RDAP/WHOIS、SSL、DNS 采集
├── notifiers.py       # 邮件 / Telegram / Webhook
├── registrars.py      # Cloudflare / DNSHE 同步适配器
├── importer.py        # CSV 解析
├── config.py          # 配置读写与时区工具
├── fx.py              # 汇率拉取、本地缓存、手动覆盖与换算
├── auth.py            # 登录、会话、首设令牌、TOTP 恢复码、Passkey 凭据与挑战值
├── webauthn.py        # 纯标准库 WebAuthn：CBOR 解码、ES256/RS256 验签、结构校验
├── qrcode.py          # 纯标准库二维码生成（TOTP 密钥扫码）
├── static/            # 前端页面、样式、脚本、多语言、品牌图标 logo.svg
├── docs/screenshots/  # README 用脱敏截图
├── data/              # 运行时数据（数据库 / 配置 / 会话 / 汇率缓存），需持久化，已 gitignore
├── docker-entrypoint.sh      # 启动时修正 data 权限并降权到 appuser
├── Dockerfile
├── docker-compose.yml        # 本地构建部署
├── docker-compose.ghcr.yml    # 使用 GHCR 已发布镜像部署
├── .github/workflows/
│   └── docker-publish.yml     # 自动构建并推送多架构镜像到 GHCR
├── LICENSE            # MIT 许可证
├── README.md
└── README.en.md
```

---

## 十、贡献

欢迎通过 Issue 与 Pull Request 参与改进。提交前请注意：

- **保持零依赖**：后端新增能力优先用 Python 标准库实现；若确需第三方库，请在 Issue 中先说明理由。
- **安全相关改动**：认证、会话、WebAuthn、加密相关代码请附测试或验证方式，避免引入回归。
- **前端改动**：新增文案需同步补齐简中 / 繁中 / 英文三语（`static/i18n.js`）。
- **本地验证**：提交前运行 `python3 -m py_compile *.py` 与 `node --check static/app.js`，并确认健康检查 `/api/health` 正常。
- **不要提交敏感数据**：`data/` 已在 `.gitignore` 中，请勿提交真实域名、密码、令牌或截图。README 截图请使用脱敏数据。

功能建议、Bug 反馈与文档改进同样欢迎。

---

## 十一、许可证

本项目采用 [MIT License](LICENSE) 开源，可自由使用、修改与分发，仅需保留版权声明。

界面字体 Space Grotesk 采用 SIL Open Font License 1.1；品牌图标与内联功能图标为本项目原创。外部数据源的版权与条款见[第七章](#七数据来源与版权说明)。

---

<div align="center">

**如果本项目对你有帮助，欢迎 Star ⭐ 支持。**

</div>
