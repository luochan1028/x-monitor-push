"""
批量历史推送 - 从 Playwright + Syndication API 拉取最近推文并推送到微信

运行方式:
    python batch_history_push.py
"""
import json
import logging
import re
import time
from datetime import datetime

from config import Config
from poller import TweetItem, TRUTH_USERS, fetch_truth_posts, fetch_twitter_syndication
from pusher import push_tweet
from translator import translate_tweet

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("batch-history")


def push_batch(tweets: list[TweetItem], label: str = "") -> int:
    """批量推送推文，返回成功数"""
    pushed = 0
    for i, tweet in enumerate(tweets):
        logger.info(f"  [{i+1}/{len(tweets)}] {tweet.title[:60]}...")

        # 翻译
        if Config.TRANSLATE:
            try:
                translated_title, translated_summary = translate_tweet(tweet.title, tweet.summary)
                if translated_title:
                    tweet.title = translated_title
                if translated_summary:
                    tweet.summary = translated_summary
            except Exception as e:
                logger.warning(f"    ⚠️ 翻译失败: {e}")

        # 推送
        success = push_tweet(tweet, "")
        if success:
            pushed += 1
            logger.info(f"    ✅ 推送成功")
        else:
            logger.warning(f"    ❌ 推送失败")

        # 间隔2秒
        time.sleep(2)

    return pushed


def fetch_with_playwright(username: str, max_tweets: int = 20, scroll_count: int = 5) -> list[TweetItem]:
    """用 Playwright 从 xcancel.com 抓取推文"""
    from playwright.sync_api import sync_playwright

    tweets = []
    seen_ids = set()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            locale="en-US",
        )
        page = context.new_page()

        url = f"https://xcancel.com/{username}"
        logger.info(f"🔍 Playwright 打开 {url}")

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            logger.error(f"❌ 页面加载失败: {e}")
            browser.close()
            return []

        time.sleep(3)

        # 滚动加载更多
        for i in range(scroll_count):
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(2)

        # 提取推文
        items = page.query_selector_all(".timeline-item")
        logger.info(f"📋 找到 {len(items)} 个推文元素")

        for item in items:
            try:
                content_el = item.query_selector(".tweet-content")
                text = content_el.inner_text().strip() if content_el else ""

                time_el = item.query_selector(".tweet-date a")
                time_attr = time_el.get_attribute("title") if time_el else ""
                link = time_el.get_attribute("href") if time_el else ""

                # 提取 tweet ID
                tweet_id = ""
                if link:
                    m = re.search(r'/status/(\d+)', link)
                    if m:
                        tweet_id = m.group(1)

                # 提取用户名（从link路径中）
                screen_name = username
                if link:
                    m = re.match(r'/([^/]+)/status/', link)
                    if m:
                        screen_name = m.group(1)

                if not text:
                    continue

                # 去重
                dedup_key = tweet_id or text[:50]
                if dedup_key in seen_ids:
                    continue
                seen_ids.add(dedup_key)

                # 构造推文
                tweet = TweetItem(
                    username=username,
                    title=text[:200],
                    link=f"https://x.com/{screen_name}/status/{tweet_id}" if tweet_id else f"https://x.com/{username}",
                    published=time_attr or datetime.now().strftime("%Y-%m-%d %H:%M"),
                    summary=text,
                    author=screen_name,
                    original_id=tweet_id,
                )
                tweets.append(tweet)

                if len(tweets) >= max_tweets:
                    break

            except Exception as e:
                logger.debug(f"解析推文失败: {e}")
                continue

        browser.close()

    logger.info(f"✅ Playwright 抓取到 {len(tweets)} 条推文 @{username}")
    return tweets


def main():
    logger.info("=" * 60)
    logger.info("📦 批量历史推送 - 最近一周")
    logger.info(f"📋 推送渠道: {Config.PUSH_TYPE}")
    logger.info("=" * 60)

    total_pushed = 0

    for username in Config.MONITOR_USERS:
        logger.info(f"\n{'='*40}")
        logger.info(f"🔍 处理 @{username}")

        try:
            if username.lower() in TRUTH_USERS:
                # Trump - Truth Social RSS
                tweets = fetch_truth_posts(username, max_items=20)
            else:
                # 其他账号 - 优先用 Playwright（数据更全），失败则 Syndication API
                tweets = []
                try:
                    tweets = fetch_with_playwright(username, max_tweets=20, scroll_count=5)
                except Exception as e:
                    logger.warning(f"⚠️ Playwright 抓取失败 @{username}: {e}")

                if not tweets:
                    logger.info(f"🔄 回退到 Syndication API @{username}")
                    import poller
                    poller._syndication_rate_limited_until = 0  # 重置限流
                    tweets = fetch_twitter_syndication(username, max_items=20)

            if not tweets:
                logger.warning(f"⚠️ 未拉取到 @{username} 的推文，跳过")
                continue

            # 按时间倒序排列（最新的先推送）
            tweets.reverse()

            # 批量推送
            pushed = push_batch(tweets, label=username)
            total_pushed += pushed
            logger.info(f"📊 @{username}: 推送 {pushed}/{len(tweets)} 条")

        except Exception as e:
            logger.error(f"❌ @{username} 处理失败: {e}")
            import traceback
            traceback.print_exc()

        # 用户间间隔
        time.sleep(5)

    logger.info("\n" + "=" * 60)
    logger.info(f"📊 批量推送完成: 共推送 {total_pushed} 条")
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
