"""
Playwright 抓取 X/Twitter 用户最新推文

用法:
    python fetch_x.py elonmusk          # 抓取 Musk 最近推文
    python fetch_x.py justinsuntron 5   # 抓取孙宇晨最近5条
    python fetch_x.py elonmusk --scroll 3  # 滚动3次加载更多
"""
import argparse
import json
import logging
import re
import time
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("fetch-x")


def fetch_tweets_playwright(username: str, max_tweets: int = 20, scroll_count: int = 5) -> list[dict]:
    """
    使用 Playwright 抓取 X/Twitter 用户的最新推文

    Args:
        username: Twitter 用户名
        max_tweets: 最多返回的推文数
        scroll_count: 页面滚动次数（加载更多推文）
    """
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
        logger.info(f"🔍 正在打开 {url} ...")

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:
            logger.warning(f"xcancel.com 失败: {e}, 尝试 nitter.poast.org")
            url = f"https://nitter.poast.org/{username}"
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
            except Exception as e2:
                logger.error(f"nitter.poast.org 也失败: {e2}")
                browser.close()
                return []

        # 等待页面加载
        time.sleep(3)

        # 滚动加载更多推文
        for i in range(scroll_count):
            logger.info(f"📜 滚动 {i+1}/{scroll_count} ...")
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(2)

        # 提取推文 - 使用 Nitter 的 DOM 结构
        items = page.query_selector_all(".timeline-item")

        if not items:
            # 尝试另一种选择器
            items = page.query_selector_all("[class*='tweet'], [class*='post']")

        logger.info(f"📋 找到 {len(items)} 个推文元素")

        for item in items:
            try:
                # 提取推文文本
                content_el = item.query_selector(".tweet-content, .content, [class*='text']")
                text = content_el.inner_text().strip() if content_el else ""

                # 提取时间
                time_el = item.query_selector(".tweet-date a, time, [class*='time'] span, .tweet-date")
                time_attr = time_el.get_attribute("title") if time_el else ""
                time_text = time_el.inner_text().strip() if time_el else ""

                # 提取链接
                link_el = item.query_selector(".tweet-date a, a[class*='link']")
                link = link_el.get_attribute("href") if link_el else ""

                # 生成推文ID
                tweet_id = ""
                if link:
                    m = re.search(r'/status/(\d+)', link)
                    if m:
                        tweet_id = m.group(1)

                if not text:
                    continue

                # 去重
                dedup_key = tweet_id or text[:50]
                if dedup_key in seen_ids:
                    continue
                seen_ids.add(dedup_key)

                tweets.append({
                    "username": username,
                    "text": text,
                    "time": time_attr or time_text,
                    "link": link,
                    "tweet_id": tweet_id,
                })

                if len(tweets) >= max_tweets:
                    break

            except Exception as e:
                logger.debug(f"解析推文元素失败: {e}")
                continue

        browser.close()

    logger.info(f"✅ 抓取到 {len(tweets)} 条推文 @{username}")
    return tweets


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="抓取 X/Twitter 用户推文")
    parser.add_argument("username", help="Twitter 用户名")
    parser.add_argument("max", type=int, default=20, nargs="?", help="最多推文数")
    parser.add_argument("--scroll", type=int, default=5, help="滚动次数")
    args = parser.parse_args()

    tweets = fetch_tweets_playwright(args.username, args.max, args.scroll)
    for i, t in enumerate(tweets):
        print(f"\n[{i+1}] {t['time']}")
        print(f"    {t['text'][:150]}")
        if t['link']:
            print(f"    🔗 {t['link']}")
