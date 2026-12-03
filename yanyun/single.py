"""单文起推：从一篇文章的**措辞缝隙**里起一条可证伪的结论。

模式 A 的假设来自"两篇说法不一样"；但只有一篇时，没有参照物，
所以起推点必须换成文章内部的信号——那些作者不自觉留下的痕迹：

  模糊化   约 / 左右 / 超过 / 多名      → 数字被处理过
  匿名源   据透露 / 知情人士 / 据悉      → 有人不希望具名
  被动式   被要求 / 被安排              → 动作主体被藏起来
  绝对化   首次 / 唯一 / 从未 / 全部     → 通常经不起核对

这四类都不需要外部知识就能判定"这里有一根线"，
但它们的结论必须靠检索来验证——这正是模式 B 的闭环。
"""
from __future__ import annotations

import re
from typing import Optional

from .graph import EvidenceBase
from .schema import Clue, Hypothesis, stable_id

_PATTERNS: list[tuple[str, re.Pattern, str, str]] = [
    (
        "vague_number",
        # 必须绑定数字，否则「近」会命中「習近平」、「余」会命中「剩餘」
        re.compile(
            r"(?:约|大约|超过|不足|近|至少|至多|接近)\s*\d"
            r"|\d[\d,.]*\s*(?:余|多|左右|以上|以下|万|亿)?"
        ),
        "数字被模糊化",
        "应在备案、财报或统计口径中找到同一指标的具体数值，"
        "并看它是否落在原文给的模糊区间之外。",
    ),
    (
        "anonymous_source",
        re.compile(r"(有消息称|消息人士|知情人士|不愿具名|据透露|据悉|据了解|业内人士)"),
        "信息由不愿具名的一方释放",
        "应在官方渠道或当事方声明中找到几乎相同的措辞——"
        "若找不到，这条表述的来源需要打问号。",
    ),
    (
        "passive_voice",
        re.compile(r"(被要求|被安排|被通知|被曝|被指)"),
        "动作的主体被隐去",
        "应能在其他材料里确认是谁做出的这个决定，以及为什么由他做。",
    ),
    (
        "absolute_claim",
        re.compile(r"(首次|唯一|从未|无一|全部|彻底|完全)"),
        "绝对化表述",
        "应能找到至少一个反例；找不到才说明这句话站得住。",
    ),
]


def _hit(clue: Clue) -> Optional[tuple[str, str, str]]:
    text = clue.content or clue.excerpt
    for key, pattern, label, prediction in _PATTERNS:
        if pattern.search(text):
            return key, label, prediction
    return None


_ORG_TAIL = ("公司", "集团", "科技", "物流", "银行", "研究院", "管理局", "委员会",
             "大学", "医院", "能源", "地产", "海事局", "航空公司", "保险公司", "通讯社")


def _looks_like_org(name: str) -> bool:
    return len(name) >= 2 and (name.endswith(_ORG_TAIL) or name.endswith("办") or name.endswith("会"))


def _subject(clue: Clue, base: EvidenceBase, preferred: tuple[str, ...] = ()) -> str:
    """主体优先级：题材包专名 > 机构后缀名 > 全文最高频实体 > 标题。

    之前直接用"最高频实体"，结果把「生吞活剝」这种引号里的口语当成了主体——
    名字选错，检索就全是噪声，后面全错。
    """
    names = set(preferred)

    def score(entity: str) -> tuple[int, int]:
        hits = len(base.entity_index.get(entity, []))
        rank = 3 if entity in names else (2 if _looks_like_org(entity) else 1)
        return rank, hits

    candidates = [e for e in base.entity_index if 2 <= len(e) <= 12]
    if clue.entities:
        same = [e for e in clue.entities if e in base.entity_index]
        if same:
            candidates = same
    if candidates:
        return max(candidates, key=score)
    # 没有任何像样的实体时，用标题的开头当主体（而不是引号里的成语）
    title = (clue.source_title or "").split("　")[0]
    title = re.split(r"[，。、：！？\s]", title)[0]
    return title[:12] or "该主体"


def single_article_hypotheses(base: EvidenceBase, max_h: int = 4,
                              preferred_names: tuple[str, ...] = ()) -> list[Hypothesis]:
    """从单篇（或少源）材料里起推：一条线索只贡献一条假设。"""
    out: list[Hypothesis] = []
    used: dict[str, int] = {}

    for clue in base.clues:
        found = _hit(clue)
        if found is None:
            continue
        key, label, prediction = found
        entity = _subject(clue, base, preferred_names)
        if used.get((key, entity), 0) >= 1:  # 同一主体同一类信号只出一条，避免同质堆叠
            continue
        used[(key, entity)] = used.get((key, entity), 0) + 1
        out.append(
            Hypothesis(
                hypothesis=(
                    f"{entity} 这条表述存在「{label}」——"
                    f"该写法通常意味着有人在控制信息的精度或归属。"
                ),
                type="counterfactual" if key == "vague_number" else "motive",
                trigger_clue_ids=[clue.clue_id],
                falsifiable_prediction=prediction,
                confidence_prior="medium",
                probe={
                    "kind": "document_lookup",
                    "entity": entity,
                    "label": label,
                    "hint": prediction,
                },
            )
        )
        if len(out) >= max_h:
            break
    return out
