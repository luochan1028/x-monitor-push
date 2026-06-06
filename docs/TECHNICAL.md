# X-Monitor-Push 技术文档

---

## 1. 系统架构

### 1.1 整体数据流

```
定时轮询 (5min)
    │
    ▼
Poller.fetch_all_monitored()
    ├─ realDonaldTrump → fetch_truth_posts()          [trumpstruth.org RSS]
    ├─ elonmusk        → fetch_twitter_syndication()  [Syndication API]
    └─ justinsuntron   → fetch_twitter_syndication()  [Syndication API]
    │
    ▼
main.process_tweets() — 逐条处理
    │
    ├─ 1. is_duplicate()           → 去重 (MD5(username|link|published))
    ├─ 2. classify_tweet()         → 智能分级 (AnalysisResult)
    ├─ 3. save_tweet()             → SQLite 存储 (所有级别都存)
    ├─ 4. PUSH_PRIORITY 阈值判断   → 高/中推, 低跳过
    └─ 5. push_tweet()            → 翻译 + 模板渲染 + 微信推送
```

### 1.2 模块依赖关系

```
main.py
  ├── poller.py        (数据拉取)
  ├── analyzer.py      (智能分级)
  ├── pusher.py        (推送渲染)
  │     └── translator.py  (翻译)
  ├── store.py         (SQLite存储)
  └── config.py        (配置管理)
```

---

## 2. 核心模块详解

### 2.1 Poller — 数据拉取

**文件**: `poller.py`

#### 数据源路由策略

```python
TRUTH_USERS = {"realdonaldtrump", "trump", "donaldtrump"}

def fetch_all_monitored():
    for username in Config.MONITOR_USERS:
        if username.lower() in TRUTH_USERS:
            posts = fetch_truth_posts(username)       # Truth Social RSS
        else:
            posts = fetch_twitter_syndication(username)  # Syndication API
            if not posts and Config.TWITTER_AUTH_TOKEN:
                posts = fetch_twitter_tweets(username)    # RSSHub 备选
```

#### Truth Social RSS

- **URL**: `https://www.trumpstruth.org/feed`
- **无需 Token**，国内直连，返回完整帖文
- `max_items=10` 防止首次推送历史全量
- 自动清理 HTML 标签、提取 Truth Social 原始链接

#### Twitter Syndication API

- **URL**: `https://syndication.twitter.com/srv/timeline-profile/screen-name/{username}`
- **原理**: X 平台的嵌入式 Timeline 页面，从 `__NEXT_DATA__` JSON 提取推文
- **无需 Token**，国内直连
- **限流保护**:
  - 两次请求间隔 ≥ 10 秒 (`_SYNDICATION_MIN_INTERVAL`)
  - 429 限流时读取 `x-rate-limit-reset` 响应头，精确计算退避时间
  - 全局状态变量 `_syndication_rate_limited_until` 跟踪限流窗口

```python
# 429 退避逻辑
if e.response.status_code == 429:
    reset_ts = e.response.headers.get("x-rate-limit-reset")
    if reset_ts:
        _syndication_rate_limited_until = int(reset_ts) + 5
    else:
        _syndication_rate_limited_until = time.time() + 900
```

#### 推文提取

从 `__NEXT_DATA__` JSON 递归搜索包含 `full_text` + `id_str` 的对象：

```python
def _extract_tweets_from_syndication(data, username, max_items):
    def _find_tweet_objects(obj, depth=0):
        if isinstance(obj, dict):
            if "full_text" in obj and "id_str" in obj:
                # 跳过转推
                if not obj["full_text"].startswith("RT @"):
                    tweets.append(TweetItem(...))
                return
            for v in obj.values():
                _find_tweet_objects(v, depth + 1)
```

#### Playwright 抓取（备选）

**文件**: `fetch_x.py`

- 用 Playwright headless Chrome 访问 xcancel.com
- 滚动加载更多推文
- 解析 `.timeline-item` DOM 元素
- 提取推文文本、时间、链接
- 适用于需要更多历史推文的场景

#### 数据结构

