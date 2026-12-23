"""Draw the ModelPilot ER diagram in Chen notation and export it as a PDF.

    python scripts/make_erd_pdf.py            -> docs/ERD_Chen.html, .pdf and .png

Page 1: the complete diagram: entities, relationships and every attribute (also saved as ERD_Chen.png).
Page 2: entities and relationships only: cardinality (1 / N) and participation
        (double line = total participation: every row of that entity takes part).
Pages 3-4: every entity with all of its attributes (key attributes underlined).
Page 5: the relationship list with the foreign key and ON DELETE rule behind each one.

The PDF is printed with the Microsoft Edge (or Chrome) that is already installed.
"""
from __future__ import annotations

import html
import math
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_HTML = ROOT / "docs" / "ERD_Chen.html"
OUT_PDF = ROOT / "docs" / "ERD_Chen.pdf"
OUT_PNG = ROOT / "docs" / "ERD_Chen.png"

INK = "#1f1a33"
ENT_FILL = "#ede9fe"
ENT_STROKE = "#5b21b6"
REL_FILL = "#fef3c7"
REL_STROKE = "#b45309"
ATT_FILL = "#ffffff"
ATT_STROKE = "#475569"
FONT = "Segoe UI, Arial, sans-serif"

# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------
# name: (x, y, associative?)
ENTITIES = {
    "USERS":                  (1060, 860, False),
    "PROJECTS":               (780, 190, False),
    "TASKS":                  (230, 640, False),
    "AGENTS":                 (230, 1080, False),
    "AGENT_VERSIONS":         (780, 1080, False),
    "BENCHMARKS":             (1340, 190, False),
    "BENCHMARK_PARTICIPANTS": (780, 640, True),
    "TEST_CASES":             (1900, 190, False),
    "EVALUATION_CRITERIA":    (2460, 190, False),
    "BENCHMARK_RUNS":         (1340, 640, False),
    "AGENT_RUN_RESULTS":      (1900, 640, False),
    "QUALITY_SCORES":         (2460, 640, False),
    "COMPARISONS":            (1340, 1080, False),
    "COMPARISON_RANKINGS":    (1340, 1420, True),
}

# (parent "1" side, child "N" side, relationship label, child total?, parent total?,
#  FK column, ON DELETE, diamond position override or None)
RELATIONSHIPS = [
    ("USERS", "PROJECTS", "OWNS", True, False, "projects.owner_id", "RESTRICT", (1010, 730)),
    ("USERS", "AGENTS", "REGISTERS", True, False, "agents.created_by", "RESTRICT", (500, 960)),
    ("USERS", "BENCHMARK_RUNS", "TRIGGERS", True, False, "benchmark_runs.triggered_by", "RESTRICT", (1205, 715)),
    ("USERS", "COMPARISONS", "REQUESTS", True, False, "comparisons.requested_by", "RESTRICT", (1175, 995)),
    ("USERS", "QUALITY_SCORES", "REVIEWS", False, False, "quality_scores.scorer_user_id (NULL = automatic)", "SET NULL", (2200, 905)),
    ("TASKS", "AGENTS", "CATEGORIZES", False, False, "agents.task_id (NULL = general-purpose, any task)", "RESTRICT", None),
    ("TASKS", "BENCHMARKS", "TYPES", True, False, "benchmarks.task_id", "RESTRICT", (520, 400)),
    ("PROJECTS", "BENCHMARKS", "CONTAINS", True, False, "benchmarks.project_id", "CASCADE", None),
    ("AGENTS", "AGENT_VERSIONS", "HAS_VERSION", True, True, "agent_versions.agent_id", "CASCADE", None),
    ("BENCHMARKS", "BENCHMARK_PARTICIPANTS", "INCLUDES", True, False, "benchmark_participants.benchmark_id", "CASCADE", (1060, 415)),
    ("AGENT_VERSIONS", "BENCHMARK_PARTICIPANTS", "JOINS", True, False, "benchmark_participants.version_id", "RESTRICT", None),
    ("BENCHMARKS", "TEST_CASES", "DEFINES", True, False, "test_cases.benchmark_id", "CASCADE", None),
    ("BENCHMARKS", "EVALUATION_CRITERIA", "SCORED_BY", True, False, "evaluation_criteria.benchmark_id", "CASCADE", (1900, 50)),
    ("BENCHMARKS", "BENCHMARK_RUNS", "EXECUTED_AS", True, False, "benchmark_runs.benchmark_id", "CASCADE", None),
    ("BENCHMARK_RUNS", "AGENT_RUN_RESULTS", "PRODUCES", True, False, "agent_run_results.run_id", "CASCADE", None),
    ("AGENT_VERSIONS", "AGENT_RUN_RESULTS", "ANSWERS", True, False, "agent_run_results.version_id", "RESTRICT", (1620, 775)),
    ("TEST_CASES", "AGENT_RUN_RESULTS", "ANSWERED_IN", True, False, "agent_run_results.test_case_id", "CASCADE", None),
    ("AGENT_RUN_RESULTS", "QUALITY_SCORES", "RECEIVES", True, False, "quality_scores.result_id", "CASCADE", None),
    ("EVALUATION_CRITERIA", "QUALITY_SCORES", "APPLIED_IN", True, False, "quality_scores.criterion_id", "CASCADE", None),
    ("BENCHMARK_RUNS", "COMPARISONS", "COMPARED_IN", True, False, "comparisons.run_id", "CASCADE", (1340, 805)),
    ("AGENT_VERSIONS", "COMPARISONS", "RECOMMENDED", False, False, "comparisons.recommended_version_id (nullable)", "SET NULL", None),
    ("COMPARISONS", "COMPARISON_RANKINGS", "RANKS", True, True, "comparison_rankings.comparison_id", "CASCADE", None),
    ("AGENT_VERSIONS", "COMPARISON_RANKINGS", "RANKED_IN", True, False, "comparison_rankings.version_id", "RESTRICT", None),
]

