"""Builds a single self-contained report.html with embedded charts."""
from __future__ import annotations

import base64
import html
import io
import statistics as st
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .analysis import BENCHMARK_MINUTES, PHASES, GameSummary, phase_of  # noqa: E402

MAP_MAX = 15000
QUEUE_NAMES = {420: "Solo/Duo", 440: "Flex"}


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _draw_rift(ax):
    """Rough Summoner's Rift guides: lanes + river, no copyrighted art."""
    ax.set_xlim(0, MAP_MAX)
    ax.set_ylim(0, MAP_MAX)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    kw = dict(color="#888", lw=1, alpha=0.5)
    ax.plot([1500, 1500, 13500], [1500, 13500, 13500], **kw)   # top lane
    ax.plot([1500, 13500, 13500], [1500, 1500, 13500], **kw)   # bot lane
    ax.plot([1500, 13500], [1500, 13500], **kw)                # mid lane
    ax.plot([1500, 13500], [13500, 1500], color="#4a90d9", lw=1, alpha=0.4)  # river


def cs_benchmark_chart(games: list[GameSummary]) -> str:
    fig, ax = plt.subplots(figsize=(6, 3.4))
    mine = [st.mean([g.cs_at[m] for g in games if m in g.cs_at] or [0]) for m in BENCHMARK_MINUTES]
    opp = [st.mean([g.opp_cs_at[m] for g in games if m in g.opp_cs_at] or [0]) for m in BENCHMARK_MINUTES]
    x = np.arange(len(BENCHMARK_MINUTES))
    ax.bar(x - 0.18, mine, 0.36, label="You", color="#2a7de1")
    ax.bar(x + 0.18, opp, 0.36, label="Lane opponent", color="#bbb")
    ax.set_xticks(x, [f"{m} min" for m in BENCHMARK_MINUTES])
    ax.set_ylabel("Average CS")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    return _png(fig)


def heatmaps(games: list[GameSummary]) -> str:
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.2))
    for ax, (phase, _) in zip(axes, PHASES.items()):
        pts = [(x, y) for g in games for (m, x, y) in g.positions if phase_of(m) == phase]
        _draw_rift(ax)
        if pts:
            xs, ys = zip(*pts)
            ax.hist2d(xs, ys, bins=30, range=[[0, MAP_MAX], [0, MAP_MAX]], cmap="Blues", cmin=1)
        deaths = [(x, y) for g in games for (m, x, y) in g.deaths if phase_of(m) == phase]
        if deaths:
            dx, dy = zip(*deaths)
            ax.scatter(dx, dy, marker="x", color="#d33", s=28, label="Deaths")
        ax.set_title(f"{phase} - {len(deaths)} deaths", fontsize=10)
    return _png(fig)


def death_timing_chart(games: list[GameSummary]) -> str:
    fig, ax = plt.subplots(figsize=(6, 3))
    times = [m for g in games for (m, _, _) in g.deaths]
    ax.hist(times, bins=range(0, 46, 2), color="#d33", alpha=0.8)
    ax.set_xlabel("Game minute")
    ax.set_ylabel("Deaths")
    ax.spines[["top", "right"]].set_visible(False)
    return _png(fig)


def insights(games: list[GameSummary]) -> list[str]:
    out = []
    for m in BENCHMARK_MINUTES:
        diffs = [g.cs_at[m] - g.opp_cs_at[m] for g in games if m in g.cs_at and m in g.opp_cs_at]
        if diffs:
            behind = sum(d < 0 for d in diffs)
            out.append(
                f"At {m} min you average {st.mean(diffs):+.1f} CS vs your lane opponent "
                f"(behind in {behind}/{len(diffs)} games)."
            )
    pl = [g.post_laning_cspm for g in games if g.post_laning_cspm is not None]
    if pl:
        out.append(f"After laning phase (14+ min) you farm {st.mean(pl):.1f} CS/min.")
    early = [m for g in games for (m, _, _) in g.deaths if m < 14]
    if games:
        out.append(f"You die {len(early) / len(games):.1f} times per game before 14 min.")
    win_ahead = [g.win for g in games if g.gold_diff_at.get(15, 0) > 0]
    win_behind = [g.win for g in games if g.gold_diff_at.get(15, 0) <= 0 and 15 in g.gold_diff_at]
    if win_ahead and win_behind:
        out.append(
            f"Win rate when ahead in gold at 15: {100 * sum(win_ahead) / len(win_ahead):.0f}% "
            f"({len(win_ahead)} games); when even or behind: "
            f"{100 * sum(win_behind) / len(win_behind):.0f}% ({len(win_behind)} games)."
        )
    return out


def champ_role_table(games: list[GameSummary]) -> str:
    groups = defaultdict(list)
    for g in games:
        groups[(g.champion, g.role)].append(g)
    rows = []
    for (champ, role), gs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        wr = 100 * sum(g.win for g in gs) / len(gs)
        cs10 = [g.cs_at[10] for g in gs if 10 in g.cs_at]
        kda = sum(g.kills + g.assists for g in gs) / max(1, sum(g.deaths_n for g in gs))
        rows.append(
            f"<tr><td>{html.escape(champ)}</td><td>{role}</td><td>{len(gs)}</td>"
            f"<td>{wr:.0f}%</td><td>{st.mean(cs10) if cs10 else 0:.0f}</td><td>{kda:.2f}</td></tr>"
        )
    return "".join(rows)


def build(games: list[GameSummary], ranked: list[dict], riot_id: str) -> str:
    rank_bits = " · ".join(
        f"{QUEUE_NAMES.get(420 if e['queueType'] == 'RANKED_SOLO_5x5' else 440, e['queueType'])}: "
        f"{e['tier'].title()} {e['rank']} {e['leaguePoints']} LP ({e['wins']}W {e['losses']}L)"
        for e in ranked
    )
    ins = "".join(f"<li>{html.escape(s)}</li>" for s in insights(games))
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Pixel Coach</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:1100px;margin:2rem auto;padding:0 1rem;color:#222}}
h1{{margin-bottom:.2rem}} .sub{{color:#666;margin-top:0}}
section{{margin:2rem 0}} img{{max-width:100%}}
table{{border-collapse:collapse}} td,th{{padding:.35rem .8rem;border-bottom:1px solid #eee;text-align:left}}
li{{margin:.3rem 0}}
</style></head><body>
<h1>Pixel Coach - {html.escape(riot_id)}</h1>
<p class="sub">{html.escape(rank_bits)} · {len(games)} games analyzed</p>
<section><h2>Key findings</h2><ul>{ins}</ul></section>
<section><h2>CS vs lane opponent</h2><img src="{cs_benchmark_chart(games)}"></section>
<section><h2>Where you are on the map (heat) and where you die (x)</h2><img src="{heatmaps(games)}"></section>
<section><h2>When you die</h2><img src="{death_timing_chart(games)}"></section>
<section><h2>By champion and role</h2><table>
<tr><th>Champion</th><th>Role</th><th>Games</th><th>Win rate</th><th>CS@10</th><th>KDA</th></tr>
{champ_role_table(games)}</table></section>
</body></html>"""