```python
@dataclass
class TweetItem:
    username: str
    title: str
    link: str
    published: str
    summary: str
    author: str
    original_url: str = ""   # Truth Social 原始链接
    original_id: str = ""    # Truth Social 原始 ID
```

---

### 2.2 Analyzer — 智能分级

**文件**: `analyzer.py`

#### AnalysisResult 结构

```python
@dataclass
class AnalysisResult:
    impact_level: str   # "high" / "medium" / "low"
    direction: str      # "positive" / "negative" / "neutral"
    sectors: list[str]  # 影响的 A 股板块
    category: str       # 分类标签 (关税/战争/选举/加密货币等)
    analysis: str       # 完整分析文本
    raw_response: str   # AI 原始响应

    @property
    def level_icon(self) -> str:
        return {"high": "🔴", "medium": "🟡", "low": "⚪"}.get(self.impact_level, "⚪")

    @property
    def direction_icon(self) -> str:
        return {"positive": "📈", "negative": "📉", "neutral": "↔️"}.get(self.direction, "↔️")
```

#### 分级流程

```python
def classify_tweet(tweet) -> AnalysisResult:
    # 1. 白名单模式（向后兼容）
    if Config.KEYWORDS:
        return _whitelist_classify(tweet)

    # 2. AI 分析模式
    if Config.AI_ANALYSIS and Config.DEEPSEEK_API_KEY:
        result = _ai_classify(tweet)
        if result:
            return result

    # 3. 关键词分析（默认路径）
    return _keyword_classify(tweet)
```

#### 关键词分级逻辑

```
1. 遍历 HIGH_PRIORITY_KEYWORDS (4组: 关税/战争/选举/重大政策)
   → 命中任一 → impact_level="high"

2. 遍历 MEDIUM_PRIORITY_KEYWORDS (5组: 股市/币圈/中美/经济/科技)
   → 命中任一 → impact_level="medium"

3. 均未命中 → impact_level="low"

4. 方向判断：
   positive_keywords only → direction="positive"
   negative_keywords only → direction="negative"
   both or neither        → direction="neutral"
```

#### 板块映射

`SECTOR_MAP` 字典：50+ 英文关键词 → A 股板块列表

```python
SECTOR_MAP = {
    "tariff": ["出口链", "消费电子", "纺织服装"],
    "war": ["军工", "黄金", "石油石化"],
    "crypto": ["区块链", "数字货币"],
    ...
}
```

#### AI 分析模式

调用 DeepSeek/OpenAI 兼容 API，要求输出 JSON：

```json
{
  "impact_level": "high/medium/low",
  "direction": "positive/negative/neutral",
  "category": "关税/战争/选举/加密货币/...",
  "sectors": ["板块1", "板块2"],
  "summary": "一句话总结影响"
}
```

SYSTEM_PROMPT 明确要求 AI 区分高/中/低优先级，关注对 A 股和加密货币市场的影响。

---

### 2.3 Translator — 翻译模块

**文件**: `translator.py`

#### 三级 API 级联

```
translate_text(text)
    │
    ├─ 1. MyMemory API (免费, 无需key)
    │     GET https://api.mymemory.translated.net/get?q=...&langpair=en|zh-CN
    │     限制: 480字符/请求, 每天1000次
    │     429 → 记录退避时间, 切换到下一级
    │
    ├─ 2. Google Translate (免费端点, 兜底主力)
    │     GET https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=zh-CN&dt=t&q=...
    │     无需key, 无明显限制
    │
    └─ 3. LibreTranslate (开源备选)
          POST https://libretranslate.de/translate
          可能需要 key
```

#### 长文本分片

```python
# 超过480字符的文本按句子边界分割
sentences = re.split(r'(?<=[.!?])\s+', text)
# 每个 chunk ≤ 480 字符，逐片翻译后拼接
```

#### 兜底机制

```python
# 所有 API 都失败时，截取前200字符再试一次
result = _fallback_chunked_translate(text, source, target)
# 最终兜底：返回原文（模板仍会显示原文+翻译区）
```

---

