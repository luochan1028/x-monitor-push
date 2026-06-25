"""
配置管理模块 - 从环境变量加载所有配置
"""
import os
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()


class Config:
    """全局配置，从环境变量读取"""

    # RSSHub
    RSSHUB_URL: str = os.getenv("RSSHUB_URL", "http://localhost:1200")
    TWITTER_AUTH_TOKEN: str = os.getenv("TWITTER_AUTH_TOKEN", "")

    # 监控目标
    MONITOR_USERS: list[str] = [
        u.strip()
        for u in os.getenv("MONITOR_USERS", "realDonaldTrump").split(",")
        if u.strip()
    ]

    # 轮询间隔
    POLL_INTERVAL: int = int(os.getenv("POLL_INTERVAL", "300"))

    # 推送方式: serverchan / wxpusher / pushplus
    PUSH_TYPE: str = os.getenv("PUSH_TYPE", "pushplus")

    # Server酱
    SERVERCHAN_KEY: str = os.getenv("SERVERCHAN_KEY", "")

    # WxPusher
    WXPUSHER_TOKEN: str = os.getenv("WXPUSHER_TOKEN", "")
    WXPUSHER_UID: str = os.getenv("WXPUSHER_UID", "")

    # PushPlus
    PUSHPLUS_TOKEN: str = os.getenv("PUSHPLUS_TOKEN", "")

    # 数据库
    DB_PATH: str = os.getenv("DB_PATH", "data/monitor.db")

    # AI分析
    AI_ANALYSIS: bool = os.getenv("AI_ANALYSIS", "false").lower() == "true"
    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    DEEPSEEK_BASE_URL: str = os.getenv(
        "DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"
    )
    DEEPSEEK_MODEL: str = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

    # 翻译（英文→中文）
    TRANSLATE: bool = os.getenv("TRANSLATE", "true").lower() == "true"

    # 代理配置 (VPS在国内需要代理才能访问X/Twitter)
    PROXY_URL: str = os.getenv("PROXY_URL", "")

    # 关键词过滤
    KEYWORDS: list[str] = [
        k.strip()
        for k in os.getenv("KEYWORDS", "").split(",")
        if k.strip()
    ]

    # 推送优先级阈值: high=只推重大 / medium=推重大+有影响(默认) / low=全部推送
    PUSH_PRIORITY: str = os.getenv("PUSH_PRIORITY", "medium")

    # 每日推送上限（默认20条）
    MAX_DAILY_PUSH: int = int(os.getenv("MAX_DAILY_PUSH", "20"))

    # 自动切换high模式阈值（当日推送超过此数后自动只推high）
    AUTO_HIGH_THRESHOLD: int = int(os.getenv("AUTO_HIGH_THRESHOLD", "15"))

    # 用户推送冷却时间（分钟），同一用户连续推文至少间隔此时间
    USER_COOLDOWN_MINUTES: int = int(os.getenv("USER_COOLDOWN_MINUTES", "30"))

    @classmethod
    def validate(cls) -> list[str]:
        """校验配置完整性，返回错误列表"""
        errors = []
        if not cls.MONITOR_USERS:
            errors.append("MONITOR_USERS 不能为空")
        if cls.PUSH_TYPE == "serverchan" and not cls.SERVERCHAN_KEY:
            errors.append("使用Server酱推送需配置 SERVERCHAN_KEY")
        if cls.PUSH_TYPE == "wxpusher" and not cls.WXPUSHER_TOKEN:
            errors.append("使用WxPusher推送需配置 WXPUSHER_TOKEN")
        if cls.PUSH_TYPE == "wxpusher" and not cls.WXPUSHER_UID:
            errors.append("使用WxPusher推送需配置 WXPUSHER_UID")
        if cls.PUSH_TYPE == "pushplus" and not cls.PUSHPLUS_TOKEN:
            errors.append("使用PushPlus推送需配置 PUSHPLUS_TOKEN")
        if cls.AI_ANALYSIS and not cls.DEEPSEEK_API_KEY:
            errors.append("启用AI分析需配置 DEEPSEEK_API_KEY")
        return errors

    @classmethod
    def summary(cls) -> dict:
        """配置摘要（隐藏敏感信息）"""
        return {
            "rsshub_url": cls.RSSHUB_URL,
            "monitor_users": cls.MONITOR_USERS,
            "poll_interval": cls.POLL_INTERVAL,
            "push_type": cls.PUSH_TYPE,
            "pushplus_token": cls.PUSHPLUS_TOKEN[:8] + "..." if cls.PUSHPLUS_TOKEN else "未配置",
            "serverchan_key": cls.SERVERCHAN_KEY[:8] + "..." if cls.SERVERCHAN_KEY else "未配置",
            "wxpusher_token": cls.WXPUSHER_TOKEN[:8] + "..." if cls.WXPUSHER_TOKEN else "未配置",
            "ai_analysis": cls.AI_ANALYSIS,
            "proxy_url": cls.PROXY_URL[:20] + "..." if cls.PROXY_URL else "未配置",
            "keywords": cls.KEYWORDS or ["智能分级"],
            "push_priority": cls.PUSH_PRIORITY,
            "db_path": cls.DB_PATH,
        }
