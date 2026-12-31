"""Multi-source real-time scrapers for CCTV, Gov.cn, WallstreetCN, Eastmoney, 36Kr, Huxiu, ITHome, Sspai, BBC."""

from __future__ import annotations

import html
import json
import logging
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Dict, List, Tuple

from .config import CST
from .storage import FeedItem

logger = logging.getLogger("omni.scrapers")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Breaking / major alert keyword scoring
P0_KEYWORDS = (
    "特大", "突发", "地震", "海啸", "红色预警", "橙色预警", "紧急通知", "重大突破",
    "国务院决定", "重磅发布", "降准", "降息", "美联储利率", "加息", "熔断", "暴跌",
    "暴涨", "停牌", "战争", "袭击", "导弹", "核电", "重大事故", "全国两会",
    "中央经济工作会议", "政治局会议", "新规施行", "官方通报",
)
P1_KEYWORDS = (
    "重磅", "国务院", "央行", "发改委", "财政部", "工信部", "证监会", "外交部",
    "习近平", "李强", "新闻联播", "政策", "补贴", "以旧换新", "关税", "原油",
    "黄金", "汇率", "人工智能", "大模型", "芯片", "量子", "航天", "医保",
    "养老金", "房贷", "LPR", "CPI", "GDP", "PMI", "防骗", "预警", "召回",
)

# 24 Solar Terms approximate Gregorian dates (month, day, name, tcm_tip)
SOLAR_TERMS: List[Tuple[int, int, str, str]] = [
    (1, 5, "小寒", "天寒地冻阳气潜藏，重在温补肾阳、防寒护腰膝，早睡晚起待日光"),
    (1, 20, "大寒", "岁末阴极阳生，宜温散风寒、健脾暖胃，切忌大汗耗阳"),
    (2, 4, "立春", "阳气生发肝气当令，宜少酸增甘、舒畅情志、春捂护下肢"),
    (2, 19, "雨水", "湿气渐增易困脾胃，宜健脾祛湿（山药、薏米、红枣）、防倒春寒"),
    (3, 5, "惊蛰", "蛰虫始振肝火易旺，宜清淡平肝、润肺生津（梨、银耳、荠菜）"),
    (3, 20, "春分", "阴阳相半贵在平衡，饮食寒热均衡，早起梳头百下助阳升"),
    (4, 4, "清明", "气清景明宜踏青疏肝，忌发物助火，常按太冲穴调畅气机"),
    (4, 20, "谷雨", "雨生百谷湿邪偏重，重点祛湿健脾、护关节防风湿"),
    (5, 5, "立夏", "夏气通心阳气外发，宜养心安神、午睡养心阴、少贪冰饮"),
    (5, 21, "小满", "湿热交蒸易生湿疹烦躁，宜清热利湿（苦瓜、绿豆、冬瓜）"),
    (6, 5, "芒种", "仲夏闷热易耗气伤津，宜晚睡早起、补水加淡盐、按内关护心"),
    (6, 21, "夏至", "阳极阴生消化偏弱，宜清暑益气、冬病夏治贴敷好时机"),
    (7, 7, "小暑", "入伏渐近湿热夹杂，防空调直吹肩颈，常喝姜枣茶护中阳"),
    (7, 23, "大暑", "一年最热谨防中暑，宜益气生津（乌梅汤、莲子百合）、静心养神"),
    (8, 7, "立秋", "暑去凉来燥气渐生，润肺生津防秋燥，切忌盲目大鱼大肉贴秋膘"),
    (8, 23, "处暑", "出暑秋乏渐显，宜早睡早起收敛神气、多食银耳莲藕蜂蜜"),
    (9, 7, "白露", "昼夜温差拉大，白露身不露，护好肚脐与双脚、温水泡脚"),
    (9, 23, "秋分", "凉燥渐重肺喜润恶燥，宜滋阴润肺、深呼吸扩胸调肺气"),
    (10, 8, "寒露", "露寒霜降寒从脚起，重在温润养阴、忌生冷瓜果伤脾胃"),
    (10, 23, "霜降", "深秋过渡平补最佳，宜健脾养胃（板栗、柿子适量、白萝卜）"),
    (11, 7, "立冬", "万物收藏冬气通肾，宜早卧晚起、温补肾精（黑芝麻、核桃、羊肉）"),
    (11, 22, "小雪", "阴冷干燥室内暖气易上火，宜温补兼清内热（白萝卜炖汤）、晒背补阳"),
    (12, 7, "大雪", "寒邪易伤阳气，重点护头颈与足底涌泉穴，适度运动微汗即止"),
    (12, 21, "冬至", "一阳来复滋补黄金期，宜静养培元、艾灸关元足三里、忌熬夜耗阴"),
]


