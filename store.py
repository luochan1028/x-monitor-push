"""
数据存储模块 - SQLite去重 + 推文记录
"""
import sqlite3
import hashlib
import os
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
    """)
    conn.commit()
    conn.close()


def _generate_tweet_id(username: str, link: str, published: str, original_id: str = "") -> str:
    """
    根据推文特征生成唯一ID

    优先使用 original_id（推文的X平台数字ID），最可靠
    其次使用 link（推文URL含数字ID）
    最后回退到 username|link|published
    """
    # 优先用原始ID（X平台的推文数字ID，全局唯一）
    if original_id:
        return f"id_{original_id}"

    # 从link中提取推文ID（URL格式: https://x.com/user/status/1234567890）
    if link:
        import re
        m = re.search(r'/status/(\d+)', link)
        if m:
            return f"id_{m.group(1)}"

    # 回退：username + link 的哈希（不依赖published，因为时间格式不固定）
    raw = f"{username}|{link}"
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
