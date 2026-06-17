#!/usr/bin/env python3
"""
x-monitor-push VPS一键更新脚本 v2
在VPS上执行: python3 update-vps.py

本次更新内容：
1. 新增 Nitter 镜像备选数据源（Syndication API 失败时自动切换）
2. 修复去重逻辑：用推文ID替代时间哈希，彻底解决重复推送
3. 降低 Syndication API 请求间隔 10s→5s，避免超时
4. 加入第二批监控账号（共12个账号）
5. 更新 .env 配置
"""
import os
import shutil
import sys
import re

INSTALL_DIR = "/opt/x-monitor-push"


def backup_file(path):
    if os.path.exists(path):
        bak = f"{path}.bak2"
        shutil.copy2(path, bak)
        print(f"  📦 备份: {os.path.basename(path)} → {os.path.basename(path)}.bak2")


def update_poller():
    """更新 poller.py"""
    path = os.path.join(INSTALL_DIR, "poller.py")
    backup_file(path)

    with open(path, "r") as f:
        content = f.read()

    changed = False

    # 1. 降低请求间隔
    if "_SYNDICATION_MIN_INTERVAL = 10.0" in content:
        content = content.replace(
            "_SYNDICATION_MIN_INTERVAL = 10.0",
            "_SYNDICATION_MIN_INTERVAL = 5.0  # 降低到5秒间隔"
        )
        changed = True
        print("  ✅ 请求间隔 10s→5s")

    # 2. 添加连续失败计数
    if "_syndication_consecutive_failures" not in content:
        content = content.replace(
            '_syndication_rate_limited_until = 0.0  # 429限流恢复时间戳',
            '_syndication_rate_limited_until = 0.0  # 429限流恢复时间戳\n_syndication_consecutive_failures = 0  # 连续失败计数'
        )
        changed = True
        print("  ✅ 添加连续失败计数器")

    # 3. 添加 Nitter 镜像列表
    if "NITTER_INSTANCES" not in content:
        nitter_code = '''
# Nitter 镜像列表（Syndication API 失败时的备选数据源）
NITTER_INSTANCES = [
    "https://nitter.net",
    "https://nitter.privacydev.net",
    "https://nitter.poast.org",
]

'''
        content = content.replace(
            "def _extract_tweets_from_syndication",
            nitter_code + "def _extract_tweets_from_syndication"
        )
        changed = True
        print("  ✅ 添加 Nitter 镜像列表")

    # 4. 添加 fetch_from_nitter 函数
    if "def fetch_from_nitter" not in content:
        nitter_func = '''

# ==================== Nitter 备选方案 ====================

def _parse_nitter_date(date_str):
    """将 Nitter 的时间格式标准化"""
    from datetime import datetime
    try:
        dt = datetime.strptime(date_str.strip(), "%b %d, %Y · %I:%M %p %Z")
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return date_str


def fetch_from_nitter(username, max_items=10):
    """从 Nitter 镜像拉取推文（Syndication API 失败时的备选）"""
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

        tweets = []
        items = re.findall(
            r'<div class="timeline-item[^"]*">(.*?)</div>\\s*(?=<div class="timeline-item|<div class="timeline-footer)',
            html, re.DOTALL
        )
        for item in items[:max_items]:
            text_match = re.search(r'<div class="tweet-content[^"]*"[^>]*>(.*?)</div>', item, re.DOTALL)
            text = re.sub(r'<[^>]+>', '', text_match.group(1)).strip() if text_match else ""
            link_match = re.search(r'href="(/[^/]+/status/(\\d+))"', item)
            link = f"https://x.com/{username}/status/{link_match.group(2)}" if link_match else ""
            tweet_id = link_match.group(2) if link_match else ""
            time_match = re.search(r'<span class="tweet-date"[^>]*><a[^>]*title="([^"]+)"', item)
            published = _parse_nitter_date(time_match.group(1)) if time_match else ""
            if text and link:
                tweets.append(TweetItem(
                    username=username, title=text[:200], link=link,
                    published=published, summary=text, author=username,
                    original_id=tweet_id,
                ))
        if tweets:
            logger.info(f"✅ Nitter 拉取到 {len(tweets)} 条推文 @{username}")
            return tweets

    logger.warning(f"⚠️ 所有 Nitter 镜像均失败 @{username}")
    return []

'''
        # 在 fetch_all_monitored 之前插入
        content = content.replace(
            "\ndef fetch_all_monitored",
            nitter_func + "\ndef fetch_all_monitored"
        )
        changed = True
        print("  ✅ 添加 fetch_from_nitter 函数")

    # 5. 更新 fetch_all_monitored 加入 Nitter 路由
    if "尝试 Nitter 镜像" not in content:
        old = '''                # Syndication 失败时，回退到 RSSHub（如果有token）
                if not posts and Config.TWITTER_AUTH_TOKEN:
                    logger.info(f"🔄 Syndication 失败，尝试 RSSHub 备选 @{username}")
                    posts = fetch_twitter_tweets(username)'''
        new = '''                # Syndication 失败 → Nitter 镜像备选
                if not posts:
                    logger.info(f"🔄 Syndication 失败，尝试 Nitter 镜像 @{username}")
                    posts = fetch_from_nitter(username)

                # Nitter 也失败 → RSSHub（如果有token）
                if not posts and Config.TWITTER_AUTH_TOKEN:
                    logger.info(f"🔄 Nitter 失败，尝试 RSSHub 备选 @{username}")
                    posts = fetch_twitter_tweets(username)'''
        content = content.replace(old, new)
        changed = True
        print("  ✅ fetch_all_monitored 加入 Nitter 路由")

    if changed:
        with open(path, "w") as f:
            f.write(content)
    else:
        print("  ⏭️ poller.py 已是最新")


