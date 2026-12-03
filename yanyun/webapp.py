"""本地 Web 界面：首页切模式，跑一次，看结果。

刻意做成"本地单机 + 无状态进度"：
调查是长任务，但不需要数据库，进程内字典够用——
这东西是给你自己用的，不是给多人协作的。
"""
from __future__ import annotations

import threading
import traceback
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from flask import Flask, jsonify, request, send_from_directory

from .backends.heuristic import HeuristicBackend
from .fetch import FetchError, resolve_inputs
from .pipeline import Investigation, investigate
from .retrieve import Thresholds
from .sources import load_registry
from .topics import load_topic

WEB_DIR = Path(__file__).resolve().parent / "web"
TOPIC_DIR = Path(__file__).resolve().parent.parent / "topics"

app = Flask(__name__, static_folder=None)

_RUNS: dict[str, dict[str, Any]] = {}
_LOCK = threading.Lock()


def _push(run_id: str, message: str) -> None:
    with _LOCK:
        run = _RUNS.get(run_id)
        if run is not None:
            run["progress"].append({"t": datetime.now().strftime("%H:%M:%S"), "m": message})


def _clue_view(inv: Investigation, clue_id: str) -> dict:
    clue = inv.base.clue(clue_id)
    if clue is None:
        return {"id": clue_id, "missing": True}
    return {
        "id": clue.clue_id,
        "kind": clue.kind,
        "content": clue.content,
        "excerpt": clue.excerpt,
        "source": clue.source_domain or "",
        "group": clue.independence_group or "",
        "tier": clue.tier or "",
        "time": clue.timestamp or "",
    }


def to_payload(inv: Investigation) -> dict:
    groups: dict[str, list[str]] = {}
    for clue in inv.base.clues:
        groups.setdefault(clue.independence_group or "?", []).append(clue.source_domain or "?")

    return {
        "mode": inv.mode,
        "backend": inv.backend_name,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "summary": {
            "articles": len(inv.articles),
            "clues": len(inv.base.clues),
            "hypotheses": len(inv.hypotheses),
            "signals": len(inv.base.contradictions),
            "groups": len(groups),
        },
        "quota": inv.quota.to_dict(),
        "thresholds": inv.thresholds.to_dict() if inv.thresholds else None,
        "warnings": inv.warnings,
        "signals": [
            {"kind": c.kind, "a": c.clue_a, "b": c.clue_b, "detail": c.detail}
            for c in inv.base.contradictions
        ],
        "verdicts": [
            {
                "hypothesis": v.hypothesis,
                "type": v.type,
                "verdict": v.verdict,
                "confidence": v.revised_confidence,
                "prediction": v.falsifiable_prediction,
                "falsification": v.falsification_result,
                "independence": v.source_independence,
                "claim_fact_confusion": v.claim_fact_confusion,
                "overrides": v.overrides,
                "gap": v.evidence_gap,
                "reason": v.one_line_reason,
                "support": [_clue_view(inv, cid) for cid in v.supporting_clue_ids],
                "contradict": [_clue_view(inv, cid) for cid in v.contradicting_clue_ids],
            }
            for v in inv.verdicts
        ],
        "retrievals": [r.to_dict() for r in inv.retrievals],
        "chain": None
        if inv.chain is None
        else {
            "topic": inv.chain.topic,
            "events": [
                {
                    "id": e.event_id,
                    "entity": e.entity,
                    "action": e.action,
                    "date": e.date,
                    "tier": e.tier,
                }
                for e in inv.chain.events
            ],
            "chains": [
                {
                    "id": c.chain_id,
                    "entity": c.entity,
                    "action": c.action,
                    "strength": c.strength,
                    "links": [
                        {"from": l.from_event, "to": l.to_event, "gap": l.gap_hours, "reason": l.reason}
                        for l in c.links
                    ],
                    "nodes": [n.event_id for n in c.nodes],
                }
                for c in inv.chain.chains
            ],
            "candidates": [
                {
                    "kind": c.kind,
                    "strength": c.strength,
                    "statement": c.statement,
                    "gap": c.gap,
                    "support": c.support_clue_ids,
                }
                for c in inv.chain.candidates
            ],
            "notes": inv.chain.notes,
        },
        "groups": {g: sorted(set(d)) for g, d in groups.items()},
        "articles": [
            {"url": a.url, "title": a.title, "domain": a.source_domain, "tier": a.tier}
            for a in inv.articles
        ],
    }


