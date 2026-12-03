"""信源登记表：谁算权威，谁只是转述。

一条硬规矩：**权威不是"名气大"，是"能出原文"。**
所以 A 级全是发公告、发预算、发判决的机构；通讯社和智库是 B；
市场化媒体一律 C——它们可以交叉验证，但不能单独承重。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

_TIER_ORDER = {"A": 0, "B": 1, "C": 2, "D": 3}
_DATA = Path(__file__).resolve().parent / "data" / "sources.json"


@dataclass
class Source:
    id: str
    name: str
    tier: str
    region: str = ""
    kind: str = "media"
    feed: Optional[str] = None
    site: Optional[str] = None
    note: str = ""

    @property
    def has_feed(self) -> bool:
        return bool(self.feed)


@dataclass
class Registry:
    sources: list[Source] = field(default_factory=list)
    version: int = 0
    updated: str = ""

    def feeds(self, tiers: Optional[set[str]] = None) -> list[Source]:
        items = [s for s in self.sources if s.has_feed]
        if tiers:
            items = [s for s in items if s.tier in tiers]
        return sorted(items, key=lambda s: (_TIER_ORDER.get(s.tier, 9), s.name))

    def by_tier(self, tier: str) -> list[Source]:
        return [s for s in self.sources if s.tier == tier]

    def get(self, source_id: str) -> Optional[Source]:
        return next((s for s in self.sources if s.id == source_id), None)

    def authoritative_without_feed(self) -> list[Source]:
        """A 级但抓不到的源——它们的内容需要人工/直连补，报告里要显式提示。"""
        return [s for s in self.sources if s.tier == "A" and not s.has_feed]


def load_registry(path: Optional[str | Path] = None) -> Registry:
    data = json.loads(Path(path or _DATA).read_text(encoding="utf-8"))
    sources = [
        Source(
            id=str(item["id"]),
            name=str(item["name"]),
            tier=str(item.get("tier", "C")).upper()[:1],
            region=str(item.get("region", "")),
            kind=str(item.get("kind", "media")),
            feed=item.get("feed"),
            site=item.get("site"),
            note=str(item.get("note", "")),
        )
        for item in data.get("sources", [])
    ]
    return Registry(
        sources=sources,
        version=int(data.get("version", 0)),
        updated=str(data.get("updated", "")),
    )