# Attributes (foreign keys are not attributes in Chen notation: they are the relationships).
# ("name", "key" | "" | "composite:<a>,<b>,...")
ATTRIBUTES = {
    "USERS": [("user_id", "key"), ("full_name", ""), ("email", "unique"), ("role", ""), ("created_at", "")],
    "PROJECTS": [("project_id", "key"), ("name", ""), ("description", ""), ("created_at", "")],
    "TASKS": [("task_id", "key"), ("name", "unique"), ("description", ""), ("output_type", "")],
    "AGENTS": [("agent_id", "key"), ("name", ""), ("provider", ""), ("description", ""), ("created_at", "")],
    "AGENT_VERSIONS": [("version_id", "key"), ("version_label", ""), ("adapter_type", ""), ("endpoint_url", ""),
                       ("model_name", ""), ("config", ""), ("is_active", ""), ("released_at", ""),
                       ("pricing", "composite:cost_per_1k_input_tokens,cost_per_1k_output_tokens")],
    "BENCHMARKS": [("benchmark_id", "key"), ("name", ""), ("goal", ""), ("repetitions", ""),
                   ("timeout_seconds", ""), ("status", ""), ("created_at", "")],
    "BENCHMARK_PARTICIPANTS": [("added_at", "")],
    "TEST_CASES": [("test_case_id", "key"), ("case_number", ""), ("title", ""), ("input_payload", ""),
                   ("expected_notes", ""), ("difficulty", "")],
    "EVALUATION_CRITERIA": [("criterion_id", "key"), ("name", ""), ("description", ""), ("weight", ""),
                            ("scoring_method", ""), ("scale", "composite:min_score,max_score")],
    "BENCHMARK_RUNS": [("run_id", "key"), ("status", ""), ("started_at", ""), ("finished_at", ""), ("notes", "")],
    "AGENT_RUN_RESULTS": [("result_id", "key"), ("attempt_no", ""), ("status", ""), ("output_text", ""),
                          ("output_ref", ""), ("latency_ms", ""), ("error_message", ""), ("estimated_cost_usd", ""),
                          ("created_at", ""), ("tokens", "composite:input_tokens,output_tokens")],
    "QUALITY_SCORES": [("score_id", "key"), ("score", ""), ("scored_by", ""), ("comment", ""), ("scored_at", "")],
    "COMPARISONS": [("comparison_id", "key"), ("explanation", ""), ("created_at", ""),
                    ("weights", "composite:weight_quality,weight_cost,weight_latency,weight_success")],
    "COMPARISON_RANKINGS": [("rank_position", ""), ("weighted_score", ""), ("avg_quality", ""),
                            ("avg_cost_usd", ""), ("avg_latency_ms", ""), ("success_rate", "")],
}

