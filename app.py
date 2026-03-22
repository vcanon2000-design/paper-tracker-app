import re
import html
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import List, Dict, Any, Optional
from urllib.parse import urljoin, urlparse

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup
from deep_translator import GoogleTranslator


# =============================
# 页面基础配置
# =============================
st.set_page_config(
    page_title="污水处理前沿论文 + 中文期刊 + 国际新闻",
    page_icon="📚",
    layout="wide",
)

UTC = timezone.utc
LOCAL_TZ = timezone(timedelta(hours=8))

HEADERS = {
    "User-Agent": "PaperTrackerApp/3.0 (mailto:vcanon2000@gmail.com)"
}

REQUEST_TIMEOUT = 25
CROSSREF_API = "https://api.crossref.org/works"


# =============================
# 英文期刊名单
# =============================
RAW_JOURNAL_LIST = [
    "Nature Sustainability",
    "Water Research",
    "Environmental Science & Technology",
    "Journal of Hazardous Materials",
    "Environment International",
    "Water Research X",
    "Bioresource Technology",
    "Chemical Engineering Journal",
    "Water Resources and Industry",
    "Desalination",
    "npj Clean Water",
    "Journal of Water Process Engineering",
    "Environmental Science: Water Research & Technology",
    "Water",
    "Journal of Environmental Management",
    "Separation and Purification Technology",
    "Environmental Science and Pollution Research",
    "Desalination and Water Treatment",
    "Environmental Modelling & Software",
    "Applied Water Science",
    "Advances in Water Resources",
    "Water Environment Research",
    "Water Supply",
    "Water Policy",
    "Water Reuse",
]
JOURNAL_LIST = []
_seen = set()
for x in RAW_JOURNAL_LIST:
    k = x.strip().lower()
    if k not in _seen:
        _seen.add(k)
        JOURNAL_LIST.append(x.strip())


# =============================
# 中文期刊真实抓取入口
# =============================
CHINESE_JOURNAL_SOURCES = [
    {"journal": "中国给水排水", "url": "https://zggsps.paperonce.org/oa/default.aspx", "type": "html_list"},
    {"journal": "给水排水", "url": "https://www.wwe1964.cn/", "type": "html_list"},
    {"journal": "环境工程", "url": "https://hjgc.ic-mag.com/", "type": "html_list"},
    {"journal": "水处理技术", "url": "https://www.scljs1975.com/", "type": "html_list"},
    {"journal": "工业水处理", "url": "https://www.iwt.cn/", "type": "html_list"},
    {"journal": "净水技术", "url": "https://www.jsjs1982.com/", "type": "html_list"},
    {"journal": "环境工程学报", "url": "https://www.sciengine.com/CJEE/home", "type": "html_list"},
    {"journal": "环境科学", "url": "https://www.hjkx.ac.cn/", "type": "html_list"},
    {"journal": "环境科学与技术", "url": "https://fjks.chinajournal.net.cn/", "type": "html_list"},
    {"journal": "环境污染与防治", "url": "https://www.schwyx.com/hjwryfz", "type": "html_list"},
]


# =============================
# 国际新闻源
# =============================
NEWS_SOURCES = [
    {"name": "IWA", "url": "https://www.iwa-network.org/posts/News", "type": "html_list", "priority": 10},
    {"name": "WWC", "url": "https://www.worldwatercouncil.org/news/", "type": "html_list", "priority": 8},
    {"name": "UN-Water", "url": "https://www.unwater.org/news", "type": "html_list", "priority": 10},
    {"name": "EPA", "url": "https://www.epa.gov/subject/water", "type": "html_list", "priority": 9},
    {"name": "EEA", "url": "https://www.eea.europa.eu/en/newsroom", "type": "html_list", "priority": 8},
    {"name": "GEF", "url": "https://www.thegef.org/newsroom", "type": "html_list", "priority": 8},
    {"name": "IMO", "url": "https://www.imo.org/en/MediaCentre/PressBriefings/Pages/default.aspx", "type": "html_list", "priority": 7},
    {"name": "Singapore PUB", "url": "https://www.pub.gov.sg/Resources/News-Room/PressReleases", "type": "html_list", "priority": 8},
]


# =============================
# 主题关键词
# =============================
TOPIC_KEYWORDS = {
    "生物处理与脱氮除磷": [
        "nitrogen", "nitrification", "denitrification", "phosphorus", "phosphate", "ebpr",
        "anammox", "activated sludge", "sludge", "ammonia", "ammonium", "nitrite", "nitrate",
        "biological nutrient removal", "a2o", "aao", "anaerobic", "anoxic", "aerobic",
        "脱氮", "除磷", "活性污泥", "厌氧", "缺氧", "好氧", "反硝化", "硝化"
    ],
    "深度处理与再生水回用": [
        "reuse", "reclaimed", "advanced treatment", "tertiary", "disinfection", "uv",
        "chlorination", "ozonation", "advanced oxidation", "water reuse", "reclaimed water",
        "再生水", "回用", "深度处理", "消毒"
    ],
    "膜、吸附、氧化与分离技术": [
        "membrane", "nanofiltration", "ultrafiltration", "reverse osmosis", "adsorption",
        "separation", "desalination", "fouling", "electrodialysis", "mbr", "membrane bioreactor",
        "膜", "膜污染", "过滤", "吸附", "氧化"
    ],
    "污泥处理处置与资源化": [
        "sludge", "digestion", "dewatering", "biochar", "resource recovery", "incineration",
        "anaerobic digestion", "biosolids", "污泥", "污泥处理", "污泥处置", "资源化"
    ],
    "工业废水与高盐/难降解污染物": [
        "industrial wastewater", "salinity", "brine", "toxic", "hazardous", "pfas",
        "pharmaceutical", "antibiotic", "microplastic", "heavy metal", "refractory",
        "工业废水", "高盐", "难降解", "有毒", "重金属"
    ],
    "模型、优化、AI 与数字化水务": [
        "model", "modelling", "modeling", "simulation", "optimization", "optimisation",
        "machine learning", "artificial intelligence", "digital twin", "control", "forecast",
        "prediction", "data-driven", "模型", "建模", "模拟", "优化", "机器学习", "数字孪生", "预测", "控制", "智慧水务"
    ],
    "政策、管理与可持续发展": [
        "policy", "regulation", "governance", "standard", "sustainability", "circular economy",
        "climate", "financing", "framework", "guideline", "政策", "标准", "管理", "可持续", "法规"
    ],
}


