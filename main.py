"""
X账号监控 + 微信推送 - 主程序

用法:
    python main.py              # 持续监控模式
    python main.py --once       # 单次运行
    python main.py --interval 60  # 自定义轮询间隔
    python main.py --test-push  # 测试推送
    python main.py --status     # 查看状态
"""
import argparse
import logging
import sys
import time
from datetime import datetime

from config import Config
from poller import fetch_all_monitored, TweetItem
from analyzer import classify_tweet, AnalysisResult
from pusher import push_tweet
from store import (
    init_db, is_duplicate, save_tweet, mark_pushed, get_stats, get_recent_tweets,
    get_today_push_count, increment_today_push_count, is_auto_high_mode,
    enable_auto_high_mode, reset_daily_push_count,
    is_user_in_cooldown, update_user_push_time,
)

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("x-monitor")

# 优先级排序
PRIORITY_ORDER = {"high": 1, "medium": 2, "low": 3}


def get_effective_threshold() -> int:
    """
    获取当前有效的推送阈值
    
    如果当日已推送数超过 AUTO_HIGH_THRESHOLD，自动切换到 high 模式
    只推送重大消息，直到次日重置
    """
    # 先检查是否已启用自动 high 模式
    if is_auto_high_mode():
        return PRIORITY_ORDER["high"]
    
    # 检查今日推送数是否超过阈值，如果超过则启用自动 high 模式
    today_count = get_today_push_count()
    if today_count >= Config.AUTO_HIGH_THRESHOLD:
        logger.warning(f"🚨 今日已推送 {today_count} 条，超过阈值 {Config.AUTO_HIGH_THRESHOLD}，自动切换到只推重大消息")
        enable_auto_high_mode()
        return PRIORITY_ORDER["high"]
    
    return PRIORITY_ORDER.get(Config.PUSH_PRIORITY, 2)