NOTES = {
    "USERS": "email is unique",
    "TASKS": "name is unique",
    "AGENTS": "unique (task, name); task optional",
    "AGENT_VERSIONS": "unique (agent, version_label)",
    "BENCHMARKS": "unique (project, name)",
    "BENCHMARK_PARTICIPANTS": "key = (benchmark, version): resolves BENCHMARKS M:N AGENT_VERSIONS",
    "TEST_CASES": "unique (benchmark, case_number)",
    "EVALUATION_CRITERIA": "unique (benchmark, name)",
    "AGENT_RUN_RESULTS": "unique (run, version, test case, attempt_no)",
    "QUALITY_SCORES": "unique (result, criterion)",
    "COMPARISON_RANKINGS": "key = (comparison, version); unique (comparison, rank_position)",
}

ENT_W, ENT_H = 250, 62
ASSOC_W, ASSOC_H = 310, 84
REL_W, REL_H = 172, 70


def ent_size(name):
    return (ASSOC_W, ASSOC_H) if ENTITIES[name][2] else (ENT_W, ENT_H)


# ---------------------------------------------------------------------------
# SVG helpers
# ---------------------------------------------------------------------------
def esc(s: str) -> str:
    return html.escape(s, quote=True)


def text(x, y, s, size=15, weight=400, fill=INK, anchor="middle", deco=""):
    d = f' text-decoration="{deco}"' if deco else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" dominant-baseline="central"{d}>{esc(s)}</text>')


def entity(x, y, name, assoc=False, w=None, h=None, size=17):
    if w is None:
        w, h = (ASSOC_W, ASSOC_H) if assoc else (ENT_W, ENT_H)
    out = [f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w}" height="{h}" rx="3" '
           f'fill="{ENT_FILL}" stroke="{ENT_STROKE}" stroke-width="2.2"/>']
    if assoc:  # associative entity: diamond inside the rectangle
        out.append(f'<polygon points="{x - w / 2 + 6},{y} {x},{y - h / 2 + 5} {x + w / 2 - 6},{y} {x},{y + h / 2 - 5}" '
                   f'fill="#f5f3ff" stroke="{ENT_STROKE}" stroke-width="1.3"/>')
    out.append(text(x, y, name, size=size if len(name) < 17 else size - 2, weight=700))
    return "".join(out)


def diamond(x, y, label, w=REL_W, h=REL_H):
    pts = f"{x - w / 2},{y} {x},{y - h / 2} {x + w / 2},{y} {x},{y + h / 2}"
    size = 15 if len(label) <= 9 else 13.5 if len(label) <= 11 else 12.5
    return (f'<polygon points="{pts}" fill="{REL_FILL}" stroke="{REL_STROKE}" stroke-width="2"/>'
            + text(x, y, label.replace("_", " "), size=size, weight=600))


def edge_point(cx, cy, tx, ty, w, h, shape="rect"):
    """Where the line from (cx,cy) towards (tx,ty) leaves a rectangle / diamond centred at (cx,cy)."""
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    if shape == "diamond":
        t = 1 / (abs(dx) / (w / 2) + abs(dy) / (h / 2))
    else:
        t = min((w / 2) / abs(dx) if dx else math.inf, (h / 2) / abs(dy) if dy else math.inf)
    return cx + dx * t, cy + dy * t


def line(x1, y1, x2, y2, double=False, color=INK, width=1.8):
    if not double:
        return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}"/>'
    L = math.hypot(x2 - x1, y2 - y1) or 1
    ox, oy = -(y2 - y1) / L * 3.2, (x2 - x1) / L * 3.2
    return (f'<line x1="{x1 + ox:.1f}" y1="{y1 + oy:.1f}" x2="{x2 + ox:.1f}" y2="{y2 + oy:.1f}" stroke="{color}" stroke-width="{width}"/>'
            f'<line x1="{x1 - ox:.1f}" y1="{y1 - oy:.1f}" x2="{x2 - ox:.1f}" y2="{y2 - oy:.1f}" stroke="{color}" stroke-width="{width}"/>')


