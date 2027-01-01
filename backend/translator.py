"""Multi-tier automatic Chinese translator with SQLite caching.

Priority order:
1. Local SQLite translation_cache (instant, 0 network calls)
2. Gemini / DeepSeek batch AI translation (journalistic quality when API key is set)
3. Free Google clients5 batch GET endpoint (no API key needed, supports auto EN/JA/DE/FR/ES/AR -> zh-CN)
4. Free fallback endpoints (translate.googleapis.com / MyMemory)
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import time
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

from .ai_engine import AIEngine
from .storage import FeedItem

logger = logging.getLogger("omni.translator")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

LANG_LABELS: Dict[str, str] = {
    "en": "英译中",
    "ja": "日译中",
    "de": "德译中",
    "fr": "法译中",
    "es": "西译中",
    "ko": "韩译中",
    "ru": "俄译中",
    "ar": "阿译中",
    "auto": "外译中",
}

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_KANA_RE = re.compile(r"[\u3040-\u30ff]")


def needs_translation(text: str, hint_lang: str = "auto") -> bool:
    """Return True if text is non-Chinese (e.g. English, Japanese with kana, German, French)."""
    if not text or not text.strip():
        return False
    if hint_lang == "zh":
        return False
    if hint_lang == "ja" or _KANA_RE.search(text):
        return True
    non_space = re.sub(r"\s+", "", text)
    if not non_space:
        return False
    cjk_count = len(_CJK_RE.findall(non_space))
    # If >= 28% Han characters and no Japanese kana, treat as already Chinese
    return (cjk_count / len(non_space)) < 0.28


def _hash_text(text: str) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:20]


class AutoTranslator:
    def __init__(self, conn: sqlite3.Connection, ai_engine: Optional[AIEngine] = None):
        self.conn = conn
        self.ai = ai_engine
        self._init_cache_table()

    def _init_cache_table(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS translation_cache (
                hash TEXT PRIMARY KEY,
                src_lang TEXT DEFAULT 'auto',
                zh_text TEXT NOT NULL,
                created_at REAL NOT NULL
            )
            """
        )
        self.conn.commit()

    def _cache_get(self, text: str) -> Optional[Tuple[str, str]]:
        row = self.conn.execute(
            "SELECT zh_text, src_lang FROM translation_cache WHERE hash = ?",
            (_hash_text(text),),
        ).fetchone()
        if row:
            return str(row["zh_text"]), str(row["src_lang"] or "auto")
        return None

    def _cache_put(self, text: str, zh_text: str, src_lang: str = "auto") -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO translation_cache (hash, src_lang, zh_text, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (_hash_text(text), src_lang, zh_text, time.time()),
        )
        self.conn.commit()

    # ---------------- Tier 2: AI Batch Translation (Gemini -> DeepSeek) ----------------
    def _ai_translate_batch(self, items_map: Dict[str, str]) -> Dict[str, Tuple[str, str]]:
        if not self.ai or not self.ai.is_enabled or not items_map:
            return {}
        prompt = (
            "请将以下多语种全球新闻标题和摘要准确、自然、专业地翻译为简体中文（新闻编译风格，保留专有名词与数字准确）。\n"
            "严格输出 JSON：{\"translations\": {\"key\": {\"zh\": \"中文译文\", \"lang\": \"en|ja|de|fr|auto\"}}}\n\n"
            f"待翻译文本：\n{json.dumps(items_map, ensure_ascii=False)}"
        )
        data = self.ai._generate_json(prompt, temperature=0.15, max_tokens=3200)
        if not data:
            return {}
        out: Dict[str, Tuple[str, str]] = {}
        trans = data.get("translations") or {}
        if isinstance(trans, dict):
            for k, v in trans.items():
                if isinstance(v, dict) and v.get("zh"):
                    out[k] = (str(v["zh"]).strip(), str(v.get("lang") or "auto"))
                elif isinstance(v, str) and v.strip():
                    out[k] = (v.strip(), "auto")
        return out

    # ---------------- Tier 3: Free Google clients5 GET batching ----------------
    def _google_c5_translate_single(self, text: str, src_lang: str = "auto") -> Optional[Tuple[str, str]]:
        sl = src_lang if src_lang in ("en", "ja", "de", "fr", "es", "ko", "ru", "ar") else "auto"
        q = urllib.parse.quote(text[:1500])
        url = f"https://clients5.google.com/translate_a/t?client=dict-chrome-ex&sl={sl}&tl=zh-CN&q={q}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            # Response format: [["translated", "detected_lang"]] or ["translated"]
            if isinstance(data, list) and data:
                first = data[0]
                if isinstance(first, list) and first:
                    zh = str(first[0]).strip()
                    det = str(first[1]) if len(first) > 1 and first[1] else sl
                    return zh, det
                if isinstance(first, str):
                    return first.strip(), sl
        except Exception as exc:
            logger.debug("clients5 translate error: %s", exc)
        return None

    def _google_gtx_translate_single(self, text: str, src_lang: str = "auto") -> Optional[Tuple[str, str]]:
        sl = src_lang if src_lang in ("en", "ja", "de", "fr", "es", "ko", "ru", "ar") else "auto"
        q = urllib.parse.quote(text[:1500])
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl={sl}&tl=zh-CN&dt=t&q={q}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list) and data and isinstance(data[0], list):
                zh = "".join(str(seg[0]) for seg in data[0] if seg and seg[0]).strip()
                det = str(data[2]) if len(data) > 2 and isinstance(data[2], str) else sl
                if zh:
                    return zh, det
        except Exception:
            pass
        return None

    def _free_translate_batch(
        self, pairs: List[Tuple[str, str, str]]
    ) -> Dict[str, Tuple[str, str]]:
        """Translate (key, text, hint_lang) in safe newline-delimited chunks via free GET API."""
        results: Dict[str, Tuple[str, str]] = {}
        if not pairs:
            return results

        # Group by hint_lang so mixed JA/EN never confuses auto-detection
        by_lang: Dict[str, List[Tuple[str, str]]] = {}
        for key, text, lang in pairs:
            clean = re.sub(r"\s+", " ", text).strip()[:320]
            if clean:
                by_lang.setdefault(lang or "auto", []).append((key, clean))

        for lang, entries in by_lang.items():
            # Pack into chunks <= 950 chars (~5-8 items per single HTTP request)
            chunks: List[List[Tuple[str, str]]] = []
            cur: List[Tuple[str, str]] = []
            cur_len = 0
            for key, text in entries:
                piece_len = len(text) + 12
                if cur and (cur_len + piece_len > 950 or len(cur) >= 6):
                    chunks.append(cur)
                    cur = []
                    cur_len = 0
                cur.append((key, text))
                cur_len += piece_len
            if cur:
                chunks.append(cur)

            for chunk in chunks:
                # Use numbered prefix markers that Google Translate reliably preserves per line
                joined = "\n".join(f"[{idx}] {text}" for idx, (_, text) in enumerate(chunk))
                res = self._google_c5_translate_single(joined, src_lang=lang)
                if not res:
                    res = self._google_gtx_translate_single(joined, src_lang=lang)

                if res:
                    zh_block, det_lang = res
                    lines = [ln.strip() for ln in zh_block.splitlines() if ln.strip()]
                    parsed_any = False
                    for ln in lines:
                        m = re.match(r"^[\[【\(]\s*(\d+)\s*[\]】\)]\s*(.+)$", ln)
                        if m:
                            idx = int(m.group(1))
                            if 0 <= idx < len(chunk):
                                key = chunk[idx][0]
                                results[key] = (m.group(2).strip(), det_lang if lang == "auto" else lang)
                                parsed_any = True
                    # Positional fallback if line count matches exactly
                    if not parsed_any and len(lines) == len(chunk):
                        for (key, _), ln in zip(chunk, lines):
                            results[key] = (re.sub(r"^[\[【\(]?\d+[\]】\)\.\s]*", "", ln).strip(), det_lang if lang == "auto" else lang)

                # Retry any missed item individually
                for key, text in chunk:
                    if key not in results:
                        single = self._google_c5_translate_single(text, src_lang=lang)
                        if single:
                            results[key] = (single[0], single[1] if lang == "auto" else lang)
                time.sleep(0.15)
        return results

    def translate_items(self, items: List[FeedItem]) -> int:
        """Translate all non-Chinese items in-place to Simplified Chinese, preserving originals."""
        to_translate_ai: Dict[str, str] = {}
        to_translate_free: List[Tuple[str, str, str]] = []
        pending_map: Dict[str, Tuple[FeedItem, str, str]] = {}  # key -> (item, field_name, orig_text)

        cache_hits = 0
        for item in items:
            lang = item.original_lang or "auto"
            t_needed = needs_translation(item.title, lang)
            s_needed = needs_translation(item.summary, lang) and item.summary.strip() != item.title.strip()
            if not t_needed and not s_needed:
                continue

            if t_needed:
                if not item.original_title:
                    item.original_title = item.title
                cached = self._cache_get(item.title)
                if cached:
                    item.title = cached[0]
                    if lang == "auto":
                        item.original_lang = cached[1]
                    cache_hits += 1
                else:
                    k = f"{item.id}:t"
                    pending_map[k] = (item, "title", item.title)
                    to_translate_ai[k] = item.title[:220]
                    to_translate_free.append((k, item.title[:220], lang))

            if s_needed:
                cached = self._cache_get(item.summary)
                if cached:
                    item.summary = cached[0]
                    item.content = f"{cached[0]}\n\n【外文原文】\n{item.original_title or ''}\n{item.content[:420]}"
                    cache_hits += 1
                else:
                    k = f"{item.id}:s"
                    pending_map[k] = (item, "summary", item.summary)
                    to_translate_ai[k] = item.summary[:280]
                    to_translate_free.append((k, item.summary[:280], lang))

        translated: Dict[str, Tuple[str, str]] = {}

        # Tier 2: AI translation in batches of 16 keys when Gemini/DeepSeek is configured
        if self.ai and self.ai.is_enabled and to_translate_ai:
            keys = list(to_translate_ai.keys())
            for i in range(0, len(keys), 16):
                batch_keys = keys[i : i + 16]
                batch_dict = {k: to_translate_ai[k] for k in batch_keys}
                translated.update(self._ai_translate_batch(batch_dict))

        # Tier 3: Free GET translator for any remaining keys (or when no AI key is configured)
        remaining = [(k, txt, lng) for k, txt, lng in to_translate_free if k not in translated]
        if remaining:
            translated.update(self._free_translate_batch(remaining))

        applied = 0
        touched_items: Dict[str, FeedItem] = {}
        for k, (zh_text, det_lang) in translated.items():
            if not zh_text or k not in pending_map:
                continue
            item, field_name, orig_text = pending_map[k]
            self._cache_put(orig_text, zh_text, det_lang)
            if item.original_lang in ("", "auto"):
                item.original_lang = det_lang
            if field_name == "title":
                item.title = zh_text
            elif field_name == "summary":
                item.summary = zh_text
                item.content = (
                    f"{zh_text}\n\n"
                    f"—— 原文对照 ({LANG_LABELS.get(item.original_lang, '外译中')}) ——\n"
                    f"{item.original_title}\n{orig_text}"
                )
            touched_items[item.id] = item
            applied += 1

        # Ensure title-only translated items also sync summary/content and tag
        for item in items:
            if item.original_title:
                if item.summary == item.original_title or needs_translation(item.summary, item.original_lang):
                    item.summary = item.title
                    item.content = (
                        f"{item.title}\n\n"
                        f"—— 原文对照 ({LANG_LABELS.get(item.original_lang, '外译中')}) ——\n"
                        f"{item.original_title}"
                    )
                label = LANG_LABELS.get(item.original_lang, "外译中")
                if label not in item.tags:
                    item.tags = [label, *item.tags][:4]

        logger.info(
            "Auto-translation complete: %d newly translated, %d cache hits (%d pending)",
            applied,
            cache_hits,
            len(pending_map),
        )
        return applied + cache_hits
