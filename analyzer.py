"""
智能分析过滤模块 - 分级识别投资信号

三级优先级体系：
- 🔴 高优先级（重大影响）：关税、战争、选举、重大政策 → 必推
- 🟡 中优先级（有影响）：股市、币圈、中美关系、经济 → 正常推送
- ⚪ 低优先级（影响较小）：日常发帖、无关内容 → 静默存储
"""
import logging
import re
from dataclasses import dataclass, field

from config import Config
from poller import TweetItem

logger = logging.getLogger(__name__)


# ==================== 数据结构 ====================

@dataclass
class AnalysisResult:
    """结构化分析结果"""
    impact_level: str   # "high" / "medium" / "low"
    direction: str      # "positive" / "negative" / "neutral"
    sectors: list[str] = field(default_factory=list)
    category: str = ""  # 分类标签：关税、战争、选举、加密货币等
    analysis: str = ""  # 完整分析文本（用于推送展示）
    raw_response: str = ""  # AI 原始响应

    @property
    def level_icon(self) -> str:
        return {"high": "🔴", "medium": "🟡", "low": "⚪"}.get(self.impact_level, "⚪")

    @property
    def direction_icon(self) -> str:
        return {"positive": "📈", "negative": "📉", "neutral": "↔️"}.get(self.direction, "↔️")


# ==================== 关键词体系 ====================

# 高优先级关键词 — 命中即 🔴
HIGH_PRIORITY_KEYWORDS = {
    "关税": ["tariff", "trade war", "duties", "import tax", "trade barrier",
             "customs", "trade deal", "trade agreement", "trade negotiat"],
    "战争": ["war", "military", "invasion", "attack", "troops", "nuclear",
             "missile", "strike", "combat", "weapon", "armed force", "deploy"],
    "选举": ["election", "vote", "ballot", "polling", "campaign", "primary",
             "governor", "senate", "congress", "republican", "democrat",
             "presidential", "swing state", "voter"],
    "重大政策": ["sanction", "embargo", "executive order", "national security",
                "national emergency", "state of emergency", "crackdown",
                "restrict", "ban chinese", "ban on"],
    "加密持仓": ["buy bitcoin", "sell bitcoin", "bitcoin purchase", "btc purchase",
                "acquired btc", "microstrategy bought", "saylor", "treasury bond",
                "digital gold", "bitcoin reserve", "strategic reserve",
                "digital asset stockpile"],
}

# 中优先级关键词 — 命中即 🟡
MEDIUM_PRIORITY_KEYWORDS = {
    "股市": ["stock", "market", "s&p", "nasdaq", "dow", "rally", "crash",
             "bear market", "bull market", "selloff", "correction", "index"],
    "币圈": ["crypto", "bitcoin", "btc", "ethereum", "eth", "blockchain",
             "exchange", "sec", "token", "defi", "nft", "coin", "mining",
             "wallet", "doge", "dogecoin", "xrp", "solana", "tron", "trx"],
    "中美关系": ["china", "chinese", "beijing", "xi jinping", "taiwan",
                "semiconductor", "chip", "huawei", "tiktok", "fentanyl",
                "south china sea", "spy balloon", "consulate"],
    "经济": ["fed", "interest rate", "dollar", "inflation", "recession",
            "gdp", "employment", "jobs report", "cpi", "fomc", "quantitative",
            "treasury", "bond", "yield", "oil price", "opec"],
    "科技": ["spacex", "starlink", "starship", "ai", "artificial intelligence",
            "gpt", "grok", "tesla", "neuralink", "ipo"],
    "监管": ["sec", "regulation", "regulatory", "compliance", "enforcement",
            "litigation", "subpoena", "registration", "license", "approval",
            "etf approval", "spot etf", "classified", "unregistered"],
}

# 方向判断关键词
POSITIVE_KEYWORDS = [
    "deal", "agreement", "cooperation", "growth", "boost", "cut",
    "reduce", "relief", "stimulus", "recovery", "progress", "breakthrough",
    "success", "win", "approval", "launch", "partnership",
]

