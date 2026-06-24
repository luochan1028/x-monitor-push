"""
数据轮询模块 - 多数据源拉取最新帖文

数据源优先级：
1. Truth Social RSS (trumpstruth.org) - 川普专用，零token
2. Twitter Syndication API - 其他Twitter账号，零token
3. RSSHub Twitter 路由 - 备选，需要 TWITTER_AUTH_TOKEN
"""
import json
import logging
import re
from dataclasses import dataclass

import feedparser
import httpx

from config import Config

logger = logging.getLogger(__name__)


@dataclass
class TweetItem:
    """推文/帖文数据结构"""
    username: str
    title: str
    link: str
    published: str
    summary: str
    author: str
    original_url: str = ""  # 原始链接
    original_id: str = ""   # 原始ID

    def __repr__(self):
        title_preview = self.title[:40] + "..." if len(self.title) > 40 else self.title
        return f"Post(@{self.username}: {title_preview})"


def _clean_html(text: str) -> str:
    """清理HTML标签"""
    text = re.sub(r'<br\s*/?>', '\n', text)
    text = re.sub(r'<p[^>]*>', '', text)
    text = re.sub(r'</p>', '\n', text)
    text = re.sub(r'<[^>]+>', '', text)
    text = text.strip()
    # 去掉末尾 "President DONALD J. TRUMP" 签名行
    text = re.sub(r'\n*President DONALD J\. TRUMP\s*$', '', text)
    return text.strip()


# ==================== Truth Social RSS ====================

TRUTH_RSS_URL = "https://www.trumpstruth.org/feed"


def fetch_truth_posts(username: str = "realDonaldTrump", max_items: int = 10) -> list[TweetItem]:
    """
    从 trumpstruth.org RSS 拉取川普 Truth Social 最新帖文

    ✅ 无需 token、无需代理、完全免费

    Args:
        max_items: 最多返回的帖文数（避免首次拉取时推送历史全量）

    Returns:
        帖文列表，按时间倒序
    """
    logger.info(f"🔍 正在从 Truth Social RSS 拉取 @{username} 的帖文...")

    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            resp = client.get(TRUTH_RSS_URL)
            resp.raise_for_status()
            feed_content = resp.text
    except httpx.HTTPStatusError as e:
        logger.error(f"❌ Truth Social RSS请求失败 [{e.response.status_code}]")
        return []
    except httpx.RequestError as e:
        logger.error(f"❌ Truth Social RSS连接失败: {e}")
        return []

    # 解析RSS
    feed = feedparser.parse(feed_content)

    if feed.bozo and not feed.entries:
        logger.warning(f"⚠️ RSS解析异常: {feed.bozo_exception}")
        return []

    if not feed.entries:
        logger.info(f"📭 暂无新帖文")
        return []

    posts = []
    for entry in feed.entries:
        title = entry.get("title", "")
        link = entry.get("link", "")
        published = entry.get("published", "")
        summary_raw = entry.get("description", "")
        summary = _clean_html(summary_raw)

        # 提取 Truth Social 原始链接和ID
        original_url = ""
        original_id = ""
        for ns_prefix in ["truth_originalurl", "truth_originalid"]:
            tag = getattr(entry, ns_prefix, None)
            if tag:
                if "url" in ns_prefix:
                    original_url = tag
                elif "id" in ns_prefix:
                    original_id = tag

        # 过滤空帖文
        if not summary and title.startswith("[No Title]"):
            continue

        # 如果title是 "[No Title] - Post from ..."，用summary作为title
        if title.startswith("[No Title]"):
            title = summary[:200] if summary else title

        post = TweetItem(
            username=username,
            title=title,
            link=link,
            published=published,
            summary=summary,
            author="Donald Trump",
            original_url=original_url,
            original_id=original_id,
        )
        posts.append(post)
        if len(posts) >= max_items:
            break

    logger.info(f"✅ 拉取到 {len(posts)} 条 Truth Social 帖文")
    return posts


# ==================== Twitter Syndication API ====================

