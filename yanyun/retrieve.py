"""模式 B 的求证循环：一条结论 → 生成查询 → 检索 → 抓正文 → 重算 → 看门槛。

和"随便搜搜"的区别全在纪律上：
  1. 每个假设必须同时生成**证实**与**推翻**两批查询。只搜证实的是找背书。
  2. 命中的正文要过锚点校验，摘要永远不进证据图。
  3. 门槛按**独立信源组**算，不按篇数算——十篇通稿算一个论据。
  4. 查过什么、在哪查、结果几条，全部留痕；找不到也要写进去。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from .fetch import Article, FetchError, fetch_url
from .graph import EvidenceBase, evidence_pool
from .schema import Hypothesis, Verdict
from .search import search
from .sources import Registry
from .topics import Topic


@dataclass
class Thresholds:
    """论据门槛。只对模式 B 的结论升级生效，但报告里对 A 也照实显示。"""

    min_groups: int = 2          # 至少几个独立信源组
    min_authoritative: int = 1   # 至少几个 A 级（公告/备案/判决/财报）
    max_rounds: int = 3          # 检索轮次上限
    max_sources: int = 12        # 单轮最多抓取篇数
    require_refutation: bool = True  # 强制尝试推翻

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class RoundLog:
    round: int
    queries: list[str] = field(default_factory=list)
    hits: int = 0
    fetched: list[str] = field(default_factory=list)
    added_clues: int = 0
    note: str = ""

    def to_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class RetrievalResult:
    hypothesis: str
    rounds: list[RoundLog] = field(default_factory=list)
    added_articles: list[Article] = field(default_factory=list)
    met: bool = False
    groups: int = 0
    authoritative: int = 0
    verdict: Optional[Verdict] = None
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "hypothesis": self.hypothesis,
            "met": self.met,
            "groups": self.groups,
            "authoritative": self.authoritative,
            "reason": self.reason,
            "added_articles": [
                {"url": a.url, "title": a.title, "tier": a.tier} for a in self.added_articles
            ],
            "rounds": [r.to_dict() for r in self.rounds],
        }


def build_queries(hypothesis: Hypothesis, base: EvidenceBase,
                  topic: Optional[Topic]) -> tuple[list[str], list[str]]:
    """证实查询 / 推翻查询。成对生成是硬要求。"""
    entities: list[str] = []
    for cid in hypothesis.trigger_clue_ids:
        clue = base.clue(cid)
        if clue:
            for entity in clue.entities:
                if entity not in entities:
                    entities.append(entity)
    entities = entities[:3]
    subject = entities[0] if entities else hypothesis.hypothesis[:12]

    actions: list[str] = []
    if topic:
        for action, keywords in topic.action_types.items():
            if action in hypothesis.hypothesis or any(kw in hypothesis.hypothesis for kw in keywords):
                actions.append(action)
    actions = actions[:2]

    confirm = [f"{subject} {action}" for action in actions] or [subject]
    if entities[1:]:
        confirm.append(" ".join([subject, entities[1]]))

    refute: list[str] = []
    for action in actions or [""]:
        refute.append(f"{subject} {action} 否认".strip())
        refute.append(f"{subject} {action} 更正".strip())
    if not refute:
        refute = [f"{subject} 更正", f"{subject} 否认"]
    return confirm, refute


def _count_support(base: EvidenceBase, verdict: Optional[Verdict]) -> tuple[int, int]:
    if verdict is None:
        return 0, 0
    clues = [base.clue(cid) for cid in verdict.supporting_clue_ids]
    clues = [c for c in clues if c]
    groups = {c.independence_group for c in clues if c.independence_group}
    authoritative = {c.clue_id for c in clues if (c.tier or "C") == "A"}
    return len(groups), len(authoritative)


def run_retrieval(
    hypothesis: Hypothesis,
    articles: list[Article],
    base: EvidenceBase,
    backend,
    topic: Optional[Topic],
    registry: Registry,
    thresholds: Thresholds,
    rebuild: Callable[[list[Article]], EvidenceBase],
    on_progress: Optional[Callable[[str], None]] = None,
) -> RetrievalResult:
    """跑求证循环。每一轮：查 → 抓 → 重算 → 看门槛。"""
    result = RetrievalResult(hypothesis=hypothesis.hypothesis)
    pool_articles = list(articles)
    seen_urls = {a.url for a in pool_articles}
    log_fn = on_progress or (lambda _m: None)

    for round_no in range(1, thresholds.max_rounds + 1):
        confirm, refute = build_queries(hypothesis, base, topic)
        queries = confirm + (refute if thresholds.require_refutation else [])
        log = RoundLog(round=round_no, queries=queries)
        log_fn(f"第 {round_no} 轮：检索 {len(queries)} 条查询")

        hits = [h for h in search(queries, registry) if h.url not in seen_urls]
        hits = hits[: thresholds.max_sources]
        log.hits = len(hits)

        if not hits:
            log.note = "没有新的候选；可能只有同源转载，或这批信源没覆盖到"
            result.rounds.append(log)
            break

        fetched_any = False
        for hit in hits:
            try:
                article = fetch_url(hit.url, timeout=15.0)
            except FetchError:
                continue
            article.tier = hit.tier
            article.source_domain = hit.source_name
            pool_articles.append(article)
            seen_urls.add(hit.url)
            log.fetched.append(hit.url)
            fetched_any = True

        log_fn(f"第 {round_no} 轮：抓取成功 {len(log.fetched)} 篇")

        if not fetched_any:
            log.note = "候选都抓不到正文（反爬或超时），本轮无新增"
            result.rounds.append(log)
            break

        base = rebuild(pool_articles)
        pool_text = evidence_pool(base, hypothesis.trigger_clue_ids, hops=1)
        verdict = backend.adjudicate(hypothesis, base, pool_text)
        result.verdict = verdict
        result.groups, result.authoritative = _count_support(base, verdict)
        log.added_clues = len(base.clues)
        result.rounds.append(log)

        if result.groups >= thresholds.min_groups and result.authoritative >= thresholds.min_authoritative:
            result.met = True
            result.reason = (
                f"达到门槛：{result.groups} 个独立信源组、{result.authoritative} 个 A 级来源"
            )
            break
        log_fn(
            f"第 {round_no} 轮：{result.groups} 组 / {result.authoritative} 个 A 级，"
            f"未达 {thresholds.min_groups} 组 + {thresholds.min_authoritative} 个 A 级"
        )

    if not result.met and not result.reason:
        if result.groups == 0 and result.authoritative == 0:
            result.reason = "检索未补充到可用证据；结论维持原判，缺口保留"
        else:
            result.reason = (
                f"用尽 {len(result.rounds)} 轮仍未达标："
                f"{result.groups} 组 / {result.authoritative} 个 A 级"
            )
    result.added_articles = [a for a in pool_articles if a not in articles]
    return result
