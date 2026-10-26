"""Orrery v2 MCP server (Streamable HTTP, SDK default SSE responses). 127.0.0.1 only.

Usage: python server.py --port 8773 --seed 7 --log logs/x.jsonl --record logs/x.match.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import random
import secrets
import time

import uvicorn
from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context

import engine as E

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8773)
ap.add_argument("--wait", type=float, default=25.0)
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--bot-delay", default="2,6", help="min,max seconds before the bot moves")
ap.add_argument("--deadline", type=float, default=240.0, help="seconds per round before a random move is substituted")
ap.add_argument("--log", default="logs/server_log.jsonl")
ap.add_argument("--record", default="logs/match.json")
args = ap.parse_args()
DMIN, DMAX = (float(x) for x in args.bot_delay.split(","))

T0 = time.monotonic()
LOGF = open(args.log, "a", encoding="utf-8")


def log(kind: str, **kw):
    rec = {"t": round(time.monotonic() - T0, 3), "wall": time.strftime("%H:%M:%S"), "kind": kind, **kw}
    LOGF.write(json.dumps(rec, ensure_ascii=False) + "\n")
    LOGF.flush()


RULES = (
    "Orrery: 4 concentric rings (ring 0 inner .. ring 3 outer), each with 12 sectors at positions 0..11. "
    "A sector is R (red), B (blue) or . (empty). Spoke p = the 4 sectors at position p. "
    "Each round both players secretly and simultaneously choose one ring and a step in {-2,-1,1,2}. "
    "Rotating a ring by +k moves the sector at position p to position (p+k) mod 12 (negative = the other way). "
    "If both pick the same ring the steps are added (e.g. +1 and -1 cancel). "
    "After rotation, for each spoke: r = #R, b = #B. If r>b red scores (r-b)^2; if b>r blue scores (b-r)^2; else nobody. "
    "10 rounds; higher total wins; tie -> higher points in the last round; still tie -> draw. "
    "Illegal actions are rejected (you may resubmit). If you do not act within the round deadline, the server plays a random legal action for you."
)


class Match:
    def __init__(self, mid: str, seed: int):
        self.id = mid
        self.token = secrets.token_urlsafe(24)
        self.seed = seed
        self.base = E.make_base(seed)
        self.offsets = [0] * E.R
        self.round = 1
        self.you: tuple | None = None  # human/LLM = red
        self.bot: tuple | None = None  # bot = blue
        self.total = {"red": 0, "blue": 0}
        self.history: list[dict] = []
        self.illegal: list[dict] = []
        self.cond = asyncio.Condition()
        self.rng = random.Random(seed * 7919 + 1)
        self.created = time.monotonic()
        self.result = None
        self.start_round()

    @property
    def finished(self):
        return self.round > E.T

    def start_round(self):
        if self.finished:
            self.finish()
            return
        self.round_opened = time.monotonic()
        self.you_submitted_at = None
        d = self.rng.uniform(DMIN, DMAX)
        r = self.round
        loop = asyncio.get_running_loop()
        loop.create_task(self._bot(r, d))
        loop.create_task(self._deadline(r))
        log("round_open", match=self.id, round=r, bot_delay=round(d, 2))

    async def _bot(self, r, d):
        await asyncio.sleep(d)
        mv = await asyncio.to_thread(E.mixed_move, self.base, list(self.offsets), "blue", self.rng)
        async with self.cond:
            if self.round != r:
                return
            self.bot = mv
            log("bot_moved", match=self.id, round=r, ring=mv[0], step=mv[1])
            self._maybe_resolve()
            self.cond.notify_all()

    async def _deadline(self, r):
        await asyncio.sleep(args.deadline)
        async with self.cond:
            if self.round != r or self.you is not None:
                return
            self.you = random.Random(self.seed * 31 + r).choice(E.MOVES)
            self.you_timeout = True
            log("timeout_substitute", match=self.id, round=r, ring=self.you[0], step=self.you[1])
            self.history_flag_timeout = r
            self._maybe_resolve()
            self.cond.notify_all()

    def _maybe_resolve(self):
        if self.you is None or self.bot is None:
            return
        self.offsets = E.apply(self.offsets, self.you, self.bot)
        rings = E.rotate(self.base, self.offsets)
        rp = E.round_points(rings)
        self.total["red"] += rp["red"]
        self.total["blue"] += rp["blue"]
        now = time.monotonic()
        rec = {"round": self.round,
               "you": {"ring": self.you[0], "step": self.you[1]},
               "opponent": {"ring": self.bot[0], "step": self.bot[1]},
               "round_points": {"you": rp["red"], "opponent": rp["blue"]},
               "totals_after": {"you": self.total["red"], "opponent": self.total["blue"]},
               "timeout_substituted": getattr(self, "history_flag_timeout", None) == self.round}
        self.history.append(rec)
        self.timeline_entry = {**rec, "offsets": list(self.offsets), "rings": rings,
                               "round_seconds": round(now - self.round_opened, 2),
                               "you_think_seconds": None if self.you_submitted_at is None else round(self.you_submitted_at - self.round_opened, 2)}
        TIMELINE.setdefault(self.id, []).append(self.timeline_entry)
        log("round_resolved", match=self.id, **rec, rings=rings)
        self.round += 1
        self.you = None
        self.bot = None
        self.start_round()

    def finish(self):
        if self.result:
            return
        a, b = self.total["red"], self.total["blue"]
        if a == b and self.history:
            lr = self.history[-1]["round_points"]
            a, b = lr["you"], lr["opponent"]
            how = "tiebreak_last_round"
        else:
            how = "total"
        self.result = {"winner": "you" if a > b else ("opponent" if b > a else "draw"), "decided_by": how}
        log("match_finished", match=self.id, total=self.total, result=self.result)
        write_record(self)

    def view(self) -> dict:
        rings = E.rotate(self.base, self.offsets)
        sp = E.spokes(rings)
        for s in sp:
            s["leader"] = {"red": "you", "blue": "opponent"}.get(s["leader"], "none")
            s["you"] = s.pop("red")
            s["opponent"] = s.pop("blue")
        return {"rings": {f"ring{i}": rings[i] for i in range(E.R)},
                "spokes": sp,
                "points_if_board_stays": {"you": sum(s["points"] for s in sp if s["leader"] == "you"),
                                          "opponent": sum(s["points"] for s in sp if s["leader"] == "opponent")}}

    def state(self) -> dict:
        last = self.history[-1]["round"] if self.history else 0
        if self.finished:
            nxt = "match_finished: stop"
        elif self.you is None:
            nxt = f"submit_action for round {self.round}"
        else:
            nxt = f"wait_for_round (you already acted in round {self.round}; opponent has not yet)"
        return {"match_id": self.id,
                "you_are": "red (R)", "opponent_is": "blue (B)",
                "rounds_total": E.T,
                "last_resolved_round": last,
                "current_round": None if self.finished else self.round,
                "you_acted_this_round": (not self.finished) and self.you is not None,
                "totals": {"you": self.total["red"], "opponent": self.total["blue"]},
                "board": self.view(),
                "last_round": self.history[-1] if self.history else None,
                "finished": self.finished,
                "result": self.result,
                "next_action": nxt}


MATCHES: dict[str, Match] = {}
TIMELINE: dict[str, list] = {}
TOOLCALLS: dict[str, list] = {}


def write_record(m: Match):
    rec = {"game": "orrery_v2", "rings": E.R, "sectors": E.N, "rounds": E.T, "seed": m.seed,
           "red": "llm", "blue": "mixed_bot",
           "initial_rings": m.base, "rounds_log": TIMELINE.get(m.id, []),
           "totals": {"llm": m.total["red"], "bot": m.total["blue"]},
           "result": m.result, "illegal_actions": m.illegal,
           "tool_calls": TOOLCALLS.get(m.id, []),
           "match_seconds": round(time.monotonic() - m.created, 2)}
    with open(args.record, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)


mcp = MCPServer(
    name="orrery",
    instructions="Orrery: a 10-round simultaneous-move game against a practice bot. "
    "Flow: join_match -> (submit_action -> wait_for_round until last_resolved_round advances) x10. "
    "Always follow the `next_action` field. preview and get_state never change the game.",
)


def _get(match_id, token) -> Match:
    m = MATCHES.get(str(match_id))
    if m is None or not secrets.compare_digest(m.token, str(token)):
        raise ValueError("unknown match_id or bad player_token")
    return m


def _tc(m: Match | None, name: str, **kw):
    rec = {"t": round(time.monotonic() - T0, 2), "tool": name, **kw}
    if m:
        TOOLCALLS.setdefault(m.id, []).append(rec)
    log("tool", **rec, match=m.id if m else None)
    if m and m.finished:
        write_record(m)


@mcp.tool()
async def join_match(ctx: Context) -> dict:
    """Start a new match against the practice bot. Returns match_id, a secret player_token
    (needed for every other call), the rules and the initial state."""
    mid = secrets.token_hex(4)
    m = Match(mid, args.seed)
    MATCHES[mid] = m
    _tc(m, "join_match")
    return {"player_token": m.token, "rules": RULES, **m.state()}


@mcp.tool()
async def get_state(match_id: str, player_token: str, ctx: Context) -> dict:
    """Current state: rings (as 12-char strings, index = position), spoke table, totals,
    last resolved round, and next_action. Read-only."""
    m = _get(match_id, player_token)
    _tc(m, "get_state")
    return {**m.state(), "history": m.history}


@mcp.tool()
async def preview(match_id: str, player_token: str, my_ring: int, my_step: int,
                  their_ring: int, their_step: int, ctx: Context) -> dict:
    """Hypothetical: the board and this round's points if you play (my_ring, my_step) and the
    opponent plays (their_ring, their_step). Does NOT change the game."""
    m = _get(match_id, player_token)
    for r_, s_ in ((my_ring, my_step), (their_ring, their_step)):
        err = E.validate(r_, s_)
        if err:
            _tc(m, "preview", error=err)
            return {"error": err}
    o = E.apply(m.offsets, (int(my_ring), int(my_step)), (int(their_ring), int(their_step)))
    rings = E.rotate(m.base, o)
    rp = E.round_points(rings)
    _tc(m, "preview", args=[my_ring, my_step, their_ring, their_step])
    return {"rings_after": {f"ring{i}": rings[i] for i in range(E.R)},
            "round_points": {"you": rp["red"], "opponent": rp["blue"]}}


@mcp.tool()
async def submit_action(match_id: str, player_token: str, ring: int, step: int, ctx: Context) -> dict:
    """Submit your action for the current round: ring in 0..3, step in {-2,-1,1,2}.
    Then call wait_for_round (unless the response already shows the round resolved)."""
    m = _get(match_id, player_token)
    async with m.cond:
        rnd = m.round
        err = E.validate(ring, step)
        if err is None and m.finished:
            err = "match already finished"
        if err is None and m.you is not None:
            err = f"you already acted in round {rnd}"
        if err:
            m.illegal.append({"round": rnd, "ring": ring, "step": step, "reason": err})
            _tc(m, "submit_action", round=rnd, ring=ring, step=step, error=err)
            return {"accepted": False, "error": err, **m.state()}
        m.you = (int(ring), int(step))
        m.you_submitted_at = time.monotonic()
        _tc(m, "submit_action", round=rnd, ring=ring, step=step)
        m._maybe_resolve()
        m.cond.notify_all()
    return {"accepted": True, "submitted_for_round": rnd, **m.state()}


@mcp.tool()
async def wait_for_round(match_id: str, player_token: str, ctx: Context, after_round: int | None = None) -> dict:
    """Read-only wait (up to ~25 s) until a round later than `after_round` is resolved
    (default: the round you are currently in). Returns the state with last_resolved_round
    and next_action. If next_action still says wait_for_round, just call it again."""
    m = _get(match_id, player_token)
    t0 = time.monotonic()
    target = int(after_round) if after_round is not None else (m.round - 1)
    deadline = t0 + args.wait
    async with m.cond:
        while True:
            last = m.history[-1]["round"] if m.history else 0
            if m.finished or last > target:
                status = "resolved"; break
            if m.you is None:
                status = "you_must_act"; break
            now = time.monotonic()
            if now >= deadline:
                status = "still_waiting"; break
            try:
                await asyncio.wait_for(m.cond.wait(), timeout=deadline - now)
            except asyncio.TimeoutError:
                pass
    el = round(time.monotonic() - t0, 2)
    _tc(m, "wait_for_round", after_round=after_round, status=status, waited=el)
    return {"wait_status": status, "waited_seconds": el, **m.state()}


app = mcp.streamable_http_app(host="127.0.0.1")

if __name__ == "__main__":
    log("server_start", seed=args.seed, wait=args.wait, bot_delay=[DMIN, DMAX], deadline=args.deadline)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
