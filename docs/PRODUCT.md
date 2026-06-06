# X-Monitor-Push

> 实时监控 Trump、Musk、Cathie Wood、Saylor 等关键人物，智能分级投资信号，微信实时推送

---

## 产品概述

X-Monitor-Push 是一个自动化的社交媒体监控系统，专为 A 股和加密货币投资者设计。它实时追踪关键政商人士的社交媒体动态，通过智能关键词分级和 AI 分析，精准识别影响市场的信号，并推送到微信。

**核心价值**：不是所有推文都值得看——系统自动过滤噪音，只推送真正影响市场的消息。

### 产品特性

| 特性 | 说明 |
|------|------|
| 🎯 **智能分级** | 三级优先级自动分类：关税/战争/选举/加密持仓 → 必推；币圈/经济/中美/监管 → 正常推；无关内容 → 静默 |
| 🆓 **零 Token** | 所有数据源均无需 API 密钥，开箱即用 |
| 🇨🇳 **中英双语** | 英文原文 + 中文翻译同时展示，翻译 API 三级兜底 |
| 📱 **微信推送** | 支持 WxPusher（免费无限量）、PushPlus、Server酱 |
| 🔄 **自动运行** | 5 分钟一轮询，systemd 托管，开机自启 |
| 🤖 **AI 可选** | 支持 DeepSeek/OpenAI 深度分析，关键词分析兜底 |
| 🛡️ **限流保护** | 内置请求间隔控制、429 退避、API 级联切换 |

---

## 推荐监控账号

### 🔴 第一批（核心信号，建议全部加入）

| X用户名 | 真实姓名 | 身份 | 投资信号价值 |
|---------|---------|------|------------|
| `realDonaldTrump` | 唐纳德·特朗普 | 美国总统 | 关税/政策/制裁信号第一来源 |
| `elonmusk` | 埃隆·马斯克 | Tesla/SpaceX/X | DOGE+科技+BTC情绪，一句话波动5% |
| `CathieDWood` | Cathie Wood | ARK Invest创始人 | 科技/加密持仓风向标，调仓=个股波动 |
| `saylor` | Michael Saylor | MicroStrategy董事长 | 持71.4万BTC，每发帖影响BTC情绪 |
| `VitalikButerin` | Vitalik Buterin | 以太坊创始人 | ETH生态决策者，技术升级=价格催化 |
| `cz_binance` | 赵长鹏 | 币安创始人 | 表情包推文预示新币上线，900万粉 |
| `PeterNavarro45` | Peter Navarro | 白宫贸易顾问 | 关税政策大脑，推文常预告关税走向 |
| `HowardLutnick` | Howard Lutnick | 商务部长 | 关税执行+贸易谈判核心人物 |

### 🟡 第二批（宏观+量化，按需加入）

| X用户名 | 真实姓名 | 身份 | 投资信号价值 |
|---------|---------|------|------------|
| `brian_armstrong` | Brian Armstrong | Coinbase CEO | 监管风向标，SEC/ETF时间线暗示 |
| `CryptoHayes` | Arthur Hayes | BitMEX创始人 | 宏观+交易双视角，全球流动性判断 |
| `balajis` | Balaji Srinivasan | 前Coinbase CTO | 长周期宏观叙事，"网络国家"理论 |
| `100trillionUSD` | PlanB | BTC S2F模型作者 | 数据驱动量化周期判断 |

### ⚪ 不建议加入

| X用户名 | 原因 |
|---------|------|
| `WatcherGuru` | 发帖频率过高（日均50+），淹没高价值信号 |
| `whale_alert` | 链上大额转账，频率过高 |
| `theRealKiyosaki` | 内容重复，长期看空法币，信号价值递减 |
| `justinsuntron` | Syndication API返回多为置顶旧帖，实际收益有限 |

---

## 架构

```
┌──────────────────────────┐
│     数据源（零Token）      │
├──────────────────────────┤
│ trumpstruth.org RSS      │  ← 川普 Truth Social
│ Twitter Syndication API  │  ← 其他 X 用户
│ xcancel.com (Playwright) │  ← 备选（数据更全）
└───────────┬──────────────┘
            │
            ▼
┌───────────────────────────┐
│  Poller - 统一拉取入口     │
│  自动路由：Trump→RSS       │
│  其他→Syndication/Playwright│
│  限流保护 + 429退避        │
└───────────┬───────────────┘
            │
            ▼
┌───────────────────────────┐
│  Analyzer - 智能分级       │
│  🔴高优：关税/战争/选举    │
│  🟡中优：币圈/经济/中美    │
│  ⚪低优：无关内容(不推送)   │
│  AI模式：DeepSeek精准判断  │
└───────────┬───────────────┘
            │
            ▼
┌───────────────────────────┐
│  Translator - 中英翻译     │
│  1. MyMemory API          │
│  2. Google Translate (兜底)│
│  3. LibreTranslate (备选)  │
│  保证：英文原文+中文翻译    │
└───────────┬───────────────┘
            │
            ▼
┌───────────────────────────┐
│  Pusher - 微信推送         │
│  WxPusher (HTML精美卡片)   │
│  PushPlus  (Markdown)      │
│  Server酱  (Markdown)      │
│  高优先级红色醒目样式       │
└───────────┬───────────────┘
            │
            ▼
┌───────────────────────────┐
│  Store - SQLite 存储       │
│  MD5去重 + 推送状态追踪    │
└───────────────────────────┘
```

