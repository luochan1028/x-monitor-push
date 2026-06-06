# X-Monitor-Push 🚀

> 实时监控 Trump、Musk、Cathie Wood、Saylor 等关键人物，智能分级投资信号，微信实时推送
>
> 🎯 **零 Token、零代理、开箱即用**

## 一句话介绍

自动监控关键政商人士的社交媒体，用智能关键词分级识别影响股市和币圈的消息，只推送真正重要的内容到你的微信。

## 核心特性

- 🎯 **智能分级** — 关税/战争/选举/加密持仓🔴必推，币圈/经济/监管🟡正常推，无关内容⚪静默
- 🆓 **零 Token** — 所有数据源无需 API 密钥
- 🇨🇳 **中英双语** — 英文原文 + 中文翻译同时展示
- 📱 **微信推送** — WxPusher 免费无限量，精美 HTML 卡片
- 🤖 **AI 可选** — DeepSeek 深度分析，关键词兜底

## 快速开始

```bash
git clone https://github.com/luochan1028/x-monitor-push.git
cd x-monitor-push
pip3 install -r requirements.txt
cp .env.example .env
# 编辑 .env 填入推送 Token
python3 main.py
```

## 监控账号

| 优先级 | 账号 | 身份 | 信号价值 |
|--------|------|------|---------|
| 🔴核心 | `realDonaldTrump` | 美国总统 | 关税/政策第一信号源 |
| 🔴核心 | `elonmusk` | Tesla/SpaceX/X | DOGE+科技+BTC情绪 |
| 🔴核心 | `CathieDWood` | ARK Invest | 科技/加密持仓风向标 |
| 🔴核心 | `saylor` | MicroStrategy | BTC持仓信号 |
| 🔴核心 | `VitalikButerin` | 以太坊创始人 | ETH生态决策 |
| 🔴核心 | `cz_binance` | 币安创始人 | 上币/交易所信号 |
| 🔴核心 | `PeterNavarro45` | 白宫贸易顾问 | 关税预告 |
| 🔴核心 | `HowardLutnick` | 商务部长 | 贸易谈判 |
| 🟡扩展 | `brian_armstrong` | Coinbase CEO | 监管风向 |
| 🟡扩展 | `CryptoHayes` | BitMEX创始人 | 宏观流动性 |
| 🟡扩展 | `100trillionUSD` | PlanB | BTC量化周期 |

## 文档

| 文档 | 说明 |
|------|------|
| [产品文档](docs/PRODUCT.md) | 功能介绍、分级体系、推送渠道、配置说明、FAQ |
| [技术文档](docs/TECHNICAL.md) | 架构设计、模块详解、API 接口、限流策略、错误处理 |

## 推送效果

| 优先级 | 样式 |
|--------|------|
| 🔴 高优先级（关税/战争/选举/加密持仓） | 红色渐变卡片 + "重大"标签 |
| 🟡 中优先级（币圈/经济/中美/监管） | 深蓝渐变卡片 + "关注"标签 |
| ⚪ 低优先级（无关内容） | 不推送，仅存储 |

每条消息包含：🇺🇸英文原文 → 🇨🇳中文翻译 → 📊信号分析 → 🎯影响板块 → 🔗原文链接

## License

MIT
