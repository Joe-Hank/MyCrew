#!/usr/bin/env python
"""
CrewAI Workflow Flow Visualizer
===============================
生成两种工作流（Simple / Complex）的对比可视化图。
展示 6 个 Crew 的编排关系和 14 个 Agent 的分组。
"""

import matplotlib
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import warnings
from pathlib import Path
from typing import Optional, Union

try:
    from matplotlib import _api

    def _compat_warn_external(message, category=None, **kwargs):
        kwargs.pop("skip_file_prefixes", None)
        if category is None:
            category = UserWarning
        warnings.warn(message, category, **kwargs)

    _api.warn_external = _compat_warn_external
except Exception:
    pass

matplotlib.rcParams["font.family"] = ["Microsoft YaHei", "SimHei", "sans-serif"]
matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "sans-serif"]
matplotlib.rcParams["axes.unicode_minus"] = False

# ── 数据定义 ─────────────────────────────────────────────────

CREWS = {
    "Planning\nCrew": {
        "agents": ["Project\nManager"],
        "color": "#E74C3C",
        "bg": "#FADBD8",
    },
    "Design\nCrew": {
        "agents": ["System\nDesigner", "Level\nDesigner", "Narrative\nDesigner"],
        "color": "#2E86C1",
        "bg": "#D6EAF8",
    },
    "Art\nCrew": {
        "agents": ["Art Director", "Concept\nArtist", "3D Modeler", "Animator", "VFX Artist", "UI/UX\nDesigner"],
        "color": "#8E44AD",
        "bg": "#E8DAEF",
    },
    "Tech\nCrew": {
        "agents": ["Technical\nArtist", "Unity\nDeveloper"],
        "color": "#27AE60",
        "bg": "#D5F5E3",
    },
    "Audio\nCrew": {
        "agents": ["Audio\nDesigner"],
        "color": "#E67E22",
        "bg": "#FDEBD0",
    },
    "QA\nCrew": {
        "agents": ["QA\nEngineer", "Project\nManager"],
        "color": "#C0392B",
        "bg": "#F5B7B1",
    },
}


def _draw_crew_box(ax, cx, cy, w, h, crew_name, crew_info, show_agents=True):
    """Draw a single crew box with agent pills inside"""
    rect = mpatches.FancyBboxPatch(
        (cx - w / 2, cy - h / 2), w, h,
        boxstyle="round,pad=0.15",
        facecolor=crew_info["bg"],
        edgecolor=crew_info["color"],
        linewidth=2.5,
    )
    ax.add_patch(rect)

    ax.text(cx, cy + h / 2 - 0.35, crew_name,
            ha="center", va="top",
            fontsize=9, fontweight="bold",
            color=crew_info["color"])

    if show_agents:
        agents = crew_info["agents"]
        n = len(agents)
        if n <= 3:
            cols = n
        else:
            cols = 3

        pill_w = (w - 0.6) / cols
        pill_h = 0.45
        start_y = cy + h / 2 - 1.0

        for idx, agent_name in enumerate(agents):
            row = idx // cols
            col = idx % cols
            px = cx - (w - 0.6) / 2 + col * pill_w + pill_w / 2
            py = start_y - row * (pill_h + 0.15)

            pill = mpatches.FancyBboxPatch(
                (px - pill_w / 2 + 0.05, py - pill_h / 2),
                pill_w - 0.1, pill_h,
                boxstyle="round,pad=0.08",
                facecolor="white",
                edgecolor=crew_info["color"],
                linewidth=1.0,
                alpha=0.9,
            )
            ax.add_patch(pill)
            ax.text(px, py, agent_name, ha="center", va="center",
                    fontsize=5.5, color="#333333")


def _draw_arrow(ax, x1, y1, x2, y2, color="#555555", lw=2.0, style="-|>"):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle=style, color=color, lw=lw),
                zorder=5)


def _draw_parallel_bracket(ax, x, y_top, y_bot, label, color="#555555"):
    """Draw a bracket indicating parallel execution"""
    ax.plot([x, x], [y_top, y_bot], color=color, lw=1.5, linestyle="--", alpha=0.6)
    ax.text(x - 0.15, (y_top + y_bot) / 2, label,
            ha="right", va="center", fontsize=7, color=color,
            rotation=90, style="italic")


