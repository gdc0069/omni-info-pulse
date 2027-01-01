"""Zero-dependency environment & .env configuration loader."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

CST = timezone(timedelta(hours=8))
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


@dataclass
class Config:
    web_base_url: str
    # iPhone 16 Pro (Bark)
    bark_url: str
    bark_sound: str
    bark_breaking_level: str
    # Redmi K70 & Cross-platform channels
    ntfy_server: str
    ntfy_topic: str
    ntfy_token: str
    pushplus_token: str
    serverchan_key: str
    feishu_webhook: str
    wecom_webhook: str
    dingtalk_webhook: str
    tg_bot_token: str
    tg_chat_id: str
    # AI (Gemini -> DeepSeek failover)
    gemini_api_key: str
    gemini_model: str
    gemini_base_url: str
    deepseek_api_key: str
    deepseek_model: str
    deepseek_base_url: str
    # Runtime & quiet hours
    quiet_hours_start: str
    quiet_hours_end: str
    server_host: str
    server_port: int
    breaking_poll_minutes: int
    journal_sync_token: str
    # Paths
    db_path: Path
    feed_json_path: Path

    @classmethod
    def load(cls) -> "Config":
        _load_dotenv(PROJECT_ROOT / ".env")
        data_dir = PROJECT_ROOT / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        feed_path = PROJECT_ROOT / "docs" / "data" / "feed.json"
        feed_path.parent.mkdir(parents=True, exist_ok=True)
        return cls(
            web_base_url=os.getenv("WEB_BASE_URL", "https://gdc0069.github.io/omni-info-pulse").rstrip("/"),
            bark_url=os.getenv("BARK_URL", "").strip().rstrip("/"),
            bark_sound=os.getenv("BARK_SOUND", "minuet").strip(),
            bark_breaking_level=os.getenv("BARK_BREAKING_LEVEL", "timeSensitive").strip(),
            ntfy_server=os.getenv("NTFY_SERVER", "https://ntfy.sh").strip().rstrip("/"),
            ntfy_topic=os.getenv("NTFY_TOPIC", "").strip(),
            ntfy_token=os.getenv("NTFY_TOKEN", "").strip(),
            pushplus_token=os.getenv("PUSHPLUS_TOKEN", "").strip(),
            serverchan_key=os.getenv("SERVERCHAN_KEY", "").strip(),
            feishu_webhook=os.getenv("FEISHU_WEBHOOK", "").strip(),
            wecom_webhook=os.getenv("WECOM_WEBHOOK", "").strip(),
            dingtalk_webhook=os.getenv("DINGTALK_WEBHOOK", "").strip(),
            tg_bot_token=os.getenv("TG_BOT_TOKEN", "").strip(),
            tg_chat_id=os.getenv("TG_CHAT_ID", "").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            gemini_base_url=os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com").strip().rstrip("/"),
            deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", "").strip(),
            deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat").strip(),
            deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip().rstrip("/"),
            quiet_hours_start=os.getenv("QUIET_HOURS_START", "23:30").strip(),
            quiet_hours_end=os.getenv("QUIET_HOURS_END", "06:30").strip(),
            server_host=os.getenv("SERVER_HOST", "0.0.0.0").strip(),
            server_port=int(os.getenv("SERVER_PORT", "8787")),
            breaking_poll_minutes=max(1, int(os.getenv("BREAKING_POLL_MINUTES", "1"))),
            journal_sync_token=os.getenv("JOURNAL_SYNC_TOKEN", "").strip(),
            db_path=Path(os.getenv("DB_PATH", str(data_dir / "omni_pulse.db"))),
            feed_json_path=feed_path,
        )

    def is_quiet_hours(self, now: datetime | None = None) -> bool:
        if not self.quiet_hours_start or not self.quiet_hours_end:
            return False
        now = now or datetime.now(CST)
        try:
            sh, sm = (int(x) for x in self.quiet_hours_start.split(":"))
            eh, em = (int(x) for x in self.quiet_hours_end.split(":"))
        except ValueError:
            return False
        cur = now.hour * 60 + now.minute
        start = sh * 60 + sm
        end = eh * 60 + em
        if start <= end:
            return start <= cur < end
        return cur >= start or cur < end

    def configured_push_channels(self) -> list[str]:
        channels: list[str] = []
        if self.bark_url:
            channels.append("Bark(iPhone 16 Pro)")
        if self.ntfy_topic:
            channels.append("ntfy(红米K70)")
        if self.pushplus_token:
            channels.append("PushPlus(微信)")
        if self.serverchan_key:
            channels.append("Server酱(微信)")
        if self.feishu_webhook:
            channels.append("飞书")
        if self.wecom_webhook:
            channels.append("企业微信")
        if self.dingtalk_webhook:
            channels.append("钉钉")
        if self.tg_bot_token and self.tg_chat_id:
            channels.append("Telegram")
        return channels
