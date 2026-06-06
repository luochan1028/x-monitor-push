"""
批量历史推送脚本 - 拉取最近推文并强制推送（跳过去重）

用法:
    python batch_push.py                # 拉取并推送所有监控用户的历史推文
    python batch_push.py --user elonmusk # 只推送指定用户
    python batch_push.py --days 7        # 推送最近7天的（默认）
    python batch_push.py --dry-run       # 只预览不推送
"""
import argparse
import json
import logging
import re
import time
from datetime import datetime, timedelta

import httpx

from config import Config
from poller import (
    fetch_truth_posts, fetch_twitter_syndication, TweetItem, TRUTH_USERS,
    _syndication_rate_limited_until
)
from pusher import push_tweet
from translator import translate_tweet

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("batch-push")


def push_history_tweets(username: str, tweets: list[TweetItem], dry_run: bool = False) -> int:
    """推送历史推文（跳过去重检查）"""
    pushed = 0
    for i, tweet in enumerate(tweets):
        logger.info(f"  [{i+1}/{len(tweets)}] {tweet.title[:60]}...")

        if dry_run:
            logger.info(f"    📋 预览模式，跳过推送")
            pushed += 1
            continue

        # 翻译
        if Config.TRANSLATE:
            try:
                translated_title, translated_summary = translate_tweet(tweet.title, tweet.summary)
                tweet.title = translated_title or tweet.title
                tweet.summary = translated_summary or tweet.summary
            except Exception as e:
                logger.warning(f"    ⚠️ 翻译失败: {e}")

        # 推送
        analysis = ""  # 历史推文不做分析
        success = push_tweet(tweet, analysis)
        if success:
            pushed += 1
            logger.info(f"    ✅ 推送成功")
        else:
            logger.warning(f"    ❌ 推送失败")

        # 推送间隔，避免触发微信推送限流
        time.sleep(2)

    return pushed


def main():
    parser = argparse.ArgumentParser(description="批量历史推送")
    parser.add_argument("--user", help="只推送指定用户")
    parser.add_argument("--days", type=int, default=7, help="推送最近N天（默认7）")
    parser.add_argument("--dry-run", action="store_true", help="只预览不推送")
    parser.add_argument("--max", type=int, default=20, help="每个用户最多推送条数")
    args = parser.parse_args()

    logger.info("=" * 60)
    logger.info(f"📦 批量历史推送 - 最近{args.days}天")
    logger.info(f"📋 推送渠道: {Config.PUSH_TYPE}")
    logger.info(f"{'📋 预览模式' if args.dry_run else '📨 正式推送'}")
    logger.info("=" * 60)

    users = [args.user] if args.user else Config.MONITOR_USERS
    total_pushed = 0

    for username in users:
        logger.info(f"\n{'='*40}")
        logger.info(f"🔍 拉取 @{username} 的推文...")

        try:
            if username.lower() in TRUTH_USERS:
                tweets = fetch_truth_posts(username, max_items=args.max)
            else:
                # Syndication API 限流恢复后再请求
                import poller
                now = time.time()
                if now < poller._syndication_rate_limited_until:
                    wait = int(poller._syndication_rate_limited_until - now)
                    logger.info(f"⏳ Syndication API 限流中，等待 {wait}秒恢复...")
                    time.sleep(wait + 5)

                tweets = fetch_twitter_syndication(username, max_items=args.max)

            if not tweets:
                logger.warning(f"⚠️ 未拉取到 @{username} 的推文")
                continue

            logger.info(f"✅ 拉取到 {len(tweets)} 条推文")

            # 推送
            pushed = push_history_tweets(username, tweets, dry_run=args.dry_run)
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