SYNDICATION_BASE_URL = "https://syndication.twitter.com/srv/timeline-profile/screen-name"

# Nitter 镜像列表（Syndication API 失败时的备选数据源）
NITTER_INSTANCES = [
    "https://nitter.cz",
    "https://nitter.poast.org",
    "https://nitter.net",
]

# 公共 RSSHub 实例（不需要自建，用于备选）
PUBLIC_RSSHUB_INSTANCES = [
    "https://rsshub.app",
]

# 全局限流状态
_last_syndication_request_time = 0.0
_SYNDICATION_MIN_INTERVAL = 5.0  # 请求间隔5秒
_syndication_rate_limited_until = 0.0  # 429限流恢复时间戳
# 关键策略：一轮轮询中一旦遇到429，本轮所有后续账号跳过Syndication
# 避免反复触发429加重IP限流，等下一轮再试
_syndication_skip_this_round = False  # 本轮是否跳过Syndication


def _extract_tweets_from_syndication(data: dict, username: str, max_items: int = 10) -> list[TweetItem]:
    """
    从 syndication 页面的 __NEXT_DATA__ JSON 中递归提取推文

    递归搜索所有包含 full_text + id_str 的对象
    """
    tweets = []

    def _find_tweet_objects(obj, depth=0, max_depth=15):
        if depth > max_depth or len(tweets) >= max_items:
            return
        if isinstance(obj, dict):
            # 找到推文对象
            if "full_text" in obj and "id_str" in obj:
                full_text = obj.get("full_text", "")
                id_str = obj.get("id_str", "")
                created_at = obj.get("created_at", "")
                user = obj.get("user", {})
                screen_name = user.get("screen_name", username) if isinstance(user, dict) else username

                # 跳过转推（RT开头的）
                if full_text.startswith("RT @"):
                    return

                tweet = TweetItem(
                    username=screen_name or username,
                    title=full_text[:200],
                    link=f"https://x.com/{screen_name or username}/status/{id_str}",
                    published=created_at,
                    summary=full_text,
                    author=screen_name or username,
                    original_id=id_str,
                )
                tweets.append(tweet)
                return  # 不再递归已找到的推文对象

            for v in obj.values():
                _find_tweet_objects(v, depth + 1, max_depth)
        elif isinstance(obj, list):
            for item in obj:
                _find_tweet_objects(item, depth + 1, max_depth)

    _find_tweet_objects(data)
    return tweets