### 2.4 Pusher — 推送模块

**文件**: `pusher.py`

#### 推送入口

```python
def push_tweet(tweet, result, **kwargs) -> bool:
    # result 可以是 AnalysisResult 或 str（兼容旧接口）
    # 1. 翻译标题和摘要
    # 2. 构建推送标题（优先级图标 + 分类 + 用户名 + 翻译标题）
    # 3. 渲染模板
    # 4. 路由到推送通道
```

#### 推送标题格式

```
🔴 [关税、战争]@realDonaldTrump: 我将对所有中国进口商品征收25%的关税...
🟡 [科技]@elonmusk: SpaceX Starship V3 准备首次轨道发射...
⚪ @realDonaldTrump: Beautiful weather today...
```

#### WxPusher HTML 模板

- **高优先级**：`background: linear-gradient(135deg, #8B0000, #B22222, #DC143C)` 红色渐变
- **中优先级**：`background: linear-gradient(135deg, #1a1a2e, #16213e)` 深蓝渐变
- 翻译区：黄底橙边框 `border-left: 4px solid #ff9800`
- 分析区：高优红色边框，中优灰色边框
- 板块标签：蓝色小标签 `background: #e8f4f5`

#### 三通道差异

| 通道 | API | 认证方式 | 成功码 |
|------|-----|---------|--------|
| WxPusher | `wxpusher.zjiecode.com/api/send/message` | appToken + uids in body | code=1000 |
| PushPlus | `pushplus.plus/send` | token in body | code=200 |
| Server酱 | `sctapi.ftqq.com/{key}.send` | key in URL | code=0 |

---

### 2.5 Store — 数据存储

**文件**: `store.py`

#### 数据库表结构

```sql
CREATE TABLE tweets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tweet_id TEXT UNIQUE NOT NULL,   -- MD5(username|link|published)[:16]
    username TEXT NOT NULL,
    title TEXT,
    link TEXT,
    published TEXT,
    summary TEXT,
    ai_analysis TEXT,
    pushed INTEGER DEFAULT 0,
    push_time TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX idx_tweets_tweet_id ON tweets(tweet_id);
CREATE INDEX idx_tweets_username ON tweets(username);
CREATE INDEX idx_tweets_created ON tweets(created_at);
```

#### 去重机制

```python
def _generate_tweet_id(username, link, published) -> str:
    raw = f"{username}|{link}|{published}"
    return hashlib.md5(raw.encode()).hexdigest()[:16]
```

---

### 2.6 Config — 配置管理

**文件**: `config.py`

- 从 `.env` 文件加载所有配置（python-dotenv）
- `validate()` 校验配置完整性
- `summary()` 返回配置摘要（隐藏敏感信息）
- `PUSH_PRIORITY` 控制推送阈值

---

## 3. 部署架构

### 3.1 systemd 服务

```ini
[Unit]
Description=X Monitor Push Service
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/x-monitor-push
ExecStart=/usr/bin/python3 main.py
Restart=always
RestartSec=30
EnvironmentFile=/opt/x-monitor-push/.env

[Install]
WantedBy=multi-user.target
```

### 3.2 RSSHub 侧车服务

Merk 和孙宇晨的完整推文时间线需要 RSSHub 的 Twitter 路由：

```bash
# 安装 RSSHub
npm install -g rsshub

# 配置环境变量
export TWITTER_AUTH_TOKEN=your_token

# 启动
rsshub --port 1200
```

RSSHub 作为独立 systemd 服务运行，x-monitor-push 通过 `RSSHUB_URL=http://localhost:1200` 连接。

### 3.3 云主机依赖

| 组件 | 版本 | 用途 |
|------|------|------|
| Python | 3.12 | 主程序 |
| Node.js | 20+ | RSSHub |
| Playwright + Chromium | Latest | Playwright 抓取（可选） |

---

## 4. 限流策略

### 4.1 Twitter Syndication API

