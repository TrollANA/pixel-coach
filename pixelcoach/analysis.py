"""Turns match + timeline JSON into per-game rows the report can chart."""
from __future__ import annotations

from dataclasses import dataclass, field

BENCHMARK_MINUTES = (10, 15, 20)
LANING_END_MIN = 14
PHASES = {"Early (0-14)": (0, 14), "Mid (14-25)": (14, 25), "Late (25+)": (25, 999)}


@dataclass
class GameSummary:
    match_id: str
    queue: int
    champion: str
    role: str
    win: bool
    duration_min: float
    opponent_champion: str | None
    cs_at: dict[int, int] = field(default_factory=dict)          # minute -> my CS
    opp_cs_at: dict[int, int] = field(default_factory=dict)      # minute -> opponent CS
    gold_diff_at: dict[int, int] = field(default_factory=dict)   # minute -> my gold - opp gold
    post_laning_cspm: float | None = None
    positions: list[tuple[int, int, int]] = field(default_factory=list)  # (minute, x, y)
    deaths: list[tuple[float, int, int]] = field(default_factory=list)   # (minute, x, y)
    kills: int = 0
    deaths_n: int = 0
    assists: int = 0
    vision: int = 0


def _cs(frame: dict) -> int:
    return frame.get("minionsKilled", 0) + frame.get("jungleMinionsKilled", 0)


def summarize(match: dict, timeline: dict, puuid: str) -> GameSummary | None:
    info = match["info"]
    me = next((p for p in info["participants"] if p["puuid"] == puuid), None)
    if me is None or info.get("gameDuration", 0) < 300:  # skip remakes
        return None

    role = me.get("teamPosition") or me.get("individualPosition") or "UNKNOWN"
    opp = next(
        (p for p in info["participants"] if p["teamId"] != me["teamId"] and p.get("teamPosition") == role),
        None,
    )
    my_id = str(me["participantId"])
    opp_id = str(opp["participantId"]) if opp else None

    g = GameSummary(
        match_id=match["metadata"]["matchId"],
        queue=info["queueId"],
        champion=me["championName"],
        role=role,
        win=me["win"],
        duration_min=info["gameDuration"] / 60,
        opponent_champion=opp["championName"] if opp else None,
        kills=me["kills"],
        deaths_n=me["deaths"],
        assists=me["assists"],
        vision=me.get("visionScore", 0),
    )

    frames = timeline["info"]["frames"]
    for i, fr in enumerate(frames):
        minute = round(fr["timestamp"] / 60000)
        pf = fr["participantFrames"].get(my_id)
        if pf:
            pos = pf.get("position")
            if pos and minute > 0:
                g.positions.append((minute, pos["x"], pos["y"]))
            if minute in BENCHMARK_MINUTES:
                g.cs_at[minute] = _cs(pf)
                if opp_id:
                    of = fr["participantFrames"][opp_id]
                    g.opp_cs_at[minute] = _cs(of)
                    g.gold_diff_at[minute] = pf["totalGold"] - of["totalGold"]

        for ev in fr.get("events", []):
            if ev.get("type") == "CHAMPION_KILL" and str(ev.get("victimId")) == my_id and "position" in ev:
                g.deaths.append((ev["timestamp"] / 60000, ev["position"]["x"], ev["position"]["y"]))

    # CS per minute after laning phase
    start = next((fr for fr in frames if fr["timestamp"] >= LANING_END_MIN * 60000), None)
    end = frames[-1]
    if start and end["timestamp"] > start["timestamp"]:
        cs_gain = _cs(end["participantFrames"][my_id]) - _cs(start["participantFrames"][my_id])
        g.post_laning_cspm = cs_gain / ((end["timestamp"] - start["timestamp"]) / 60000)

    return g


def phase_of(minute: float) -> str:
    for name, (a, b) in PHASES.items():
        if a <= minute < b:
            return name
    return "Late (25+)"
