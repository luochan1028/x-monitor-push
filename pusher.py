"""
微信推送模块 - 支持 Server酱、WxPusher、PushPlus

支持优先级推送：
- 🔴 高优先级：红色醒目样式
- 🟡 中优先级：普通样式
"""
import logging
from datetime import datetime

import httpx
from jinja2 import Template

from config import Config
from poller import TweetItem, USERNAME_MAP
from analyzer import AnalysisResult

logger = logging.getLogger(__name__)


# ==================== 消息模板 ====================

# Server酱 / PushPlus 通用 Markdown 模板
MARKDOWN_TEMPLATE = Template("""## {{ level_icon }} {{ category_label }}监控提醒

**{{ display_name }}** (@{{ tweet.username }}) 发布了新帖文

### 🇺🇸 英文原文
> {{ tweet.title }}

{% if show_translation %}
### 🇨🇳 中文翻译
> {{ translated_title }}
{% endif %}

{% if show_summary_translation %}

> {{ translated_summary }}
{% endif %}

---

{% if result.analysis %}
### 📊 投资信号分析

{{ result.analysis }}

{% endif %}
{% if result.sectors %}
🎯 **影响板块**: {{ result.sectors | join(', ') }}
{% endif %}
📅 **发布时间**: {{ tweet.published }}
🔗 **原文链接**: [点击查看]({{ tweet.link }})
{% if tweet.original_url %}
🔗 **Truth Social**: [查看原文]({{ tweet.original_url }})
{% endif %}

---
⏰ 推送时间: {{ push_time }}
🤖 x-monitor-push
""")


# WxPusher HTML 模板 — 支持优先级差异化
WXPUSHER_TEMPLATE = Template("""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body { 
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            background: #f0f2f5; 
            padding: 16px;
        }
        .card {
            background: #fff;
            border-radius: 12px;
            overflow: hidden;
            box-shadow: 0 2px 12px rgba(0,0,0,0.08);
            max-width: 100%;
        }
        /* 高优先级红色渐变头部 */
        .card-header {
            background: linear-gradient(135deg, {% if result.impact_level == 'high' %}#8B0000 0%, #B22222 50%, #DC143C 100%{% else %}#1a1a2e 0%, #16213e 100%{% endif %});
            color: #fff;
            padding: 16px 20px;
            display: flex;
            align-items: center;
            gap: 12px;
        }
        .avatar {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: rgba(255,255,255,0.2);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
        }
        .user-info h3 { font-size: 15px; font-weight: 600; }
        .user-info p { font-size: 12px; opacity: 0.8; margin-top: 2px; }
        /* 优先级标签 */
        .priority-tag {
            margin-left: auto;
            padding: 3px 10px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
            background: {% if result.impact_level == 'high' %}rgba(255,255,255,0.3){% else %}rgba(255,255,255,0.15){% endif %};
        }
        .card-body { padding: 16px 20px; }
        .tweet-text {
            font-size: 15px;
            line-height: 1.6;
            color: #1a1a1a;
            word-break: break-word;
        }
        .original-label {
            font-size: 12px;
            color: #999;
            margin-bottom: 4px;
        }
        .translation-box {
            margin-top: 12px;
            padding: 10px 14px;
            background: #fff8e1;
            border-radius: 6px;
            border-left: 4px solid #ff9800;
            font-size: 14px;
            line-height: 1.6;
            color: #333;
        }
        .translation-label {
            font-size: 12px;
            color: #ff9800;
            margin-bottom: 4px;
        }
        /* 高优先级红色分析框 / 中优先级灰色 */
        .analysis-box {
            margin-top: 16px;
            background: {% if result.impact_level == 'high' %}#fff5f5{% else %}#f8f9fa{% endif %};
            border-radius: 8px;
            padding: 14px 16px;
            border-left: 4px solid {% if result.impact_level == 'high' %}#DC143C{% else %}#e94560{% endif %};
        }
        .analysis-box h4 {
            font-size: 14px;
            color: {% if result.impact_level == 'high' %}#DC143C{% else %}#e94560{% endif %};
            margin-bottom: 8px;
        }
        .analysis-box p, .analysis-box div {
            font-size: 13px;
            line-height: 1.5;
            color: #333;
        }
        /* 板块标签 */
        .sector-tags {
            margin-top: 12px;
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
        }
        .sector-tag {
            padding: 2px 8px;
            background: #e8f4f8;
            color: #0277bd;
            border-radius: 4px;
            font-size: 12px;
        }
        .meta-row {
            margin-top: 16px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 12px;
            color: #999;
        }
        .link-btn {
            display: inline-block;
            padding: 4px 12px;
            background: {% if result.impact_level == 'high' %}#DC143C{% else %}#1a1a2e{% endif %};
            color: #fff;
            text-decoration: none;
            border-radius: 4px;
            font-size: 12px;
        }
        .footer {
            margin-top: 16px;
            padding-top: 12px;
            border-top: 1px solid #eee;
            text-align: center;
            font-size: 11px;
            color: #bbb;
        }
    </style>
</head>
<body>
    <div class="card">
        <div class="card-header">
            <div class="avatar">{{ result.level_icon }}</div>
            <div class="user-info">
                <h3>{{ display_name }}</h3>
                <p>@{{ tweet.username }} · {{ tweet.published }}</p>
            </div>
            <div class="priority-tag">{{ result.level_icon }} {% if result.impact_level == 'high' %}重大{% else %}关注{% endif %}</div>
        </div>
        <div class="card-body">
            <div class="original-label">🇺🇸 英文原文</div>
            <div class="tweet-text">{{ tweet.title }}</div>
            {% if show_translation %}
            <div class="translation-box">
                <div class="translation-label">🇨🇳 中文翻译</div>
                {{ translated_title }}
            </div>
            {% endif %}
            {% if show_summary_translation %}
            <div class="translation-box">
                <div class="translation-label">🇨🇳 摘要翻译</div>
                {{ translated_summary }}
            </div>
            {% endif %}
            {% if result.analysis %}
            <div class="analysis-box">
                <h4>{{ result.level_icon }} {{ result.category }} · {{ result.direction_icon }}</h4>
                <div>{{ result.analysis }}</div>
            </div>
            {% endif %}
            {% if result.sectors %}
            <div class="sector-tags">
                {% for sector in result.sectors %}
                <span class="sector-tag">{{ sector }}</span>
                {% endfor %}
            </div>
            {% endif %}
            <div class="meta-row">
                <span>{{ push_time }}</span>
                <a class="link-btn" href="{{ tweet.link }}">查看原文 →</a>
            </div>
        </div>
        <div class="footer">🤖 x-monitor-push</div>
    </div>
</body>
</html>
""")


