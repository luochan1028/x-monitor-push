"""
数据存储模块 - SQLite去重 + 推文记录 + 推送频率控制
"""
import sqlite3
import hashlib
import os
import re
from datetime import datetime
from config import Config


def _ensure_db_dir():
    """确保数据库目录存在"""
    db_dir = os.path.dirname(Config.DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)


def get_connection() -> sqlite3.Connection:
    """获取数据库连接"""
    _ensure_db_dir()
    conn = sqlite3.connect(Config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    """初始化数据库表"""
    conn = get_connection()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS tweets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tweet_id TEXT UNIQUE NOT NULL,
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

        CREATE INDEX IF NOT EXISTS idx_tweets_tweet_id ON tweets(tweet_id);
        CREATE INDEX IF NOT EXISTS idx_tweets_username ON tweets(username);
        CREATE INDEX IF NOT EXISTS idx_tweets_created ON tweets(created_at);
        CREATE INDEX IF NOT EXISTS idx_tweets_pushed ON tweets(pushed, push_time);

        -- 每日推送计数表
        CREATE TABLE IF NOT EXISTS daily_push_stats (
            date TEXT PRIMARY KEY,
            push_count INTEGER DEFAULT 0,
            auto_high_mode INTEGER DEFAULT 0,  -- 是否已自动切换到high模式
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        );

        -- 用户推送冷却记录表
        CREATE TABLE IF NOT EXISTS user_push_cooldown (
            username TEXT PRIMARY KEY,
            last_push_time TEXT NOT NULL,
            updated_at TEXT DEFAULT (datetime('now', 'localtime'))
        );
    """)
    conn.commit()
    conn.close()


def _normalize_tweet_id(original_id: str) -> str:
    """
    标准化推文ID，消除格式差异导致的重复
    
    - 去除前导/尾随空格
    - 统一数字ID格式
    - 处理可能的重复ID
    """
    if not original_id:
        return ""
    
    # 去除空格和特殊字符
    cleaned = original_id.strip()
    
    # 如果是纯数字ID，确保格式一致
    if cleaned.isdigit():
        return cleaned
    
    return cleaned


def _generate_tweet_id(username: str, link: str, published: str, original_id: str = "") -> str:
    """
    根据推文特征生成唯一ID

    优先使用 original_id（推文的X平台数字ID），最可靠
    其次使用 link（推文URL含数字ID）
    最后回退到 username|link 的哈希（不依赖published，因为时间格式不固定）
    """
    # 优先用原始ID（X平台的推文数字ID，全局唯一）
    normalized_id = _normalize_tweet_id(original_id)
    if normalized_id:
        return f"id_{normalized_id}"

    # 从link中提取推文ID（URL格式: https://x.com/user/status/1234567890）
    if link:
        m = re.search(r'/status/(\d+)', link)
        if m:
            return f"id_{m.group(1)}"

    # 标准化link（去除协议差异、www等）
    normalized_link = link.lower() if link else ""
    for prefix in ["https://", "http://", "www."]:
        normalized_link = normalized_link.replace(prefix, "")
    
    # 回退：username + normalized_link 的哈希
    raw = f"{username}|{normalized_link}"
    return hashlib.md5(raw.encode()).hexdigest()[:16]


def is_duplicate(username: str, link: str, published: str, original_id: str = "") -> bool:
    """检查推文是否已存在（去重）"""
    tweet_id = _generate_tweet_id(username, link, published, original_id)
    conn = get_connection()
    row = conn.execute(
        "SELECT 1 FROM tweets WHERE tweet_id = ?", (tweet_id,)
    ).fetchone()
    conn.close()
    return row is not None


def save_tweet(
    username: str,
    title: str,
    link: str,
    published: str,
    summary: str = "",
    ai_analysis: str = "",
    pushed: bool = False,
    original_id: str = "",
) -> str:
    """保存推文记录，返回tweet_id"""
    tweet_id = _generate_tweet_id(username, link, published, original_id)
    conn = get_connection()
    try:
        conn.execute(
            """INSERT OR IGNORE INTO tweets 
               (tweet_id, username, title, link, published, summary, ai_analysis, pushed, push_time)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                tweet_id,
                username,
                title,
                link,
                published,
                summary,
                ai_analysis,
                1 if pushed else 0,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S") if pushed else None,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return tweet_id


def mark_pushed(tweet_id: str):
    """标记推文已推送"""
    conn = get_connection()
    conn.execute(
        "UPDATE tweets SET pushed = 1, push_time = ? WHERE tweet_id = ?",
        (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), tweet_id),
    )
    conn.commit()
    conn.close()