def update_store():
    """更新 store.py — 修复去重逻辑"""
    path = os.path.join(INSTALL_DIR, "store.py")
    backup_file(path)

    with open(path, "r") as f:
        content = f.read()

    if "original_id" in content and "id_" in content:
        print("  ⏭️ store.py 去重逻辑已是最新")
        return

    # 替换 _generate_tweet_id
    old_func = '''def _generate_tweet_id(username: str, link: str, published: str) -> str:
    """根据推文特征生成唯一ID"""
    raw = f"{username}|{link}|{published}"
    return hashlib.md5(raw.encode()).hexdigest()[:16]'''

    new_func = '''def _generate_tweet_id(username: str, link: str, published: str, original_id: str = "") -> str:
    """
    根据推文特征生成唯一ID
    优先使用 original_id（推文的X平台数字ID），最可靠
    其次从 link 中提取推文ID
    最后回退到 username|link 的哈希
    """
    if original_id:
        return f"id_{original_id}"
    if link:
        import re
        m = re.search(r'/status/(\\d+)', link)
        if m:
            return f"id_{m.group(1)}"
    raw = f"{username}|{link}"
    return hashlib.md5(raw.encode()).hexdigest()[:16]'''

    content = content.replace(old_func, new_func)

    # 更新 is_duplicate 签名
    content = content.replace(
        "def is_duplicate(username: str, link: str, published: str) -> bool:",
        "def is_duplicate(username: str, link: str, published: str, original_id: str = \"\") -> bool:"
    )
    content = content.replace(
        "tweet_id = _generate_tweet_id(username, link, published)\n    conn = get_connection()\n    row = conn.execute",
        "tweet_id = _generate_tweet_id(username, link, published, original_id)\n    conn = get_connection()\n    row = conn.execute"
    )

    # 更新 save_tweet 签名
    content = content.replace(
        "    pushed: bool = False,\n) -> str:\n    \"\"\"保存推文记录，返回tweet_id\"\"\"\n    tweet_id = _generate_tweet_id(username, link, published)",
        "    pushed: bool = False,\n    original_id: str = \"\",\n) -> str:\n    \"\"\"保存推文记录，返回tweet_id\"\"\"\n    tweet_id = _generate_tweet_id(username, link, published, original_id)"
    )

    with open(path, "w") as f:
        f.write(content)
    print("  ✅ 去重逻辑已修复：优先用推文ID，不再依赖时间格式")