# ==================== 推送通道实现 ====================

def _get_client() -> httpx.Client:
    """获取带代理的httpx Client"""
    kwargs = {"timeout": 15}
    if Config.PROXY_URL:
        kwargs["proxy"] = Config.PROXY_URL
    return httpx.Client(**kwargs)


def push_via_serverchan(title: str, desp: str) -> bool:
    """通过Server酱推送消息"""
    if not Config.SERVERCHAN_KEY:
        logger.error("❌ Server酱 SendKey 未配置")
        return False

    url = f"https://sctapi.ftqq.com/{Config.SERVERCHAN_KEY}.send"
    payload = {"title": title, "desp": desp}

    try:
        with _get_client() as client:
            resp = client.post(url, data=payload)
            result = resp.json()

            if result.get("code") == 0:
                logger.info("✅ Server酱推送成功")
                return True
            else:
                logger.error(f"❌ Server酱推送失败: {result.get('message', '未知错误')}")
                return False
    except Exception as e:
        logger.error(f"❌ Server酱推送异常: {e}")
        return False


def push_via_wxpusher(title: str, content: str, content_type: int = 1) -> bool:
    """通过WxPusher推送消息"""
    if not Config.WXPUSHER_TOKEN or not Config.WXPUSHER_UID:
        logger.error("❌ WxPusher Token或UID未配置")
        return False

    url = "https://wxpusher.zjiecode.com/api/send/message"
    payload = {
        "appToken": Config.WXPUSHER_TOKEN,
        "content": content,
        "summary": title,
        "contentType": content_type,
        "uids": [Config.WXPUSHER_UID],
    }

    try:
        with _get_client() as client:
            resp = client.post(url, json=payload)
            result = resp.json()

            if result.get("code") == 1000:
                logger.info("✅ WxPusher推送成功")
                return True
            else:
                logger.error(f"❌ WxPusher推送失败: {result.get('msg', '未知错误')}")
                return False
    except Exception as e:
        logger.error(f"❌ WxPusher推送异常: {e}")
        return False


