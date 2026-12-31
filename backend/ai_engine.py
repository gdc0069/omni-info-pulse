"""AI enrichment engine: Gemini primary -> DeepSeek automatic failover -> graceful offline fallback."""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from .categories import CATEGORY_BY_SLUG
from .config import CST, Config
from .scrapers import get_current_solar_term
from .storage import FeedItem

logger = logging.getLogger("omni.ai")


class AIEngine:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.last_provider = "rules-only"

    @property
    def is_enabled(self) -> bool:
        return bool(self.cfg.gemini_api_key or self.cfg.deepseek_api_key)

    def _call_gemini(self, prompt: str, temperature: float = 0.4, max_tokens: int = 2048) -> str:
        url = (
            f"{self.cfg.gemini_base_url}/v1beta/models/"
            f"{self.cfg.gemini_model}:generateContent?key={self.cfg.gemini_api_key}"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=35) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
        text = "".join(str(p.get("text") or "") for p in parts).strip()
        if not text:
            raise RuntimeError("Gemini returned empty response")
        self.last_provider = f"gemini:{self.cfg.gemini_model}"
        return text

    def _call_deepseek(self, prompt: str, temperature: float = 0.4, max_tokens: int = 2048) -> str:
        url = f"{self.cfg.deepseek_base_url}/chat/completions"
        payload = {
            "model": self.cfg.deepseek_model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是严谨高效的中文信息情报与知识提炼专家，必须严格输出合法 JSON。",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.cfg.deepseek_api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=35) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        choices = data.get("choices") or []
        text = ((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""
        if not text:
            raise RuntimeError("DeepSeek returned empty response")
        self.last_provider = f"deepseek:{self.cfg.deepseek_model}"
        return text

    def _generate_json(self, prompt: str, temperature: float = 0.4, max_tokens: int = 2400) -> Optional[Dict[str, Any]]:
        if not self.is_enabled:
            self.last_provider = "rules-only"
            return None

        raw = ""
        # Strictly prefer Gemini first, seamless failover to DeepSeek
        if self.cfg.gemini_api_key:
            try:
                raw = self._call_gemini(prompt, temperature=temperature, max_tokens=max_tokens)
            except Exception as exc:
                logger.warning("Gemini failed (%s), attempting DeepSeek failover...", exc)
                raw = ""

        if not raw and self.cfg.deepseek_api_key:
            try:
                raw = self._call_deepseek(prompt, temperature=temperature, max_tokens=max_tokens)
            except Exception as exc:
                logger.warning("DeepSeek failed (%s), falling back to rules/knowledge bank.", exc)
                return None

        if not raw:
            return None

        # Strip markdown fences if model wrapped JSON
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.S)
        try:
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else {"items": parsed}
        except Exception as exc:
            logger.warning("Failed to parse AI JSON output: %s", exc)
            return None

    def enrich_live_news(self, items: List[FeedItem], max_items: int = 12) -> None:
        """Use AI to refine P0/P1/P2 urgency and add concise '核心干货与影响' insights."""
        if not self.is_enabled or not items:
            return

        # Prioritize fresh high-signal candidates to keep token usage minimal
        candidates = sorted(items, key=lambda x: (x.priority, x.published_at))[:max_items]
        compact = [
            {
                "id": it.id,
                "category": it.category,
                "source": it.source,
                "title": it.title,
                "summary": it.summary[:160],
                "current_priority": it.priority,
            }
            for it in candidates
        ]
        prompt = (
            "以下是刚刚抓取的最新中文实时新闻/政策/财经快讯。请评估每条的真实重大程度，并写一句极简干货洞察。\n"
            "评级标准：\n"
            "- priority=0：极少数真正重大的突发事件/重磅国家级政策/央行降准降息/重大灾害安全预警（值得立即弹窗打断用户）。\n"
            "- priority=1：重要必读的政经/科技/民生要闻。\n"
            "- priority=2：一般资讯或常规播报。\n"
            "返回严格 JSON：{\"results\": [{\"id\": \"...\", \"priority\": 0|1|2, \"insight\": \"不超过65字的核心要点/底层逻辑/对普通人的影响\"}]}\n\n"
            f"输入列表：\n{json.dumps(compact, ensure_ascii=False)}"
        )
        data = self._generate_json(prompt, temperature=0.2, max_tokens=2000)
        if not data:
            return
        by_id = {it.id: it for it in candidates}
        for row in data.get("results") or []:
            iid = str(row.get("id") or "")
            if iid not in by_id:
                continue
            it = by_id[iid]
            try:
                p = int(row.get("priority", it.priority))
                if p in (0, 1, 2):
                    it.priority = p
            except (TypeError, ValueError):
                pass
            insight = str(row.get("insight") or "").strip()
            if insight:
                it.ai_insight = insight[:160]

    def generate_knowledge_cards(
        self, slugs: List[str], now: datetime | None = None
    ) -> List[FeedItem]:
        """Generate fresh, non-repetitive daily knowledge cards for the given categories via AI."""
        if not self.is_enabled or not slugs:
            return []

        now = now or datetime.now(CST)
        date_str = now.strftime("%Y-%m-%d")
        weekday = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()]
        solar_term, solar_tip = get_current_solar_term(now)

        specs = []
        for slug in slugs:
            c = CATEGORY_BY_SLUG.get(slug)
            if not c:
                continue
            specs.append(f"- {c.slug}（{c.num}. {c.name}）：{c.ai_focus}")

        prompt = (
            f"今天是 {date_str}（{weekday}），当前节气：{solar_term}（{solar_tip}）。\n"
            "请为以下每个分类各创作 1 张高质量、干货密度高、手机端 1 分钟可读完的每日精选知识卡片。\n"
            "要求：\n"
            "1. 拒绝空泛鸡汤和陈词滥调，必须给出具体原理、经典出处或可立即执行的步骤/案例。\n"
            "2. 心理学与教育学知识、英语知识面向「通用经典教材与日常实用提升」（非纯应试死记硬背）。\n"
            "3. 中医养生卡片须结合当前节气，并在文末简短注明非医疗诊断替代。\n"
            "4. 严格输出 JSON：{\"cards\": [{\"category\": \"slug\", \"title\": \"简明吸睛标题(<=32字)\", "
            "\"summary\": \"一句话核心摘要(<=65字)\", \"content\": \"结构化正文(200-380字，使用换行与条目)\", "
            "\"tags\": [\"标签1\", \"标签2\"]}]}\n\n"
            "待生成分类：\n" + "\n".join(specs)
        )
        data = self._generate_json(prompt, temperature=0.7, max_tokens=3600)
        if not data:
            return []

        iso_now = now.isoformat(timespec="seconds")
        cards: List[FeedItem] = []
        for row in data.get("cards") or []:
            slug = str(row.get("category") or "").strip()
            if slug not in CATEGORY_BY_SLUG:
                continue
            title = str(row.get("title") or "").strip()
            content = str(row.get("content") or "").strip()
            if not title or not content:
                continue
            summary = str(row.get("summary") or content[:65]).strip()
            tags = [str(t).strip() for t in (row.get("tags") or []) if str(t).strip()][:4]
            cards.append(
                FeedItem(
                    id=FeedItem.make_id(slug, f"ai|{date_str}|{title}", ""),
                    category=slug,
                    title=title,
                    summary=summary[:180],
                    content=content,
                    source=f"AI 每日精编 ({self.last_provider})",
                    url="",
                    published_at=iso_now,
                    fetched_at=iso_now,
                    priority=2,
                    tags=tags or ["AI精编"],
                )
            )
        return cards