RELEVANCE_KEYWORDS = [
    "污水", "废水", "污泥", "污水处理", "污水处理厂", "城镇污水处理厂", "城市污水处理厂",
    "水处理", "再生水", "回用", "处理工艺", "厌氧", "缺氧", "好氧", "反硝化", "硝化",
    "脱氮", "除磷", "活性污泥", "膜污染", "机器学习", "建模", "模拟", "优化", "预测",
    "控制", "运行", "工程", "技术", "政策", "工艺", "污泥处理", "污泥处置", "资源化",
    "污水厂", "给水", "排水", "深度处理", "过滤", "加药", "消毒", "黑臭水体", "提标改造",
    "wastewater", "sewage", "sludge", "wastewater treatment", "wastewater treatment plant",
    "municipal wastewater", "municipal wastewater treatment plant", "wwtp", "water treatment",
    "water reuse", "reclaimed water", "anaerobic", "anoxic", "aerobic", "nitrification",
    "denitrification", "nitrogen removal", "phosphorus removal", "activated sludge", "anammox",
    "biofilm", "membrane bioreactor", "mbr", "sequencing batch reactor", "sbr", "a2o", "aao",
    "process", "operation", "engineering", "technology", "policy", "modelling", "modeling",
    "simulation", "optimization", "optimisation", "machine learning", "artificial intelligence",
    "prediction", "control", "sewage treatment", "wastewater engineering", "sludge treatment",
    "resource recovery", "biological treatment", "tertiary treatment", "disinfection", "filtration",
    "water policy", "wastewater utility", "sanitation"
]

STRONG_KEYWORDS = [
    "wastewater", "sewage", "sludge", "wastewater treatment", "wastewater treatment plant",
    "municipal wastewater", "municipal wastewater treatment plant", "wwtp",
    "污水", "废水", "污泥", "污水处理", "污水处理厂", "城镇污水处理厂", "城市污水处理厂", "污水厂"
]

STOPWORDS_EN = {
    "the", "a", "an", "and", "or", "of", "to", "for", "in", "on", "at", "by", "with",
    "from", "as", "is", "are", "was", "were", "be", "this", "that", "these", "those",
    "it", "its", "their", "his", "her", "our", "will", "can", "could", "may", "might",
    "into", "about", "after", "before", "during", "than", "through", "over", "under",
    "have", "has", "had", "not", "but", "also", "more", "most", "new", "news"
}

BAD_LINK_TEXT = {
    "首页", "期刊信息", "作者中心", "专家审稿", "在线办公系统", "联系我们", "投稿须知", "编委会",
    "下载中心", "征稿启事", "广告合作", "学术会议", "高级检索", "文章总目", "过刊浏览", "最新一期",
    "排行", "订阅", "登录", "注册", "更多", "详细", "read more", "news", "blogs", "press", "podcasts",
}


# =============================
# 通用函数
# =============================
def clean_text(text: Optional[str]) -> str:
    if not text:
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_title(text: str) -> str:
    text = clean_text(text).lower()
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"[^\w\u4e00-\u9fff]", "", text)
    return text


def split_long_text(text: str, max_len: int = 4000) -> List[str]:
    if len(text) <= max_len:
        return [text]
    sentences = re.split(r"(?<=[\.\!\?。！？])\s+", text)
    chunks = []
    current = ""
    for sent in sentences:
        if len(current) + len(sent) + 1 <= max_len:
            current += (" " if current else "") + sent
        else:
            if current:
                chunks.append(current)
            current = sent
    if current:
        chunks.append(current)
    return chunks


@st.cache_data(ttl=60 * 60 * 6, show_spinner=False)
def translate_text(text: str, target: str = "zh-CN") -> str:
    text = clean_text(text)
    if not text:
        return ""
    try:
        translator = GoogleTranslator(source="auto", target=target)
        result = []
        for chunk in split_long_text(text, 4000):
            result.append(translator.translate(chunk))
            time.sleep(0.08)
        return "\n".join(result)
    except Exception:
        return "【翻译暂时失败，请稍后重试】"


def parse_date_to_str(dt_obj: Optional[datetime]) -> str:
    if not dt_obj:
        return "未知"
    try:
        return dt_obj.astimezone(LOCAL_TZ).strftime("%Y-%m-%d")
    except Exception:
        return "未知"