def push_via_pushplus(title: str, content: str, template: str = "markdown") -> bool:
    """通过PushPlus推送消息"""
    if not Config.PUSHPLUS_TOKEN:
        logger.error("❌ PushPlus Token 未配置")
        return False

    url = "https://www.pushplus.plus/send"
    payload = {
        "token": Config.PUSHPLUS_TOKEN,
        "title": title,
        "content": content,
        "template": template,
    }

    try:
        with _get_client() as client:
            resp = client.post(url, json=payload)
            result = resp.json()

            if result.get("code") == 200:
                logger.info("✅ PushPlus推送成功")
                return True
            else:
                logger.error(f"❌ PushPlus推送失败: {result.get('msg', '未知错误')}")
                return False
    except Exception as e:
        logger.error(f"❌ PushPlus推送异常: {e}")
        return False


# ==================== 统一推送入口 ====================

def push_tweet(tweet: TweetItem, result: AnalysisResult | str = "", **kwargs) -> bool:
    """
    推送单条推文到微信

    Args:
        tweet: 推文数据
        result: AnalysisResult 对象或分析文本字符串（兼容旧接口）

    Returns:
        推送是否成功
    """
    push_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 获取显示名：真实姓名（如果有映射）
    display_name = USERNAME_MAP.get(tweet.username.lower(), f"@{tweet.username}")

    # 兼容旧接口：如果传入 str，转为 AnalysisResult
    if isinstance(result, str):
        result = AnalysisResult(
            impact_level="high" if any(k in result for k in ["重大", "🔴"]) else
                        "medium" if any(k in result for k in ["中等", "🟡"]) else "low",
            direction="neutral",
            analysis=result,
        )

    # 翻译标题和摘要
    translated_title = ""
    translated_summary = ""
    if Config.TRANSLATE:
        from translator import translate_text
        translated_title = translate_text(tweet.title)
        if tweet.summary:
            translated_summary = translate_text(tweet.summary)
        logger.info(f"🌐 翻译完成: {translated_title[:50]}...")

    # 关键：翻译结果和原文相同时也必须显示（中英文都要展示）
    # 只有翻译确实为空时才不显示
    show_translation = bool(translated_title) and translated_title != tweet.title
    show_summary_translation = bool(translated_summary) and translated_summary != tweet.summary

    # 推送标题 — 优先显示中文翻译
    display_title = translated_title if show_translation else tweet.title
    title_prefix = result.level_icon
    category_label = f"[{result.category}]" if result.category else ""
    push_title = f"{title_prefix} {category_label}{display_name}: {display_title[:50]}"

    # 模板变量 — 始终传递原文和翻译
    template_vars = {
        "tweet": tweet,
        "result": result,
        "push_time": push_time,
        "display_name": display_name,
        "translated_title": translated_title if show_translation else "",
        "translated_summary": translated_summary if show_summary_translation else "",
        "show_translation": show_translation,
        "show_summary_translation": show_summary_translation,
        "level_icon": result.level_icon,
        "category_label": category_label,
    }

    if Config.PUSH_TYPE == "serverchan":
        content = MARKDOWN_TEMPLATE.render(**template_vars)
        return push_via_serverchan(push_title, content)

    elif Config.PUSH_TYPE == "wxpusher":
        content = WXPUSHER_TEMPLATE.render(**template_vars)
        return push_via_wxpusher(push_title, content, content_type=1)

    elif Config.PUSH_TYPE == "pushplus":
        content = MARKDOWN_TEMPLATE.render(**template_vars)
        return push_via_pushplus(push_title, content, template="markdown")

    else:
        logger.error(f"❌ 未知的推送方式: {Config.PUSH_TYPE}")
        return False


def push_summary(tweets_count: int, new_count: int, users_status: dict) -> bool:
    """
    推送每日/定期摘要
    """
    push_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    title = f"📊 X监控日报 - 发现 {new_count} 条新推文"

    status_lines = [f"- @{u}: {c} 条新推文" for u, c in users_status.items()]
    content = f"""## 📊 X账号监控 - 轮询摘要

- **本轮拉取**: {tweets_count} 条
- **新发现**: {new_count} 条

### 各账号状态
{chr(10).join(status_lines)}

---
⏰ {push_time}
🤖 x-monitor-push"""

    if Config.PUSH_TYPE == "serverchan":
        return push_via_serverchan(title, content)
    elif Config.PUSH_TYPE == "wxpusher":
        html = f"<div style='font-family:sans-serif;padding:16px;'>{content}</div>"
        return push_via_wxpusher(title, html, content_type=1)
    elif Config.PUSH_TYPE == "pushplus":
        return push_via_pushplus(title, content, template="markdown")
    return False
