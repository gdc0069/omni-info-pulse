"""SQLite + JSON dual-mode persistence with cross-run GitHub Actions dedup hydration."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from .categories import CATEGORIES, CATEGORY_BY_SLUG
from .config import CST


@dataclass
class FeedItem:
    id: str
    category: str              # category slug (1..17)
    title: str
    summary: str
    content: str               # full readable markdown/text body
    source: str
    url: str = ""
    published_at: str = ""     # ISO-8601 CST string
    fetched_at: str = ""
    priority: int = 2          # 0 = P0 特大突发(立即突破推送), 1 = P1 重要必读, 2 = P2 日常精选
    tags: List[str] = field(default_factory=list)
    ai_insight: str = ""       # AI 提炼的干货/底层逻辑/实操要点
    image: str = ""
    pushed: bool = False
    pushed_at: str = ""
    original_title: str = ""   # 外文原标题（自动翻译为中文后保留对照）
    original_lang: str = "zh"  # 原始语种：zh / en / ja / de / fr / auto
    region: str = "中国"       # 来源地区：中国 / 全球 / 欧美 / 日本 / 中东 / 国际科研

    @staticmethod
    def make_id(category: str, title: str, url: str = "") -> str:
        norm = f"{category}|{title.strip()}|{url.strip()}"
        return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:16]


class Storage:
    def __init__(self, db_path: Path, feed_json_path: Path):
        self.db_path = db_path
        self.feed_json_path = feed_json_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
        self._hydrate_from_feed_json_if_empty()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                content TEXT NOT NULL,
                source TEXT NOT NULL,
                url TEXT DEFAULT '',
                published_at TEXT NOT NULL,
                fetched_at TEXT NOT NULL,
                priority INTEGER DEFAULT 2,
                tags_json TEXT DEFAULT '[]',
                ai_insight TEXT DEFAULT '',
                image TEXT DEFAULT '',
                pushed INTEGER DEFAULT 0,
                pushed_at TEXT DEFAULT '',
                original_title TEXT DEFAULT '',
                original_lang TEXT DEFAULT 'zh',
                region TEXT DEFAULT '中国'
            );
            CREATE INDEX IF NOT EXISTS idx_items_cat_pub ON items(category, published_at DESC);
            CREATE INDEX IF NOT EXISTS idx_items_prio_pub ON items(priority, published_at DESC);

            CREATE TABLE IF NOT EXISTS journal_entries (
                id TEXT PRIMARY KEY,
                date TEXT NOT NULL,
                mood TEXT DEFAULT '平静',
                title TEXT DEFAULT '',
                body TEXT NOT NULL,
                tags_json TEXT DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_journal_date ON journal_entries(date DESC, updated_at DESC);

            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        # Safe additive migration for existing SQLite databases
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(items)").fetchall()}
        for col, ddl in (
            ("original_title", "TEXT DEFAULT ''"),
            ("original_lang", "TEXT DEFAULT 'zh'"),
            ("region", "TEXT DEFAULT '中国'"),
        ):
            if col not in cols:
                self.conn.execute(f"ALTER TABLE items ADD COLUMN {col} {ddl}")
        self.conn.commit()

    def _hydrate_from_feed_json_if_empty(self) -> None:
        """Restore recent items & pushed state from docs/data/feed.json on ephemeral CI runners."""
        count = self.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        if count > 0 or not self.feed_json_path.is_file():
            return
        try:
            payload = json.loads(self.feed_json_path.read_text(encoding="utf-8"))
        except Exception:
            return
        items = payload.get("items") or []
        for raw in items:
            try:
                item = FeedItem(
                    id=str(raw["id"]),
                    category=str(raw["category"]),
                    title=str(raw["title"]),
                    summary=str(raw.get("summary", "")),
                    content=str(raw.get("content", "")),
                    source=str(raw.get("source", "")),
                    url=str(raw.get("url", "")),
                    published_at=str(raw.get("published_at", "")),
                    fetched_at=str(raw.get("fetched_at", "")),
                    priority=int(raw.get("priority", 2)),
                    tags=list(raw.get("tags") or []),
                    ai_insight=str(raw.get("ai_insight", "")),
                    image=str(raw.get("image", "")),
                    pushed=bool(raw.get("pushed", False)),
                    pushed_at=str(raw.get("pushed_at", "")),
                    original_title=str(raw.get("original_title", "")),
                    original_lang=str(raw.get("original_lang", "zh")),
                    region=str(raw.get("region", "中国")),
                )
                self.upsert_item(item, preserve_pushed=True)
            except Exception:
                continue

    def exists_similar_title(self, title: str, within_hours: int = 36) -> bool:
        """Prevent near-duplicate news across different sources (checks both Chinese & original foreign titles)."""
        clean = "".join(ch for ch in title.lower() if ch.isalnum())[:24]
        if len(clean) < 8:
            return False
        cutoff = (datetime.now(CST) - timedelta(hours=within_hours)).isoformat()
        rows = self.conn.execute(
            "SELECT title, original_title FROM items WHERE fetched_at >= ?", (cutoff,)
        ).fetchall()
        for r in rows:
            for cand in (r["title"], r["original_title"]):
                if not cand:
                    continue
                existing = "".join(ch for ch in cand.lower() if ch.isalnum())[:24]
                if existing == clean:
                    return True
        return False

    def upsert_item(self, item: FeedItem, preserve_pushed: bool = True) -> bool:
        """Insert or update an item. Returns True if this is a brand-new item."""
        existing = self.conn.execute(
            "SELECT id, pushed, pushed_at, ai_insight, original_title, original_lang, region FROM items WHERE id = ?",
            (item.id,),
        ).fetchone()
        if existing:
            pushed_val = existing["pushed"] if preserve_pushed else (1 if item.pushed else 0)
            pushed_at = existing["pushed_at"] if (preserve_pushed and existing["pushed"]) else item.pushed_at
            ai_insight = item.ai_insight or existing["ai_insight"]
            orig_title = item.original_title or existing["original_title"] or ""
            orig_lang = item.original_lang or existing["original_lang"] or "zh"
            region = item.region or existing["region"] or "中国"
            self.conn.execute(
                """
                UPDATE items
                SET title = ?, summary = ?, content = ?, priority = MIN(priority, ?),
                    tags_json = ?, ai_insight = ?, image = ?, pushed = ?, pushed_at = ?,
                    original_title = ?, original_lang = ?, region = ?
                WHERE id = ?
                """,
                (
                    item.title,
                    item.summary,
                    item.content,
                    item.priority,
                    json.dumps(item.tags, ensure_ascii=False),
                    ai_insight,
                    item.image,
                    pushed_val,
                    pushed_at,
                    orig_title,
                    orig_lang,
                    region,
                    item.id,
                ),
            )
            self.conn.commit()
            return False

        self.conn.execute(
            """
            INSERT INTO items (
                id, category, title, summary, content, source, url,
                published_at, fetched_at, priority, tags_json, ai_insight,
                image, pushed, pushed_at, original_title, original_lang, region
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item.id,
                item.category,
                item.title,
                item.summary,
                item.content,
                item.source,
                item.url,
                item.published_at,
                item.fetched_at,
                item.priority,
                json.dumps(item.tags, ensure_ascii=False),
                item.ai_insight,
                item.image,
                1 if item.pushed else 0,
                item.pushed_at,
                item.original_title,
                item.original_lang,
                item.region,
            ),
        )
        self.conn.commit()
        return True

    def mark_pushed(self, item_ids: List[str]) -> None:
        if not item_ids:
            return
        now = datetime.now(CST).isoformat(timespec="seconds")
        self.conn.executemany(
            "UPDATE items SET pushed = 1, pushed_at = ? WHERE id = ?",
            [(now, iid) for iid in item_ids],
        )
        self.conn.commit()

    def _row_to_item(self, row: sqlite3.Row) -> FeedItem:
        return FeedItem(
            id=row["id"],
            category=row["category"],
            title=row["title"],
            summary=row["summary"],
            content=row["content"],
            source=row["source"],
            url=row["url"] or "",
            published_at=row["published_at"],
            fetched_at=row["fetched_at"],
            priority=int(row["priority"]),
            tags=json.loads(row["tags_json"] or "[]"),
            ai_insight=row["ai_insight"] or "",
            image=row["image"] or "",
            pushed=bool(row["pushed"]),
            pushed_at=row["pushed_at"] or "",
            original_title=row["original_title"] or "",
            original_lang=row["original_lang"] or "zh",
            region=row["region"] or "中国",
        )

    def get_unpushed_breaking(self, limit: int = 8) -> List[FeedItem]:
        cutoff = (datetime.now(CST) - timedelta(hours=12)).isoformat()
        rows = self.conn.execute(
            """
            SELECT * FROM items
            WHERE pushed = 0 AND priority <= 1 AND fetched_at >= ?
            ORDER BY priority ASC, published_at DESC
            LIMIT ?
            """,
            (cutoff, limit),
        ).fetchall()
        return [self._row_to_item(r) for r in rows]

    def get_recent_by_categories(
        self, categories: List[str], per_cat: int = 3, hours: int = 36
    ) -> List[FeedItem]:
        cutoff = (datetime.now(CST) - timedelta(hours=hours)).isoformat()
        results: List[FeedItem] = []
        for cat in categories:
            rows = self.conn.execute(
                """
                SELECT * FROM items
                WHERE category = ? AND fetched_at >= ?
                ORDER BY priority ASC, published_at DESC
                LIMIT ?
                """,
                (cat, cutoff, per_cat),
            ).fetchall()
            results.extend(self._row_to_item(r) for r in rows)
        return results

    def prune_old_items(self, keep_days: int = 14) -> int:
        cutoff = (datetime.now(CST) - timedelta(days=keep_days)).isoformat()
        cur = self.conn.execute("DELETE FROM items WHERE fetched_at < ?", (cutoff,))
        self.conn.commit()
        return cur.rowcount

    def export_feed_json(
        self,
        solar_term: str,
        ai_provider: str,
        channels: List[str],
        max_per_category: int = 35,
    ) -> Dict[str, Any]:
        """Export a clean, bounded feed.json consumed by both GitHub Pages PWA and Redmi K70 APK."""
        all_items: List[Dict[str, Any]] = []
        cat_counts: Dict[str, int] = {}
        for cat in CATEGORIES:
            rows = self.conn.execute(
                """
                SELECT * FROM items
                WHERE category = ?
                ORDER BY published_at DESC, priority ASC
                LIMIT ?
                """,
                (cat.slug, max_per_category),
            ).fetchall()
            cat_counts[cat.slug] = len(rows)
            for r in rows:
                all_items.append(asdict(self._row_to_item(r)))

        # Sort global list by published_at desc
        all_items.sort(key=lambda x: (x["published_at"], -x["priority"]), reverse=True)

        breaking = [
            it for it in all_items if it["priority"] <= 1
        ][:12]
        global_translated = sum(1 for it in all_items if it.get("original_lang", "zh") != "zh")

        now_str = datetime.now(CST).isoformat(timespec="seconds")
        payload: Dict[str, Any] = {
            "schema_version": 2,
            "generated_at": now_str,
            "date_cst": datetime.now(CST).strftime("%Y-%m-%d"),
            "solar_term": solar_term,
            "ai_provider": ai_provider,
            "push_channels": channels,
            "total_items": len(all_items),
            "global_translated_count": global_translated,
            "category_counts": cat_counts,
            "categories": [
                {
                    "num": c.num,
                    "slug": c.slug,
                    "name": c.name,
                    "short_name": c.short_name,
                    "icon": c.icon,
                    "group": c.group,
                    "slot": c.slot,
                    "color": c.color,
                    "description": c.description,
                }
                for c in CATEGORIES
            ],
            "breaking": breaking,
            "items": all_items,
        }

        self.feed_json_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.feed_json_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.feed_json_path)
        return payload

    # ---------------- Journal CRUD (for self-hosted cross-device sync) ----------------
    def list_journals(self, limit: int = 200) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM journal_entries ORDER BY date DESC, updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "date": r["date"],
                "mood": r["mood"],
                "title": r["title"],
                "body": r["body"],
                "tags": json.loads(r["tags_json"] or "[]"),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def upsert_journal(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        now = datetime.now(CST).isoformat(timespec="seconds")
        jid = str(entry.get("id") or hashlib.sha1(f"{now}{entry.get('body','')}".encode()).hexdigest()[:12])
        date_str = str(entry.get("date") or datetime.now(CST).strftime("%Y-%m-%d"))
        mood = str(entry.get("mood") or "平静")
        title = str(entry.get("title") or "").strip()
        body = str(entry.get("body") or "").strip()
        tags = list(entry.get("tags") or [])
        created_at = str(entry.get("created_at") or now)
        updated_at = now
        self.conn.execute(
            """
            INSERT INTO journal_entries (id, date, mood, title, body, tags_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                date=excluded.date, mood=excluded.mood, title=excluded.title,
                body=excluded.body, tags_json=excluded.tags_json, updated_at=excluded.updated_at
            """,
            (jid, date_str, mood, title, body, json.dumps(tags, ensure_ascii=False), created_at, updated_at),
        )
        self.conn.commit()
        return {
            "id": jid,
            "date": date_str,
            "mood": mood,
            "title": title,
            "body": body,
            "tags": tags,
            "created_at": created_at,
            "updated_at": updated_at,
        }

    def delete_journal(self, jid: str) -> bool:
        cur = self.conn.execute("DELETE FROM journal_entries WHERE id = ?", (jid,))
        self.conn.commit()
        return cur.rowcount > 0