def card_label(dx, dy, ex, ey, s):
    """Cardinality label on the segment diamond->entity, near the entity, offset sideways."""
    px, py = ex + (dx - ex) * 0.22, ey + (dy - ey) * 0.22
    L = math.hypot(dx - ex, dy - ey) or 1
    nx, ny = -(dy - ey) / L, (dx - ex) / L
    x, y = px + nx * 16, py + ny * 16
    return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="13" fill="white" stroke="#a78bfa" stroke-width="1.3"/>'
            + text(x, y, s, size=16, weight=700, fill="#6d28d9"))


# ---------------------------------------------------------------------------
# Page 1: relationship diagram
# ---------------------------------------------------------------------------
def overview_svg() -> str:
    W, H = 2720, 1480
    lines, shapes = [], []
    for parent, child, label, child_total, parent_total, *_rest, pos in RELATIONSHIPS:
        px, py, _ = ENTITIES[parent]
        cx, cy, _ = ENTITIES[child]
        dx, dy = pos if pos else ((px + cx) / 2, (py + cy) / 2)
        for (ex, ey), total, card in (((px, py), parent_total, "1"), ((cx, cy), child_total, "N")):
            name = parent if card == "1" else child
            ax, ay = edge_point(ex, ey, dx, dy, *ent_size(name))
            bx, by = edge_point(dx, dy, ex, ey, REL_W, REL_H, "diamond")
            lines.append(line(ax, ay, bx, by, double=total))
            shapes.append(card_label(bx, by, ax, ay, card))
        shapes.insert(0, diamond(dx, dy, label))
    ents = [entity(x, y, n, a) for n, (x, y, a) in ENTITIES.items()]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" height="100%" '
            f'preserveAspectRatio="xMidYMid meet">' + "".join(lines) + "".join(shapes) + "".join(ents) + "</svg>")


# ---------------------------------------------------------------------------
# Pages 2-3: attributes of each entity
# ---------------------------------------------------------------------------
def oval(x, y, label, kind="", size=17):
    w = max(110, len(label) * size * 0.56 + 30)
    deco = "underline" if kind == "key" else ""
    weight = 700 if kind == "key" else 400
    return (f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{w / 2:.1f}" ry="{size + 5}" fill="{ATT_FILL}" '
            f'stroke="{ATT_STROKE}" stroke-width="1.6"/>' + text(x, y, label, size=size, weight=weight, deco=deco)), w


def attribute_cell(name, ox, oy, cw, ch):
    cx, cy = ox + cw / 2, oy + ch / 2 - 10
    attrs = list(ATTRIBUTES[name])
    # a composite attribute goes to the bottom of the ring (parts in a row underneath);
    # the other attributes share the rest of the ring, key attribute on top
    comp = [a for a in attrs if a[1].startswith("composite:")]
    plain = [a for a in attrs if not a[1].startswith("composite:")]
    m = len(plain)
    if comp:
        gap = math.radians(110)
        start = math.pi / 2 + gap / 2
        angles = [start + k * (2 * math.pi - gap) / max(1, m - 1) for k in range(m)] if m > 1 else [-math.pi / 2]
        top = min(range(m), key=lambda k: abs(math.remainder(angles[k] + math.pi / 2, 2 * math.pi)))
        order = [top] + [k for k in range(m) if k != top]
        placed = [(plain[i], angles[order[i]]) for i in range(m)] + [(c, math.pi / 2) for c in comp]
    else:
        placed = [(a, -math.pi / 2 + 2 * math.pi * i / m) for i, a in enumerate(plain)]
    rx, ry = cw * 0.35, ch * (0.27 if comp else 0.32)
    parts_lines, parts_shapes = [], []
    for (a, kind), ang in placed:
        x, y = cx + rx * math.cos(ang), cy + ry * math.sin(ang)
        ex, ey = edge_point(cx, cy, x, y, 240, 56)
        parts_lines.append(line(ex, ey, x, y, color=ATT_STROKE, width=1.5))
        if kind.startswith("composite:"):
            kids = kind.split(":", 1)[1].split(",")
            widths = [oval(0, 0, k, size=15)[1] for k in kids]
            total = sum(widths) + 16 * (len(kids) - 1)
            kx = x - total / 2
            ky = y + 74
            for k, w in zip(kids, widths):
                parts_lines.append(line(x, y, kx + w / 2, ky, color=ATT_STROKE, width=1.3))
                parts_shapes.append(oval(kx + w / 2, ky, k, size=15)[0])
                kx += w + 16
            parts_shapes.append(oval(x, y, a + " (composite)")[0])
        else:
            parts_shapes.append(oval(x, y, a, "key" if kind == "key" else "")[0])
    frame = (f'<rect x="{ox + 6}" y="{oy + 6}" width="{cw - 12}" height="{ch - 12}" rx="14" fill="#fbfaff" '
             f'stroke="#e4def7" stroke-width="1.2"/>')
    note = NOTES.get(name)
    note_svg = text(ox + 24, oy + 32, note, size=15, fill="#6b6684", anchor="start") if note else ""
    assoc = ENTITIES[name][2]
    return frame + note_svg + "".join(parts_lines) + "".join(parts_shapes) + entity(
        cx, cy, name, assoc, w=300 if assoc else 240, h=74 if assoc else 56, size=18)


