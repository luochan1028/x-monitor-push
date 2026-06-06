"""
模拟测试脚本 - 无需真实RSSHub即可测试完整流程

用法:
    python test_mock.py              # 运行模拟测试
    python test_mock.py --full       # 包含推送测试
"""
import sys
import os
import logging
from datetime import datetime

# 确保能导入项目模块
sys.path.insert(0, os.path.dirname(__file__))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("test-mock")

# 模拟推文数据 - 真实场景的川普推文风格
MOCK_TWEETS = [
    {
        "username": "realDonaldTrump",
        "title": "Just had a very good conversation with President Xi of China. We are working hard on a new Trade Deal that will be great for both Countries!",
        "link": "https://x.com/realDonaldTrump/status/1893000001",
        "published": "2026-06-05 10:30:00",
        "summary": "Discussion about US-China trade relations and upcoming trade deal negotiations.",
        "author": "Donald Trump",
    },
    {
        "username": "realDonaldTrump",
        "title": "The Tariffs on China will be increasing to 35% starting next week. They have been taking advantage of the USA for too long!",
        "link": "https://x.com/realDonaldTrump/status/1893000002",
        "published": "2026-06-05 09:15:00",
        "summary": "Announcement of tariff increase on Chinese goods from current levels to 35%.",
        "author": "Donald Trump",
    },
    {
        "username": "realDonaldTrump",
        "title": "Great game last night! The Eagles played beautifully!",
        "link": "https://x.com/realDonaldTrump/status/1893000003",
        "published": "2026-06-05 08:00:00",
        "summary": "",
        "author": "Donald Trump",
    },
    {
        "username": "elonmusk",
        "title": "SpaceX Starship Flight 8 confirmed for next Tuesday. Full reusable architecture getting closer every day.",
        "link": "https://x.com/elonmusk/status/1893000004",
        "published": "2026-06-05 07:45:00",
        "summary": "SpaceX Starship update and launch timeline.",
        "author": "Elon Musk",
    },
    {
        "username": "realDonaldTrump",
        "title": "The Fed should lower interest rates immediately! Inflation is down, jobs are strong. No reason to wait!",
        "link": "https://x.com/realDonaldTrump/status/1893000005",
        "published": "2026-06-05 06:30:00",
        "summary": "Pressure on Federal Reserve to cut interest rates.",
        "author": "Donald Trump",
    },
]


def run_mock_test(include_push=False):
    """运行模拟测试"""
    # 先设置临时数据库路径，再import模块
    os.environ["DB_PATH"] = "/tmp/x-monitor-test.db"

    from poller import TweetItem
    from analyzer import analyze_tweet, should_filter
    from store import init_db, is_duplicate, save_tweet, mark_pushed, get_stats, get_recent_tweets
    from config import Config

    # 强制重载DB_PATH
    Config.DB_PATH = "/tmp/x-monitor-test.db"
    init_db()

    print("\n" + "=" * 70)
    print("🧪 X账号监控 - 模拟测试")
    print("=" * 70)

    pushed_count = 0
    filtered_count = 0
    dup_count = 0

    for mock in MOCK_TWEETS:
        tweet = TweetItem(**mock)

        print(f"\n{'─' * 60}")
        print(f"📝 推文: @{tweet.username}")
        print(f"   内容: {tweet.title[:80]}...")
        print(f"   时间: {tweet.published}")

        # 1. 去重
        if is_duplicate(tweet.username, tweet.link, tweet.published):
            print("   🔄 已存在(去重)")
            dup_count += 1
            continue

        # 2. 过滤
        if should_filter(tweet):
            print("   🚫 被关键词过滤")
            filtered_count += 1
            save_tweet(
                username=tweet.username,
                title=tweet.title,
                link=tweet.link,
                published=tweet.published,
                summary=tweet.summary,
                pushed=False,
            )
            continue

        # 3. 分析
        print("   🔍 分析中...")
        analysis = analyze_tweet(tweet)
        print(f"\n   📊 分析结果:")
        for line in analysis.split("\n"):
            if line.strip():
                print(f"      {line}")

        # 4. 保存
        tweet_id = save_tweet(
            username=tweet.username,
            title=tweet.title,
            link=tweet.link,
            published=tweet.published,
            summary=tweet.summary,
            ai_analysis=analysis,
            pushed=False,
        )

        # 5. 推送（可选）
        if include_push:
            from pusher import push_tweet
            success = push_tweet(tweet, analysis)
            if success:
                mark_pushed(tweet_id)
                pushed_count += 1
                print("   ✅ 推送成功")
            else:
                print("   ❌ 推送失败（可能未配置推送Key）")
        else:
            print("   💾 已保存(跳过推送，使用 --full 测试推送)")

    # 统计
    stats = get_stats()
    recent = get_recent_tweets(limit=5)

    print(f"\n{'=' * 70}")
    print(f"📊 测试统计:")
    print(f"   模拟推文: {len(MOCK_TWEETS)}")
    print(f"   去重: {dup_count} | 过滤: {filtered_count} | 推送: {pushed_count}")
    print(f"   数据库总记录: {stats['total']}")
    print(f"\n📝 最近记录:")
    for t in recent:
        push_status = "✅已推送" if t["pushed"] else "⏳未推送"
        print(f"   [{push_status}] @{t['username']}: {t['title'][:50]}...")
    print(f"{'=' * 70}\n")

    # 演示消息模板效果
    print("🎨 Server酱消息模板预览:")
    print("─" * 50)
    from pusher import SERVERCHAN_TEMPLATE
    test_tweet = TweetItem(**MOCK_TWEETS[0])
    test_analysis = analyze_tweet(test_tweet)
    content = SERVERCHAN_TEMPLATE.render(
        tweet=test_tweet,
        analysis=test_analysis,
        push_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    print(content)

    print("\n🎨 WxPusher消息模板预览 (HTML):")
    print("─" * 50)
    from pusher import WXPUSHER_TEMPLATE
    html_content = WXPUSHER_TEMPLATE.render(
        tweet=test_tweet,
        analysis=test_analysis,
        push_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    # 只展示部分HTML
    print(html_content[:500] + "\n... (完整HTML已生成)")

    # 保存HTML预览文件
    preview_path = "/tmp/wxpusher-preview.html"
    with open(preview_path, "w") as f:
        f.write(html_content)
    print(f"\n📄 WxPusher HTML预览已保存: {preview_path}")

    # 清理临时数据库
    if os.path.exists("/tmp/x-monitor-test.db"):
        os.remove("/tmp/x-monitor-test.db")

    print("\n✅ 模拟测试完成！")


if __name__ == "__main__":
    include_push = "--full" in sys.argv
    run_mock_test(include_push=include_push)
