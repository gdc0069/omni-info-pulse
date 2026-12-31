"""Multi-channel push dispatcher tailored for iPhone 16 Pro (Bark) & Redmi K70 (ntfy/WeChat/Feishu/WeCom/DingTalk/TG)."""

from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from typing import Dict, List, Tuple

from .categories import CATEGORY_BY_SLUG
from .config import Config
from .storage import FeedItem

logger = logging.getLogger("omni.notifier")


def _post_json(url: str, payload: dict, headers: dict | None = None, timeout: int = 12) -> Tuple[bool, str]:
    req_headers = {"Content-Type": "application/json; charset=utf-8", "User-Agent": "OmniInfoPulse/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=req_headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return (200 <= resp.status < 300), resp.read().decode("utf-8", errors="replace")[:160]
    except Exception as exc:
        return False, str(exc)


class PushNotifier:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    def _deep_link(self, item: FeedItem | None = None) -> str:
        if item is None:
            return self.cfg.web_base_url
        return f"{self.cfg.web_base_url}/#item={urllib.parse.quote(item.id)}"

    # ---------------- iPhone 16 Pro: Bark (APNs) ----------------
    def _send_bark(
        self, title: str, body: str, group: str, url: str, urgent: bool = False
    ) -> Tuple[bool, str]:
        if not self.cfg.bark_url:
            return False, "not configured"
        payload = {
            "title": title[:120],
            "body": body[:1600],
            "group": group,
            "sound": self.cfg.bark_sound or "minuet",
            "isArchive": 1,
            "url": url,
            "level": self.cfg.bark_breaking_level if urgent else "active",
        }
        return _post_json(self.cfg.bark_url, payload)

    # ---------------- Redmi K70: ntfy (JSON publish handles UTF-8 cleanly) ----------------
    def _send_ntfy(
        self, title: str, body: str, tags: List[str], url: str, urgent: bool = False
    ) -> Tuple[bool, str]:
        if not self.cfg.ntfy_topic:
            return False, "not configured"
        headers: Dict[str, str] = {}
        if self.cfg.ntfy_token:
            headers["Authorization"] = f"Bearer {self.cfg.ntfy_token}"
        payload = {
            "topic": self.cfg.ntfy_topic,
            "title": title[:120],
            "message": body[:2000],
            "priority": 5 if urgent else 3,
            "tags": tags[:4] or ["newspaper"],
            "click": url,
        }
        return _post_json(self.cfg.ntfy_server, payload, headers=headers)

    # ---------------- Redmi K70 / WeChat: PushPlus ----------------
    def _send_pushplus(self, title: str, markdown_body: str) -> Tuple[bool, str]:
        if not self.cfg.pushplus_token:
            return False, "not configured"
        payload = {
            "token": self.cfg.pushplus_token,
            "title": title[:100],
            "content": markdown_body,
            "template": "markdown",
        }
        return _post_json("https://www.pushplus.plus/send", payload)

    # ---------------- Redmi K70 / WeChat: ServerChan Turbo ----------------
    def _send_serverchan(self, title: str, markdown_body: str) -> Tuple[bool, str]:
        if not self.cfg.serverchan_key:
            return False, "not configured"
        url = f"https://sctapi.ftqq.com/{self.cfg.serverchan_key}.send"
        payload = {"title": title[:100], "desp": markdown_body}
        return _post_json(url, payload)

    # ---------------- Feishu Webhook ----------------
    def _send_feishu(self, title: str, markdown_body: str, url: str) -> Tuple[bool, str]:
        if not self.cfg.feishu_webhook:
            return False, "not configured"
        payload = {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": title[:100]},
                    "template": "red" if "突发" in title or "重大" in title else "blue",
                },
                "elements": [
                    {"tag": "markdown", "content": markdown_body[:3500]},
                    {
                        "tag": "action",
                        "actions": [
                            {
                                "tag": "button",
                                "text": {"tag": "plain_text", "content": "打开手机端全文阅读 / 记录生活"},
                                "type": "primary",
                                "url": url,
                            }
                        ],
                    },
                ],
            },
        }
        return _post_json(self.cfg.feishu_webhook, payload)

    # ---------------- WeCom Webhook ----------------
    def _send_wecom(self, title: str, markdown_body: str) -> Tuple[bool, str]:
        if not self.cfg.wecom_webhook:
            return False, "not configured"
        payload = {
            "msg_type": "markdown",
            "msgtype": "markdown",
            "markdown": {"content": f"### {title}\n{markdown_body}"[:3800]},
        }
        return _post_json(self.cfg.wecom_webhook, payload)

    # ---------------- DingTalk Webhook ----------------
    def _send_dingtalk(self, title: str, markdown_body: str) -> Tuple[bool, str]:
        if not self.cfg.dingtalk_webhook:
            return False, "not configured"
        payload = {
            "msgtype": "markdown",
            "markdown": {"title": title[:80], "text": f"### {title}\n\n{markdown_body}"[:3800]},
        }
        return _post_json(self.cfg.dingtalk_webhook, payload)

    # ---------------- Telegram Bot ----------------
    def _send_telegram(self, title: str, body: str, url: str) -> Tuple[bool, str]:
        if not (self.cfg.tg_bot_token and self.cfg.tg_chat_id):
            return False, "not configured"
        api = f"https://api.telegram.org/bot{self.cfg.tg_bot_token}/sendMessage"
        payload = {
            "chat_id": self.cfg.tg_chat_id,
            "text": f"{title}\n\n{body}\n\n🔗 {url}"[:3900],
            "disable_web_page_preview": False,
        }
        return _post_json(api, payload)

    # ---------------- Unified Dispatch ----------------
    def dispatch(
        self,
        title: str,
        plain_body: str,
        markdown_body: str,
        group: str = "OmniInfoPulse",
        url: str = "",
        urgent: bool = False,
        bypass_quiet_hours: bool = False,
    ) -> Dict[str, Tuple[bool, str]]:
        """Broadcast notification to all configured phone push channels."""
        results: Dict[str, Tuple[bool, str]] = {}
        if self.cfg.is_quiet_hours() and not (urgent and bypass_quiet_hours):
            logger.info("Quiet hours active; skipping non-P0 push: %s", title)
            return {"quiet_hours": (True, "suppressed")}

        target_url = url or self.cfg.web_base_url
        ntfy_tags = ["rotating_light", "zap"] if urgent else ["newspaper"]

        if self.cfg.bark_url:
            results["bark"] = self._send_bark(title, plain_body, group, target_url, urgent=urgent)
        if self.cfg.ntfy_topic:
            results["ntfy"] = self._send_ntfy(title, plain_body, ntfy_tags, target_url, urgent=urgent)
        if self.cfg.pushplus_token:
            results["pushplus"] = self._send_pushplus(title, markdown_body)
        if self.cfg.serverchan_key:
            results["serverchan"] = self._send_serverchan(title, markdown_body)
        if self.cfg.feishu_webhook:
            results["feishu"] = self._send_feishu(title, markdown_body, target_url)
        if self.cfg.wecom_webhook:
            results["wecom"] = self._send_wecom(title, markdown_body)
        if self.cfg.dingtalk_webhook:
            results["dingtalk"] = self._send_dingtalk(title, markdown_body)
        if self.cfg.tg_bot_token and self.cfg.tg_chat_id:
            results["telegram"] = self._send_telegram(title, plain_body, target_url)

        for name, (ok, msg) in results.items():
            if ok:
                logger.info("Push [%s] OK: %s", name, title)
            else:
                logger.warning("Push [%s] FAILED: %s", name, msg)
        return results

    def push_breaking_item(self, item: FeedItem) -> Dict[str, Tuple[bool, str]]:
        cat = CATEGORY_BY_SLUG.get(item.category)
        icon = cat.icon if cat else "🚨"
        badge = "🚨【重大突发】" if item.priority == 0 else "⚡【重要快讯】"
        title = f"{badge} {item.title}"
        insight_line = f"\n💡 AI要点：{item.ai_insight}" if item.ai_insight else ""
        plain = f"{item.summary}{insight_line}\n来源：{item.source} · {item.published_at[11:16]}"
        md = (
            f"**{item.title}**\n\n"
            f"{item.summary}\n\n"
            + (f"> 💡 **AI干货洞察**：{item.ai_insight}\n\n" if item.ai_insight else "")
            + f"- 分类：{icon} {cat.name if cat else item.category}\n"
            f"- 来源：{item.source}\n"
            f"- [点此打开手机端全文]({self._deep_link(item)})"
        )
        return self.dispatch(
            title=title,
            plain_body=plain,
            markdown_body=md,
            group=f"重大消息-{cat.short_name if cat else '快讯'}",
            url=self._deep_link(item),
            urgent=(item.priority == 0),
            bypass_quiet_hours=(item.priority == 0),
        )

    def push_slot_digest(self, slot_name: str, slot_label: str, items: List[FeedItem]) -> Dict[str, Tuple[bool, str]]:
        if not items:
            return {}
        title = f"📡 Omni情报站｜{slot_label}（{len(items)}条精选）"
        plain_lines: List[str] = []
        md_lines: List[str] = []
        for idx, it in enumerate(items[:10], 1):
            cat = CATEGORY_BY_SLUG.get(it.category)
            tag = f"{cat.icon}{cat.short_name}" if cat else it.category
            plain_lines.append(f"{idx}. [{tag}] {it.title}")
            snippet = it.ai_insight or it.summary[:75]
            md_lines.append(
                f"#### {idx}. [{tag}] {it.title}\n"
                f"{snippet}  \n"
                f"[查看详情]({self._deep_link(it)})\n"
            )
        plain_lines.append("\n👉 点击通知直达 17 分类阅读器与「记录生活」")
        md_lines.append(f"\n---\n📱 [打开完整 17 分类阅读器与记录生活]({self.cfg.web_base_url})")
        return self.dispatch(
            title=title,
            plain_body="\n".join(plain_lines),
            markdown_body="\n".join(md_lines),
            group=f"每日精选-{slot_name}",
            url=self.cfg.web_base_url,
            urgent=False,
            bypass_quiet_hours=False,
        )
