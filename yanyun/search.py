"""检索层：先用 RSS 把候选捞出来，再按"整段命中"筛。

上一版的教训写在这里，别再犯：
  · 用二元组切词 → "航行警告" 被拆成 "警告"，于是任何带"警告"的新闻都命中。
  · 不卡时效 → 2022 年的归档稿混进今天的结果。
  · 不卡主体 → 查询里最关键的实体名可以缺席，命中却照样算数。

所以现在的匹配是：**按空格切段、整段子串命中、第一段（主体）必须出现、
超过 45 天的条目直接丢掉**。宁可召回少，不要噪声多——
噪声多的检索，等于给模型喂毒。
"""
from __future__ import annotations

import concurrent.futures as cf
import re
import ssl
import time
import urllib3
from dataclasses import dataclass, field
from typing import Iterable, Optional

import feedparser
import requests

try:  # 港台信源是繁体、大陆是简体；不做归一，跨区检索会静默失败
    from zhconv import convert as _zh_convert

    def _to_simplified(text: str) -> str:
        return _zh_convert(text, "zh-cn")
except ImportError:  # 没装就退化成原样：宁可少召回，也不要报错
    def _to_simplified(text: str) -> str:
        return text

from .sources import Registry, Source

urllib3.disable_warnings()  # 本机走代理，部分站点证书链不完整

_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
_TIER_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
MAX_AGE_DAYS = 45
MIN_COVERAGE = 0.5


@dataclass
class Hit:
    title: str
    url: str
    source_id: str
    source_name: str
    tier: str
    published: str = ""
    published_ts: float = 0.0
    summary: str = ""
    matched: list[str] = field(default_factory=list)
    score: float = 0.0

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "url": self.url,
            "source": self.source_name,
            "tier": self.tier,
            "published": self.published,
            "matched": self.matched,
            "score": round(self.score, 2),
        }


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", _to_simplified((text or "").lower()))


def _segments(query: str) -> list[str]:
    return [s for s in re.split(r"\s+", (query or "").strip()) if s]


def match_score(query: str, title: str, summary: str) -> tuple[float, list[str]]:
    """整段命中才算数；查询第一段是主体，必须出现。

    返回 (score, matched_segments)。score=0 表示不合格。
    """
    segs = _segments(query)
    if not segs:
        return 0.0, []
    t, s = _norm(title), _norm(summary)
    subject = _norm(segs[0])
    if not subject or (subject not in t and subject not in s):
        return 0.0, []

    matched = [seg for seg in segs if _norm(seg) and _norm(seg) in (t + s)]
    coverage = len(matched) / len(segs)
    if coverage < MIN_COVERAGE:
        return 0.0, []
    # 命中的段太短（单字）时基本是噪声
    if all(len(_norm(seg)) <= 1 for seg in matched):
        return 0.0, []
    title_bonus = 0.4 if subject in t else 0.0
    return coverage + title_bonus, matched


_FEED_CACHE: dict[str, tuple[float, list[dict]]] = {}
_CACHE_TTL = 300.0


def fetch_feed(source: Source, timeout: float = 10.0) -> list[dict]:
    """抓一个 RSS。失败返回空——一个源挂了不该拖垮整轮检索。"""
    cached = _FEED_CACHE.get(source.feed or "")
    if cached and time.time() - cached[0] < _CACHE_TTL:
        return cached[1]
    try:
        resp = requests.get(
            source.feed, timeout=timeout, headers={"User-Agent": _UA}, verify=False
        )
        parsed = feedparser.parse(resp.content)
        items = []
        for entry in parsed.entries[:100]:
            ts = 0.0
            struct = entry.get("published_parsed") or entry.get("updated_parsed")
            if struct:
                try:
                    ts = time.mktime(struct)
                except (OverflowError, ValueError):
                    ts = 0.0
            items.append(
                {
                    "title": (entry.get("title") or "").strip(),
                    "url": (entry.get("link") or "").strip(),
                    "summary": re.sub(r"<[^>]+>", " ", entry.get("summary") or "").strip(),
                    "published": (entry.get("published") or entry.get("updated") or "")[:32],
                    "ts": ts,
                }
            )
        _FEED_CACHE[source.feed or ""] = (time.time(), items)
        return items
    except (requests.RequestException, ssl.SSLError, OSError, ValueError):
        return []


def search(
    queries: Iterable[str],
    registry: Registry,
    max_per_query: int = 4,
    timeout: float = 10.0,
    workers: int = 8,
    max_age_days: int = MAX_AGE_DAYS,
) -> list[Hit]:
    """在登记的 RSS 里检索，返回按（tier, 得分）排序的候选。"""
    queries = [q for q in queries if q and q.strip()]
    if not queries:
        return []

    sources = registry.feeds()
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        feed_results = list(pool.map(lambda s: (s, fetch_feed(s, timeout)), sources))

    now = time.time()
    stale_after = max_age_days * 86400
    hits: list[Hit] = []
    for source, items in feed_results:
        for item in items:
            if not item["url"] or not item["title"]:
                continue
            ts = item.get("ts") or 0.0
            if ts and now - ts > stale_after:
                continue  # 旧稿不进候选

            best_score, best_hit = 0.0, []
            for query in queries:
                score, matched = match_score(query, item["title"], item["summary"])
                # 没有日期的条目要求更高的分数，避免无从判断的新旧
                if score and not ts and score < 0.9:
                    continue
                if score > best_score:
                    best_score, best_hit = score, matched
            if best_score <= 0:
                continue

            hits.append(
                Hit(
                    title=item["title"],
                    url=item["url"],
                    source_id=source.id,
                    source_name=source.name,
                    tier=source.tier,
                    published=item["published"],
                    published_ts=ts,
                    summary=item["summary"][:200],
                    matched=best_hit,
                    score=best_score,
                )
            )

    # 去重：同 URL，或标题高度重合（通稿转载）
    seen_urls: set[str] = set()
    seen_titles: list[set[str]] = []
    unique: list[Hit] = []
    for hit in sorted(hits, key=lambda h: (_TIER_ORDER.get(h.tier, 9), -h.score)):
        if hit.url in seen_urls:
            continue
        grams = set(re.findall(r".{2}", _norm(hit.title)))
        if any(len(grams & other) / max(len(grams | other), 1) > 0.7 for other in seen_titles):
            continue
        seen_urls.add(hit.url)
        seen_titles.append(grams)
        unique.append(hit)

    return unique[: max_per_query * max(len(queries), 1)]
