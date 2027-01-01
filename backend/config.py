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

        def _env(key: str, default: str = "") -> str:
            val = (os.getenv(key) or "").strip()
            return val if val else default

        return cls(
            web_base_url=_env("WEB_BASE_URL", "https://gdc0069.github.io/omni-info-pulse").rstrip("/"),
            bark_url=_env("BARK_URL").rstrip("/"),
            bark_sound=_env("BARK_SOUND", "minuet"),
            bark_breaking_level=_env("BARK_BREAKING_LEVEL", "timeSensitive"),
            ntfy_server=_env("NTFY_SERVER", "https://ntfy.sh").rstrip("/"),
            ntfy_topic=_env("NTFY_TOPIC"),
            ntfy_token=_env("NTFY_TOKEN"),
            pushplus_token=_env("PUSHPLUS_TOKEN"),
            serverchan_key=_env("SERVERCHAN_KEY"),
            feishu_webhook=_env("FEISHU_WEBHOOK"),
            wecom_webhook=_env("WECOM_WEBHOOK"),
            dingtalk_webhook=_env("DINGTALK_WEBHOOK"),
            tg_bot_token=_env("TG_BOT_TOKEN"),
            tg_chat_id=_env("TG_CHAT_ID"),
            gemini_api_key=_env("GEMINI_API_KEY"),
            gemini_model=_env("GEMINI_MODEL", "gemini-2.5-flash"),
            gemini_base_url=_env("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com").rstrip("/"),
            deepseek_api_key=_env("DEEPSEEK_API_KEY"),
            deepseek_model=_env("DEEPSEEK_MODEL", "deepseek-chat"),
            deepseek_base_url=_env("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/"),
            quiet_hours_start=_env("QUIET_HOURS_START", "23:30"),
            quiet_hours_end=_env("QUIET_HOURS_END", "06:30"),
            server_host=_env("SERVER_HOST", "0.0.0.0"),
            server_port=int(_env("SERVER_PORT", "8787")),
            breaking_poll_minutes=max(1, int(_env("BREAKING_POLL_MINUTES", "1"))),
            journal_sync_token=_env("JOURNAL_SYNC_TOKEN"),
            db_path=Path(_env("DB_PATH", str(data_dir / "omni_pulse.db"))),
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