def update_main():
    """更新 main.py — 传入 original_id"""
    path = os.path.join(INSTALL_DIR, "main.py")
    backup_file(path)

    with open(path, "r") as f:
        content = f.read()

    if "tweet.original_id" in content:
        print("  ⏭️ main.py 已是最新")
        return

    # 更新去重调用
    content = content.replace(
        "if is_duplicate(username, tweet.link, tweet.published):",
        "if is_duplicate(username, tweet.link, tweet.published, tweet.original_id):"
    )

    # 更新 save_tweet 调用
    content = content.replace(
        '                pushed=False,\n            )',
        '                pushed=False,\n                original_id=tweet.original_id,\n            )'
    )

    with open(path, "w") as f:
        f.write(content)
    print("  ✅ main.py 已更新：传入 original_id")


def update_env():
    """更新 .env — 加入第二批账号"""
    path = os.path.join(INSTALL_DIR, ".env")
    backup_file(path)

    new_users = "realDonaldTrump,elonmusk,CathieDWood,saylor,VitalikButerin,cz_binance,PeterNavarro45,HowardLutnick,brian_armstrong,CryptoHayes,balajis,100trillionUSD"

    with open(path, "r") as f:
        content = f.read()

    if "brian_armstrong" in content:
        print("  ⏭️ .env 已包含第二批账号")
        return

    content = re.sub(
        r'^MONITOR_USERS=.*$',
        f'MONITOR_USERS={new_users}',
        content,
        flags=re.MULTILINE
    )

    with open(path, "w") as f:
        f.write(content)
    print(f"  ✅ MONITOR_USERS 已更新为12个账号")


def verify():
    print("\n🔍 验证更新...")
    os.chdir(INSTALL_DIR)
    sys.path.insert(0, '.')

    try:
        from poller import NITTER_INSTANCES, fetch_from_nitter
        print(f"  Nitter镜像: {len(NITTER_INSTANCES)}个 ✅")
    except ImportError as e:
        print(f"  ❌ poller验证失败: {e}")
        return False

    try:
        from store import _generate_tweet_id
        id1 = _generate_tweet_id('saylor', 'https://x.com/saylor/status/123', 'time1', '123')
        id2 = _generate_tweet_id('saylor', 'https://x.com/saylor/status/123', 'time2', '123')
        assert id1 == id2, "去重ID不一致"
        print(f"  去重逻辑: 相同推文不同时间 → 相同ID ✅")
    except Exception as e:
        print(f"  ❌ store验证失败: {e}")
        return False

    return True


def restart_service():
    import subprocess
    print("\n🔄 重启服务...")
    try:
        subprocess.run(["systemctl", "restart", "x-monitor-push"], check=True)
        print("✅ 服务重启成功！")
    except Exception:
        print("⚠️ 请手动重启: systemctl restart x-monitor-push")


def main():
    print("🚀 x-monitor-push VPS更新脚本 v2")
    print("=" * 50)

    if not os.path.isdir(INSTALL_DIR):
        print(f"❌ 安装目录不存在: {INSTALL_DIR}")
        sys.exit(1)

    os.chdir(INSTALL_DIR)

    print("\n📄 [1/4] 更新 poller.py（Nitter备选 + 间隔降低）...")
    update_poller()

    print("\n📄 [2/4] 更新 store.py（修复去重逻辑）...")
    update_store()

    print("\n📄 [3/4] 更新 main.py（传入original_id）...")
    update_main()

    print("\n📄 [4/4] 更新 .env（加入第二批账号）...")
    update_env()

    if not verify():
        print("\n❌ 验证失败，请手动检查")
        sys.exit(1)

    restart_service()

    print("\n" + "=" * 50)
    print("✅ 全部更新完成！")
    print("\n📋 当前监控账号:")
    with open(os.path.join(INSTALL_DIR, ".env")) as f:
        for line in f:
            if line.startswith("MONITOR_USERS="):
                print(f"   {line.strip()}")
    print(f"\n💡 查看日志: journalctl -u x-monitor-push -f")
    print(f"💡 手动测试: cd {INSTALL_DIR} && python3 main.py --test-push")


if __name__ == "__main__":
    main()
