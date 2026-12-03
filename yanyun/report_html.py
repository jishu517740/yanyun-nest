"""HTML 报告：给"看"而不是给"读终端"的那一版。

排版原则只有三条：
  1. 结论一句话一行，不截断、不腰斩——半句话比错话更伤。
  2. 一眼能分出"哪条能信"：左侧色条 + 徽章，颜色只用来表示置信层级。
  3. 证据折叠在结论下面：想看细节再展开，不干扰主判断。
"""
from __future__ import annotations

from datetime import datetime
from html import escape

from .pipeline import Investigation

_TIER = {"confirmed": "ok", "probable": "warn", "speculative": "info", "rejected": "bad"}

_CSS = """
:root{
  --paper:#faf8f4; --card:#fffefb; --ink:#1e2227; --ink2:#4a5158; --ink3:#8a9099;
  --line:#e6e0d4; --gold:#9a7635; --ok:#2f7d54; --warn:#a8761f; --info:#3d6fa8; --bad:#a8464f;
}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);
  font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",system-ui,sans-serif;
  font-size:15px;line-height:1.75}
.wrap{max-width:940px;margin:0 auto;padding:56px 28px 90px}
h1,h2,h3{font-family:"Songti SC","Noto Serif SC",Georgia,serif;font-weight:600;letter-spacing:.01em;margin:0}
header{border-bottom:2px solid var(--ink);padding-bottom:18px;margin-bottom:26px}
header h1{font-size:26px}
.meta{margin-top:8px;font-size:12.5px;color:var(--ink3);letter-spacing:.02em}
.meta b{color:var(--ink2);font-weight:500}
.quota{border-left:3px solid var(--gold);background:#fdf8ec;padding:12px 16px;border-radius:0 8px 8px 0;
  font-size:13.5px;color:var(--ink2);margin:22px 0}
.section{margin:38px 0 12px;display:flex;align-items:center;gap:14px}
.section h2{font-size:17px;white-space:nowrap}
.section .rule{flex:1;height:1px;background:linear-gradient(90deg,var(--line),transparent)}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:20px 22px;margin:12px 0;
  border-left:3px solid var(--line)}
.card.ok{border-left-color:var(--ok)} .card.warn{border-left-color:var(--warn)}
.card.info{border-left-color:var(--info)} .card.bad{border-left-color:var(--bad)}
.badge{display:inline-block;font-size:11.5px;letter-spacing:.06em;padding:2px 10px;border-radius:999px;
  border:1px solid currentColor;margin-right:8px}
.badge.ok{color:var(--ok)} .badge.warn{color:var(--warn)}
.badge.info{color:var(--info)} .badge.bad{color:var(--bad)}
.tag{font-size:11.5px;color:var(--ink3);border:1px solid var(--line);border-radius:5px;padding:1px 7px;margin-right:6px}
.claim{font-size:16.5px;line-height:1.8;margin:12px 0 14px;font-weight:500}
dl.kv{display:grid;grid-template-columns:82px 1fr;gap:6px 14px;margin:0;font-size:13.5px}
dl.kv dt{color:var(--ink3);font-size:12.5px;padding-top:2px}
dl.kv dd{margin:0;color:var(--ink2)}
details{margin-top:12px;border-top:1px dashed var(--line);padding-top:10px}
summary{cursor:pointer;font-size:13px;color:var(--ink3);outline:none}
summary:hover{color:var(--gold)}
.clue{font-size:12.8px;color:var(--ink2);padding:9px 0;border-bottom:1px solid #f0ece3}
.clue:last-child{border-bottom:none}
.clue .cid{font-family:ui-monospace,Consolas,monospace;font-size:11px;color:var(--ink3);margin-right:8px}
.clue q{display:block;margin:5px 0 0;padding-left:12px;border-left:2px solid var(--line);
  color:var(--ink3);font-size:12.3px;quotes:"「" "」"}
table{width:100%;border-collapse:collapse;font-size:12.8px;margin-top:6px}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid #f0ece3;vertical-align:top}
th{color:var(--ink3);font-weight:500;font-size:11.5px;letter-spacing:.05em}
.mono{font-family:ui-monospace,Consolas,monospace;font-size:11.8px}
.chips{display:flex;flex-wrap:wrap;gap:8px}
.chip{font-size:11.5px;border:1px solid var(--line);border-radius:999px;padding:3px 10px;color:var(--ink2)}
.empty{color:var(--ink3);font-size:13px;padding:10px 0}
.foot{margin-top:44px;padding-top:16px;border-top:1px solid var(--line);font-size:12px;color:var(--ink3)}
@media print{body{background:#fff}.card{break-inside:avoid}}
"""