def try_parse_any_date(date_str: str) -> Optional[datetime]:
    if not date_str:
        return None
    s = date_str.strip()
    if not s:
        return None

    try:
        return parsedate_to_datetime(s)
    except Exception:
        pass

    formats = [
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d-%b-%y",
        "%d-%b-%Y",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%SZ",
        "%d %B %Y",
        "%d %b %Y",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(s, fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return dt
        except Exception:
            continue

    m = re.search(r"(20\d{2})[-/年\.](\d{1,2})[-/月\.](\d{1,2})", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=UTC)
        except Exception:
            return None

    return None


def classify_topic(title: str, abstract: str) -> str:
    text = f"{title} {abstract}".lower()
    best_topic = "其他"
    best_score = 0
    for topic, keywords in TOPIC_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw.lower() in text)
        if score > best_score:
            best_score = score
            best_topic = topic
    return best_topic


def get_relevance_score(title: str, abstract: str) -> int:
    text = f"{title} {abstract}".lower()
    score = 0
    for kw in RELEVANCE_KEYWORDS:
        if kw.lower() in text:
            score += 1
    for kw in STRONG_KEYWORDS:
        if kw.lower() in text:
            score += 2
    return score


def short_relevance_comment(title: str, abstract: str, topic: str) -> str:
    text = f"{title} {abstract}".lower()
    if topic == "生物处理与脱氮除磷":
        return "偏生物处理与脱氮除磷方向，对AAO/AO、生物池调控及营养盐去除优化有参考价值。"
    if topic == "深度处理与再生水回用":
        return "偏深度处理与回用方向，对再生水系统、消毒及出水提标运行有参考价值。"
    if topic == "膜、吸附、氧化与分离技术":
        return "偏膜与分离强化方向，对深度处理、回用和高盐废水处理方案评估有参考价值。"
    if topic == "污泥处理处置与资源化":
        return "偏污泥减量化、稳定化或资源化方向，对污泥线运行与处置优化有参考价值。"
    if topic == "工业废水与高盐/难降解污染物":
        return "偏工业废水和难降解污染物控制方向，适合跟踪新污染物与复杂水质处理前沿。"
    if topic == "模型、优化、AI 与数字化水务":
        return "偏建模、预测或智能优化方向，对智慧水厂、运行预测和控制优化有参考价值。"
    if topic == "政策、管理与可持续发展":
        return "偏政策、标准或可持续治理方向，适合把握行业监管、国际框架和发展趋势。"
    if any(k in text for k in ["wastewater", "sewage", "sludge", "water treatment", "污水", "废水", "污泥"]):
        return "与水处理工程相关，可作为工艺优化与行业动态跟踪材料。"
    return "偏基础或交叉研究，可作为前沿动态储备阅读。"


@st.cache_data(ttl=60 * 30, show_spinner=False)
def fetch_url_text(url: str) -> str:
    try:
        r = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        r.raise_for_status()
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = r.apparent_encoding or "utf-8"
        return r.text
    except Exception:
        return ""


def fetch_soup(url: str) -> Optional[BeautifulSoup]:
    txt = fetch_url_text(url)
    if not txt:
        return None
    return BeautifulSoup(txt, "html.parser")


def extract_meta_summary(soup: BeautifulSoup) -> str:
    candidates = [
        {"name": "description"},
        {"property": "og:description"},
        {"name": "twitter:description"},
    ]
    for attrs in candidates:
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            content = clean_text(tag.get("content"))
            if len(content) >= 20:
                return content
    return ""


def extract_page_title(soup: BeautifulSoup) -> str:
    selectors = [
        "h1", "article h1", ".article-title", ".post-title", ".entry-title", ".page-title",
        ".node__title", ".c-article__title", ".headline", ".title"
    ]
    for sel in selectors:
        node = soup.select_one(sel)
        if node:
            t = clean_text(node.get_text(" ", strip=True))
            if 8 <= len(t) <= 220:
                return t

    if soup.title and soup.title.string:
        title = clean_text(soup.title.string)
        if title:
            parts = re.split(r"\s*[|\-–—]\s*", title)
            return parts[0].strip() if parts else title
    return ""


def extract_body_paragraphs(soup: BeautifulSoup, max_paragraphs: int = 20) -> List[str]:
    paragraphs = []
    container_selectors = [
        "article", "main", ".article", ".post", ".entry-content", ".article-content",
        ".content", ".node__content", ".field-item"
    ]

    found_containers = []
    for sel in container_selectors:
        found_containers.extend(soup.select(sel))

    if not found_containers:
        found_containers = [soup]

    seen = set()
    for container in found_containers:
        for p in container.find_all(["p", "div", "li"]):
            text = clean_text(p.get_text(" ", strip=True))
            if len(text) < 40:
                continue
            low = text.lower()
            if any(x in low for x in ["cookie", "privacy", "copyright", "subscribe", "登录", "注册", "newsletter"]):
                continue
            key = normalize_title(text[:120])
            if key in seen:
                continue
            seen.add(key)
            paragraphs.append(text)
            if len(paragraphs) >= max_paragraphs:
                return paragraphs
    return paragraphs


def split_sentences(text: str) -> List[str]:
    text = clean_text(text)
    if not text:
        return []
    parts = re.split(r"(?<=[\.\!\?。！？；;])\s+", text)
    return [p.strip() for p in parts if len(p.strip()) >= 20]


def sentence_score(sentence: str) -> int:
    s = sentence.lower()
    score = 0
    for kw in RELEVANCE_KEYWORDS:
        if kw.lower() in s:
            score += 2
    for kw in STRONG_KEYWORDS:
        if kw.lower() in s:
            score += 3
    words = re.findall(r"[a-zA-Z]+", s)
    for w in words:
        if w not in STOPWORDS_EN and len(w) > 4:
            score += 0.05
    if any(k in s for k in ["policy", "standard", "technology", "wastewater", "water", "污水", "废水", "技术", "政策", "标准"]):
        score += 1
    return score


def summarize_body_text(text: str, max_sentences: int = 3, max_chars: int = 420) -> str:
    text = clean_text(text)
    if not text:
        return ""
    sentences = split_sentences(text)
    if not sentences:
        return text[:max_chars]

    scored = [(idx, sent, sentence_score(sent)) for idx, sent in enumerate(sentences)]
    scored.sort(key=lambda x: (-x[2], x[0]))
    top = scored[:max_sentences]
    top_sorted = sorted(top, key=lambda x: x[0])

    summary = " ".join([x[1] for x in top_sorted])
    summary = clean_text(summary)
    if len(summary) > max_chars:
        summary = summary[:max_chars] + "..."
    return summary


@st.cache_data(ttl=60 * 60 * 3, show_spinner=False)
def fetch_article_content(url: str) -> Dict[str, str]:
    soup = fetch_soup(url)
    if not soup:
        return {
            "page_title": "",
            "body_text": "",
            "summary": "",
        }

    page_title = extract_page_title(soup)
    meta_summary = extract_meta_summary(soup)
    paragraphs = extract_body_paragraphs(soup, max_paragraphs=20)
    body_text = " ".join(paragraphs)

    if not body_text and meta_summary:
        body_text = meta_summary

    summary = summarize_body_text(body_text if body_text else meta_summary, max_sentences=3, max_chars=420)
    if not summary:
        summary = meta_summary

    return {
        "page_title": page_title,
        "body_text": body_text,
        "summary": summary,
    }


def is_probably_article_title(text: str) -> bool:
    t = clean_text(text)
    if not t or len(t) < 8 or len(t) > 180:
        return False
    if t.lower() in BAD_LINK_TEXT:
        return False
    if re.fullmatch(r"[\d\-\./年月日: ]+", t):
        return False
    if sum(ch.isalpha() for ch in t) == 0 and sum('\u4e00' <= ch <= '\u9fff' for ch in t) < 3:
        return False
    return True


def extract_date_from_text(text: str) -> Optional[datetime]:
    text = clean_text(text)
    m = re.search(r"(20\d{2})[-/年\.](\d{1,2})[-/月\.](\d{1,2})", text)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=UTC)
        except Exception:
            pass
    m2 = re.search(r"(\d{1,2})[-/](\d{1,2})[-/](20\d{2})", text)
    if m2:
        try:
            return datetime(int(m2.group(3)), int(m2.group(1)), int(m2.group(2)), tzinfo=UTC)
        except Exception:
            pass
    return None