def attributes_svg(names) -> str:
    cols, rows = 3, 3
    cw, ch = 900, 600
    W, H = cols * cw, rows * ch
    cells = [attribute_cell(n, (i % cols) * cw, (i // cols) * ch, cw, ch) for i, n in enumerate(names)]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" height="100%" '
            f'preserveAspectRatio="xMidYMin meet">' + "".join(cells) + "</svg>")


# ---------------------------------------------------------------------------
# Legend + relationship table
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Full diagram: entities + relationships + every attribute in one picture
# ---------------------------------------------------------------------------
FX, FY, FPAD = 1.5, 1.62, 260


# Hand-placed attribute directions for the crowded entities: attr -> (degrees, radius);
# 0 deg = right, 90 deg = down. Other entities are placed automatically in the free directions.
FULL_ANGLES = {
    "BENCHMARKS": {"benchmark_id": (-90, 180), "name": (-55, 200), "created_at": (-125, 190), "status": (-155, 240),
                   "goal": (20, 215), "repetitions": (52, 235), "timeout_seconds": (113, 255)},
    "AGENT_VERSIONS": {"version_id": (-90, 185), "version_label": (-50, 205), "released_at": (-125, 200),
                       "is_active": (-158, 185), "adapter_type": (55, 190), "pricing": (100, 200),
                       "config": (150, 195), "endpoint_url": (165, 300), "model_name": (22, 300)},
    "USERS": {"user_id": (-78, 180), "created_at": (-145, 190), "full_name": (25, 210), "email": (105, 190),
              "role": (145, 200)},
    "AGENT_RUN_RESULTS": {"result_id": (-70, 190), "estimated_cost_usd": (-35, 280), "error_message": (22, 230),
                          "attempt_no": (45, 265), "output_text": (66, 200), "output_ref": (88, 265),
                          "latency_ms": (112, 200), "status": (-105, 330), "created_at": (-155, 215),
                          "tokens": (-140, 220)},
    "BENCHMARK_RUNS": {"run_id": (-125, 180), "status": (-45, 200), "finished_at": (-162, 205),
                       "started_at": (28, 210), "notes": (65, 230)},
    "COMPARISONS": {"comparison_id": (-62, 195), "explanation": (35, 210), "created_at": (68, 235),
                    "weights": (-35, 260)},
}


def fpos(xy):
    return xy[0] * FX + FPAD, xy[1] * FY + FPAD - 40


def full_svg() -> str:
    W = int(2720 * FX + 2 * FPAD)
    H = int(1480 * FY + 2 * FPAD)
    lines, shapes, att_lines, att_shapes, pts = [], [], [], [], []
    blocked = {n: [] for n in ENTITIES}
    for parent, child, label, child_total, parent_total, *_rest, pos in RELATIONSHIPS:
        px, py = fpos(ENTITIES[parent][:2])
        cx, cy = fpos(ENTITIES[child][:2])
        dx, dy = fpos(pos) if pos else ((px + cx) / 2, (py + cy) / 2)
        for name, (ex, ey), total, card in ((parent, (px, py), parent_total, "1"), (child, (cx, cy), child_total, "N")):
            blocked[name].append(math.atan2(dy - ey, dx - ex))
            ax, ay = edge_point(ex, ey, dx, dy, *ent_size(name))
            bx, by = edge_point(dx, dy, ex, ey, REL_W, REL_H, "diamond")
            lines.append(line(ax, ay, bx, by, double=total, width=2.2))
            shapes.append(card_label(bx, by, ax, ay, card))
        shapes.insert(0, diamond(dx, dy, label))

    def adist(a, b):
        return abs(math.remainder(a - b, 2 * math.pi))

    for name, (x0, y0, assoc) in ENTITIES.items():
        ex, ey = fpos((x0, y0))
        attrs = ATTRIBUTES[name]
        taken = list(blocked[name])
        cands = [math.radians(d) for d in range(0, 360, 3)]
        chosen = []
        for _ in attrs:  # greedy: the free direction farthest from lines and earlier attributes
            best = max(cands, key=lambda a: min([adist(a, b) * (1.0 if b in chosen else 0.7) for b in taken] or [9]))
            chosen.append(best)
            taken.append(best)
        # key first, keep the ring order clockwise so neighbours stay neighbours
        order = sorted(chosen, key=lambda a: (a + math.pi / 2) % (2 * math.pi))
        keyfirst = sorted(range(len(attrs)), key=lambda i: 0 if attrs[i][1] == "key" else 1)
        top = min(order, key=lambda a: adist(a, -math.pi / 2))
        k0 = order.index(top)
        ring = order[k0:] + order[:k0]
        manual = FULL_ANGLES.get(name, {})
        for slot, i in enumerate(keyfirst):
            a, kind = attrs[i]
            ang = ring[slot]
            rad = 185 + (60 if slot % 2 else 0)
            if kind.startswith("composite:"):
                rad = 190
            if a in manual:
                ang, rad = math.radians(manual[a][0]), manual[a][1]
            ax, ay = ex + rad * 1.15 * math.cos(ang), ey + rad * 0.78 * math.sin(ang)
            pts.append((ax, ay))
            sx, sy = edge_point(ex, ey, ax, ay, *ent_size(name))
            att_lines.append(line(sx, sy, ax, ay, color=ATT_STROKE, width=1.4))
            if kind.startswith("composite:"):
                kids = kind.split(":", 1)[1].split(",")
                for j, k in enumerate(kids):
                    off = (j - (len(kids) - 1) / 2) * (0.45 if len(kids) > 2 else 1.1)
                    kx = ax + 230 * math.cos(ang + off)
                    ky = ay + 125 * math.sin(ang + off)
                    pts.append((kx, ky))
                    att_lines.append(line(ax, ay, kx, ky, color=ATT_STROKE, width=1.3))
                    att_shapes.append(oval(kx, ky, k, size=15)[0])
                att_shapes.append(oval(ax, ay, a, size=17)[0])
            else:
                att_shapes.append(oval(ax, ay, a, "key" if kind == "key" else "", size=17)[0])
    ents = [entity(*fpos((x, y)), n, a) for n, (x, y, a) in ENTITIES.items()]
    pts += [fpos(v[:2]) for v in ENTITIES.values()] + [fpos(r[-1]) for r in RELATIONSHIPS if r[-1]]
    x0, x1 = min(p[0] for p in pts) - 190, max(p[0] for p in pts) + 190
    y0, y1 = min(p[1] for p in pts) - 70, max(p[1] for p in pts) + 70
    W, H = x1 - x0, y1 - y0
    full_svg.size = (W, H)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.0f} {y0:.0f} {W:.0f} {H:.0f}" width="100%" height="100%" '
            f'preserveAspectRatio="xMidYMid meet">' + "".join(att_lines) + "".join(att_shapes)
            + "".join(lines) + "".join(shapes) + "".join(ents) + "</svg>")