def process_tweets(tweets_map: dict[str, list[TweetItem]]) -> dict:
    """
    处理拉取到的推文：去重 → 智能分级 → 按优先级推送 → 每日上限 → 冷却期控制

    Returns:
        处理结果统计
    """
    stats = {
        "total_fetched": 0,
        "duplicates": 0,
        "high_pushed": 0,
        "medium_pushed": 0,
        "low_skipped": 0,
        "daily_limit_hit": 0,
        "cooldown_skipped": 0,
        "failed": 0,
        "users_status": {},
    }

    # 获取当前有效推送阈值（可能因自动high模式而提升）
    threshold = get_effective_threshold()

    # 检查今日是否已达推送上限
    today_count = get_today_push_count()
    daily_limit_reached = today_count >= Config.MAX_DAILY_PUSH

    if daily_limit_reached and not is_auto_high_mode():
        logger.info(f"🚫 今日已推送 {today_count} 条，达到上限 {Config.MAX_DAILY_PUSH}，切换到只推重大消息")
        enable_auto_high_mode()
        threshold = PRIORITY_ORDER["high"]

    for username, tweets in tweets_map.items():
        user_new = 0
        stats["total_fetched"] += len(tweets)

        # 检查用户是否在冷却期内
        user_cooldown = is_user_in_cooldown(username, Config.USER_COOLDOWN_MINUTES)

        for tweet in tweets:
            # 1. 去重检查（优先用推文ID去重，避免时间格式不一致导致重复）
            if is_duplicate(username, tweet.link, tweet.published, tweet.original_id):
                stats["duplicates"] += 1
                continue

            # 2. 智能分级分析
            result = classify_tweet(tweet)

            # 3. 保存推文（所有级别都存）
            tweet_id = save_tweet(
                username=username,
                title=tweet.title,
                link=tweet.link,
                published=tweet.published,
                summary=tweet.summary,
                ai_analysis=result.analysis,
                pushed=False,
                original_id=tweet.original_id,
            )

            # 4. 按优先级决定是否推送
            msg_level = PRIORITY_ORDER.get(result.impact_level, 3)

            if msg_level > threshold:
                # 低优先级，静默存储不推送
                stats["low_skipped"] += 1
                logger.info(f"⚪ 跳过 @{username} [{result.category or '无关'}]: {tweet.title[:40]}...")
                continue

            # 5. 检查用户冷却期（high优先级消息跳过冷却期）
            if result.impact_level != "high" and user_cooldown:
                stats["cooldown_skipped"] += 1
                logger.info(f"⏱️ 冷却中 @{username} [{result.category}]: {tweet.title[:40]}...")
                # 仍然保存但不推送，标记为冷却跳过
                continue

            # 6. 检查每日推送上限（high优先级消息不受上限限制）
            if result.impact_level != "high":
                current_count = get_today_push_count()
                if current_count >= Config.MAX_DAILY_PUSH:
                    stats["daily_limit_hit"] += 1
                    logger.info(f"🚫 每日上限 @{username} [{result.category}]: {tweet.title[:40]}...")
                    if not is_auto_high_mode():
                        enable_auto_high_mode()
                        threshold = PRIORITY_ORDER["high"]
                    continue

            # 7. 推送到微信
            success = push_tweet(tweet, result)
            if success:
                mark_pushed(tweet_id)
                update_user_push_time(username)
                
                # 增加今日推送计数
                new_count = increment_today_push_count()
                
                # 检查是否需要自动切换到 high 模式
                if new_count >= Config.AUTO_HIGH_THRESHOLD and not is_auto_high_mode():
                    logger.warning(f"🚨 今日已推送 {new_count} 条，达到自动切换阈值，后续只推重大消息")
                    enable_auto_high_mode()
                    threshold = PRIORITY_ORDER["high"]

                if result.impact_level == "high":
                    stats["high_pushed"] += 1
                else:
                    stats["medium_pushed"] += 1
                user_new += 1
                icon = result.level_icon
                logger.info(f"{icon} 推送 @{username} [{result.category}]: {tweet.title[:40]}... (今日第{new_count}条)")
            else:
                stats["failed"] += 1
                logger.warning(f"⚠️ 推送失败 @{username}: {tweet.title[:40]}...")

        stats["users_status"][username] = user_new

    return stats