def fetch_twitter_syndication(username: str, max_items: int = 10) -> list[TweetItem]:
    """
    通过 Twitter Syndication API 拉取用户推文

    ✅ 无需 token、无需代理
    原理：抓取 Twitter 嵌入式 timeline 页面，从 __NEXT_DATA__ JSON 提取推文

    限流策略：
    - 同一IP两次请求间隔 >= 5秒
    - 遇到429退避120秒，且本轮所有后续账号跳过Syndication
    - 避免反复触发429加重IP限流

    Args:
        username: Twitter 用户名（不含@）
        max_items: 最多返回的推文数

    Returns:
        推文列表
    """
    global _last_syndication_request_time, _syndication_rate_limited_until, _syndication_skip_this_round
    import time

    now = time.time()

    # 本轮已触发429，跳过所有后续Syndication请求
    if _syndication_skip_this_round:
        logger.info(f"⏭️ 本轮Syndication已限流，跳过 @{username}（下轮再试）")
        return []

    # 检查是否在限流窗口内
    if now < _syndication_rate_limited_until:
        remaining = int(_syndication_rate_limited_until - now)
        logger.warning(f"⚠️ Syndication API 限流中，还需等待 {remaining}秒 @{username}，跳过")
        return []

    # 保证请求间隔
    elapsed = now - _last_syndication_request_time
    if elapsed < _SYNDICATION_MIN_INTERVAL:
        wait = _SYNDICATION_MIN_INTERVAL - elapsed
        logger.debug(f"⏳ Syndication 请求间隔保护，等待 {wait:.1f}秒")
        time.sleep(wait)

    url = f"{SYNDICATION_BASE_URL}/{username}"
    logger.info(f"🔍 正在从 Twitter Syndication API 拉取 @{username} 的推文...")

    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            resp = client.get(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            })
            _last_syndication_request_time = time.time()
            resp.raise_for_status()
            html = resp.text
    except httpx.HTTPStatusError as e:
        _last_syndication_request_time = time.time()
        if e.response.status_code == 429:
            # 使用 x-rate-limit-reset 头精确计算退避时间
            reset_ts = e.response.headers.get("x-rate-limit-reset")
            if reset_ts:
                wait_time = int(reset_ts) - int(time.time()) + 5
                _syndication_rate_limited_until = time.time() + min(max(wait_time, 30), 180)
            else:
                _syndication_rate_limited_until = time.time() + 180  # 默认3分钟
            # 关键：本轮所有后续账号跳过Syndication，避免反复触发429
            _syndication_skip_this_round = True
            logger.warning(f"⚠️ Syndication API 429限流 @{username}，退避至 {time.strftime('%H:%M:%S', time.localtime(_syndication_rate_limited_until))}，本轮跳过所有Syndication请求")
        else:
            logger.error(f"❌ Syndication API 请求失败 @{username} [{e.response.status_code}]")
        return []
    except httpx.RequestError as e:
        _last_syndication_request_time = time.time()
        logger.error(f"❌ Syndication API 连接失败 @{username}: {e}")
        return []

    # 提取 __NEXT_DATA__ JSON
    pattern = r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>'
    m = re.search(pattern, html, re.DOTALL)
    if not m:
        logger.warning(f"⚠️ Syndication 页面未找到推文数据 @{username}")
        return []

    try:
        data = json.loads(m.group(1))
    except json.JSONDecodeError as e:
        logger.error(f"❌ Syndication JSON 解析失败 @{username}: {e}")
        return []

    tweets = _extract_tweets_from_syndication(data, username, max_items)
    logger.info(f"✅ 拉取到 {len(tweets)} 条 Twitter 推文 @{username}")
    return tweets


# ==================== Nitter 备选方案 ====================

def _parse_nitter_date(date_str: str) -> str:
    """将 Nitter 的时间格式标准化"""
    from datetime import datetime, timezone
    # Nitter 格式: "Jan 15, 2024 · 10:30 AM UTC"
    try:
        dt = datetime.strptime(date_str.strip(), "%b %d, %Y · %I:%M %p %Z")
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return date_str


def fetch_from_nitter(username: str, max_items: int = 10) -> list[TweetItem]:
    """
    从 Nitter 镜像拉取推文（Syndication API 失败时的备选方案）

    ✅ 无需 token
    原理：Nitter 是 Twitter 的开源前端镜像，可直接解析 HTML
    """
    for base_url in NITTER_INSTANCES:
        url = f"{base_url}/{username}"
        logger.info(f"🔍 尝试 Nitter 镜像: {url}")

        try:
            with httpx.Client(timeout=15, follow_redirects=True) as client:
                resp = client.get(url, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                })
                resp.raise_for_status()
                html = resp.text
        except Exception as e:
            logger.debug(f"Nitter {base_url} 失败: {e}")
            continue

        if not html or len(html) < 500:
            logger.debug(f"Nitter {base_url} 返回内容过少，可能已失效")
            continue

        # 解析推文 — 适配多种 Nitter HTML 结构
        tweets = []

        # 方式1: 标准 Nitter 格式 (.timeline-item)
        items = re.findall(
            r'<div class="timeline-item[^"]*">(.*?)(?=<div class="timeline-item|<div class="timeline-footer|$)',
            html, re.DOTALL
        )

        for item in items[:max_items]:
            # 提取推文文本 — 多种class名兼容
            text = ""
            for pattern in [
                r'<div class="tweet-content[^"]*"[^>]*>(.*?)</div>',
                r'<div class="post-body[^"]*"[^>]*>.*?<div[^>]*>(.*?)</div>',
                r'<p class="tweet-content[^"]*"[^>]*>(.*?)</p>',
            ]:
                text_match = re.search(pattern, item, re.DOTALL)
                if text_match:
                    text = re.sub(r'<[^>]+>', '', text_match.group(1)).strip()
                    break

            # 提取链接和推文ID
            link = ""
            tweet_id = ""
            link_match = re.search(r'href="(/[^/]+/status/(\d+))"', item)
            if link_match:
                link = f"https://x.com/{username}/status/{link_match.group(2)}"
                tweet_id = link_match.group(2)

            # 提取时间
            published = ""
            time_match = re.search(r'title="([^"]+)"[^>]*>\s*<span', item)
            if time_match:
                published = _parse_nitter_date(time_match.group(1))

            if text and tweet_id:
                tweets.append(TweetItem(
                    username=username,
                    title=text[:200],
                    link=link,
                    published=published,
                    summary=text,
                    author=username,
                    original_id=tweet_id,
                ))

        if tweets:
            logger.info(f"✅ Nitter 拉取到 {len(tweets)} 条推文 @{username} ({base_url})")
            return tweets

    logger.warning(f"⚠️ 所有 Nitter 镜像均失败 @{username}")
    return []


