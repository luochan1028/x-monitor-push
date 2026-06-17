# X-Monitor-Push

> 实时监控 Trump、Musk、Cathie Wood、Saylor、Vitalik 等关键政商人物的 X/Truth Social 动态，智能分级识别投资信号，微信实时推送。
>
> **零 Token · 零代理 · 开箱即用**

---

## 目录

- [项目背景](#项目背景)
- [核心特性](#核心特性)
- [系统架构](#系统架构)
- [快速开始](#快速开始)
- [监控账号](#监控账号)
- [智能分级体系](#智能分级体系)
- [推送效果](#推送效果)
- [配置说明](#配置说明)
- [部署方式](#部署方式)
- [项目结构](#项目结构)
- [模块详解](#模块详解)
- [API 限流策略](#api-限流策略)
- [常见问题](#常见问题)
- [文档](#文档)
- [License](#license)

---

## 项目背景

作为 A 股投资者和加密货币参与者，你需要第一时间获取可能影响市场的关键信息——关税政策变动、军事冲突、加密监管动态、美联储利率决议。但手动刷推效率太低，全量推送又会被噪音淹没。

**X-Monitor-Push 解决的问题**：不是所有推文都值得看。系统自动抓取关键人物的社交媒体动态，通过智能关键词分级 + 可选 AI 分析，只推送真正影响市场的消息到你的微信。

**设计原则**：

- **零成本运行** — 所有数据源免费，无需 Twitter API 付费 token
- **零代理需求** — 从国内服务器直接访问，无需科学上网
- **信号优先** — 三级优先级过滤，只推送有投资价值的内容
- **中英双语** — 英文原文 + 中文翻译同时展示，消除语言障碍
- **绝不编造** — 系统只推送真实抓取的内容，测试也用真实推文

---

## 核心特性

| 特性 | 说明 |
|------|------|
| **智能分级** | 三级优先级自动分类：关税/战争/选举/加密持仓 → 必推；币圈/经济/中美/监管 → 正常推；无关内容 → 静默存储 |
| **零 Token** | Truth Social RSS + Twitter Syndication API，所有数据源均无需 API 密钥 |
| **中英双语** | 英文原文 + 中文翻译同时展示，翻译 API 三级级联兜底（MyMemory → Google → LibreTranslate） |
| **微信推送** | WxPusher（免费无限量，精美 HTML 卡片）、PushPlus、Server酱 |
| **AI 可选** | 支持 DeepSeek/OpenAI 深度分析，关键词分析兜底 |
| **自动运行** | 5 分钟一轮询，systemd 托管，开机自启、崩溃自重启 |
| **限流保护** | 内置请求间隔控制、429 精确退避、API 级联切换 |
| **去重存储** | SQLite + MD5 哈希去重，所有推文留存可查 |
| **显示名映射** | 推送消息展示真实姓名（如"Michael Saylor"），而非 @saylor |

---

## 系统架构

```
┌──────────────────────────────────────────┐
│              数据源（零 Token）             │
├──────────────────────────────────────────┤
│  trumpstruth.org RSS      ← 川普 Truth Social  │
│  Twitter Syndication API  ← 其他 X 用户        │
│  RSSHub (备选)            ← 需 TWITTER_AUTH_TOKEN │
└─────────────────┬────────────────────────┘
                  │
                  ▼
┌──────────────────────────────────────────┐
│         Poller - 统一拉取入口               │
│  路由：Trump → Truth RSS                    │
│       其他 → Syndication API                │
│       失败 → RSSHub 备选                     │
│  限流保护 + 429 退避 + 请求间隔控制            │
└─────────────────┬────────────────────────┘
                  │
                  ▼
┌──────────────────────────────────────────┐
│         Analyzer - 智能分级                 │
│  🔴 高优：关税/战争/选举/重大政策/加密持仓    │
│  🟡 中优：股市/币圈/中美关系/经济/科技/监管    │
│  ⚪ 低优：无关内容（不推送，仅存储）           │
│  AI 模式：DeepSeek 精准判断（可选）           │
└─────────────────┬────────────────────────┘
                  │
                  ▼
┌──────────────────────────────────────────┐
│         Translator - 中英翻译               │
│  1. MyMemory API（主）                      │
│  2. Google Translate（兜底）                │
│  3. LibreTranslate（备选）                  │
│  长文本分段翻译 + 短文本截断兜底              │
└─────────────────┬────────────────────────┘
                  │
                  ▼
┌──────────────────────────────────────────┐
│         Pusher - 微信推送                   │
│  WxPusher（HTML 卡片，优先级差异化样式）      │
│  PushPlus（Markdown）                       │
│  Server酱（Markdown，1 条/天免费）            │
└─────────────────┬────────────────────────┘
                  │
                  ▼
┌──────────────────────────────────────────┐
│         Store - SQLite 存储                 │
│  MD5 去重 + 推文记录 + 推送状态追踪           │
└──────────────────────────────────────────┘
```

---

## 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/luochan1028/x-monitor-push.git
cd x-monitor-push
```

### 2. 安装依赖

```bash
pip3 install -r requirements.txt
```

### 3. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，至少填入推送渠道的 Token：

```bash
# 监控账号（8个核心账号）
MONITOR_USERS=realDonaldTrump,elonmusk,CathieDWood,saylor,VitalikButerin,cz_binance,PeterNavarro45,HowardLutnick

# 推送方式
PUSH_TYPE=wxpusher
WXPUSHER_TOKEN=你的AppToken
WXPUSHER_UID=你的UID

# 智能分级阈值
PUSH_PRIORITY=medium
```

> **获取 WxPusher Token**：访问 [wxpusher.zjiecode.com](https://wxpusher.zjiecode.com) → 创建应用 → 扫码获取 UID

### 4. 启动

```bash
# 单次运行（测试）
python3 main.py --once

# 测试推送（用真实最新推文）
python3 main.py --test-push

# 查看状态
python3 main.py --status

# 持续监控模式（默认 5 分钟轮询）
python3 main.py
```

---

## 监控账号

### 第一批：核心信号（建议全部加入）

| X 用户名 | 真实姓名 | 身份 | 投资信号价值 |
|----------|---------|------|------------|
| `realDonaldTrump` | 唐纳德·特朗普 | 美国总统 | 关税/政策/制裁信号第一来源 |
| `elonmusk` | 埃隆·马斯克 | Tesla / SpaceX / X | DOGE + 科技 + BTC 情绪，一句话波动 5% |
| `CathieDWood` | Cathie Wood | ARK Invest 创始人 | 科技/加密持仓风向标，调仓 = 个股波动 |
| `saylor` | Michael Saylor | MicroStrategy 董事长 | 持 71.4 万 BTC，每发帖影响 BTC 情绪 |
| `VitalikButerin` | Vitalik Buterin | 以太坊创始人 | ETH 生态决策者，技术升级 = 价格催化 |
| `cz_binance` | 赵长鹏 | 币安创始人 | 表情包推文预示新币上线，900 万粉丝 |
| `PeterNavarro45` | Peter Navarro | 白宫贸易顾问 | 关税政策大脑，推文常预告关税走向 |
| `HowardLutnick` | Howard Lutnick | 商务部长 | 关税执行 + 贸易谈判核心人物 |

### 第二批：宏观 + 量化（按需加入）

| X 用户名 | 真实姓名 | 身份 | 投资信号价值 |
|----------|---------|------|------------|
| `brian_armstrong` | Brian Armstrong | Coinbase CEO | 监管风向标，SEC/ETF 时间线暗示 |
| `CryptoHayes` | Arthur Hayes | BitMEX 创始人 | 宏观 + 交易双视角，全球流动性判断 |
| `balajis` | Balaji Srinivasan | 前 Coinbase CTO | 长周期宏观叙事，"网络国家"理论 |
| `100trillionUSD` | PlanB | BTC S2F 模型作者 | 数据驱动量化周期判断 |

### 不建议加入

| 账号 | 原因 |
|------|------|
| `WatcherGuru` | 发帖频率过高（日均 50+），淹没高价值信号 |
| `whale_alert` | 链上大额转账，频率过高 |
| `theRealKiyosaki` | 内容重复，长期看空法币，信号价值递减 |
| `justinsuntron` | Syndication API 返回多为置顶旧帖，实际收益有限 |

---

## 智能分级体系

系统对每条推文进行三级优先级分类，只推送达到阈值的内容：

| 优先级 | 图标 | 触发条件 | 处理方式 | 推送样式 |
|--------|------|---------|---------|---------|
| **高** | 🔴 | 关税/战争/选举/重大政策/加密持仓 | 必推 | 红色渐变卡片 + "重大"标签 |
| **中** | 🟡 | 股市/币圈/中美关系/经济/科技/监管 | 正常推 | 深蓝渐变卡片 + "关注"标签 |
| **低** | ⚪ | 日常发言、无关内容 | 仅存储，不推送 | — |

### 高优先级关键词（5 类）

| 分类 | 关键词示例 |
|------|-----------|
| 关税 | tariff, trade war, duties, import tax, trade barrier, customs, trade deal |
| 战争 | war, military, invasion, attack, troops, nuclear, missile, strike, weapon |
| 选举 | election, vote, ballot, campaign, senate, congress, republican, democrat |
| 重大政策 | sanction, embargo, executive order, national security, crackdown, restrict |
| 加密持仓 | buy bitcoin, sell bitcoin, bitcoin purchase, acquired btc, digital gold, bitcoin reserve |

### 中优先级关键词（6 类）

| 分类 | 关键词示例 |
|------|-----------|
| 股市 | stock, market, S&P, nasdaq, dow, rally, crash, bear market, bull market |
| 币圈 | crypto, bitcoin, btc, ethereum, eth, blockchain, defi, nft, doge, solana, tron |
| 中美关系 | china, chinese, beijing, taiwan, semiconductor, chip, huawei, tiktok |
| 经济 | fed, interest rate, dollar, inflation, recession, gdp, cpi, fomc, treasury, oil price |
| 科技 | spacex, starlink, starship, ai, artificial intelligence, gpt, tesla, neuralink, ipo |
| 监管 | sec, regulation, regulatory, compliance, enforcement, etf approval, spot etf |

### 板块映射

55+ 关键词自动映射到 A 股板块，推送时直接展示影响范围：

```
tariff        → 出口链、消费电子、纺织服装
war           → 军工、黄金、石油石化
election      → 全市场、北向资金
semiconductor → 半导体、芯片
fed           → 全市场、北向资金
bitcoin       → 区块链、数字货币
spacex        → 航天、军工
etf approval  → 券商、数字货币、区块链
...共 55 个映射
```

---

## 推送效果

每条推送消息包含完整的投资决策信息链：

```
┌─────────────────────────────────────┐
│  🔴  [关税] Michael Saylor          │  ← 优先级标签 + 真实姓名
│  @saylor · 2024-01-15 10:30         │
├─────────────────────────────────────┤
│  🇺🇸 英文原文                        │
│  Bitcoin is digital energy.          │  ← 英文原文
│  ┌─────────────────────────────────┐│
│  │ 🇨🇳 中文翻译                     ││  ← 中文翻译（黄底橙边）
│  │ 比特币是数字能源。                ││
│  └─────────────────────────────────┘│
│  ┌─────────────────────────────────┐│
│  │ 🔴 加密持仓 · 📈 偏利好           ││  ← 分析框（红边框）
│  │ 🔴 重大影响                       ││
│  │ 📂 分类: 加密持仓                 ││
│  │ 🔑 关键词: bitcoin, digital gold  ││
│  │ 🎯 影响板块: 区块链, 数字货币, 黄金 ││
│  └─────────────────────────────────┘│
│  [区块链] [数字货币] [黄金]           │  ← 板块标签
├─────────────────────────────────────┤
│  2024-01-15 10:31  [查看原文 →]      │
│  🤖 x-monitor-push                   │
└─────────────────────────────────────┘
```

### 三种推送渠道对比

| 渠道 | 免费额度 | 样式 | 推荐度 |
|------|---------|------|--------|
| **WxPusher** | 无限 | HTML 卡片（优先级差异化） | ⭐⭐⭐⭐⭐ |
| **PushPlus** | 200 条/天 | Markdown | ⭐⭐⭐ |
| **Server酱** | 1 条/天 | Markdown | ⭐⭐ |

---

## 配置说明

所有配置通过 `.env` 文件管理，完整配置项：

```bash
# ===== 监控配置 =====
# 监控账号，逗号分隔（川普走 Truth Social RSS，其他走 Syndication API）
MONITOR_USERS=realDonaldTrump,elonmusk,CathieDWood,saylor,VitalikButerin,cz_binance,PeterNavarro45,HowardLutnick

# 轮询间隔（秒），建议 300（5 分钟）
POLL_INTERVAL=300

# ===== 推送配置 =====
# 推送方式: wxpusher / pushplus / serverchan
PUSH_TYPE=wxpusher

# WxPusher（推荐，免费无限量）
WXPUSHER_TOKEN=你的AppToken
WXPUSHER_UID=你的UID

# PushPlus
PUSHPLUS_TOKEN=你的Token

# Server酱
SERVERCHAN_KEY=你的SendKey

# ===== 推送优先级 =====
# high=只推重大 / medium=推重大+有影响（默认） / low=全部推送
PUSH_PRIORITY=medium

# ===== 翻译配置 =====
# 自动翻译英文帖文为中文（三级 API 兜底）
TRANSLATE=true

# ===== AI 分析配置（可选）=====
# 启用 AI 深度分析（需配置 DEEPSEEK_API_KEY）
AI_ANALYSIS=false
DEEPSEEK_API_KEY=你的DeepSeek密钥
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
DEEPSEEK_MODEL=deepseek-chat

# ===== 关键词过滤（可选）=====
# 白名单模式：配置后只推送包含这些关键词的推文
# 留空则使用智能分级（推荐）
KEYWORDS=

# ===== RSSHub 配置（备选）=====
# 自建 RSSHub 地址（用于完整 Twitter 时间线，需要 TWITTER_AUTH_TOKEN）
RSSHUB_URL=http://localhost:1200
# Twitter Auth Token（从浏览器 Cookie 获取）
TWITTER_AUTH_TOKEN=

# ===== 代理配置（可选）=====
# 国内 VPS 访问 X/Twitter 需要代理时配置
# 格式: socks5://127.0.0.1:1080
PROXY_URL=

# ===== 数据存储 =====
DB_PATH=data/monitor.db
```

---

## 部署方式

### 方式一：systemd 服务（推荐，VPS 部署）

```bash
# 1. 克隆到 /opt
cd /opt
git clone https://github.com/luochan1028/x-monitor-push.git
cd x-monitor-push

# 2. 安装依赖
pip3 install -r requirements.txt

# 3. 配置
cp .env.example .env
# 编辑 .env 填入推送 Token

# 4. 安装 systemd 服务
cp x-monitor-push.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable x-monitor-push
systemctl start x-monitor-push

# 5. 查看运行状态
systemctl status x-monitor-push

# 6. 实时查看日志
journalctl -u x-monitor-push -f
```

### 方式二：Docker

```bash
# 使用 docker-compose
docker-compose up -d

# 或直接 docker build
docker build -t x-monitor-push .
docker run -d --name x-monitor --env-file .env x-monitor-push
```

### 方式三：直接运行

```bash
python3 main.py              # 持续监控
python3 main.py --once       # 单次运行
python3 main.py --test-push  # 测试推送
python3 main.py --status     # 查看状态
```

### 更新已部署的系统

```bash
cd /opt/x-monitor-push

# 拉取最新代码
git pull origin main

# 更新依赖（如有变更）
pip3 install -r requirements.txt

# 重启服务
systemctl restart x-monitor-push
```

---

## 项目结构

```
x-monitor-push/
├── main.py                 # 主程序入口（CLI + 监控循环）
├── config.py               # 配置管理（从 .env 加载）
├── poller.py               # 数据轮询（多数据源 + 限流保护）
├── analyzer.py             # 智能分析（三级分级 + AI + 板块映射）
├── translator.py           # 翻译模块（三级 API 级联）
├── pusher.py               # 推送模块（WxPusher/PushPlus/Server酱）
├── store.py                # 数据存储（SQLite 去重 + 记录）
├── fetch_x.py              # Playwright 爬虫（备选，数据更全）
├── batch_history_push.py   # 批量历史推文推送
├── batch_push.py           # 批量推送工具
├── test_mock.py            # 模拟测试
├── .env.example            # 配置模板
├── .gitignore
├── requirements.txt        # Python 依赖
├── x-monitor-push.service  # systemd 服务文件
├── Dockerfile              # Docker 镜像
├── docker-compose.yml      # Docker Compose
├── deploy.sh               # 一键部署脚本
├── update-vps.py           # VPS 更新脚本
├── docs/
│   ├── PRODUCT.md          # 产品文档
│   └── TECHNICAL.md        # 技术文档
└── data/
    └── monitor.db          # SQLite 数据库（运行时生成）
```

---

## 模块详解

### Poller（数据轮询）

多数据源自动路由，零 Token 优先：

| 数据源 | 适用账号 | Token 需求 | 原理 |
|--------|---------|-----------|------|
| Truth Social RSS | 川普 | 无 | 抓取 trumpstruth.org/feed XML |
| Twitter Syndication API | 所有 X 用户 | 无 | 抓取嵌入式 timeline 页面，解析 `__NEXT_DATA__` JSON |
| RSSHub | 所有 X 用户 | 需 `TWITTER_AUTH_TOKEN` | 自建 RSSHub 实例的 Twitter 路由 |

**路由逻辑**：`realDonaldTrump` → Truth Social RSS → 其他账号 → Syndication API → 失败回退 RSSHub

### Analyzer（智能分析）

三种分析模式，按优先级自动选择：

1. **白名单模式**（配置 `KEYWORDS` 时生效）— 匹配关键词即推送，不匹配静默
2. **AI 分析模式**（`AI_ANALYSIS=true` + `DEEPSEEK_API_KEY`）— 调用 DeepSeek 做精准判断，输出结构化 JSON
3. **关键词分级**（默认）— 90+ 关键词三级分类 + 方向判断 + 板块推断

### Translator（翻译）

三级 API 级联，保证翻译成功率：

| 优先级 | API | 限制 | 特点 |
|--------|-----|------|------|
| 1 | MyMemory | 480 字符/次，有频率限制 | 免费，无需 Key |
| 2 | Google Translate | 无 | 免费 `client=gtx` 端点 |
| 3 | LibreTranslate | 无 | 开源，自建可用 |

长文本（>480 字符）自动按句子分段翻译后拼接；所有 API 失败时截取前 200 字符重试。

### Pusher（推送）

三种渠道，模板差异化展示：

- **WxPusher** — HTML 卡片，高优先级红色渐变头部 + 红边框分析框，中优先级深蓝渐变
- **PushPlus** — Markdown 格式
- **Server酱** — Markdown 格式

### Store（存储）

SQLite + MD5 去重：

- 推文唯一 ID = `MD5(username|link|published)[:16]`
- 所有推文均存储（含未推送的低优先级）
- 支持查询统计、最近推文、推送状态追踪

---

## API 限流策略

### Twitter Syndication API

| 策略 | 参数 | 说明 |
|------|------|------|
| 请求间隔 | 最少 10 秒 | 同一 IP 两次请求最小间隔 |
| 429 退避 | 精确计算 | 读取 `x-rate-limit-reset` 响应头，加 5 秒缓冲 |
| 默认退避 | 15 分钟 | 无响应头时的兜底退避时间 |

### 翻译 API

| 策略 | 说明 |
|------|------|
| MyMemory 429 | 退避 60 秒，自动切换下一个 API |
| 级联切换 | MyMemory → Google → LibreTranslate 依次尝试 |
| 长文本分段 | >480 字符按句子切分，逐段翻译 |

---

## 常见问题

### Q: 需要翻墙吗？

**不需要。** Truth Social RSS 和 Twitter Syndication API 均可从国内服务器直接访问。如果 VPS 网络环境受限，可配置 `PROXY_URL`。

### Q: 需要 Twitter API 付费 Token 吗？

**不需要。** 本项目的核心设计就是零 Token 运行。Twitter Syndication API 是 X 的嵌入式 timeline 页面，解析其中的 JSON 数据即可获取推文，完全免费。

### Q: 为什么有些账号只能拿到少量推文？

Twitter Syndication API 返回的是嵌入式 timeline 的默认数据量（约 10-20 条），且可能包含置顶推文。如需完整时间线，可配置 `TWITTER_AUTH_TOKEN` 使用 RSSHub 备选方案。

### Q: 推送消息会包含中文翻译吗？

**一定会。** 系统设计要求中英文原文同时展示。翻译 API 三级级联确保翻译成功率，即使所有 API 失败也会返回原文（模板仍显示原文 + 翻译两个区域）。

### Q: 系统会编造测试内容推送吗？

**绝不会。** 所有推送均来自真实抓取的推文。`test-push` 命令也是拉取真实最新推文进行测试，不使用任何编造数据。

### Q: 如何添加新的监控账号？

编辑 `.env` 文件，在 `MONITOR_USERS` 后添加用户名（逗号分隔），然后重启服务：

```bash
systemctl restart x-monitor-push
```

### Q: 如何启用 AI 深度分析？

在 `.env` 中配置：

```bash
AI_ANALYSIS=true
DEEPSEEK_API_KEY=你的密钥
```

AI 模式会调用 DeepSeek 对每条推文进行精准分析，输出结构化判断（影响级别、方向、板块、摘要）。AI 失败时自动回退到关键词分析。

---

## 文档

| 文档 | 说明 |
|------|------|
| [产品文档](docs/PRODUCT.md) | 功能介绍、分级体系、推送渠道、配置说明、FAQ |
| [技术文档](docs/TECHNICAL.md) | 架构设计、模块详解、API 接口、限流策略、错误处理 |

---

## License

[MIT](LICENSE)