def run_once() -> dict:
    """执行一次完整的监控流程"""
    logger.info("=" * 60)
    logger.info(f"🚀 开始监控轮询 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"📋 监控账号: {', '.join(Config.MONITOR_USERS)}")
    
    # 获取当前有效推送阈值
    threshold = get_effective_threshold()
    threshold_name = {1: "high(只推重大)", 2: "medium(重大+有影响)", 3: "low(全部)"}[threshold]
    logger.info(f"🎯 推送阈值: {threshold_name} | 今日已推送: {get_today_push_count()}/{Config.MAX_DAILY_PUSH}")
    logger.info("=" * 60)

    # 拉取所有监控用户的推文
    tweets_map = fetch_all_monitored()

    # 处理推文
    result = process_tweets(tweets_map)

    # 输出统计
    logger.info("-" * 60)
    logger.info(f"📊 轮询统计:")
    logger.info(f"   拉取: {result['total_fetched']} | 去重: {result['duplicates']}")
    logger.info(f"   🔴高优推送: {result['high_pushed']} | 🟡中优推送: {result['medium_pushed']}")
    logger.info(f"   ⚪低优跳过: {result['low_skipped']} | ❌推送失败: {result['failed']}")
    logger.info(f"   🚫每日上限跳过: {result['daily_limit_hit']} | ⏱️冷却跳过: {result['cooldown_skipped']}")
    for user, count in result["users_status"].items():
        logger.info(f"   @{user}: {count} 条新推文")
    logger.info("=" * 60)

    return result


def run_loop(interval: int = None):
    """持续监控模式"""
    interval = interval or Config.POLL_INTERVAL
    logger.info(f"🔄 持续监控模式，轮询间隔: {interval}秒")
    logger.info(f"📊 每日推送上限: {Config.MAX_DAILY_PUSH} 条")
    logger.info(f"🔒 用户冷却时间: {Config.USER_COOLDOWN_MINUTES} 分钟")
    logger.info(f"🚨 自动切换阈值: {Config.AUTO_HIGH_THRESHOLD} 条")

    while True:
        try:
            run_once()
        except KeyboardInterrupt:
            logger.info("👋 收到中断信号，退出监控")
            break
        except Exception as e:
            logger.error(f"❌ 轮询异常: {e}", exc_info=True)

        logger.info(f"⏳ 等待 {interval} 秒后进行下一轮轮询...")
        try:
            time.sleep(interval)
        except KeyboardInterrupt:
            logger.info("👋 收到中断信号，退出监控")
            break


def test_push():
    """测试推送功能 — 用真实最新推文测试，不编造内容"""
    logger.info("🧪 测试推送 — 拉取真实最新推文...")

    # 拉取真实推文
    tweets_map = fetch_all_monitored()

    if not tweets_map:
        logger.error("❌ 未拉取到任何推文")
        return

    # 从每个用户取1条真实推文做测试
    pushed = 0
    for username, tweets in tweets_map.items():
        if not tweets:
            logger.info(f"⚠️ @{username} 无推文")
            continue

        tweet = tweets[0]
        result = classify_tweet(tweet)

        icon = result.level_icon
        logger.info(f"{icon} @{username}: impact={result.impact_level}, "
                     f"category={result.category}, direction={result.direction}")
        logger.info(f"   标题: {tweet.title[:60]}...")

        # 按优先级阈值决定是否推送
        threshold = get_effective_threshold()
        msg_level = PRIORITY_ORDER.get(result.impact_level, 3)
        if msg_level <= threshold:
            success = push_tweet(tweet, result)
            if success:
                pushed += 1
                logger.info(f"   📨 推送成功")
            else:
                logger.error(f"   ❌ 推送失败")
        else:
            logger.info(f"   ⚪ 低优先级，跳过推送")

    logger.info(f"🧪 测试完成: 推送 {pushed} 条真实推文")


def show_status():
    """显示系统状态"""
    stats = get_stats()
    config_summary = Config.summary()
    recent = get_recent_tweets(limit=5)
    today_count = get_today_push_count()
    auto_high = is_auto_high_mode()

    print("\n" + "=" * 60)
    print("📊 X账号监控系统 - 状态概览")
    print("=" * 60)

    print("\n🔧 配置:")
    for k, v in config_summary.items():
        print(f"   {k}: {v}")

    print(f"\n📈 统计:")
    print(f"   总推文数: {stats['total']}")
    print(f"   已推送: {stats['pushed']}")
    print(f"   今日新增: {stats['today']}")
    print(f"   今日已推送: {today_count}/{Config.MAX_DAILY_PUSH}")
    print(f"   自动high模式: {'是' if auto_high else '否'}")

    print(f"\n📝 最近5条推文:")
    for t in recent:
        push_status = "✅已推送" if t["pushed"] else "⚪未推送"
        print(f"   [{push_status}] @{t['username']}: {t['title'][:40]}...")
    print()


def main():
    parser = argparse.ArgumentParser(description="X账号监控 + 微信推送")
    parser.add_argument("--once", action="store_true", help="单次运行（不循环）")
    parser.add_argument("--interval", type=int, help="轮询间隔(秒)")
    parser.add_argument("--test-push", action="store_true", help="测试推送功能")
    parser.add_argument("--status", action="store_true", help="查看系统状态")
    args = parser.parse_args()

    # 初始化数据库
    init_db()
    
    # 重置每日推送计数（新的一天）
    reset_daily_push_count()

    # 校验配置
    errors = Config.validate()
    if errors and not args.status:
        for err in errors:
            logger.warning(f"⚠️ 配置警告: {err}")

    # 路由
    if args.test_push:
        test_push()
    elif args.status:
        show_status()
    elif args.once:
        run_once()
    else:
        run_loop(interval=args.interval)


if __name__ == "__main__":
    main()