NEGATIVE_KEYWORDS = [
    "war", "conflict", "ban", "restrict", "sanction", "threat", "crisis",
    "emergency", "crash", "collapse", "attack", "invasion", "escalat",
    "tension", "retaliat", "confrontation", "failure", "warning",
]

# 板块映射
SECTOR_MAP = {
    # 关税相关
    "tariff": ["出口链", "消费电子", "纺织服装"],
    "trade war": ["全市场", "出口链", "国产替代"],
    "duties": ["出口链", "消费电子"],
    "trade barrier": ["出口链", "国产替代"],
    # 战争/军事
    "war": ["军工", "黄金", "石油石化"],
    "military": ["军工"],
    "nuclear": ["军工", "核能"],
    "missile": ["军工", "航天"],
    "troops": ["军工"],
    "invasion": ["军工", "黄金", "石油石化"],
    # 选举
    "election": ["全市场", "北向资金"],
    "vote": ["全市场"],
    "senate": ["全市场"],
    "congress": ["全市场"],
    # 中美
    "china": ["全市场", "北向资金"],
    "chinese": ["全市场"],
    "sanction": ["半导体", "军工", "国产替代"],
    "semiconductor": ["半导体", "芯片"],
    "chip": ["半导体", "芯片"],
    "huawei": ["华为概念", "消费电子"],
    "tiktok": ["互联网", "传媒"],
    "taiwan": ["军工", "半导体"],
    # 经济
    "fed": ["全市场", "北向资金"],
    "interest rate": ["银行", "券商", "房地产"],
    "dollar": ["出口链", "黄金"],
    "inflation": ["消费", "黄金", "农业"],
    "recession": ["全市场", "黄金"],
    "oil": ["石油石化", "新能源"],
    "energy": ["新能源", "石油石化"],
    # 币圈
    "crypto": ["区块链", "数字货币"],
    "bitcoin": ["区块链", "数字货币"],
    "btc": ["区块链", "数字货币"],
    "ethereum": ["区块链", "数字货币"],
    "doge": ["区块链", "数字货币"],
    "dogecoin": ["区块链", "数字货币"],
    "tron": ["区块链", "数字货币"],
    "trx": ["区块链", "数字货币"],
    # 科技
    "spacex": ["航天", "军工"],
    "starlink": ["卫星通信", "6G"],
    "starship": ["航天"],
    "tesla": ["新能源车", "锂电池"],
    "ipo": ["券商", "次新股"],
    # 加密持仓/宏观
    "buy bitcoin": ["区块链", "数字货币"],
    "bitcoin purchase": ["区块链", "数字货币"],
    "acquired btc": ["区块链", "数字货币"],
    "digital gold": ["黄金", "区块链"],
    "bitcoin reserve": ["区块链", "数字货币"],
    "strategic reserve": ["黄金", "数字货币"],
    "digital asset stockpile": ["区块链", "数字货币"],
    # 监管
    "sec": ["券商", "数字货币"],
    "etf approval": ["券商", "数字货币", "区块链"],
    "spot etf": ["券商", "数字货币", "区块链"],
    "regulation": ["数字货币", "互联网"],
    "regulatory": ["数字货币", "互联网"],
    "compliance": ["数字货币", "金融IT"],
}


# ==================== 核心分析逻辑 ====================

def classify_tweet(tweet: TweetItem) -> AnalysisResult:
    """
    智能分级 — 对推文进行优先级分类

    逻辑优先级：
    1. 如果配置了 KEYWORDS（白名单模式）→ 匹配到的设为 high，不匹配设为 low
    2. AI 分析模式 → 用 AI 判断
    3. 关键词分析（默认）→ 按高/中/低关键词体系分级
    """
    # 白名单模式（向后兼容）
    if Config.KEYWORDS:
        return _whitelist_classify(tweet)

    # AI 分析模式
    if Config.AI_ANALYSIS and Config.DEEPSEEK_API_KEY:
        logger.info(f"🤖 AI分析 @{tweet.username}...")
        ai_result = _ai_classify(tweet)
        if ai_result:
            return ai_result
        logger.warning("⚠️ AI分析失败，回退到关键词分析")

    # 关键词分析（默认路径）
    return _keyword_classify(tweet)