def fetch_from_public_rsshub(username: str, max_items: int = 10) -> list[TweetItem]:
    """
    从公共 RSSHub 实例拉取推文（备选方案，无需自建）

    ✅ 无需 token（使用公共实例）
    """
    for base_url in PUBLIC_RSSHUB_INSTANCES:
        url = f"{base_url}/twitter/user/{username}"
        logger.info(f"🔍 尝试公共 RSSHub: {url}")

        proxy_kwargs = {}
        if Config.PROXY_URL:
            proxy_kwargs["proxy"] = Config.PROXY_URL

        try:
            with httpx.Client(timeout=20, follow_redirects=True, **proxy_kwargs) as client:
                resp = client.get(url, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                })
                resp.raise_for_status()
                feed_content = resp.text
        except Exception as e:
            logger.debug(f"公共RSSHub {base_url} 失败: {e}")
            continue

        feed = feedparser.parse(feed_content)
        if feed.bozo and not feed.entries:
            continue

        if not feed.entries:
            continue

        tweets = []
        for entry in feed.entries[:max_items]:
            link = entry.get("link", "")
            # 从link提取推文ID
            tweet_id = ""
            id_match = re.search(r'/status/(\d+)', link)
            if id_match:
                tweet_id = id_match.group(1)

            tweets.append(TweetItem(
                username=username,
                title=entry.get("title", ""),
                link=link,
                published=entry.get("published", entry.get("updated", "")),
                summary=entry.get("summary", entry.get("description", "")),
                author=entry.get("author", username),
                original_id=tweet_id,
            ))

        if tweets:
            logger.info(f"✅ 公共RSSHub 拉取到 {len(tweets)} 条推文 @{username}")
            return tweets

    logger.warning(f"⚠️ 公共 RSSHub 也失败 @{username}")
    return []


# ==================== RSSHub Twitter 备选方案 ====================

def build_rss_url(username: str) -> str:
    """构建RSSHub的Twitter用户RSS地址（备选方案，需要token）"""
    base = Config.RSSHUB_URL.rstrip("/")
    return f"{base}/twitter/user/{username}"