---

## 智能分级详解

### 三级优先级体系

| 优先级 | 图标 | 触发场景 | 推送行为 | 消息样式 |
|--------|------|---------|---------|---------|
| **高** | 🔴 | 关税/贸易战、战争/军事、选举、重大政策 | 必推 | 红色渐变头部 + 红色分析框 |
| **中** | 🟡 | 股市、加密货币、中美关系、经济数据、科技大事 | 正常推送 | 普通深色头部 |
| **低** | ⚪ | 日常发言、无关内容 | 仅存储，不推送 | — |

### 高优先级关键词（40+）

| 分类 | 关键词 |
|------|--------|
| 关税 | tariff, trade war, duties, import tax, trade barrier, customs, trade deal, trade agreement, trade negotiat |
| 战争 | war, military, invasion, attack, troops, nuclear, missile, strike, combat, weapon, armed force, deploy |
| 选举 | election, vote, ballot, polling, campaign, primary, governor, senate, congress, republican, democrat, presidential, swing state, voter |
| 重大政策 | sanction, embargo, executive order, national security, national emergency, crackdown, restrict, ban chinese |
| 加密持仓 | buy bitcoin, sell bitcoin, bitcoin purchase, btc purchase, acquired btc, microstrategy bought, digital gold, bitcoin reserve, strategic reserve, digital asset stockpile |

### 中优先级关键词（50+）

| 分类 | 关键词 |
|------|--------|
| 股市 | stock, market, S&P, nasdaq, dow, rally, crash, bear market, bull market, selloff, correction, index |
| 币圈 | crypto, bitcoin, btc, ethereum, eth, blockchain, exchange, sec, token, defi, nft, coin, doge, dogecoin, xrp, solana, tron, trx |
| 中美关系 | china, chinese, beijing, xi jinping, taiwan, semiconductor, chip, huawei, tiktok, fentanyl |
| 经济 | fed, interest rate, dollar, inflation, recession, gdp, employment, cpi, fomc, treasury, bond, yield, oil price |
| 科技 | spacex, starlink, starship, ai, artificial intelligence, gpt, grok, tesla, neuralink, ipo |
| 监管 | sec, regulation, regulatory, compliance, enforcement, litigation, subpoena, etf approval, spot etf |

### 板块映射

50+ 关键词 → A 股板块自动映射：

```
tariff       → 出口链、消费电子、纺织服装
war          → 军工、黄金、石油石化
election     → 全市场、北向资金
semiconductor → 半导体、芯片
crypto       → 区块链、数字货币
fed          → 全市场、北向资金
spacex       → 航天、军工
ipo          → 券商、次新股
...
```

### 分级逻辑流程

```
推文进入
  │
  ├─ 配了 KEYWORDS？→ 白名单模式（匹配=高优，不匹配=低优）
  │
  ├─ AI_ANALYSIS=true？→ DeepSeek AI 精准判断（JSON结构化输出）
  │
  └─ 默认：关键词分级
       ├─ 命中高优先级词 → 🔴 high
       ├─ 命中中优先级词 → 🟡 medium
       └─ 均未命中       → ⚪ low
```

---

## 推送渠道

| 渠道 | 免费额度 | 消息格式 | 推荐场景 |
|------|---------|---------|---------|
| **WxPusher** ✅ | 基本无限制 | HTML 精美卡片 | **日常监控首选** |
| PushPlus | 每日限额 | Markdown | 低频推送 |
| Server酱 | 1条/天 | Markdown | 关键告警 |

### WxPusher 消息样式

- **高优先级**：红色渐变卡片头部 + "🔴 重大" 标签 + 红色分析框
- **中优先级**：深蓝渐变头部 + "🟡 关注" 标签 + 灰色分析框
- 每条消息包含：英文原文 → 中文翻译 → 信号分析 → 影响板块 → 原文链接

---

## 数据源

| 数据源 | 适用账号 | 需要 Token | 国内直连 | 数据量 |
|--------|---------|-----------|---------|--------|
| trumpstruth.org RSS | 川普专用 | ❌ | ✅ | 最近20条 |
| Twitter Syndication API | 任意 X 用户 | ❌ | ✅ | 置顶+最近几条 |
| xcancel.com (Playwright) | 任意 X 用户 | ❌ | ✅ | 可滚动加载更多 |
| RSSHub Twitter 路由 | 任意 X 用户 | ✅ auth_token | 需代理 | 完整时间线 |

**智能路由**：
- `realDonaldTrump` / `trump` / `donaldtrump` → Truth Social RSS
- 其他账号 → Syndication API（零 token 优先）→ RSSHub 备选（需 token）

---

## 快速开始

### 1. 克隆项目

