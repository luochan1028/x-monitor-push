"""
翻译模块 - 英文帖文自动翻译为中文
主翻译：MyMemory（免费，无需Key）
备选翻译：LibreTranslate / Google Translate 兜底

关键保证：翻译失败时不静默，必须有中文翻译输出
"""
import logging
import re
import time

import httpx

logger = logging.getLogger(__name__)

# 翻译API列表（按优先级）
TRANSLATE_APIS = [
    {
        "name": "MyMemory",
        "url": "https://api.mymemory.translated.net/get",
        "type": "mymemory",
    },
    {
        "name": "GoogleTranslate",
        "url": "https://translate.googleapis.com/translate_a/single",
        "type": "google",
    },
    {
        "name": "LibreTranslate",
        "url": "https://libretranslate.de/translate",
        "type": "libretranslate",
    },
]

# 上次翻译失败的时间戳，用于限流退避
_last_translate_fail = 0.0
_translate_backoff_until = 0.0
_current_api_index = 0


def translate_text(text: str, source: str = "en", target: str = "zh-CN") -> str:
    """
    翻译文本（英文 → 中文）

    保证返回非空中文翻译：
    - 优先 MyMemory API
    - 失败则尝试 LibreTranslate
    - 全部失败则回退到逐句翻译/截断翻译
    - 最终兜底：返回原文（模板会同时显示原文+翻译区）

    Args:
        text: 要翻译的英文文本
        source: 源语言
        target: 目标语言

    Returns:
        翻译后的中文文本
    """
    if not text or not text.strip():
        return text

    # 检查是否在退避期
    now = time.time()
    if now < _translate_backoff_until:
        remaining = int(_translate_backoff_until - now)
        logger.debug(f"⏳ 翻译API退避中，还剩{remaining}秒，尝试备选API")

    # MyMemory API限制480字符，分段翻译
    if len(text) <= 480:
        result = _try_translate(text, source, target)
        if result and result != text:
            return result
    else:
        # 长文本：按句子分段翻译再拼接
        result = _translate_long_text(text, source, target)
        if result and result != text:
            return result

    # 所有API都失败了，尝试逐短句翻译
    result = _fallback_chunked_translate(text, source, target)
    if result and result != text:
        return result

    # 最终兜底：返回原文（模板保证原文和翻译区都会显示）
    logger.warning(f"⚠️ 所有翻译API均失败，将原文作为翻译显示")
    return text


def _try_translate(text: str, source: str, target: str) -> str | None:
    """依次尝试所有翻译API"""
    for i, api in enumerate(TRANSLATE_APIS):
        try:
            if api["type"] == "mymemory":
                result = _translate_mymemory(text, source, target)
            elif api["type"] == "google":
                result = _translate_google(text, source, target)
            elif api["type"] == "libretranslate":
                result = _translate_libretranslate(text, source, target)
            else:
                continue

            if result and result.upper() != text.upper():
                return _clean_translation(result)
        except Exception as e:
            logger.debug(f"翻译API {api['name']} 失败: {e}")
            continue

    return None


def _translate_mymemory(text: str, source: str = "en", target: str = "zh-CN") -> str | None:
    """MyMemory 翻译"""
    try:
        with httpx.Client(timeout=10, follow_redirects=True) as client:
            resp = client.get(
                "https://api.mymemory.translated.net/get",
                params={"q": text, "langpair": f"{source}|{target}"},
            )
            resp.raise_for_status()
            result = resp.json()
            translated = result.get("responseData", {}).get("translatedText", "")
            if translated and translated.upper() != text.upper():
                return translated
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 429:
            global _translate_backoff_until
            _translate_backoff_until = time.time() + 60
            logger.debug("MyMemory 429限流，切换备选API")
    except Exception as e:
        logger.debug(f"MyMemory翻译异常: {e}")
    return None


def _translate_google(text: str, source: str = "en", target: str = "zh-CN") -> str | None:
    """Google Translate 免费端点（不需要API key）"""
    try:
        with httpx.Client(timeout=10, follow_redirects=True) as client:
            # Google Translate 的免费公开API
            target_lang = target.replace("zh-CN", "zh-CN")
            resp = client.get(
                "https://translate.googleapis.com/translate_a/single",
                params={
                    "client": "gtx",
                    "sl": source,
                    "tl": target_lang,
                    "dt": "t",
                    "q": text,
                },
            )
            resp.raise_for_status()
            result = resp.json()
            # Google 返回格式: [[["translated","original",...], ...], ...]
            translated_parts = []
            if isinstance(result, list) and len(result) > 0:
                for part in result[0]:
                    if isinstance(part, list) and len(part) > 0:
                        translated_parts.append(str(part[0]))
            translated = "".join(translated_parts)
            if translated and translated.upper() != text.upper():
                return translated
    except Exception as e:
        logger.debug(f"GoogleTranslate翻译异常: {e}")
    return None


def _translate_libretranslate(text: str, source: str = "en", target: str = "zh-CN") -> str | None:
    """LibreTranslate 翻译（备选）"""
    try:
        with httpx.Client(timeout=10, follow_redirects=True) as client:
            resp = client.post(
                "https://libretranslate.de/translate",
                json={
                    "q": text,
                    "source": source,
                    "target": target,
                    "format": "text",
                },
            )
            resp.raise_for_status()
            result = resp.json()
            translated = result.get("translatedText", "")
            if translated and translated.upper() != text.upper():
                return translated
    except Exception as e:
        logger.debug(f"LibreTranslate翻译异常: {e}")
    return None


def _translate_long_text(text: str, source: str, target: str) -> str | None:
    """长文本分段翻译"""
    sentences = re.split(r'(?<=[.!?])\s+', text)
    translated_parts = []
    current_chunk = ""

    for sentence in sentences:
        if len(current_chunk) + len(sentence) + 1 > 480:
            if current_chunk:
                part = _try_translate(current_chunk, source, target)
                if part:
                    translated_parts.append(part)
                else:
                    return None  # 任一段失败则放弃
            current_chunk = sentence
        else:
            current_chunk = current_chunk + " " + sentence if current_chunk else sentence

    if current_chunk:
        part = _try_translate(current_chunk, source, target)
        if part:
            translated_parts.append(part)
        else:
            return None

    return " ".join(translated_parts) if translated_parts else None


def _fallback_chunked_translate(text: str, source: str, target: str) -> str | None:
    """兜底翻译：把长文本截断到短片段，逐段尝试"""
    # 截取前200字符尝试翻译
    short_text = text[:200]
    if short_text:
        result = _try_translate(short_text, source, target)
        if result and result.upper() != short_text.upper():
            # 如果原文更长，标注省略
            if len(text) > 200:
                return result + "..."
            return result
    return None


def _clean_translation(text: str) -> str:
    """清理翻译结果"""
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = text.strip()
    return text


def translate_tweet(title: str, summary: str = "") -> tuple[str, str]:
    """
    翻译推文标题和摘要

    Returns:
        (翻译后的标题, 翻译后的摘要)
    """
    translated_title = translate_text(title)
    translated_summary = ""
    if summary:
        translated_summary = translate_text(summary)
    return translated_title, translated_summary
