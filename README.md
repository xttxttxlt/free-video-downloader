# 闪存视频 FlashSave

全网视频一键保存网站。粘贴链接即可解析并下载视频，支持 B站、抖音等上千平台，高清原画、无水印、仅音频 MP3、批量/合集下载、AI 视频总结，并提供账号体系与会员购买。

> 仅供个人学习与备份，请尊重版权，勿用于商业用途。

## 当前能力

- 链接解析、高清下载、抖音无水印、仅音频 MP3、实时进度、批量/合集、字幕下载。
- B站免登录字幕 + DeepSeek AI 总结、思维导图、字幕导出、SSE 问答。
- 账号密码注册/登录，注册需确认密码，登录/注册前通过独立 `vue3-slider-verify` 滑块弹框。
- 免费用户每日 5 次下载；登录用户按账号统计，匿名用户按 IP 统计。
- 月度会员 9.90 元/30 天，年度会员 59.00 元/365 天，一次性购买、不自动续费。
- 会员期内下载不限次数，保留并发、单文件大小和账号任务数限制；续费自动顺延。
- 右上角显示 `用户名（月度会员）` 或 `用户名（年度会员）`，非会员只显示用户名。
- MySQL 持久化用户、会话、订单、支付事件、会员、退款和下载额度。
- 支付开发默认使用本地 mock；支持支付宝 AI 网页应用收款/电脑网站支付的完整接口适配。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + Vite + Tailwind CSS v4 |
| 后端 | Python 3.10+ + FastAPI + Uvicorn |
| 数据库 | MySQL 5.7（开发）/ MySQL 8.0（生产建议） |
| 数据库访问 | SQLAlchemy 2 + PyMySQL，InnoDB + utf8mb4 |
| 下载引擎 | yt-dlp CLI + 抖音专用免登录模块 |
| AI | DeepSeek OpenAI 兼容接口 |
| 滑块 | vue3-slider-verify |
| 支付 | 本地 mock / 支付宝开放平台电脑网站支付 |

## 快速启动

### 1. 准备运行环境

- Python 3.10+
- Node.js 20+
- MySQL 5.7 或 8.0
- `tools/` 下准备 `yt-dlp.exe`、`ffmpeg.exe`、`ffprobe.exe`

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pip install -r requirements-dev.txt
```

Linux/macOS 使用 `.venv/bin/python`，并确保 `yt-dlp`、`ffmpeg` 在 PATH 中。

### 2. 初始化 MySQL

使用 root 或具备建库权限的账号执行：

```bash
mysql -uroot -p < sql/init.sql
```

然后创建专用数据库账号（把密码替换为你自己的本地密码）：

```sql
CREATE USER IF NOT EXISTS 'flashsave'@'127.0.0.1'
  IDENTIFIED BY 'ChangeThisLocalPassword123!';
GRANT ALL PRIVILEGES ON flashsave.* TO 'flashsave'@'127.0.0.1';
GRANT ALL PRIVILEGES ON flashsave_test.* TO 'flashsave'@'127.0.0.1';
FLUSH PRIVILEGES;
```

### 3. 配置 `.env`

```bash
cp .env.example .env
```

至少填写：

```dotenv
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_DATABASE=flashsave
MYSQL_USER=flashsave
MYSQL_PASSWORD=你的本地数据库密码
SESSION_SECRET=至少32位的随机字符串
```

生成本机会话密钥：

```bash
.venv/Scripts/python -c "import secrets; print(secrets.token_urlsafe(48))"
```

不要把 `.env`、数据库密码、支付宝私钥或会话密钥提交到 Git。

### 4. 启动

Windows：

```text
双击 start-backend.bat
双击 start-frontend.bat
```

命令行：

```bash
# 后端
.venv/Scripts/python -m backend.run