def legend_svg() -> str:
    items = []
    x = 10
    items.append(entity(x + 70, 34, "ENTITY", w=120, h=40, size=13))
    items.append(text(x + 70, 72, "entity (table)", size=12, fill="#6b6684"))
    x += 170
    items.append(entity(x + 80, 34, "ASSOCIATIVE", True, w=140, h=40, size=12))
    items.append(text(x + 80, 72, "associative entity", size=12, fill="#6b6684"))
    x += 190
    items.append(diamond(x + 70, 34, "RELATES", w=130, h=52))
    items.append(text(x + 70, 72, "relationship", size=12, fill="#6b6684"))
    x += 170
    items.append(oval(x + 60, 34, "attribute", size=13)[0] + text(x + 60, 72, "attribute", size=12, fill="#6b6684"))
    x += 150
    items.append(oval(x + 60, 34, "key_id", "key", size=13)[0] + text(x + 60, 72, "key (underlined)", size=12, fill="#6b6684"))
    x += 160
    items.append(line(x, 28, x + 90, 28) + text(x + 45, 50, "partial", size=12, fill="#6b6684"))
    x += 120
    items.append(line(x, 28, x + 90, 28, double=True) + text(x + 45, 50, "total participation", size=12, fill="#6b6684"))
    x += 150
    items.append(f'<circle cx="{x + 14}" cy="30" r="11" fill="white" stroke="#c4b5fd"/>' + text(x + 14, 30, "1", 14, 700, "#6d28d9")
                 + f'<circle cx="{x + 44}" cy="30" r="11" fill="white" stroke="#c4b5fd"/>' + text(x + 44, 30, "N", 14, 700, "#6d28d9")
                 + text(x + 29, 60, "cardinality", size=12, fill="#6b6684"))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {x + 80} 86" height="50">' + "".join(items) + "</svg>"