def _whitelist_classify(tweet: TweetItem) -> AnalysisResult:
    """白名单模式 — 匹配关键词为 high，不匹配为 low"""
    text = f"{tweet.title} {tweet.summary}".lower()
    matched = any(kw.lower() in text for kw in Config.KEYWORDS)

    if matched:
        return AnalysisResult(
            impact_level="high",
            direction="neutral",
            category="白名单匹配",
            analysis="🔑 **白名单匹配** — 命中配置的关键词，优先推送",
        )
    else:
        return AnalysisResult(
            impact_level="low",
            direction="neutral",
            category="白名单未匹配",
            analysis="⚪ **白名单未匹配** — 未命中配置的关键词",
        )


def _keyword_classify(tweet: TweetItem) -> AnalysisResult:
    """关键词分级 — 三级优先体系"""
    text = f"{tweet.title} {tweet.summary}".lower()

    # 1. 高优先级匹配
    high_matches = {}
    for category, keywords in HIGH_PRIORITY_KEYWORDS.items():
        found = [k for k in keywords if k in text]
        if found:
            high_matches[category] = found

    # 2. 中优先级匹配
    medium_matches = {}
    for category, keywords in MEDIUM_PRIORITY_KEYWORDS.items():
        found = [k for k in keywords if k in text]
        if found:
            medium_matches[category] = found

    # 3. 方向判断
    found_positive = [k for k in POSITIVE_KEYWORDS if k in text]
    found_negative = [k for k in NEGATIVE_KEYWORDS if k in text]

    if found_positive and not found_negative:
        direction = "positive"
    elif found_negative and not found_positive:
        direction = "negative"
    elif found_positive and found_negative:
        direction = "neutral"
    else:
        direction = "neutral"

    # 4. 确定优先级
    all_matched_keywords = []
    for keywords in high_matches.values():
        all_matched_keywords.extend(keywords)
    for keywords in medium_matches.values():
        all_matched_keywords.extend(keywords)

    if high_matches:
        impact_level = "high"
        categories = "、".join(high_matches.keys())
    elif medium_matches:
        impact_level = "medium"
        categories = "、".join(medium_matches.keys())
    else:
        impact_level = "low"
        categories = ""

    # 5. 推断板块
    sectors = _infer_sectors(all_matched_keywords)

    # 6. 构建分析文本
    analysis = _build_analysis_text(impact_level, direction, categories,
                                     high_matches, medium_matches,
                                     found_positive, found_negative, sectors)

    return AnalysisResult(
        impact_level=impact_level,
        direction=direction,
        sectors=sectors,
        category=categories,
        analysis=analysis,
    )


def _build_analysis_text(impact_level: str, direction: str, category: str,
                          high_matches: dict, medium_matches: dict,
                          found_positive: list, found_negative: list,
                          sectors: list) -> str:
    """构建可读的分析文本"""
    parts = []

    # 影响级别
    level_text = {"high": "🔴 重大影响", "medium": "🟡 有影响", "low": "⚪ 无直接影响"}
    parts.append(f"**{level_text.get(impact_level, '⚪ 未知')}**")

    # 分类
    if category:
        parts.append(f"📂 **分类**: {category}")

    # 方向
    dir_text = {"positive": "📈 偏利好", "negative": "📉 偏利空", "neutral": "↔️ 中性"}
    parts.append(f"**方向**: {dir_text.get(direction, '↔️ 中性')}")

    # 匹配关键词
    all_kw = []
    for kw_list in high_matches.values():
        all_kw.extend(kw_list)
    for kw_list in medium_matches.values():
        all_kw.extend(kw_list)
    if all_kw:
        parts.append(f"🔑 **关键词**: {', '.join(all_kw[:8])}")

    # 板块
    if sectors:
        parts.append(f"🎯 **影响板块**: {', '.join(sectors[:6])}")

    return "\n\n".join(parts)