def fetch_twitter_tweets(username: str, retries: int = 2) -> list[TweetItem]:
    """
    从RSSHub拉取X/Twitter用户推文（备选方案，需要 TWITTER_AUTH_TOKEN）

    Returns:
        推文列表
    """
    url = build_rss_url(username)
    logger.info(f"🔍 正在从 RSSHub 拉取 @{username} 的推文: {url}")

    proxy_kwargs = {}
    if Config.PROXY_URL:
        proxy_kwargs["proxy"] = Config.PROXY_URL

    feed_content = None
    for attempt in range(1, retries + 2):
        try:
            with httpx.Client(timeout=30, follow_redirects=True, **proxy_kwargs) as client:
                resp = client.get(url)
                resp.raise_for_status()
                feed_content = resp.text
                break
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 503:
                logger.warning(f"⚠️ RSSHub 503 - Twitter认证可能失效")
                break
            logger.warning(f"⚠️ 请求失败 [{e.response.status_code}]，第{attempt}次")
        except httpx.RequestError as e:
            logger.warning(f"⚠️ 请求异常: {e}，第{attempt}次")
        import time
        time.sleep(2 * attempt)

    if feed_content is None:
        logger.error(f"❌ 拉取 @{username} 推文失败")
        return []

    feed = feedparser.parse(feed_content)
    if feed.bozo and not feed.entries:
        logger.warning(f"⚠️ RSS解析异常: {feed.bozo_exception}")
        return []

    tweets = []
    for entry in feed.entries:
        tweets.append(TweetItem(
            username=username,
            title=entry.get("title", ""),
            link=entry.get("link", ""),
            published=entry.get("published", entry.get("updated", "")),
            summary=entry.get("summary", entry.get("description", "")),
            author=entry.get("author", username),
        ))

    logger.info(f"✅ 拉取到 {len(tweets)} 条 Twitter 推文")
    return tweets


# ==================== 统一拉取入口 ====================

# Truth Social 专用用户名
TRUTH_USERS = {"realdonaldtrump", "trump", "donaldtrump"}

# 用户名 → 真实姓名映射（推送展示用）
USERNAME_MAP = {
    "realdonaldtrump": "唐纳德·特朗普",
    "elonmusk": "埃隆·马斯克",
    "justinsuntron": "孙宇晨",
    "cathiedwood": "Cathie Wood",
    "saylor": "Michael Saylor",
    "vitalikbuterin": "Vitalik Buterin",
    "cz_binance": "赵长鹏 CZ",
    "peternavarro45": "Peter Navarro",
    "howardlutnick": "Howard Lutnick",
    "brian_armstrong": "Brian Armstrong",
    "cryptohayes": "Arthur Hayes",
    "balajis": "Balaji Srinivasan",
    "100trillionusd": "PlanB",
    "apompliano": "Anthony Pompliano",
}


def fetch_all_monitored() -> dict[str, list[TweetItem]]:
    """
    拉取所有监控用户的最新帖文

    数据源路由策略（四级降级）：
    1. 川普相关账号 → Truth Social RSS（零token）
    2. 其他 Twitter 账号 → Syndication API（零token）
    3. Syndication 失败 → Nitter 镜像（零token备选）
    4. Nitter 也失败 → 公共 RSSHub（零token）
    5. 全部失败 → 自建 RSSHub（需要token）

    Returns:
        {username: [TweetItem, ...]}
    """
    global _syndication_skip_this_round
    _syndication_skip_this_round = False  # 每轮重置Syndication跳过标志
    results = {}

    for username in Config.MONITOR_USERS:
        try:
            if username.lower() in TRUTH_USERS:
                # 川普 → Truth Social RSS
                posts = fetch_truth_posts(username)
            else:
                # 其他账号 → Syndication API（零token优先）
                posts = fetch_twitter_syndication(username)

                # Syndication 失败 → Nitter 镜像备选
                if not posts:
                    logger.info(f"🔄 Syndication 失败，尝试 Nitter 镜像 @{username}")
                    posts = fetch_from_nitter(username)

                # Nitter 也失败 → 公共 RSSHub（零token）
                if not posts:
                    logger.info(f"🔄 Nitter 失败，尝试公共 RSSHub @{username}")
                    posts = fetch_from_public_rsshub(username)

                # 公共 RSSHub 也失败 → 自建 RSSHub（如果有token）
                if not posts and Config.TWITTER_AUTH_TOKEN:
                    logger.info(f"🔄 公共 RSSHub 失败，尝试自建 RSSHub @{username}")
                    posts = fetch_twitter_tweets(username)

            results[username] = posts
        except Exception as e:
            logger.error(f"❌ 拉取 @{username} 失败: {e}")
            results[username] = []

    return results
