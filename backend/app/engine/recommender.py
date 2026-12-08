"""Priority-weighted recommendation with a plain-English explanation.

Input rows come from the SQL view v_run_normalized_metrics, where every metric
is already normalized to 0..1 inside the run (1 = best). The weighted score is

    score = wq*quality + wc*cost + wl*latency + ws*success      (weights sum to 1)

so the recommendation depends on the user's priorities, never on a claim that
one agent is universally best.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PRESETS: dict[str, dict[str, float]] = {
    "balanced":      {"quality": 0.40, "cost": 0.20, "latency": 0.20, "success": 0.20},
    "quality_first": {"quality": 0.70, "cost": 0.10, "latency": 0.10, "success": 0.10},
    "budget":        {"quality": 0.25, "cost": 0.50, "latency": 0.10, "success": 0.15},
    "speed":         {"quality": 0.25, "cost": 0.10, "latency": 0.50, "success": 0.15},
}

CLOSE_CALL_MARGIN = 0.03


@dataclass
class Ranked:
    version_id: int
    display_name: str
    rank: int
    weighted_score: float
    avg_quality: float
    avg_cost_usd: float
    avg_latency_ms: float
    success_rate: float
    contributions: dict[str, float]


def normalize_weights(w: dict[str, float]) -> dict[str, float]:
    keys = ("quality", "cost", "latency", "success")
    vals = {k: max(0.0, float(w.get(k, 0))) for k in keys}
    total = sum(vals.values())
    if total <= 0:
        raise ValueError("At least one priority weight must be greater than zero")
    out = {k: round(v / total, 3) for k, v in vals.items()}
    # make rounding sum exactly to 1.000 (DB CHECK)
    drift = round(1 - sum(out.values()), 3)
    biggest = max(out, key=out.get)
    out[biggest] = round(out[biggest] + drift, 3)
    return out


def rank_agents(rows: list[dict[str, Any]], weights: dict[str, float]) -> list[Ranked]:
    if len(rows) < 2:
        raise ValueError("A comparison needs results from at least two agent versions")
    w = normalize_weights(weights)
    scored = []
    for r in rows:
        contrib = {
            "quality": w["quality"] * float(r["norm_quality"]),
            "cost":    w["cost"]    * float(r["norm_cost"]),
            "latency": w["latency"] * float(r["norm_latency"]),
            "success": w["success"] * float(r["norm_success"]),
        }
        scored.append((round(sum(contrib.values()), 4), float(r["avg_quality"]), r, contrib))
    # tie-break: higher quality, then lower version id (stable)
    scored.sort(key=lambda t: (-t[0], -t[1], t[2]["version_id"]))
    return [
        Ranked(
            version_id=r["version_id"], display_name=r["display_name"], rank=i + 1,
            weighted_score=score, avg_quality=float(r["avg_quality"]),
            avg_cost_usd=float(r["avg_cost_usd"]), avg_latency_ms=float(r["avg_latency_ms"]),
            success_rate=float(r["success_rate"]),
            contributions={k: round(v, 4) for k, v in contrib.items()},
        )
        for i, (score, _, r, contrib) in enumerate(scored)
    ]


def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def explain(ranking: list[Ranked], weights: dict[str, float]) -> str:
    w = normalize_weights(weights)
    win, second = ranking[0], ranking[1]
    prio = ", ".join(f"{k} {_pct(v)}" for k, v in sorted(w.items(), key=lambda kv: -kv[1]) if v > 0)
    lines = [
        f"{win.display_name} is recommended with a weighted score of {win.weighted_score:.3f} "
        f"for your priorities ({prio})."
    ]

    best = {
        "quality": max(ranking, key=lambda r: r.avg_quality),
        "cost": min(ranking, key=lambda r: r.avg_cost_usd),
        "latency": min(ranking, key=lambda r: r.avg_latency_ms),
        "success": max(ranking, key=lambda r: r.success_rate),
    }
    leads = [k for k, r in best.items() if r.version_id == win.version_id]
    if leads:
        lines.append(f"It leads the field on {', '.join(leads)}.")

    # trade-offs against the runner-up
    gains, losses = [], []
    dq = win.avg_quality - second.avg_quality
    (gains if dq >= 0 else losses).append(f"quality {abs(dq):.2f} pts {'higher' if dq >= 0 else 'lower'}")
    if second.avg_cost_usd > 0:
        ratio = win.avg_cost_usd / second.avg_cost_usd
        if ratio <= 1:
            gains.append(f"{(1 - ratio) * 100:.0f}% cheaper per task")
        else:
            losses.append(f"{(ratio - 1) * 100:.0f}% more expensive per task")
    dl = (win.avg_latency_ms - second.avg_latency_ms) / 1000
    (gains if dl <= 0 else losses).append(f"{abs(dl):.1f}s {'faster' if dl <= 0 else 'slower'}")
    ds = win.success_rate - second.success_rate
    if abs(ds) >= 0.005:
        (gains if ds > 0 else losses).append(f"success rate {abs(ds) * 100:.0f} pts {'higher' if ds > 0 else 'lower'}")

    text = f"Compared with the runner-up {second.display_name} ({second.weighted_score:.3f}): "
    if gains:
        text += "it is " + ", ".join(gains)
    if losses:
        text += ("; but " if gains else "it is ") + ", ".join(losses)
    lines.append(text + ".")

    margin = win.weighted_score - second.weighted_score
    if margin < CLOSE_CALL_MARGIN:
        lines.append(f"This is a close call (margin {margin:.3f}); small priority changes may flip the result, "
                     "so consider running more test cases.")

    biggest = max(win.contributions, key=win.contributions.get)
    lines.append(f"Most of its score comes from {biggest} ({win.contributions[biggest]:.3f} of {win.weighted_score:.3f}).")
    return " ".join(lines)