def relationship_table() -> str:
    rows = []
    for i, (parent, child, label, child_total, parent_total, fk, ondel, _pos) in enumerate(RELATIONSHIPS, 1):
        part = f"{child}: {'total' if child_total else 'partial'}; {parent}: {'total' if parent_total else 'partial'}"
        rows.append(f"<tr><td>{i}</td><td><b>{esc(parent)}</b></td><td class='rel'>{esc(label.replace('_', ' '))}</td>"
                    f"<td><b>{esc(child)}</b></td><td class='c'>1 : N</td><td>{esc(part)}</td>"
                    f"<td><code>{esc(fk)}</code></td><td>{esc(ondel)}</td></tr>")
    mn = ("<tr class='mn'><td></td><td><b>BENCHMARKS</b></td><td class='rel'>PARTICIPATE (via BENCHMARK_PARTICIPANTS)</td>"
          "<td><b>AGENT_VERSIONS</b></td><td class='c'>M : N</td><td>resolved by relationships 10 and 11</td>"
          "<td><code>PRIMARY KEY (benchmark_id, version_id)</code></td><td>trigger: same task only (any-task agents may join all)</td></tr>"
          "<tr class='mn'><td></td><td><b>COMPARISONS</b></td><td class='rel'>RANK (via COMPARISON_RANKINGS)</td>"
          "<td><b>AGENT_VERSIONS</b></td><td class='c'>M : N</td><td>resolved by relationships 22 and 23</td>"
          "<td><code>PRIMARY KEY (comparison_id, version_id)</code></td><td>unique rank per comparison</td></tr>")
    return ("<table><thead><tr><th>#</th><th>Entity (1)</th><th>Relationship</th><th>Entity (N)</th>"
            "<th>Card.</th><th>Participation</th><th>Implemented by (foreign key)</th><th>ON DELETE</th></tr></thead>"
            f"<tbody>{''.join(rows)}{mn}</tbody></table>")