def update_ai_analysis(tweet_id: str, ai_analysis: str):
    """更新AI分析结果"""
    conn = get_connection()
    conn.execute(
        "UPDATE tweets SET ai_analysis = ? WHERE tweet_id = ?",
        (ai_analysis, tweet_id),
    )
    conn.commit()
    conn.close()


def get_recent_tweets(username: str = None, limit: int = 20) -> list[dict]:
    """获取最近推文记录"""
    conn = get_connection()
    if username:
        rows = conn.execute(
            "SELECT * FROM tweets WHERE username = ? ORDER BY created_at DESC LIMIT ?",
            (username, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM tweets ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_stats() -> dict:
    """获取统计信息"""
    conn = get_connection()
    total = conn.execute("SELECT COUNT(*) FROM tweets").fetchone()[0]
    pushed = conn.execute("SELECT COUNT(*) FROM tweets WHERE pushed = 1").fetchone()[0]
    today = conn.execute(
        "SELECT COUNT(*) FROM tweets WHERE date(created_at) = date('now', 'localtime')"
    ).fetchone()[0]
    conn.close()
    return {"total": total, "pushed": pushed, "today": today}


# ==================== 每日推送控制 ====================

def get_today_push_count() -> int:
    """获取今日已推送数量"""
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    row = conn.execute(
        "SELECT push_count FROM daily_push_stats WHERE date = ?", (today,)
    ).fetchone()
    conn.close()
    return row["push_count"] if row else 0


def increment_today_push_count() -> int:
    """今日推送计数+1，返回新计数"""
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    try:
        # 使用 INSERT OR UPDATE 确保原子性
        conn.execute(
            """INSERT INTO daily_push_stats (date, push_count, updated_at)
               VALUES (?, 1, datetime('now', 'localtime'))
               ON CONFLICT(date) DO UPDATE SET 
                   push_count = push_count + 1,
                   updated_at = datetime('now', 'localtime')""",
            (today,)
        )
        conn.commit()
        # 获取更新后的值
        row = conn.execute(
            "SELECT push_count FROM daily_push_stats WHERE date = ?", (today,)
        ).fetchone()
        return row["push_count"] if row else 1
    finally:
        conn.close()


def reset_daily_push_count():
    """重置今日推送计数（新的一天自动创建）"""
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    try:
        conn.execute(
            """INSERT OR IGNORE INTO daily_push_stats (date, push_count, auto_high_mode)
               VALUES (?, 0, 0)""",
            (today,)
        )
        conn.commit()
    finally:
        conn.close()


def is_auto_high_mode() -> bool:
    """检查是否已自动切换到high模式"""
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    row = conn.execute(
        "SELECT auto_high_mode FROM daily_push_stats WHERE date = ?", (today,)
    ).fetchone()
    conn.close()
    return bool(row and row["auto_high_mode"])


def enable_auto_high_mode():
    """启用自动high模式（当日推送超过阈值后）"""
    today = datetime.now().strftime("%Y-%m-%d")
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO daily_push_stats (date, push_count, auto_high_mode, updated_at)
               VALUES (?, 0, 1, datetime('now', 'localtime'))
               ON CONFLICT(date) DO UPDATE SET 
                   auto_high_mode = 1,
                   updated_at = datetime('now', 'localtime')""",
            (today,)
        )
        conn.commit()
    finally:
        conn.close()


# ==================== 用户推送冷却 ====================

def get_user_last_push_time(username: str) -> datetime | None:
    """获取用户最后一次推送时间"""
    conn = get_connection()
    row = conn.execute(
        "SELECT last_push_time FROM user_push_cooldown WHERE username = ?",
        (username,)
    ).fetchone()
    conn.close()
    if row and row["last_push_time"]:
        try:
            return datetime.strptime(row["last_push_time"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    return None


def update_user_push_time(username: str):
    """更新用户最后推送时间"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    try:
        conn.execute(
            """INSERT INTO user_push_cooldown (username, last_push_time, updated_at)
               VALUES (?, ?, datetime('now', 'localtime'))
               ON CONFLICT(username) DO UPDATE SET 
                   last_push_time = ?,
                   updated_at = datetime('now', 'localtime')""",
            (username, now, now)
        )
        conn.commit()
    finally:
        conn.close()


def is_user_in_cooldown(username: str, cooldown_minutes: int = 30) -> bool:
    """
    检查用户是否在冷却期内
    
    Args:
        username: 用户名
        cooldown_minutes: 冷却时间（分钟），默认30分钟
        
    Returns:
        True表示在冷却期内，应跳过推送
    """
    last_push = get_user_last_push_time(username)
    if not last_push:
        return False
    
    elapsed = (datetime.now() - last_push).total_seconds() / 60
    return elapsed < cooldown_minutes