def _run_job(run_id: str, payload: dict) -> None:
    try:
        inputs = [x.strip() for x in payload.get("inputs", "").splitlines() if x.strip()]
        if not inputs:
            raise ValueError("没有输入材料：请填至少一个链接或文件路径")

        _push(run_id, f"读取 {len(inputs)} 个输入…")
        articles = resolve_inputs(inputs)
        _push(run_id, f"拿到 {len(articles)} 篇正文")

        topic = None
        topic_name = payload.get("topic") or ""
        if topic_name:
            path = TOPIC_DIR / f"{topic_name}.json"
            if path.exists():
                topic = load_topic(path)
                _push(run_id, f"题材包：{topic.name}")

        raw = payload.get("thresholds") or {}
        thresholds = Thresholds(
            min_groups=int(raw.get("min_groups", 2)),
            min_authoritative=int(raw.get("min_authoritative", 1)),
            max_rounds=int(raw.get("max_rounds", 3)),
            max_sources=int(raw.get("max_sources", 12)),
            require_refutation=bool(raw.get("require_refutation", True)),
        )
        registry = load_registry() if payload.get("use_sources", True) else None
        if registry:
            _push(run_id, f"信源：{len(registry.feeds())} 个可用订阅源")

        # 题材包的机构后缀与专名必须传给后端，否则"海事局""台积电"这类实体识别不到
        backend = HeuristicBackend(
            extra_suffixes=tuple(topic.name_suffixes) if topic else (),
            extra_names=tuple(topic.names) if topic else (),
        )

        inv = investigate(
            articles,
            backend,
            max_hypotheses=int(payload.get("max_hypotheses", 6)),
            topic=topic,
            mode=str(payload.get("mode", "a")),
            thresholds=thresholds,
            registry=registry,
            on_progress=lambda m: _push(run_id, m),
        )

        with _LOCK:
            _RUNS[run_id]["payload"] = to_payload(inv)
            _RUNS[run_id]["status"] = "done"
        _push(run_id, "完成")
    except (FetchError, FileNotFoundError, ValueError) as exc:
        with _LOCK:
            _RUNS[run_id]["status"] = "error"
            _RUNS[run_id]["error"] = str(exc)
        _push(run_id, f"错误：{exc}")
    except Exception as exc:  # noqa: BLE001
        with _LOCK:
            _RUNS[run_id]["status"] = "error"
            _RUNS[run_id]["error"] = f"{exc}"
            _RUNS[run_id]["trace"] = traceback.format_exc()
        _push(run_id, f"崩溃：{exc}")


@app.get("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.get("/assets/<path:name>")
def assets(name: str):
    return send_from_directory(WEB_DIR, name)


@app.get("/api/sources")
def api_sources():
    registry = load_registry()
    return jsonify(
        {
            "version": registry.version,
            "updated": registry.updated,
            "sources": [
                {
                    "id": s.id,
                    "name": s.name,
                    "tier": s.tier,
                    "kind": s.kind,
                    "region": s.region,
                    "feed": bool(s.feed),
                    "note": s.note,
                }
                for s in registry.sources
            ],
        }
    )


@app.get("/api/topics")
def api_topics():
    items = []
    if TOPIC_DIR.exists():
        for path in sorted(TOPIC_DIR.glob("*.json")):
            try:
                topic = load_topic(path)
                items.append(
                    {
                        "file": path.stem,
                        "name": topic.name,
                        "actions": list(topic.action_types),
                        "window": topic.chain_window_hours,
                    }
                )
            except (OSError, ValueError):
                continue
    return jsonify({"topics": items})


@app.post("/api/run")
def api_run():
    payload = request.get_json(silent=True) or {}
    run_id = uuid.uuid4().hex[:12]
    with _LOCK:
        _RUNS[run_id] = {"status": "running", "progress": [], "payload": None, "error": None}
    threading.Thread(target=_run_job, args=(run_id, payload), daemon=True).start()
    return jsonify({"run_id": run_id})


@app.get("/api/run/<run_id>")
def api_run_status(run_id: str):
    with _LOCK:
        run = _RUNS.get(run_id)
        if run is None:
            return jsonify({"error": "not found"}), 404
        return jsonify(
            {
                "status": run["status"],
                "progress": run["progress"][-60:],
                "payload": run["payload"],
                "error": run["error"],
            }
        )


def main(host: str = "127.0.0.1", port: int = 8765, debug: bool = False) -> None:
    print(f"燕云推案 · 界面  http://{host}:{port}")
    app.run(host=host, port=port, debug=debug, threaded=True)


if __name__ == "__main__":
    main()