def get_current_solar_term(now: datetime | None = None) -> Tuple[str, str]:
    now = now or datetime.now(CST)
    md = (now.month, now.day)
    current = SOLAR_TERMS[-1]
    for m, d, name, tip in SOLAR_TERMS:
        if md >= (m, d):
            current = (m, d, name, tip)
    return current[2], current[3]


def _http_get(url: str, timeout: int = 10) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/xml, text/xml, */*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        encoding = resp.headers.get_content_charset() or "utf-8"
        return raw.decode(encoding, errors="replace")


def _strip_html(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<script[^>]*>.*?</script>", "", text, flags=re.S | re.I)
    text = re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _score_priority(title: str, text: str = "", base_boost: int = 0) -> int:
    """Return 0 (P0 Breaking), 1 (P1 Important), or 2 (P2 Normal)."""
    haystack = f"{title} {text[:240]}"
    if base_boost >= 2 or any(kw in haystack for kw in P0_KEYWORDS):
        return 0
    if base_boost == 1 or any(kw in haystack for kw in P1_KEYWORDS):
        return 1
    return 2


def _norm_time(ts_str: str) -> str:
    if not ts_str:
        return datetime.now(CST).isoformat(timespec="seconds")
    ts_str = ts_str.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(ts_str, fmt).replace(tzinfo=CST)
            return dt.isoformat(timespec="seconds")
        except ValueError:
            continue
    try:
        dt = parsedate_to_datetime(ts_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CST)
        return dt.astimezone(CST).isoformat(timespec="seconds")
    except Exception:
        return datetime.now(CST).isoformat(timespec="seconds")


# ------------------------------------------------------------------------------
# 1. CCTV News Official JSONP Channels (7 official channels)
# ------------------------------------------------------------------------------
CCTV_CHANNELS: List[Tuple[str, str, str, str, int]] = [
    # (channel_key, label, url, target_category, limit)
    ("news", "央视新闻·要闻", "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/news_1.jsonp?cb=news", "cctv_news", 14),
    ("china", "央视新闻·国内", "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/china_1.jsonp?cb=china", "cctv_news", 10),
    ("world", "央视新闻·国际", "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/world_1.jsonp?cb=world", "cctv_news", 8),
    ("economy_zixun", "央视财经", "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/economy_zixun_1.jsonp?cb=economy_zixun", "current_finance", 10),
    ("society", "央视社会民生", "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/society_1.jsonp?cb=society", "daily_life", 8),
    ("tech", "央视科技", "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/tech_1.jsonp?cb=tech", "popular_science", 8),
    ("health", "央视健康养生", "https://news.cctv.com/2019/07/gaiban/cmsdatainterface/page/health_1.jsonp?cb=health", "tcm_wellness", 8),
]


def fetch_cctv_channels(breaking_only: bool = False) -> List[FeedItem]:
    items: List[FeedItem] = []
    now = datetime.now(CST).isoformat(timespec="seconds")
    channels = CCTV_CHANNELS[:3] if breaking_only else CCTV_CHANNELS
    for _, label, url, cat, limit in channels:
        try:
            raw = _http_get(url, timeout=10)
            m = re.search(r"^[^(]+\((.*)\)\s*;?\s*$", raw.strip(), re.S)
            if not m:
                continue
            data = json.loads(m.group(1))
            entries = (data.get("data") or {}).get("list") or []
            for row in entries[:limit]:
                title = _strip_html(str(row.get("title") or ""))
                if not title:
                    continue
                brief = _strip_html(str(row.get("brief") or "")) or title
                link = str(row.get("url") or "").strip()
                pub = _norm_time(str(row.get("focus_date") or ""))
                kw_raw = str(row.get("keywords") or "").strip()
                tags = [k for k in re.split(r"[\s,，]+", kw_raw) if k][:4]
                prio = _score_priority(title, brief)
                # Mirror high-priority political / policy items into political_trends
                target_cat = cat
                if cat == "cctv_news" and any(
                    k in title for k in ("国务院", "中共中央", "外交部", "两会", "政治局", "全会", "国新办", "政策")
                ):
                    items.append(
                        FeedItem(
                            id=FeedItem.make_id("political_trends", title, link),
                            category="political_trends",
                            title=title,
                            summary=brief[:180],
                            content=brief,
                            source=label,
                            url=link,
                            published_at=pub,
                            fetched_at=now,
                            priority=min(prio, 1),
                            tags=tags or ["政策风向"],
                            image=str(row.get("image") or ""),
                        )
                    )
                items.append(
                    FeedItem(
                        id=FeedItem.make_id(target_cat, title, link),
                        category=target_cat,
                        title=title,
                        summary=brief[:180],
                        content=brief,
                        source=label,
                        url=link,
                        published_at=pub,
                        fetched_at=now,
                        priority=prio,
                        tags=tags or [label],
                        image=str(row.get("image") or ""),
                    )
                )
        except Exception as exc:
            logger.warning("CCTV channel %s failed: %s", label, exc)
    return items


# ------------------------------------------------------------------------------
# 2. China State Council Official Policies (Gov.cn) -> 9. 政治风向
# ------------------------------------------------------------------------------
def fetch_gov_policies(limit: int = 12) -> List[FeedItem]:
    items: List[FeedItem] = []
    now = datetime.now(CST).isoformat(timespec="seconds")
    url = "https://www.gov.cn/zhengce/zuixin/ZUIXINZHENGCE.json"
    try:
        data = json.loads(_http_get(url, timeout=10))
        for row in data[:limit]:
            title = _strip_html(str(row.get("TITLE") or ""))
            if not title:
                continue
            sub = _strip_html(str(row.get("SUB_TITLE") or ""))
            link = str(row.get("URL") or "").strip()
            pub = _norm_time(str(row.get("DOCRELPUBTIME") or ""))
            summary = sub or f"中国政府网最新公开发布政策文件：{title}"
            prio = _score_priority(title, summary, base_boost=1 if "国务院" in title else 0)
            items.append(
                FeedItem(
                    id=FeedItem.make_id("political_trends", title, link),
                    category="political_trends",
                    title=title,
                    summary=summary[:180],
                    content=summary,
                    source="中国政府网·最新政策",
                    url=link,
                    published_at=pub,
                    fetched_at=now,
                    priority=prio,
                    tags=["官方政策", "国务院/部委"],
                )
            )
    except Exception as exc:
        logger.warning("Gov.cn policy fetch failed: %s", exc)
    return items


# ------------------------------------------------------------------------------
# 3. WallstreetCN 7x24 Real-Time Live Wires -> 2. 重大消息 + 5. 金融经济
# ------------------------------------------------------------------------------
def fetch_wallstreetcn_lives(limit: int = 15) -> List[FeedItem]:
    items: List[FeedItem] = []
    now = datetime.now(CST).isoformat(timespec="seconds")
    endpoints = [
        ("global-channel", "华尔街见闻·全球7x24"),
        ("a-stock-channel", "华尔街见闻·A股快讯"),
    ]
    for channel, label in endpoints:
        url = f"https://api-one-wscn.awtmt.com/apiv1/content/lives?channel={channel}&client=pc&limit={limit}"
        try:
            data = json.loads(_http_get(url, timeout=10))
            for row in (data.get("data") or {}).get("items") or []:
                body = _strip_html(str(row.get("content_text") or row.get("content") or ""))
                raw_title = _strip_html(str(row.get("title") or ""))
                if not body and not raw_title:
                    continue
                if raw_title:
                    title = raw_title
                else:
                    # Extract bracketed headline or first sentence
                    m = re.match(r"^【([^】]{6,60})】", body)
                    title = m.group(1) if m else (body[:46] + ("…" if len(body) > 46 else ""))
                score = int(row.get("score") or 1)
                boost = 2 if score >= 3 else (1 if score == 2 else 0)
                prio = _score_priority(title, body, base_boost=boost)
                ts = row.get("display_time")
                pub = (
                    datetime.fromtimestamp(int(ts), tz=CST).isoformat(timespec="seconds")
                    if ts
                    else now
                )
                link = str(row.get("uri") or f"https://wallstreetcn.com/livenews/{row.get('id', '')}")
                # Finance item
                items.append(
                    FeedItem(
                        id=FeedItem.make_id("current_finance", title, link),
                        category="current_finance",
                        title=title,
                        summary=body[:180],
                        content=body,
                        source=label,
                        url=link,
                        published_at=pub,
                        fetched_at=now,
                        priority=prio,
                        tags=["7x24快讯", "重点" if score >= 2 else "财经"],
                    )
                )
                # Mirror high-urgency alerts into category 2 (重大消息实时推送)
                if prio == 0 or score >= 2:
                    items.append(
                        FeedItem(
                            id=FeedItem.make_id("skills_breaking", title, link),
                            category="skills_breaking",
                            title=f"[重大快讯] {title}",
                            summary=body[:180],
                            content=body,
                            source=label,
                            url=link,
                            published_at=pub,
                            fetched_at=now,
                            priority=prio,
                            tags=["重大消息", "实时推送"],
                        )
                    )
        except Exception as exc:
            logger.warning("WallstreetCN %s failed: %s", channel, exc)
    return items


# ------------------------------------------------------------------------------
# 4. Eastmoney 7x24 Global FastNews -> 5. 金融经济 + 2. 重大消息
# ------------------------------------------------------------------------------
def fetch_eastmoney_fastnews(limit: int = 12) -> List[FeedItem]:
    items: List[FeedItem] = []
    now = datetime.now(CST).isoformat(timespec="seconds")
    url = (
        "https://np-listapi.eastmoney.com/comm/web/getFastNewsList"
        f"?client=web&biz=web_724&fastColumn=102&sortEnd=&pageSize={limit}&req_trace=1"
    )
    try:
        data = json.loads(_http_get(url, timeout=10))
        for row in (data.get("data") or {}).get("fastNewsList") or []:
            title = _strip_html(str(row.get("title") or ""))
            summary = _strip_html(str(row.get("summary") or "")) or title
            if not title:
                continue
            code = str(row.get("code") or "")
            link = f"https://finance.eastmoney.com/a/{code}.html" if code else ""
            pub = _norm_time(str(row.get("showTime") or ""))
            is_red = str(row.get("titleColor") or "") in ("3", "red", "#ff0000")
            prio = _score_priority(title, summary, base_boost=1 if is_red else 0)
            items.append(
                FeedItem(
                    id=FeedItem.make_id("current_finance", title, link),
                    category="current_finance",
                    title=title,
                    summary=summary[:180],
                    content=summary,
                    source="东方财富·7x24电报",
                    url=link,
                    published_at=pub,
                    fetched_at=now,
                    priority=prio,
                    tags=["全球财经", "电报"],
                )
            )
    except Exception as exc:
        logger.warning("Eastmoney fetch failed: %s", exc)
    return items


# ------------------------------------------------------------------------------
# 5. Generic RSS 2.0 / Atom Feeds (36Kr, Huxiu, ITHome, Sspai, BBC Chinese)
# ------------------------------------------------------------------------------
RSS_FEEDS: List[Tuple[str, str, str, int]] = [
    ("36氪", "https://36kr.com/feed", "business_tech_culture", 10),
    ("虎嗅", "https://www.huxiu.com/rss/0.xml", "business_tech_culture", 8),
    ("IT之家", "https://www.ithome.com/rss/", "business_tech_culture", 8),
    ("少数派", "https://sspai.com/feed", "skills_breaking", 6),
    ("BBC中文", "https://feeds.bbci.co.uk/zhongwen/simp/rss.xml", "current_finance", 8),
]


def _parse_rss(xml_text: str, source: str, category: str, limit: int) -> List[FeedItem]:
    items: List[FeedItem] = []
    now = datetime.now(CST).isoformat(timespec="seconds")
    root = ET.fromstring(xml_text.strip())
    entries = root.findall(".//item")
    if not entries:
        # Atom fallback
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall(".//atom:entry", ns)
    for node in entries[:limit]:
        title_el = node.find("title")
        link_el = node.find("link")
        desc_el = node.find("description")
        pub_el = node.find("pubDate")
        title = _strip_html(title_el.text if title_el is not None and title_el.text else "")
        if not title:
            continue
        link = ""
        if link_el is not None:
            link = (link_el.text or link_el.attrib.get("href") or "").strip()
        desc = _strip_html(desc_el.text if desc_el is not None and desc_el.text else "") or title
        pub = _norm_time(pub_el.text if pub_el is not None and pub_el.text else "")
        prio = _score_priority(title, desc)
        # Route science articles from ITHome/BBC to popular_science when matching
        target_cat = category
        if any(k in title for k in ("太空", "NASA", "宇宙", "科研", "科学家", "量子", "基因", "考古", "化石", "生物学")):
            target_cat = "popular_science"
        items.append(
            FeedItem(
                id=FeedItem.make_id(target_cat, title, link),
                category=target_cat,
                title=title,
                summary=desc[:180],
                content=desc[:800],
                source=source,
                url=link,
                published_at=pub,
                fetched_at=now,
                priority=prio,
                tags=[source],
            )
        )
    return items


def fetch_rss_sources() -> List[FeedItem]:
    items: List[FeedItem] = []
    for source, url, cat, limit in RSS_FEEDS:
        try:
            xml_text = _http_get(url, timeout=12)
            items.extend(_parse_rss(xml_text, source, cat, limit))
        except Exception as exc:
            logger.warning("RSS source %s failed: %s", source, exc)
    return items


def collect_live_news(breaking_only: bool = False) -> List[FeedItem]:
    """Run all verified live scrapers and return normalized FeedItems."""
    collected: List[FeedItem] = []
    collected.extend(fetch_cctv_channels(breaking_only=breaking_only))
    collected.extend(fetch_wallstreetcn_lives(limit=12 if breaking_only else 16))
    collected.extend(fetch_eastmoney_fastnews(limit=10 if breaking_only else 14))
    if not breaking_only:
        collected.extend(fetch_gov_policies(limit=12))
        collected.extend(fetch_rss_sources())

    # Promote P0 CCTV / Gov breaking news into category 2 (重大消息实时推送) as well
    mirrors: List[FeedItem] = []
    for it in collected:
        if it.priority == 0 and it.category in ("cctv_news", "political_trends"):
            mirrors.append(
                FeedItem(
                    id=FeedItem.make_id("skills_breaking", f"[重大] {it.title}", it.url),
                    category="skills_breaking",
                    title=f"[重大消息] {it.title}",
                    summary=it.summary,
                    content=it.content,
                    source=it.source,
                    url=it.url,
                    published_at=it.published_at,
                    fetched_at=it.fetched_at,
                    priority=0,
                    tags=["重大消息", it.source],
                    image=it.image,
                )
            )
    collected.extend(mirrors)
    return collected
