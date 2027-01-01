"""Main CLI pipeline for Omni Info Pulse (--mode breaking|morning|noon|evening|all|test-push)."""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from typing import List

from .ai_engine import AIEngine
from .categories import KNOWLEDGE_SLUGS, SLOT_CATEGORIES
from .config import CST, Config
from .knowledge_bank import build_daily_knowledge_items
from .notifier import PushNotifier
from .scrapers import collect_live_news, get_current_solar_term
from .storage import FeedItem, Storage
from .translator import AutoTranslator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("omni.pipeline")

SLOT_LABELS = {
    "morning": "早间要闻·政经·节气养生·英语逻辑",
    "noon": "午间干货·技能·生活·商科科普·心理教育",
    "evening": "晚间精读·人情规则·表达情绪·优美文字·记录生活",
    "all": "全17类实时精选总览",
}


def run_pipeline(mode: str = "all", dry_run_push: bool = False) -> dict:
    cfg = Config.load()
    store = Storage(cfg.db_path, cfg.feed_json_path)
    ai = AIEngine(cfg)
    notifier = PushNotifier(cfg)
    now = datetime.now(CST)
    solar_term, _ = get_current_solar_term(now)

    if mode == "test-push":
        channels = cfg.configured_push_channels()
        if not channels:
            logger.warning("尚未配置任何推送通道！请在 .env 或 GitHub Secrets 中配置 BARK_URL / NTFY_TOPIC 等。")
            return {"status": "no_channels", "channels": []}
        res = notifier.dispatch(
            title="✅ Omni情报站｜双机推送联调成功",
            plain_body=f"红米 K70 & iPhone 16 Pro 推送通道测试正常！当前节气：{solar_term}，17大分类实时引擎已就绪。",
            markdown_body=f"**推送联调成功！**\n\n- 当前时间：{now.strftime('%Y-%m-%d %H:%M CST')}\n- 当前节气：{solar_term}\n- 已激活通道：{', '.join(channels)}\n- [点击直达手机端阅读器]({cfg.web_base_url})",
            group="系统测试",
            url=cfg.web_base_url,
            urgent=False,
            bypass_quiet_hours=True,
        )
        return {"status": "tested", "results": res}

    breaking_only = mode == "breaking"
    logger.info("Running pipeline mode=%s (solar_term=%s, AI=%s)", mode, solar_term, ai.is_enabled)

    # 1. Live multi-source scraping
    live_items = collect_live_news(breaking_only=breaking_only)
    logger.info("Scraped %d raw live items", len(live_items))

    # Deduplicate near-identical headlines across sources before translation & AI enrichment
    new_live: List[FeedItem] = []
    seen_local: set[str] = set()
    for it in live_items:
        sig = f"{it.category}|{''.join(c for c in it.title.lower() if c.isalnum())[:22]}"
        if sig in seen_local:
            continue
        seen_local.add(sig)
        if not store.exists_similar_title(it.title):
            new_live.append(it)
        elif it.original_lang == "zh":
            # Only refresh already-Chinese items in-place without overwriting translated global items
            store.upsert_item(it, preserve_pushed=True)

    # 1.5 Automatic multi-language translation to Simplified Chinese (AI -> Free Google fallback + SQLite cache)
    translated_count = 0
    if new_live:
        translator = AutoTranslator(store.conn, ai)
        translated_count = translator.translate_items(new_live)

    # 2. AI enrichment on newly discovered high-value items
    if new_live and ai.is_enabled:
        ai.enrich_live_news(new_live, max_items=10 if breaking_only else 14)

    inserted_count = 0
    for it in new_live:
        if store.upsert_item(it, preserve_pushed=True):
            inserted_count += 1
    logger.info("Inserted %d new live items (%d global fields auto-translated to Chinese)", inserted_count, translated_count)

    # 3. Daily curated / AI-generated knowledge cards (skipped in breaking-only fast loop)
    if not breaking_only:
        target_slugs = (
            KNOWLEDGE_SLUGS
            if mode == "all"
            else [s for s in SLOT_CATEGORIES.get(mode, []) if s in KNOWLEDGE_SLUGS]
        )
        # Always generate curated fallback cards first, then overlay/add fresh AI cards if configured
        curated_cards = build_daily_knowledge_items(target_slugs, now=now)
        ai_cards = ai.generate_knowledge_cards(target_slugs, now=now) if ai.is_enabled else []
        ai_covered = {c.category for c in ai_cards}
        for card in ai_cards:
            store.upsert_item(card, preserve_pushed=True)
        for card in curated_cards:
            if card.category not in ai_covered:
                store.upsert_item(card, preserve_pushed=True)
        logger.info("Prepared knowledge cards: %d AI + %d curated fallback", len(ai_cards), len(curated_cards) - len(ai_covered))

    # 4. Real-time breaking push (P0 / P1 unpushed alerts)
    pushed_ids: List[str] = []
    channels = cfg.configured_push_channels()
    if not dry_run_push and channels:
        unpushed_breaking = store.get_unpushed_breaking(limit=4 if breaking_only else 3)
        for b_item in unpushed_breaking:
            # Only immediate-push P0 during breaking mode, or P0/P1 with strong urgency
            if breaking_only and b_item.priority > 0:
                continue
            res = notifier.push_breaking_item(b_item)
            if any(ok for ok, _ in res.values()):
                pushed_ids.append(b_item.id)
        if pushed_ids:
            store.mark_pushed(pushed_ids)

        # 5. Scheduled time-slot digest push (morning / noon / evening)
        if mode in ("morning", "noon", "evening"):
            slot_cats = SLOT_CATEGORIES[mode]
            digest_items = store.get_recent_by_categories(slot_cats, per_cat=2, hours=30)
            if digest_items:
                notifier.push_slot_digest(mode, SLOT_LABELS[mode], digest_items)

    # 6. Prune stale rows (> 14 days) and export docs/data/feed.json
    store.prune_old_items(keep_days=14)
    exported = store.export_feed_json(
        solar_term=solar_term,
        ai_provider=ai.last_provider,
        channels=channels,
    )
    logger.info(
        "Exported %s (%d items, %d breaking, channels=%s)",
        cfg.feed_json_path,
        exported["total_items"],
        len(exported["breaking"]),
        channels or ["Web/APK离线轮询"],
    )
    return {
        "mode": mode,
        "inserted_live": inserted_count,
        "pushed_breaking": len(pushed_ids),
        "total_exported": exported["total_items"],
        "solar_term": solar_term,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Omni Info Pulse — 17类实时信息抓取与双机推送流水线")
    parser.add_argument(
        "--mode",
        choices=["breaking", "morning", "noon", "evening", "all", "test-push"],
        default="all",
        help="运行模式：breaking(突发实时监控) / morning(早报) / noon(午间) / evening(晚间) / all(全量刷新) / test-push(推送测试)",
    )
    parser.add_argument("--no-push", action="store_true", help="仅抓取并更新数据，不触发手机推送")
    args = parser.parse_args(argv)
    run_pipeline(mode=args.mode, dry_run_push=args.no_push)
    return 0


if __name__ == "__main__":
    sys.exit(main())