```bash
git clone https://github.com/luochan1028/x-monitor-push.git
cd x-monitor-push
```

### 2. 安装依赖

```bash
pip3 install -r requirements.txt
```

### 3. 配置

```bash
cp .env.example .env
vim .env
```

最小配置：

```bash
MONITOR_USERS=realDonaldTrump,elonmusk,CathieDWood,saylor,VitalikButerin,cz_binance,PeterNavarro45,HowardLutnick
PUSH_TYPE=wxpusher
WXPUSHER_TOKEN=AT_xxxxxx
WXPUSHER_UID=UID_xxxxxx
PUSH_PRIORITY=medium
```

### 4. 运行

```bash
# 单次运行
python3 main.py --once

# 持续监控
python3 main.py

# 查看状态
python3 main.py --status
```

---

## 配置说明

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `MONITOR_USERS` | 监控账号(逗号分隔) | `realDonaldTrump` |
| `POLL_INTERVAL` | 轮询间隔(秒) | `300` |
| `PUSH_TYPE` | 推送方式(pushplus/wxpusher/serverchan) | `pushplus` |
| `PUSH_PRIORITY` | 推送阈值(high/medium/low) | `medium` |
| `PUSHPLUS_TOKEN` | PushPlus Token | - |
| `WXPUSHER_TOKEN` | WxPusher AppToken | - |
| `WXPUSHER_UID` | WxPusher 用户UID | - |
| `SERVERCHAN_KEY` | Server酱 SendKey | - |
| `TRANSLATE` | 自动翻译为中文 | `true` |
| `AI_ANALYSIS` | 启用AI深度分析 | `false` |
| `DEEPSEEK_API_KEY` | DeepSeek API Key | - |
| `KEYWORDS` | 白名单关键词(逗号分隔) | 空(智能分级) |
| `RSSHUB_URL` | RSSHub地址 | `http://localhost:1200` |
| `TWITTER_AUTH_TOKEN` | Twitter Auth Token(备选) | 空 |
| `DB_PATH` | SQLite数据库路径 | `data/monitor.db` |

### PUSH_PRIORITY 说明

| 值 | 行为 |
|----|------|
| `high` | 只推送 🔴 高优先级消息（关税/战争/选举） |
| `medium` | 推送 🔴+🟡（默认，推荐） |
| `low` | 推送所有消息 |

---

## VPS 部署

### systemd 部署（推荐）

```bash
# 1. 上传到服务器
scp -r x-monitor-push/ root@your-vps:/opt/

# 2. 安装依赖
cd /opt/x-monitor-push
pip3 install -r requirements.txt

# 3. 配置
cp .env.example .env
vim .env

# 4. 安装服务
cp x-monitor-push.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable x-monitor-push
systemctl start x-monitor-push

# 5. 查看日志
journalctl -u x-monitor-push -f
```

### Docker 部署

```bash
docker compose up -d
docker compose logs -f monitor
```

---

## 项目结构

```
x-monitor-push/
├── main.py                  # 主入口（CLI + 调度 + 分级推送逻辑）
├── config.py                # 配置管理（环境变量加载 + 校验）
├── poller.py                # 数据拉取（Truth Social RSS + Syndication API + Playwright + RSSHub）
├── analyzer.py              # 智能分析（三级优先级关键词 + AI分析 + 板块映射）
├── translator.py            # 翻译模块（MyMemory + Google Translate + LibreTranslate 三级兜底）
├── pusher.py                # 微信推送（WxPusher + PushPlus + Server酱 + 优先级模板）
├── store.py                 # 数据存储（SQLite 去重 + 状态追踪）
├── fetch_x.py               # Playwright 抓取工具（xcancel.com 滚动加载）
├── batch_history_push.py    # 批量历史推送脚本
├── test_mock.py             # 模拟测试
├── .env.example             # 环境变量模板
├── requirements.txt         # Python 依赖
├── docker-compose.yml       # Docker 编排
├── Dockerfile               # 容器化
├── x-monitor-push.service   # systemd 服务
└── docs/
    ├── PRODUCT.md           # 产品文档
    └── TECHNICAL.md         # 技术文档
```

---

## 常见问题

### Q: 如何只监控关税和战争相关消息？

设置 `PUSH_PRIORITY=high`，只有 🔴 高优先级消息才会推送。

### Q: 如何自定义关键词？

设置 `KEYWORDS=tariff,war,bitcoin`，系统进入白名单模式，只推送包含这些关键词的消息。

### Q: 翻译API限流了怎么办？

系统内置三级翻译 API 级联：MyMemory → Google Translate → LibreTranslate，自动切换，不会出现翻译缺失。

### Q: 如何获取 WxPusher 的 Token 和 UID？

1. 访问 https://wxpusher.zjiecode.com 创建应用获取 AppToken
2. 扫描应用二维码关注，获取 UID

### Q: Musk 和孙宇晨的推文数据量少？

Twitter Syndication API 返回的是置顶+热门推文，不按时间排序。如需完整时间线，需要提供 `TWITTER_AUTH_TOKEN` 配置 RSSHub。

---

## License

MIT