def create_crew_flow_diagram(
    output_path: Optional[Union[str, Path]] = None,
) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(26, 14))
    fig.suptitle("Unity Game Dev Workflow Architecture",
                 fontsize=20, fontweight="bold", color="#2C3E50", y=0.97)

    crew_keys = list(CREWS.keys())
    crew_data = list(CREWS.values())

    # ━━━ LEFT: Simple Flow ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    ax = axes[0]
    ax.set_xlim(-1, 11)
    ax.set_ylim(-1, 16)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Simple Flow\n(Indie / Prototype / Game Jam)",
                 fontsize=14, fontweight="bold", color="#2E86C1", pad=15)

    simple_phases = [
        ("Phase 1: Planning", [0], 14.0),
        ("Phase 2: Design", [1], 11.0),
        ("Phase 3: Production", [2, 3], 7.0),
        ("Phase 4: Polish & QA", [4, 5], 2.5),
    ]

    box_w, box_h = 4.2, 2.8
    center_x = 5.0

    for phase_label, crew_indices, phase_y in simple_phases:
        ax.text(center_x, phase_y + 1.7, phase_label,
                ha="center", va="bottom",
                fontsize=10, fontweight="bold", color="#7F8C8D")

        n = len(crew_indices)
        total_w = n * (box_w + 0.5) - 0.5
        start_x = center_x - total_w / 2 + box_w / 2

        for j, ci in enumerate(crew_indices):
            bx = start_x + j * (box_w + 0.5)
            _draw_crew_box(ax, bx, phase_y, box_w, box_h,
                          crew_keys[ci], crew_data[ci])

    # Arrows between phases
    _draw_arrow(ax, center_x, 14.0 - box_h / 2, center_x, 11.0 + box_h / 2 + 1.7,
                color="#E74C3C", lw=2.5)
    _draw_arrow(ax, center_x, 11.0 - box_h / 2, center_x, 7.0 + box_h / 2 + 1.7,
                color="#2E86C1", lw=2.5)
    _draw_arrow(ax, center_x, 7.0 - box_h / 2, center_x, 2.5 + box_h / 2 + 1.7,
                color="#27AE60", lw=2.5)

    # ━━━ RIGHT: Complex Flow ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    ax = axes[1]
    ax.set_xlim(-1, 16)
    ax.set_ylim(-1, 16)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Complex Flow\n(Full Production / AAA)",
                 fontsize=14, fontweight="bold", color="#8E44AD", pad=15)

    complex_phases = [
        ("Phase 1: Planning", [0], 14.5),
        ("Phase 2: Pre-Production", [1], 11.5),
        ("Phase 3: Parallel Production", [2, 3, 4], 7.5),
        ("Phase 4: Integration", [3], 4.0),
        ("Phase 5: QA & Review", [5], 1.0),
    ]

    cx_center = 7.5

    for phase_label, crew_indices, phase_y in complex_phases:
        ax.text(cx_center, phase_y + 1.7, phase_label,
                ha="center", va="bottom",
                fontsize=10, fontweight="bold", color="#7F8C8D")

        n = len(crew_indices)
        total_w = n * (box_w + 0.5) - 0.5
        start_x = cx_center - total_w / 2 + box_w / 2

        for j, ci in enumerate(crew_indices):
            bx = start_x + j * (box_w + 0.5)
            _draw_crew_box(ax, bx, phase_y, box_w, box_h,
                          crew_keys[ci], crew_data[ci])

    # Arrows
    _draw_arrow(ax, cx_center, 14.5 - box_h / 2, cx_center, 11.5 + box_h / 2 + 1.7,
                color="#E74C3C", lw=2.5)
    _draw_arrow(ax, cx_center, 11.5 - box_h / 2, cx_center, 7.5 + box_h / 2 + 1.7,
                color="#2E86C1", lw=2.5)

    # Phase 3 parallel → Phase 4
    p3_positions = []
    n3 = 3
    total_w3 = n3 * (box_w + 0.5) - 0.5
    for j in range(n3):
        bx = cx_center - total_w3 / 2 + box_w / 2 + j * (box_w + 0.5)
        p3_positions.append(bx)
        _draw_arrow(ax, bx, 7.5 - box_h / 2, cx_center, 4.0 + box_h / 2 + 1.7,
                    color="#555555", lw=1.5)

    # Parallel indicator
    _draw_parallel_bracket(ax, cx_center - total_w3 / 2 - 0.5,
                          7.5 + box_h / 2, 7.5 - box_h / 2,
                          "parallel", "#8E44AD")

    _draw_arrow(ax, cx_center, 4.0 - box_h / 2, cx_center, 1.0 + box_h / 2 + 1.7,
                color="#27AE60", lw=2.5)

    # ── Common Legend ─────────────────────────────────────
    legend_patches = []
    for name, info in CREWS.items():
        clean_name = name.replace("\n", " ")
        legend_patches.append(mpatches.Patch(color=info["color"], label=clean_name))

    fig.legend(handles=legend_patches, loc="lower center", ncol=6,
               fontsize=10, framealpha=0.9, title="Crew Groups",
               title_fontsize=11, bbox_to_anchor=(0.5, 0.01))

    plt.tight_layout(rect=[0, 0.05, 1, 0.93])

    # ── Save ──────────────────────────────────────────────
    if output_path is None:
        output_dir = Path("output")
        output_dir.mkdir(exist_ok=True)
        output_path = output_dir / "crew_workflow.png"
    else:
        output_path = Path(output_path)

    plt.savefig(output_path, dpi=180, bbox_inches="tight",
                facecolor="white", edgecolor="none")
    plt.close()

    print(f"[OK] workflow diagram saved: {output_path}")
    return output_path


if __name__ == "__main__":
    create_crew_flow_diagram()