# ---------------------------------------------------------------------------
def build_html() -> str:
    names = list(ENTITIES)
    css = f"""
    @page {{ size: A3 landscape; margin: 10mm; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: {FONT}; color: {INK}; }}
    .page {{ width: 400mm; height: 277mm; page-break-after: always; display: flex; flex-direction: column; overflow: hidden; }}
    .page:last-child {{ page-break-after: auto; }}
    header {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2px solid #5b21b6;
              padding-bottom: 3mm; margin-bottom: 3mm; gap: 8mm; }}
    header > div {{ flex: none; }}
    h1 {{ margin: 0; font-size: 20pt; color: #3b0764; white-space: nowrap; }}
    h1 small {{ display: block; font-size: 11pt; color: #6d28d9; font-weight: 600; margin-top: 1mm; }}
    .sub {{ color: #6b6684; font-size: 10pt; margin-top: 1mm; }}
    .diagram {{ flex: 1; min-height: 0; }}
    .foot {{ font-size: 9pt; color: #6b6684; margin-top: 2mm; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 9.5pt; }}
    th {{ background: #ede9fe; color: #3b0764; text-align: left; padding: 2.2mm 2mm; border-bottom: 1.5px solid #5b21b6; }}
    td {{ padding: 1.8mm 2mm; border-bottom: 1px solid #e4def7; vertical-align: top; }}
    td.rel {{ color: #b45309; font-weight: 600; }}
    td.c {{ font-weight: 700; color: #6d28d9; white-space: nowrap; }}
    tr.mn td {{ background: #fffbeb; }}
    code {{ font-family: Consolas, monospace; font-size: 8.5pt; }}
    """
    head = lambda title, sub: (f"<header><div><h1>ModelPilot ER diagram <small>{esc(title)}</small></h1>"  # noqa: E731
                               f"<div class='sub'>{esc(sub)}</div></div>{legend_svg()}</header>")
    pages = [
        f"<section class='page'>{head('Chen notation · complete diagram', 'All 14 entities, all 23 relationships and every attribute. Key attributes underlined; composite attributes branch into their parts.')}"
        f"<div class='diagram'>{full_svg()}</div></section>",
        f"<section class='page'>{head('Chen notation · entities and relationships', 'PostgreSQL schema modelpilot · 14 entities · 23 relationships · CSC204 Database Systems')}"
        f"<div class='diagram'>{overview_svg()}</div>"
        "<div class='foot'>Every relationship is 1 : N, read from the 1 side to the N side. A double line means total participation: "
        "every row of that entity must take part (its foreign key is NOT NULL). BENCHMARK_PARTICIPANTS and COMPARISON_RANKINGS are "
        "associative entities that resolve two M : N relationships between BENCHMARKS / COMPARISONS and AGENT_VERSIONS. "
        "Attributes of every entity are on the next pages.</div></section>",
        f"<section class='page'>{head('Attributes (1 of 2)', 'Key attributes are underlined. Composite attributes branch into their parts. Foreign keys appear as relationships, not attributes.')}"
        f"<div class='diagram'>{attributes_svg(names[:9])}</div></section>",
        f"<section class='page'>{head('Attributes (2 of 2)', 'Key attributes are underlined. Composite attributes branch into their parts. Foreign keys appear as relationships, not attributes.')}"
        f"<div class='diagram'>{attributes_svg(names[9:])}</div></section>",
        f"<section class='page'>{head('Relationship list', 'How each relationship is implemented in PostgreSQL (database/01_schema.sql).')}"
        f"{relationship_table()}</section>",
    ]
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>ModelPilot ERD (Chen)</title><style>{css}</style></head><body>{''.join(pages)}</body></html>"


def find_browser() -> str | None:
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if Path(p).exists():
            return p
    return shutil.which("msedge") or shutil.which("chrome") or shutil.which("google-chrome")


def main():
    OUT_HTML.write_text(build_html(), encoding="utf-8")
    print(f"wrote {OUT_HTML}")
    browser = find_browser()
    if not browser:
        sys.exit("No Edge/Chrome found: open docs/ERD_Chen.html and print it to PDF (A3 landscape).")
    OUT_PDF.unlink(missing_ok=True)
    profile = tempfile.mkdtemp(prefix="erd-browser-")  # own profile: works even if the browser is open
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--user-data-dir={profile}", f"--print-to-pdf={OUT_PDF}", OUT_HTML.as_uri()],
                   capture_output=True, timeout=180)
    for _ in range(120):  # the launcher can return before the PDF is written
        if OUT_PDF.exists() and OUT_PDF.stat().st_size > 0:
            break
        time.sleep(0.5)
    else:
        sys.exit("The browser did not write the PDF: open docs/ERD_Chen.html and print it (A3 landscape).")
    print(f"wrote {OUT_PDF}")
    # high-resolution picture of the complete diagram
    svg = full_svg()
    w, h = full_svg.size
    vw = 1800
    vh = round(vw * h / w)
    page = Path(profile) / "full.html"
    page.write_text(f"<!DOCTYPE html><html><body style='margin:0;background:white;width:{vw}px;height:{vh}px'>{svg}</body></html>",
                    encoding="utf-8")
    OUT_PNG.unlink(missing_ok=True)
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profile}",
                    "--force-device-scale-factor=3", f"--window-size={vw},{vh}", f"--screenshot={OUT_PNG}", page.as_uri()],
                   capture_output=True, timeout=180)
    for _ in range(120):
        if OUT_PNG.exists() and OUT_PNG.stat().st_size > 0:
            break
        time.sleep(0.5)
    print(f"wrote {OUT_PNG}")
    time.sleep(1)
    shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    main()
