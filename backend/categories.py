"""Definitions for all 17 user-requested content categories."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class CategoryDef:
    num: int
    slug: str
    name: str
    short_name: str
    icon: str
    group: str          # realtime | knowledge | journal
    slot: str           # breaking | morning | noon | evening
    color: str
    description: str
    ai_focus: str


CATEGORIES: List[CategoryDef] = [
    CategoryDef(
        num=1,
        slug="cctv_news",
        name="央视新闻",
        short_name="央视",
        icon="📺",
        group="realtime",
        slot="morning",
        color="#dc2626",
        description="央视新闻客户端实时要闻、国内国际大事与新闻联播核心要点",
        ai_focus="提炼权威新闻核心事实与关键信息",
    ),
    CategoryDef(
        num=2,
        slug="skills_breaking",
        name="必备技能与重大消息",
        short_name="技能/重大",
        icon="⚡",
        group="realtime",
        slot="breaking",
        color="#ea580c",
        description="重大突发消息实时雷达推送 + 日常/职场/安全/AI高价值必备技能",
        ai_focus="实用性强、步骤清晰的必备技能（急救、防骗、效率、AI工具、维权、理财技能等）",
    ),
    CategoryDef(
        num=3,
        slug="daily_life",
        name="日常生活常识",
        short_name="生活常识",
        icon="🏠",
        group="knowledge",
        slot="noon",
        color="#059669",
        description="饮食安全、居家窍门、消费避坑、季节生活与实用小百科",
        ai_focus="贴近日常生活、立刻能用上的生活常识与防坑要点",
    ),
    CategoryDef(
        num=4,
        slug="tcm_wellness",
        name="中医知识与养生",
        short_name="中医养生",
        icon="🌿",
        group="knowledge",
        slot="morning",
        color="#15803d",
        description="结合当下节气的时令养生、经络穴位、体质辨识、食疗与中医经典解读",
        ai_focus="结合今日节气/季节，讲透1个中医养生原理+具体可执行的穴位或食疗方法（注明非医疗诊断替代）",
    ),
    CategoryDef(
        num=5,
        slug="current_finance",
        name="时事新闻·干货·金融经济",
        short_name="金融经济",
        icon="📈",
        group="realtime",
        slot="morning",
        color="#2563eb",
        description="7x24 全球财经快讯、宏观经济数据、市场主线与深度金融干货",
        ai_focus="提炼金融经济与时事新闻背后的因果逻辑及对普通人资产/行业的影响",
    ),
    CategoryDef(
        num=6,
        slug="business_tech_culture",
        name="商业逻辑·科技前沿·文化常识",
        short_name="商科文化",
        icon="🚀",
        group="realtime",
        slot="noon",
        color="#7c3aed",
        description="商业模式拆解、AI与硬科技前沿动态、历史人文与通识文化干货",
        ai_focus="商业底层逻辑、科技趋势或精选文史常识，兼具视野与干货密度",
    ),
    CategoryDef(
        num=7,
        slug="social_wisdom",
        name="人情处事",
        short_name="人情处事",
        icon="🤝",
        group="knowledge",
        slot="evening",
        color="#d97706",
        description="待人接物分寸感、职场关系维护、高情商社交与人情往来智慧",
        ai_focus="真实生活/职场人情场景分析，给出具体分寸拿捏与高情商应对策略",
    ),
    CategoryDef(
        num=8,
        slug="social_rules",
        name="社会规则",
        short_name="社会规则",
        icon="♟️",
        group="knowledge",
        slot="evening",
        color="#475569",
        description="社会运行底层逻辑、利益激励机制、博弈规律与防坑清醒认知",
        ai_focus="客观理性地拆解一条真实社会运行规则、利益结构或常见认知陷阱",
    ),
    CategoryDef(
        num=9,
        slug="political_trends",
        name="政治风向",
        short_name="政治风向",
        icon="🏛️",
        group="realtime",
        slot="morning",
        color="#b91c1c",
        description="国务院及部委最新政策文件、重要会议精神与宏观产业风向跟踪",
        ai_focus="依据权威公开政策，解读核心政策导向与重点扶持方向",
    ),
    CategoryDef(
        num=10,
        slug="psych_edu",
        name="心理学与教育学知识",
        short_name="心理教育",
        icon="🧠",
        group="knowledge",
        slot="noon",
        color="#9333ea",
        description="经典教材核心理论（普通/社会/发展心理学、教育学基础）与日常实践应用",
        ai_focus="选取1个心理学或教育学经典教材理论/效应，讲清定义、核心机制与生活中的实操应用",
    ),
    CategoryDef(
        num=11,
        slug="logical_thinking",
        name="逻辑思维",
        short_name="逻辑思维",
        icon="🧩",
        group="knowledge",
        slot="morning",
        color="#0284c7",
        description="思维模型、批判性思考、常见逻辑谬误识别与结构化决策训练",
        ai_focus="拆解1个经典思维模型或逻辑谬误，配正反案例与自检清单",
    ),
    CategoryDef(
        num=12,
        slug="life_journal",
        name="记录生活",
        short_name="记录生活",
        icon="📔",
        group="journal",
        slot="evening",
        color="#e11d48",
        description="每日微日记灵感提问 + 双端可同步的私人生活记录本（支持标签/心情/导出）",
        ai_focus="给出3个温暖有深度的今日生活记录提问，帮助用户3分钟沉淀今日收获与感受",
    ),
    CategoryDef(
        num=13,
        slug="beautiful_prose",
        name="优美文字",
        short_name="优美文字",
        icon="✒️",
        group="knowledge",
        slot="evening",
        color="#db2777",
        description="名家散文金句、古典诗词赏析与高阶写作意象素材积累",
        ai_focus="精选1段经典优美文字或古诗词，附简短意境赏析与可借鉴的表达手法",
    ),
    CategoryDef(
        num=14,
        slug="english_study",
        name="英语考本与实用知识",
        short_name="英语知识",
        icon="🔤",
        group="knowledge",
        slot="morning",
        color="#0d9488",
        description="经典英语教材语法辨析、高频词根词缀、地道场景表达与外刊精句",
        ai_focus="提供1组核心实用英语知识：词根/易混词辨析或地道表达+1句精选例句与语法拆解",
    ),
    CategoryDef(
        num=15,
        slug="popular_science",
        name="科普知识",
        short_name="科普知识",
        icon="🔬",
        group="realtime",
        slot="noon",
        color="#0891b2",
        description="自然科学前沿发现、宇宙物理生物冷知识与日常生活中的科学原理",
        ai_focus="通俗准确地讲透1个有趣或前沿的科学原理，打破常见伪科学误区",
    ),
    CategoryDef(
        num=16,
        slug="verbal_expression",
        name="语言表达",
        short_name="语言表达",
        icon="🗣️",
        group="knowledge",
        slot="evening",
        color="#ca8a04",
        description="高情商沟通话术、低情商vs高情商对比、结构化汇报与拒绝的艺术",
        ai_focus="围绕1个高频沟通场景，给出「普通/踩坑说法」vs「高情商/结构化说法」对比及心法",
    ),
    CategoryDef(
        num=17,
        slug="emotion_management",
        name="情绪管理",
        short_name="情绪管理",
        icon="🌊",
        group="knowledge",
        slot="evening",
        color="#4f46e5",
        description="情绪觉察、CBT认知重构、压力焦虑即时降噪练习与内在稳定力",
        ai_focus="提供1个可立即上手的情绪调节/减压方法（如CBT认知重构、呼吸法、边界建立）及步骤",
    ),
]

CATEGORY_BY_SLUG: Dict[str, CategoryDef] = {c.slug: c for c in CATEGORIES}
CATEGORY_BY_NUM: Dict[int, CategoryDef] = {c.num: c for c in CATEGORIES}

# Categories that receive daily curated/AI knowledge cards
KNOWLEDGE_SLUGS: List[str] = [
    "skills_breaking",
    "daily_life",
    "tcm_wellness",
    "social_wisdom",
    "social_rules",
    "psych_edu",
    "logical_thinking",
    "life_journal",
    "beautiful_prose",
    "english_study",
    "popular_science",
    "verbal_expression",
    "emotion_management",
]

SLOT_CATEGORIES: Dict[str, List[str]] = {
    "morning": [
        "cctv_news",
        "political_trends",
        "current_finance",
        "tcm_wellness",
        "english_study",
        "logical_thinking",
    ],
    "noon": [
        "skills_breaking",
        "daily_life",
        "business_tech_culture",
        "popular_science",
        "psych_edu",
    ],
    "evening": [
        "social_wisdom",
        "social_rules",
        "verbal_expression",
        "emotion_management",
        "beautiful_prose",
        "life_journal",
    ],
}