| 参数 | 值 | 来源 |
|------|-----|------|
| 限流额度 | 30次/IP | `x-rate-limit-limit` 响应头 |
| 限流恢复 | 精确时间戳 | `x-rate-limit-reset` 响应头 |
| 请求间隔 | ≥ 10秒 | `_SYNDICATION_MIN_INTERVAL` |
| 429 退避 | reset + 5秒缓冲 | 自动从响应头计算 |

### 4.2 翻译 API

| API | 限制 | 退避策略 |
|-----|------|---------|
| MyMemory | 1000次/天, 480字符/次 | 429 → 60秒退避 → 切换 Google |
| Google Translate | 无明显限制 | 异常 → 切换 LibreTranslate |
| LibreTranslate | 可能需要key | 异常 → 截断重试 → 返回原文 |

### 4.3 微信推送

| 渠道 | 限制 | 说明 |
|------|------|------|
| WxPusher | 基本无限制 | 推荐首选 |
| PushPlus | 每日限额 | 超额后返回错误 |
| Server酱 | 1条/天(免费) | 仅关键告警 |

---

## 5. API 接口说明

### 5.1 数据源 API

| API | 端点 | 方法 | 认证 |
|-----|------|------|------|
| trumpstruth.org | `GET https://www.trumpstruth.org/feed` | GET | 无 |
| Twitter Syndication | `GET https://syndication.twitter.com/srv/timeline-profile/screen-name/{user}` | GET | 无 |
| RSSHub Twitter | `GET http://localhost:1200/twitter/user/{user}` | GET | auth_token |

### 5.2 推送 API

| 服务 | 端点 | 方法 | Body |
|------|------|------|------|
| WxPusher | `POST https://wxpusher.zjiecode.com/api/send/message` | POST | JSON: appToken, content, contentType, uids |
| PushPlus | `POST https://www.pushplus.plus/send` | POST | JSON: token, title, content, template |
| Server酱 | `POST https://sctapi.ftqq.com/{key}.send` | POST | Form: title, desp |

### 5.3 翻译 API

| 服务 | 端点 | 方法 | 参数 |
|------|------|------|------|
| MyMemory | `GET https://api.mymemory.translated.net/get` | GET | q, langpair |
| Google Translate | `GET https://translate.googleapis.com/translate_a/single` | GET | client=gtx, sl, tl, dt=t, q |
| LibreTranslate | `POST https://libretranslate.de/translate` | POST | JSON: q, source, target, format |

---

## 6. 错误处理

### 6.1 数据拉取失败

- Truth Social RSS 请求失败 → 记录错误，返回空列表，下次轮询重试
- Syndication API 429 → 自动退避到恢复时间，期间跳过请求
- RSSHub 503 → Twitter 认证失效，记录警告

### 6.2 翻译失败

- MyMemory 429 → 切换 Google Translate
- Google Translate 异常 → 切换 LibreTranslate
- 全部失败 → 截断文本重试 → 返回原文（模板保证原文+翻译区都显示）

### 6.3 推送失败

- WxPusher 返回非 1000 → 记录错误码和消息
- PushPlus 返回非 200 → 记录错误
- 网络异常 → 记录日志，下次轮询重试

---

## 7. 性能考虑

### 7.1 轮询间隔

默认 300 秒（5 分钟），可配置。建议不低于 300 秒以避免：
- Syndication API 限流（30次/IP，5分钟内最多6次请求）
- MyMemory 翻译 API 限流

### 7.2 数据库

- SQLite WAL 模式，支持并发读写
- 推文 ID 使用 MD5 前16位，去重查询 O(1)
- 无需定期清理（数据量极小）

### 7.3 内存

- 单进程运行，常驻内存约 35MB
- httpx Client 短连接模式，用完即释放
- 无缓存，每次轮询重新拉取

---

## 8. 安全注意事项

1. `.env` 文件包含所有密钥，**不要提交到 Git**（已在 .gitignore 中）
2. 云主机 SSH 密码应定期更换
3. WxPusher AppToken 可在管理后台重置
4. RSSHub 的 `TWITTER_AUTH_TOKEN` 是浏览器 Cookie，过期后需重新获取
5. 推送内容仅为翻译和分析，**不编造任何原文内容**