def score_candidate(title: str, href: str, context_text: str, source_type: str) -> int:
    score = 0
    title_l = title.lower()
    href_l = href.lower()
    ctx_l = context_text.lower()

    if any(k in href_l for k in ["article", "detail", "show", "view", "press", "news", "release", ".shtml", ".html", "/posts/"]):
        score += 3
    if extract_date_from_text(context_text):
        score += 2
    if any(kw.lower() in title_l for kw in RELEVANCE_KEYWORDS):
        score += 3
    if any(kw.lower() in ctx_l for kw in RELEVANCE_KEYWORDS):
        score += 1
    if source_type == "news" and any(k in href_l for k in ["news", "press", "release", "briefing", "statement"]):
        score += 3
    if source_type == "cn_journal" and re.search(r"[一-龥]", title):
        score += 2
    return score


def extract_candidates_from_list_page(url: str, source_type: str, max_candidates: int = 25) -> List[Dict[str, Any]]:
    soup = fetch_soup(url)
    if not soup:
        return []

    records = []
    seen = set()

    for a in soup.find_all("a", href=True):
        title = clean_text(a.get_text(" ", strip=True))
        if not is_probably_article_title(title):
            continue

        href = urljoin(url, a.get("href", "").strip())
        if not href.startswith("http"):
            continue
        if href == url:
            continue

        parent_text = ""
        try:
            parent_text = clean_text(a.parent.get_text(" ", strip=True))
        except Exception:
            parent_text = title

        score = score_candidate(title, href, parent_text, source_type)
        if score < 2:
            continue

        date_obj = extract_date_from_text(parent_text)
        key = (normalize_title(title), href)
        if key in seen:
            continue
        seen.add(key)

        records.append({
            "title": title,
            "url": href,
            "published_dt": date_obj,
            "published": parse_date_to_str(date_obj),
            "score_hint": score,
            "context": parent_text[:200],
        })

    records = sorted(records, key=lambda x: (x["score_hint"], x["published"]), reverse=True)
    return records[:max_candidates]


# =============================
# 英文论文（Crossref）
# =============================
def safe_get(d: Dict[str, Any], *keys, default=None):
    cur = d
    for key in keys:
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        else:
            return default
    return cur


def extract_crossref_date(item: Dict[str, Any]) -> Optional[datetime]:
    date_parts_candidates = [
        safe_get(item, "published-print", "date-parts"),
        safe_get(item, "published-online", "date-parts"),
        safe_get(item, "issued", "date-parts"),
        safe_get(item, "created", "date-parts"),
    ]
    for dp in date_parts_candidates:
        if dp and isinstance(dp, list) and len(dp) > 0 and len(dp[0]) >= 1:
            parts = dp[0]
            year = parts[0]
            month = parts[1] if len(parts) >= 2 else 1
            day = parts[2] if len(parts) >= 3 else 1
            try:
                return datetime(year, month, day, tzinfo=UTC)
            except Exception:
                continue
    return None