# 前端
cd frontend
npm install
npm run dev
```

访问：

- 网站：http://localhost:5173
- 接口文档：http://127.0.0.1:8000/docs

生产单进程方式：

```bash
cd frontend
npm run build
cd ..
.venv/Scripts/python -m backend.run
```

后端检测到 `frontend/dist` 后会直接托管前端构建产物。

## 配置说明

所有运行配置集中在 `.env`，代码不写死连接信息、密钥、价格、时长和额度。

| 配置 | 说明 |
|---|---|
| `APP_ENV` | `development` / `test` / `production` |
| `APP_HOST` / `APP_PORT` | 后端监听地址和端口 |
| `FRONTEND_PORT` | Vite 开发服务器端口 |
| `MYSQL_*` | MySQL 连接、连接池、测试库配置 |
| `SESSION_SECRET` | 会话、滑块挑战和 CSRF 签名密钥 |
| `SESSION_COOKIE_SECURE` | 生产 HTTPS 必须为 `true` |
| `FREE_DAILY_LIMIT` | 免费用户每日下载次数 |
| `MAX_FILESIZE` | 单文件下载大小上限 |
| `MAX_CONCURRENT_DOWNLOADS` | 全局下载并发数 |
| `MAX_ACTIVE_TASKS_PER_USER` | 单账号进行中的下载任务上限 |
| `MEMBERSHIP_*_PRICE_CENTS` | 会员价格，单位为分 |
| `MEMBERSHIP_*_DAYS` | 会员时长，单位为天 |
| `PAYMENTS_ENABLED` | 是否开放支付 |
| `PAYMENT_PROVIDER` | `mock` 或 `alipay` |
| `ALIPAY_ENV` | `sandbox` 或 `production` |
| `ALIPAY_APP_ID` | 支付宝应用 ID |
| `ALIPAY_APP_PRIVATE_KEY` | 应用私钥，Python 使用 PKCS#1 原始字符串 |
| `ALIPAY_PUBLIC_KEY` | 支付宝公钥 |
| `ALIPAY_SELLER_ID` | 收款方 ID，生产环境必填 |
| `APP_PUBLIC_URL` | 公网 HTTPS 地址；mock 本地开发可为空 |
| `DEEPSEEK_*` | AI 总结配置 |

## 支付模式

### 本地 mock

```dotenv
APP_ENV=development
PAYMENTS_ENABLED=true
PAYMENT_PROVIDER=mock
```

无需 HTTPS、无需支付宝账号，可完整验证下单、模拟付款、会员生效、重复通知、退款和订单状态。mock 仅用于开发，生产环境会拒绝启动。

### 支付宝沙箱

```dotenv
APP_ENV=development
PAYMENTS_ENABLED=true
PAYMENT_PROVIDER=alipay
ALIPAY_ENV=sandbox
ALIPAY_APP_ID=沙箱应用ID
ALIPAY_APP_PRIVATE_KEY=沙箱应用私钥
ALIPAY_PUBLIC_KEY=沙箱支付宝公钥
ALIPAY_SELLER_ID=沙箱收款方ID
APP_PUBLIC_URL=https://你的临时HTTPS地址
```

真实沙箱需要可公网访问的 HTTPS 回调地址，可使用内网穿透或测试服务器。沙箱买家账号、收银台和退款需按支付宝官方流程操作。

### 生产支付宝

```dotenv
APP_ENV=production
SESSION_COOKIE_SECURE=true
PAYMENTS_ENABLED=true
PAYMENT_PROVIDER=alipay
ALIPAY_ENV=production
ALIPAY_APP_ID=正式应用ID
ALIPAY_APP_PRIVATE_KEY=正式应用私钥
ALIPAY_PUBLIC_KEY=正式支付宝公钥
ALIPAY_SELLER_ID=正式收款方ID
APP_PUBLIC_URL=https://正式域名
```

上线前必须完成产品签约、ICP 备案、真实小额付款、异步通知联调、查单补偿和退款验证。

## 支付安全与幂等

- 订单价格、套餐、时长均由服务端配置，客户端不能篡改。
- 每个用户最多一个待支付订单；重复提交复用原订单。
- 异步通知先验签，再核对 `app_id`、`out_trade_no`、`total_amount`、`seller_id` 和交易状态。
- 只有 `TRADE_SUCCESS` / `TRADE_FINISHED` 才认定支付成功。
- `notify_id`、`trade_no`、订单号和会员 grant 均有唯一约束，重复通知不会重复开通。
- 同步回跳不作为支付成功依据，前端展示结果来自服务端订单查询或已验签通知。
- 定时查单补偿漏回调；本地超时关单前先查单。
- 退款使用固定 `out_request_no`，确认成功后撤销会员并重算有效期。
- 私钥只存服务端 `.env`，不写前端、不记日志、不提交 Git。
- 任务、文件、总结和订单查询均校验账号归属。

## 测试

```bash
# 单元测试和 MySQL 集成测试
RUN_MYSQL_TESTS=1 .venv/Scripts/python -m pytest -q

# 前端构建
cd frontend
npm run build
```

Windows PowerShell：

```powershell
$env:RUN_MYSQL_TESTS=1
.venv\Scripts\python -m pytest -q
```

测试覆盖密码哈希、用户名/密码校验、金额转换、滑块一次性消费、登录限流、订单幂等、会员发放、续费顺延、免费额度、退款回收、重复通知等。

## 目录结构

```text
backend/
  main.py          FastAPI 路由、静态托管、补偿任务
  auth.py          账号、密码、滑块、会话、限流
  billing.py       套餐、订单、会员、额度、退款
  payments.py      mock / 支付宝适配与通知处理
  models.py        SQLAlchemy 数据模型
  database.py      MySQL 连接池和事务
  config.py        .env 配置加载与校验
  run.py           启动入口
  downloader.py    yt-dlp 封装、抖音路由、下载任务
  douyin.py        抖音免登录解析下载
  summarizer.py    字幕提取、AI 总结、SSE 问答

frontend/
  src/components/  页面、登录注册、独立滑块弹框、会员套餐
  src/stores/       用户、会员、额度、Toast 状态
  public/          本地验证图片等静态资源

sql/
  init.sql          生产数据库初始化脚本

docs/
  需求分析.md
  方案设计.md
  会员支付方案.md

tests/
  test_auth.py
  test_billing_mysql.py
  test_summarizer.py
```

## 已知限制

- 当前支付产品先覆盖电脑端，手机端购买提示使用电脑浏览器。
- 不做自动续费、自助退款、会员专属 AI、优先队列和字幕翻译。
- `vue3-slider-verify` 是前端交互校验，服务端保留一次性挑战和失败限流，但不能替代专业风控。
- MySQL 5.7 已停止官方维护，生产建议 MySQL 8.0。
- YouTube 等海外平台需要海外网络或代理。
- AI 总结依赖平台字幕，抖音暂无字幕时不可用。
- 下载任务、总结和临时文件仍为一小时内存/TTL 管理；用户、订单、会员和额度已持久化。