def _infer_sectors(keywords: list[str]) -> list[str]:
    """根据关键词推断受影响的A股板块"""
    sectors = set()
    for kw in keywords:
        if kw in SECTOR_MAP:
            sectors.update(SECTOR_MAP[kw])
    return list(sectors)


# ==================== AI 分析 ====================

SYSTEM_PROMPT = """你是一位专业的投资信号分析师，专注分析社交媒体发言对A股和加密货币市场的影响。

请严格按以下JSON格式输出（不要输出其他内容）：
{
  "impact_level": "high/medium/low",
  "direction": "positive/negative/neutral",
  "category": "关税/战争/选举/加密货币/中美关系/经济/科技/其他",
  "sectors": ["板块1", "板块2"],
  "summary": "一句话总结影响"
}

判断标准：
- high(重大): 涉及关税/贸易战、军事冲突/战争、重大选举结果、重大政策变动、直接制裁
- medium(有影响): 涉及加密货币、中美关系、美联储政策、经济数据、重大科技事件(如SpaceX IPO)
- low(无直接影响): 日常发言、情绪表达、与投资市场无直接关联

注意：
1. 分析要客观，不要过度解读
2. 区分实质性政策和情绪性发言
3. 加密货币相关消息重点关注对币圈的影响
4. 如果内容与投资无关，设为 low"""


def _ai_classify(tweet: TweetItem) -> AnalysisResult | None:
    """AI 分析模式 — 调用 DeepSeek/GPT 做精准分级"""
    try:
        from openai import OpenAI
        import json

        client = OpenAI(
            api_key=Config.DEEPSEEK_API_KEY,
            base_url=Config.DEEPSEEK_BASE_URL,
        )

        user_msg = f"""请分析以下推文对A股和加密货币市场的影响：

【作者】@{tweet.username}
【时间】{tweet.published}
【内容】{tweet.title}

{tweet.summary}"""

        response = client.chat.completions.create(
            model=Config.DEEPSEEK_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.2,
            max_tokens=400,
        )

        raw = response.choices[0].message.content.strip()

        # 解析 JSON
        # 处理可能的 markdown code block
        json_str = raw
        if "```" in json_str:
            json_str = re.search(r'```(?:json)?\s*(.*?)```', json_str, re.DOTALL)
            if json_str:
                json_str = json_str.group(1)
            else:
                json_str = raw

        data = json.loads(json_str)

        return AnalysisResult(
            impact_level=data.get("impact_level", "low"),
            direction=data.get("direction", "neutral"),
            sectors=data.get("sectors", []),
            category=data.get("category", ""),
            analysis=data.get("summary", ""),
            raw_response=raw,
        )

    except ImportError:
        logger.error("❌ 未安装 openai 库")
        return None
    except json.JSONDecodeError as e:
        logger.warning(f"⚠️ AI响应JSON解析失败: {e}")
        return None
    except Exception as e:
        logger.error(f"❌ AI分析调用失败: {e}")
        return None


# ==================== 兼容接口 ====================

def analyze_tweet(tweet: TweetItem) -> str:
    """兼容旧接口 — 返回分析文本字符串"""
    result = classify_tweet(tweet)
    return result.analysis


def should_filter(tweet: TweetItem) -> bool:
    """
    兼容旧接口 — 基于 PUSH_PRIORITY 判断是否应过滤

    返回 True 表示不应推送
    """
    result = classify_tweet(tweet)
    priority_order = {"high": 1, "medium": 2, "low": 3}
    threshold = priority_order.get(Config.PUSH_PRIORITY, 2)
    msg_level = priority_order.get(result.impact_level, 3)
    return msg_level > threshold