def get_crossref_article_url(item: Dict[str, Any]) -> str:
    doi = item.get("DOI", "")
    if doi:
        return f"https://doi.org/{doi}"
    links = item.get("link", [])
    if links and isinstance(links, list):
        url = links[0].get("URL")
        if url:
            return url
    return item.get("URL", "")


@st.cache_data(ttl=60 * 60 * 3, show_spinner=False)
def fetch_crossref_articles(journal: str, days: int = 7, rows: int = 15) -> List[Dict[str, Any]]:
    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=days)

    params = {
        "filter": f"from-pub-date:{start_date.date()},until-pub-date:{end_date.date()},container-title:{journal},type:journal-article",
        "sort": "published",
        "order": "desc",
        "rows": rows,
        "select": "DOI,title,abstract,container-title,published-print,published-online,issued,URL,link,author",
        "mailto": "vcanon2000@gmail.com",
    }

    try:
        resp = requests.get(CROSSREF_API, params=params, headers=HEADERS, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        items = data.get("message", {}).get("items", [])
    except Exception:
        return []

    results = []
    for item in items:
        title_list = item.get("title", [])
        title = clean_text(title_list[0]) if title_list else ""
        abstract = clean_text(item.get("abstract", ""))
        pub_date = extract_crossref_date(item)
        if not title:
            continue

        results.append({
            "source_type": "英文论文",
            "journal": journal,
            "title_en": title,
            "abstract_en": abstract,
            "published": parse_date_to_str(pub_date),
            "published_dt": pub_date,
            "url": get_crossref_article_url(item),
            "doi": item.get("DOI", ""),
        })
    return results


def fetch_all_papers(selected_journals: List[str], days: int, rows_per_journal: int, min_relevance_score: int = 2) -> pd.DataFrame:
    all_records = []
    if not selected_journals:
        return pd.DataFrame()

    progress = st.progress(0, text="正在抓取英文论文...")
    total = len(selected_journals)

    for idx, journal in enumerate(selected_journals):
        articles = fetch_crossref_articles(journal, days=days, rows=rows_per_journal)
        for article in articles:
            relevance_score = get_relevance_score(article["title_en"], article["abstract_en"])
            if relevance_score < min_relevance_score:
                continue

            article["title_zh"] = translate_text(article["title_en"]) if article["title_en"] else ""
            article["abstract_zh"] = translate_text(article["abstract_en"]) if article["abstract_en"] else ""
            article["topic"] = classify_topic(article["title_en"], article["abstract_en"])
            article["comment"] = short_relevance_comment(article["title_en"], article["abstract_en"], article["topic"])
            article["relevance_score"] = relevance_score
            all_records.append(article)

        progress.progress((idx + 1) / total, text=f"正在抓取英文论文：{journal}")

    progress.empty()

    if not all_records:
        return pd.DataFrame(columns=[
            "source_type", "journal", "published", "title_en", "title_zh", "abstract_en", "abstract_zh",
            "url", "doi", "topic", "comment", "relevance_score"
        ])

    df = pd.DataFrame(all_records)
    df["norm_title"] = df["title_en"].fillna("").map(normalize_title)
    df = df.drop_duplicates(subset=["doi", "norm_title"], keep="first").drop(columns=["norm_title"])
    df = df.sort_values(by=["relevance_score", "published"], ascending=[False, False]).reset_index(drop=True)
    return df


# =============================
# 中文期刊真实抓取
# =============================
def fetch_chinese_journal_articles(selected_journals: List[str], max_per_journal: int = 6, min_relevance_score: int = 1) -> pd.DataFrame:
    all_records = []
    chosen_sources = [x for x in CHINESE_JOURNAL_SOURCES if x["journal"] in selected_journals]
    if not chosen_sources:
        return pd.DataFrame()

    progress = st.progress(0, text="正在抓取中文期刊...")
    total = len(chosen_sources)

    for idx, src in enumerate(chosen_sources):
        candidates = extract_candidates_from_list_page(src["url"], source_type="cn_journal", max_candidates=max_per_journal * 3)

        count = 0
        for c in candidates:
            if count >= max_per_journal:
                break

            content = fetch_article_content(c["url"])
            summary = content["summary"]
            page_title = content["page_title"]

            title_zh = page_title if page_title else c["title"]
            relevance_score = get_relevance_score(title_zh, summary)
            if relevance_score < min_relevance_score:
                continue

            topic = classify_topic(title_zh, summary)
            comment = short_relevance_comment(title_zh, summary, topic)

            all_records.append({
                "source_type": "中文期刊",
                "journal": src["journal"],
                "published": c["published"],
                "published_dt": c["published_dt"],
                "title_zh": title_zh,
                "title_en": "",
                "abstract_zh": summary if summary else "未从文章页面提取到摘要，已保留原文链接。",
                "abstract_en": "",
                "url": c["url"],
                "doi": "",
                "topic": topic,
                "comment": comment,
                "relevance_score": relevance_score,
            })
            count += 1

        progress.progress((idx + 1) / total, text=f"正在抓取中文期刊：{src['journal']}")

    progress.empty()

    if not all_records:
        return pd.DataFrame(columns=[
            "source_type", "journal", "published", "title_zh", "abstract_zh", "url",
            "topic", "comment", "relevance_score"
        ])

    df = pd.DataFrame(all_records)
    df["norm_title"] = df["title_zh"].fillna("").map(normalize_title)
    df = df.drop_duplicates(subset=["journal", "norm_title", "url"], keep="first").drop(columns=["norm_title"])
    df = df.sort_values(by=["relevance_score", "published"], ascending=[False, False]).reset_index(drop=True)
    return df


# =============================
# 国际新闻升级版
# =============================
def is_within_days(dt_obj: Optional[datetime], days: int) -> bool:
    if not dt_obj:
        return True
    now = datetime.now(UTC)
    return dt_obj.astimezone(UTC) >= now - timedelta(days=days)


def fetch_all_news(
    selected_sources: List[str],
    news_days: int = 7,
    max_per_source: int = 8,
    min_relevance_score: int = 1
) -> pd.DataFrame:
    all_records = []
    active_sources = [x for x in NEWS_SOURCES if x["name"] in selected_sources]
    if not active_sources:
        return pd.DataFrame()

    progress = st.progress(0, text="正在抓取国际新闻...")
    total = len(active_sources)

    for idx, src in enumerate(active_sources):
        candidates = extract_candidates_from_list_page(src["url"], source_type="news", max_candidates=max_per_source * 5)

        count = 0
        for c in candidates:
            if count >= max_per_source:
                break

            if c["published_dt"] and not is_within_days(c["published_dt"], news_days):
                continue

            content = fetch_article_content(c["url"])
            page_title_en = content["page_title"] if content["page_title"] else c["title"]
            body_summary_en = content["summary"]

            relevance_score = get_relevance_score(page_title_en, body_summary_en)
            if relevance_score < min_relevance_score:
                continue

            title_zh = translate_text(page_title_en) if page_title_en else ""
            summary_zh = translate_text(body_summary_en) if body_summary_en else ""

            topic = classify_topic(page_title_en, body_summary_en)
            comment = short_relevance_comment(page_title_en, body_summary_en, topic)

            all_records.append({
                "source_type": "国际新闻",
                "source_name": src["name"],
                "source_priority": src["priority"],
                "published": c["published"],
                "published_dt": c["published_dt"],
                "title_en": page_title_en,          # 正文页标题
                "title_zh": title_zh,               # 正文页标题中文
                "summary_en": body_summary_en,      # 正文总结英文
                "summary_zh": summary_zh,           # 正文总结中文
                "url": c["url"],
                "topic": topic,
                "comment": comment,
                "relevance_score": relevance_score,
            })
            count += 1

        progress.progress((idx + 1) / total, text=f"正在抓取国际新闻：{src['name']}")

    progress.empty()

    if not all_records:
        return pd.DataFrame(columns=[
            "source_type", "source_name", "published", "title_en", "title_zh", "summary_en", "summary_zh",
            "url", "topic", "comment", "relevance_score", "source_priority"
        ])

    df = pd.DataFrame(all_records)
    df["norm_title"] = df["title_en"].fillna("").map(normalize_title)
    df["domain"] = df["url"].fillna("").map(lambda x: urlparse(x).netloc.lower())

    # 强去重
    df = df.drop_duplicates(subset=["norm_title"], keep="first")
    df = df.drop_duplicates(subset=["url"], keep="first")
    df = df.drop_duplicates(subset=["source_name", "published", "norm_title"], keep="first")

    df = df.sort_values(
        by=["source_priority", "relevance_score", "published"],
        ascending=[False, False, False]
    ).reset_index(drop=True)

    return df.drop(columns=["norm_title", "domain"], errors="ignore")


def build_today_news_picks(news_df: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    if news_df.empty:
        return news_df

    def recency_bonus(published_value: str) -> int:
        dt = try_parse_any_date(published_value)
        if not dt:
            return 0
        days_diff = (datetime.now(UTC) - dt.astimezone(UTC)).days
        if days_diff <= 1:
            return 4
        if days_diff <= 3:
            return 3
        if days_diff <= 7:
            return 2
        return 1

    temp = news_df.copy()
    temp["pick_score"] = (
        temp["relevance_score"].fillna(0) * 3
        + temp["source_priority"].fillna(0)
        + temp["published"].fillna("").map(recency_bonus)
    )
    temp = temp.sort_values(
        by=["pick_score", "relevance_score", "source_priority", "published"],
        ascending=[False, False, False, False]
    )
    return temp.head(top_n)


# =============================
# 过滤函数
# =============================
def apply_filter_papers(df: pd.DataFrame, keyword: str, topic_filter: str) -> pd.DataFrame:
    if df.empty:
        return df
    filtered = df.copy()
    if keyword:
        kw = keyword.lower().strip()
        filtered = filtered[
            filtered["title_en"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["title_zh"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["abstract_en"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["abstract_zh"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["journal"].fillna("").str.lower().str.contains(kw, na=False)
        ]
    if topic_filter != "全部":
        filtered = filtered[filtered["topic"] == topic_filter]
    return filtered.reset_index(drop=True)


def apply_filter_cn(df: pd.DataFrame, keyword: str, topic_filter: str) -> pd.DataFrame:
    if df.empty:
        return df
    filtered = df.copy()
    if keyword:
        kw = keyword.lower().strip()
        filtered = filtered[
            filtered["title_zh"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["abstract_zh"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["journal"].fillna("").str.lower().str.contains(kw, na=False)
        ]
    if topic_filter != "全部":
        filtered = filtered[filtered["topic"] == topic_filter]
    return filtered.reset_index(drop=True)


def apply_filter_news(df: pd.DataFrame, keyword: str, topic_filter: str) -> pd.DataFrame:
    if df.empty:
        return df
    filtered = df.copy()
    if keyword:
        kw = keyword.lower().strip()
        filtered = filtered[
            filtered["title_en"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["title_zh"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["summary_en"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["summary_zh"].fillna("").str.lower().str.contains(kw, na=False)
            | filtered["source_name"].fillna("").str.lower().str.contains(kw, na=False)
        ]
    if topic_filter != "全部":
        filtered = filtered[filtered["topic"] == topic_filter]
    return filtered.reset_index(drop=True)


def to_csv_download(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


# =============================
# 展示函数
# =============================
def render_paper_card(row: pd.Series):
    st.markdown("---")
    st.markdown(f"### {row['title_zh'] if row.get('title_zh', '') else row.get('title_en', '')}")
    st.caption(f"期刊：{row.get('journal', '')} ｜ 日期：{row.get('published', '')} ｜ 主题：{row.get('topic', '')} ｜ 相关性分：{row.get('relevance_score', 0)}")

    if row.get("title_en", ""):
        with st.expander("查看英文标题"):
            st.write(row["title_en"])

    if row.get("abstract_zh", ""):
        st.markdown("**摘要（中文）**")
        st.write(row["abstract_zh"])
    else:
        st.info("暂未获取到摘要，已保留原文链接。")

    if row.get("abstract_en", ""):
        with st.expander("查看英文摘要"):
            st.write(row["abstract_en"])

    st.markdown("**运行关联解读**")
    st.write(row.get("comment", ""))

    c1, c2 = st.columns([1, 1])
    with c1:
        if row.get("url", ""):
            st.link_button("打开原文链接", row["url"], use_container_width=True)
    with c2:
        if row.get("doi", ""):
            st.code(row["doi"], language=None)


def render_cn_card(row: pd.Series):
    st.markdown("---")
    st.markdown(f"### {row['title_zh']}")
    st.caption(f"期刊：{row.get('journal', '')} ｜ 日期：{row.get('published', '')} ｜ 主题：{row.get('topic', '')} ｜ 相关性分：{row.get('relevance_score', 0)}")
    st.markdown("**摘要/导语（中文）**")
    st.write(row.get("abstract_zh", ""))
    st.markdown("**运行关联解读**")
    st.write(row.get("comment", ""))
    if row.get("url", ""):
        st.link_button("打开期刊原文页", row["url"], use_container_width=True)


def render_news_card(row: pd.Series):
    st.markdown("---")
    st.markdown(f"### {row['title_zh'] if row.get('title_zh', '') else row.get('title_en', '')}")
    st.caption(f"来源：{row.get('source_name', '')} ｜ 日期：{row.get('published', '')} ｜ 主题：{row.get('topic', '')} ｜ 相关性分：{row.get('relevance_score', 0)}")

    if row.get("title_en", ""):
        with st.expander("查看英文原标题"):
            st.write(row["title_en"])

    if row.get("summary_zh", ""):
        st.markdown("**正文总结（中文）**")
        st.write(row["summary_zh"])
    else:
        st.info("未提取到正文总结，已保留原文链接。")

    if row.get("summary_en", ""):
        with st.expander("查看英文总结"):
            st.write(row["summary_en"])

    st.markdown("**解读**")
    st.write(row.get("comment", ""))

    if row.get("url", ""):
        st.link_button("打开新闻原文", row["url"], use_container_width=True)


# =============================
# 页面主体
# =============================
st.title("📚 污水处理前沿论文 + 中文期刊 + 国际新闻 App")
st.markdown("一次点击，同时更新 **英文论文、中文期刊真实抓取、国际水务/污水处理新闻**。")

with st.sidebar:
    st.header("更新设置")

    selected_journals = st.multiselect("英文期刊（默认全选）", options=JOURNAL_LIST, default=JOURNAL_LIST)
    selected_chinese = st.multiselect(
        "中文期刊（默认全选）",
        options=[x["journal"] for x in CHINESE_JOURNAL_SOURCES],
        default=[x["journal"] for x in CHINESE_JOURNAL_SOURCES]
    )
    selected_news = st.multiselect(
        "国际新闻源（默认全选）",
        options=[x["name"] for x in NEWS_SOURCES],
        default=[x["name"] for x in NEWS_SOURCES]
    )

    days = st.slider("英文论文检索最近多少天", min_value=1, max_value=30, value=7)
    news_days = st.slider("国际新闻检索最近多少天", min_value=1, max_value=30, value=7)
    rows_per_journal = st.slider("每本英文期刊最多抓取篇数", min_value=5, max_value=30, value=10)
    cn_per_journal = st.slider("每本中文期刊最多抓取篇数", min_value=3, max_value=12, value=5)
    news_per_source = st.slider("每个国际新闻源最多抓取条数", min_value=3, max_value=12, value=6)
    min_relevance_score = st.slider("相关性阈值", min_value=1, max_value=8, value=2)

    keyword = st.text_input("关键词筛选（可选）", placeholder="如：污泥 / 再生水 / machine learning / denitrification")
    topic_filter = st.selectbox("主题筛选", options=["全部"] + list(TOPIC_KEYWORDS.keys()) + ["其他"], index=0)

    run_btn = st.button("开始更新", type="primary", use_container_width=True)

    st.markdown("---")
    st.caption("这版新增：国际新闻可按最近多少天筛选；每条新闻会抓正文页标题、翻译标题并对正文做总结。")

# session
if "papers_df" not in st.session_state:
    st.session_state["papers_df"] = pd.DataFrame()
if "cn_df" not in st.session_state:
    st.session_state["cn_df"] = pd.DataFrame()
if "news_df" not in st.session_state:
    st.session_state["news_df"] = pd.DataFrame()

if run_btn:
    with st.spinner("正在同步更新三类内容，请稍候..."):
        st.session_state["papers_df"] = fetch_all_papers(
            selected_journals=selected_journals,
            days=days,
            rows_per_journal=rows_per_journal,
            min_relevance_score=min_relevance_score,
        )
        st.session_state["cn_df"] = fetch_chinese_journal_articles(
            selected_journals=selected_chinese,
            max_per_journal=cn_per_journal,
            min_relevance_score=max(1, min_relevance_score - 1),
        )
        st.session_state["news_df"] = fetch_all_news(
            selected_sources=selected_news,
            news_days=news_days,
            max_per_source=news_per_source,
            min_relevance_score=max(1, min_relevance_score - 1),
        )

papers_df = apply_filter_papers(st.session_state["papers_df"], keyword, topic_filter)
cn_df = apply_filter_cn(st.session_state["cn_df"], keyword, topic_filter)
news_df = apply_filter_news(st.session_state["news_df"], keyword, topic_filter)
today_picks = build_today_news_picks(news_df, top_n=5) if not news_df.empty else pd.DataFrame()

# 首页三栏
c1, c2, c3 = st.columns(3)

with c1:
    st.subheader("今日论文更新")
    st.metric("英文论文数", len(papers_df))
    if not papers_df.empty:
        top_p = papers_df.sort_values(by=["relevance_score", "published"], ascending=[False, False]).head(5)
        for _, row in top_p.iterrows():
            st.markdown(f"- **{row['title_zh'] if row['title_zh'] else row['title_en']}**")
            st.caption(f"{row['journal']} ｜ {row['published']} ｜ 分值 {row['relevance_score']}")
    else:
        st.info("暂无符合条件的英文论文。")

with c2:
    st.subheader("今日中文期刊更新")
    st.metric("中文期刊条目", len(cn_df))
    if not cn_df.empty:
        top_c = cn_df.sort_values(by=["relevance_score", "published"], ascending=[False, False]).head(5)
        for _, row in top_c.iterrows():
            st.markdown(f"- **{row['title_zh']}**")
            st.caption(f"{row['journal']} ｜ {row['published']} ｜ 分值 {row['relevance_score']}")
    else:
        st.info("暂无符合条件的中文期刊内容。")

with c3:
    st.subheader("今日国际污水/水务新闻")
    st.metric("国际新闻数", len(news_df))
    if not today_picks.empty:
        for _, row in today_picks.iterrows():
            st.markdown(f"- **{row['title_zh'] if row['title_zh'] else row['title_en']}**")
            st.caption(f"{row['source_name']} ｜ {row['published']} ｜ 分值 {row['relevance_score']}")
    else:
        st.info("暂无符合条件的国际新闻。")

st.markdown("---")

m1, m2, m3, m4 = st.columns(4)
m1.metric("英文论文", len(papers_df))
m2.metric("中文期刊", len(cn_df))
m3.metric("国际新闻", len(news_df))
m4.metric("生成时间", datetime.now(LOCAL_TZ).strftime("%m-%d %H:%M"))

tab1, tab2, tab3, tab4 = st.tabs(["英文论文", "中文期刊", "国际新闻", "今日重点推荐"])

with tab1:
    st.markdown("### 英文论文详情")
    if not papers_df.empty:
        st.download_button(
            "下载英文论文 CSV",
            data=to_csv_download(papers_df),
            file_name=f"papers_{datetime.now(LOCAL_TZ).strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
            use_container_width=True,
        )
        with st.expander("查看英文论文表格总览"):
            st.dataframe(
                papers_df[["published", "journal", "topic", "relevance_score", "title_zh", "title_en", "url"]],
                use_container_width=True,
                hide_index=True,
            )
        for _, row in papers_df.iterrows():
            render_paper_card(row)
    else:
        st.info("暂无符合条件的英文论文。")

with tab2:
    st.markdown("### 中文期刊详情")
    if not cn_df.empty:
        st.download_button(
            "下载中文期刊 CSV",
            data=to_csv_download(cn_df),
            file_name=f"cn_journals_{datetime.now(LOCAL_TZ).strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
            use_container_width=True,
        )
        with st.expander("查看中文期刊表格总览"):
            st.dataframe(
                cn_df[["published", "journal", "topic", "relevance_score", "title_zh", "url"]],
                use_container_width=True,
                hide_index=True,
            )
        for _, row in cn_df.iterrows():
            render_cn_card(row)
    else:
        st.info("暂无符合条件的中文期刊内容。")

with tab3:
    st.markdown("### 国际新闻详情")
    if not news_df.empty:
        st.download_button(
            "下载国际新闻 CSV",
            data=to_csv_download(news_df),
            file_name=f"intl_news_{datetime.now(LOCAL_TZ).strftime('%Y%m%d_%H%M')}.csv",
            mime="text/csv",
            use_container_width=True,
        )
        with st.expander("查看国际新闻表格总览"):
            st.dataframe(
                news_df[["published", "source_name", "topic", "relevance_score", "title_zh", "title_en", "url"]],
                use_container_width=True,
                hide_index=True,
            )
        for _, row in news_df.iterrows():
            render_news_card(row)
    else:
        st.info("暂无符合条件的国际新闻。")

with tab4:
    st.markdown("### 今日重点推荐")
    if not today_picks.empty:
        st.write("这里优先展示**相关性高、来源优先级高、时间更近**的国际新闻。")
        for _, row in today_picks.iterrows():
            render_news_card(row)
    else:
        st.info("暂无可推荐的国际新闻。")

st.markdown("---")
st.caption("说明：英文论文以 Crossref 元数据为主；中文期刊为真实页面抓取；国际新闻支持按最近天数筛选，并会抓正文页标题、翻译中文标题、提取正文后自动生成总结。个别源若页面结构变化或访问受限，会自动跳过，不影响整体运行。")