def _e(text: object) -> str:
    return escape(str(text or ""), quote=True)


def _clues(inv: Investigation, ids: list[str], empty: str) -> str:
    if not ids:
        return f'<div class="empty">{_e(empty)}</div>'
    by_id = inv.base.by_id()
    out = []
    for cid in ids:
        clue = by_id.get(cid)
        if clue is None:
            out.append(f'<div class="clue"><span class="cid">{_e(cid)}</span>线索不存在（已剔除）</div>')
            continue
        out.append(
            f'<div class="clue"><span class="cid">{_e(cid)}</span>'
            f'<span class="tag">{_e(clue.kind)}</span>{_e(clue.content)}'
            f'<q>{_e(clue.excerpt)}</q>'
            f'<div style="margin-top:4px;font-size:11.5px;color:var(--ink3)">'
            f'来源 {_e(clue.source_domain)} · 组 {_e(clue.independence_group)} · '
            f'{_e(clue.tier or "?")} 级</div></div>'
        )
    return "".join(out)


def render_html(inv: Investigation, title: str = "燕云推案 · 推论报告") -> str:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    mode_label = "B · 单文起推（含检索求证）" if inv.mode == "b" else "A · 多文归约"

    parts: list[str] = [
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>{_e(title)}</title><style>{_CSS}</style></head><body><div class='wrap'>",
        f"<header><h1>{_e(title)}</h1><div class='meta'>"
        f"<b>{_e(stamp)}</b>　模式 {_e(mode_label)}　后端 {_e(inv.backend_name)}　"
        f"材料 {len(inv.articles)} 篇　线索 {len(inv.base.clues)} 条　"
        f"假设 {len(inv.hypotheses)} 条　独立信源组 {len(inv.source_groups())}"
        f"</div></header>",
    ]

    # 没有证据时，报告先认账：这一轮不构成结论。此时不再堆叠其它提示，避免三块横幅互相削弱。
    if inv.inconclusive:
        parts.append(
            "<div class='card bad' style='border-left-width:4px'>"
            "<span class='badge bad'>本轮无结论</span>"
            f"<div class='claim' style='font-size:15.5px'>{_e(inv.inconclusive_reason)}</div>"
            "<dl class='kv'>"
            "<dt>缺什么</dt><dd>同事件的第二、三家独立报道；或 1 份官方材料"
            "（备案 / 通报 / 判决 / 财报）；或可核对的原始数据。</dd>"
            "<dt>下一步</dt><dd>把上面任一份材料加进来重跑，或有硬信号时再跑一次。</dd>"
            f"<dt>配额</dt><dd>{_e(inv.quota.note)}</dd>"
            "</dl></div>"
        )
    else:
        parts.append(f"<div class='quota'><b>证伪配额</b>　{_e(inv.quota.note)}</div>")
        if not inv.base.contradictions:
            parts.append(
                "<div class='quota' style='border-left-color:var(--bad);background:#fdf1f1'>"
                "<b>无硬信号</b>　这批材料里没有可机器核对的矛盾（数值/日期/否认/转载）。"
                "所以下面每一条都是<b>待证假设</b>，不是结论——它们只说明「哪里值得去查」。"
                "</div>"
            )
        if len(inv.articles) <= 1:
            parts.append(
                "<div class='quota' style='border-left-color:var(--info);background:#f1f6fb'>"
                "<b>单篇材料</b>　无法交叉比对，只能起推 + 检索求证；"
                "若检索没拿到独立来源，结论上限就是 speculative。"
                "</div>"
            )
    for warning in inv.warnings:
        parts.append(f"<div class='quota'>⚠️ {_e(warning)}</div>")

    # 结论
    heading = "候选假设（未验证）" if inv.inconclusive else "结论"
    parts.append(f"<div class='section'><h2>{heading}</h2><div class='rule'></div></div>")
    cards: list[str] = []
    if not inv.verdicts:
        cards.append("<div class='empty'>本轮没有产出结论。</div>")
    for i, v in enumerate(inv.verdicts, 1):
        cls = _TIER.get(v.revised_confidence, "info")
        tags = [f"<span class='badge {cls}'>{_e(v.revised_confidence)}</span>",
                f"<span class='tag'>{_e(v.type)}</span>",
                f"<span class='tag'>证伪检验 {_e(v.falsification_result)}</span>",
                f"<span class='tag'>独立性 {_e(v.source_independence)}</span>"]
        if v.claim_fact_confusion:
            tags.append("<span class='tag'>主张当事实</span>")
        if v.overrides:
            tags.append(f"<span class='tag'>守门覆写 {len(v.overrides)}</span>")
        contra = ""
        if v.contradicting_clue_ids:
            contra = (
                "<div style='margin-top:10px;font-size:12px;color:var(--ink3)'>反证</div>"
                + _clues(inv, v.contradicting_clue_ids, "")
            )
        cards.append(
            f"<div class='card {cls}'>{''.join(tags)}"
            f"<div class='claim'>{_e(v.hypothesis)}</div>"
            f"<dl class='kv'>"
            f"<dt>可证伪预测</dt><dd>{_e(v.falsifiable_prediction)}</dd>"
            f"<dt>证据缺口</dt><dd>{_e(v.evidence_gap) or '已被反证，无需补充'}</dd>"
            f"<dt>裁定理据</dt><dd>{_e(v.one_line_reason)}</dd></dl>"
            f"<details><summary>支撑 {len(v.supporting_clue_ids)} 条 · "
            f"反证 {len(v.contradicting_clue_ids)} 条</summary>"
            f"{_clues(inv, v.supporting_clue_ids, '没有支撑线索')}{contra}"
            f"</details></div>"
        )
    body = "".join(cards)
    if inv.inconclusive and cards:
        parts.append(
            f"<div class='card'><details><summary>展开 {len(inv.verdicts)} 条未验证的候选假设</summary>"
            f"{body}</details></div>"
        )
    else:
        parts.append(body)

    # 检索求证
    if inv.retrievals:
        parts.append("<div class='section'><h2>检索求证</h2><div class='rule'></div></div>")
        for r in inv.retrievals:
            cls = "ok" if r.met else "info"
            rounds = []
            for rd in r.rounds:
                qs = "".join(f"<span class='tag mono'>{_e(q)}</span>" for q in rd.queries)
                fetched = "".join(f"<div class='mono' style='font-size:11px'>{_e(u)}</div>" for u in rd.fetched)
                rounds.append(
                    f"<div class='clue'><b>第 {rd.round} 轮</b> · 命中 {rd.hits} · 抓到 {len(rd.fetched)}"
                    f"{(' · ' + _e(rd.note)) if rd.note else ''}<div style='margin-top:5px'>{qs}</div>{fetched}</div>"
                )
            parts.append(
                f"<div class='card {cls}'><span class='badge {cls}'>"
                f"{'达到门槛' if r.met else '未达门槛'}</span>"
                f"<span class='tag'>{r.groups} 组信源</span><span class='tag'>{r.authoritative} 个 A 级</span>"
                f"<div class='claim' style='font-size:15px'>{_e(r.hypothesis)}</div>"
                f"<dl class='kv'><dt>结果</dt><dd>{_e(r.reason)}</dd></dl>"
                f"<details><summary>检索过程（{len(r.rounds)} 轮）</summary>{''.join(rounds) or '<div class=empty>未发起检索</div>'}</details></div>"
            )

    # 纵向链
    if inv.chain is not None:
        chain = inv.chain
        parts.append("<div class='section'><h2>纵向链</h2><div class='rule'></div></div>")
        rows = "".join(
            f"<tr><td class='mono'>{_e(e.event_id)}</td><td>{_e(e.entity)}</td><td>{_e(e.action)}</td>"
            f"<td class='mono'>{_e(e.date)}</td><td>{_e(e.tier)}</td></tr>"
            for e in chain.events
        )
        cands = "".join(
            f"<div class='card warn' style='border-left-color:var(--gold)'>"
            f"<span class='badge warn'>{_e(c.kind)} · 强度 {_e(c.strength)}</span>"
            f"<div class='claim' style='font-size:15.5px'>{_e(c.statement)}</div>"
            f"<dl class='kv'><dt>证据缺口</dt><dd>{_e(c.gap)}</dd></dl></div>"
            for c in chain.candidates
        )
        links = "".join(
            f"<div class='clue'><b>{_e(c.chain_id)} · {_e(c.entity)} · {_e(c.action)}</b>"
            f"（强度 {_e(c.strength)}）"
            + "".join(f"<div class='mono' style='font-size:11.5px'>{_e(l.from_event)} → {_e(l.to_event)}　{_e(l.reason)}</div>" for l in c.links)
            + "</div>"
            for c in chain.chains
        )
        parts.append(
            f"<div class='card'><div class='meta'>题材包 {_e(chain.topic)} · 事件 {len(chain.events)} · "
            f"链 {len(chain.chains)} · 候选 {len(chain.candidates)}</div>"
            + "".join(f"<div class='empty'>⚠️ {_e(n)}</div>" for n in chain.notes)
            + f"<details open><summary>事件序列</summary><table><thead><tr><th>事件</th><th>主体</th><th>动作</th><th>日期</th><th>权重</th></tr></thead><tbody>{rows}</tbody></table></details>"
            + f"<details><summary>链</summary>{links or '<div class=empty>无</div>'}</details></div>"
            + cands
        )

    # 硬信号
    if inv.base.contradictions:
        parts.append("<div class='section'><h2>硬信号</h2><div class='rule'></div></div>")
        labels = {"numeric": "数值不一致", "temporal": "时间冲突", "negation": "否认 vs 记录", "duplicate": "转载链"}
        rows = "".join(
            f"<tr><td>{_e(labels.get(c.kind, c.kind))}</td><td class='mono'>{_e(c.clue_a)}</td>"
            f"<td class='mono'>{_e(c.clue_b)}</td><td>{_e(c.detail)}</td></tr>"
            for c in inv.base.contradictions
        )
        parts.append(
            f"<div class='card'><table><thead><tr><th>类型</th><th>线索 A</th><th>线索 B</th><th>说明</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></div>"
        )

    # 信源
    groups = inv.source_groups()
    if groups:
        parts.append("<div class='section'><h2>信源独立性</h2><div class='rule'></div></div>")
        chips = "".join(
            f"<span class='chip'>{_e(g)} · {_e('、'.join(sorted(set(d))))}</span>" for g, d in sorted(groups.items())
        )
        parts.append(
            f"<div class='card'><div class='chips'>{chips}</div>"
            f"<div class='meta'>同一组内的报道不算交叉验证，哪怕域名不同。</div></div>"
        )

    # 台账
    parts.append("<div class='section'><h2>线索台账</h2><div class='rule'></div></div>")
    rows = "".join(
        f"<tr><td class='mono'>{_e(c.clue_id)}</td><td>{_e(c.kind)}</td><td>{_e(c.content)}</td>"
        f"<td class='mono'>{_e(c.timestamp) or '-'}</td><td>{_e(c.source_domain)}</td><td>{_e(c.independence_group)}</td></tr>"
        for c in inv.base.clues
    )
    parts.append(
        f"<div class='card'><details><summary>展开 {len(inv.base.clues)} 条</summary>"
        f"<table><thead><tr><th>clue_id</th><th>类型</th><th>陈述</th><th>时间</th><th>来源</th><th>组</th></tr></thead>"
        f"<tbody>{rows}</tbody></table></details></div>"
    )

    parts.append(
        "<div class='foot'>confirmed 才值得当事实引用；probable 是值得追的线；"
        "speculative 是提问；rejected 是有价值的负结果。</div></div></body></html>"
    )
    return "".join(parts)
