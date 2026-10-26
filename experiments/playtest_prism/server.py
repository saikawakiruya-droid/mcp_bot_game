"""Prism Garden (asymlock) MCP server for LLM playtests.

You (the MCP client) play RED. BLUE is a practice bot (greedy: maximizes its own
score assuming you pass) that moves after a random delay.

Usage: python server.py --port 8771 --rounds 8 --seed 1001 --log logs/run.jsonl --record-dir records
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import secrets
import time

import uvicorn
from mcp.server import MCPServer
from mcp.server.mcpserver.context import Context

import engine as E

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8771)
ap.add_argument("--rounds", type=int, default=8)
ap.add_argument("--seed", type=int, default=1001)
ap.add_argument("--wait", type=float, default=25.0)
ap.add_argument("--bot-delay", default="3,8", help="min,max seconds")
ap.add_argument("--log", default="logs/server.jsonl")
ap.add_argument("--record-dir", default="records")
ap.add_argument("--tag", default="run")
args = ap.parse_args()
DMIN, DMAX = (float(x) for x in args.bot_delay.split(","))

T0 = time.monotonic()
os.makedirs(os.path.dirname(args.log) or ".", exist_ok=True)
os.makedirs(args.record_dir, exist_ok=True)
LOGF = open(args.log, "a", encoding="utf-8")


def log(kind: str, **kw):
    rec = {"t": round(time.monotonic() - T0, 3), "wall": time.strftime("%H:%M:%S"), "kind": kind, **kw}
    LOGF.write(json.dumps(rec, ensure_ascii=False) + "\n")
    LOGF.flush()


RULES = (
    "Prism Garden. 9x9 board, columns A-I (left to right), rows 1-9 (top to bottom). "
    "You are RED: 3 lasers enter from the LEFT edge on rows 2,5,8 heading east. "
    "BLUE (opponent) has 3 lasers entering from the RIGHT edge on rows 2,5,8 heading west. "
    "Cells: '.' empty, '/' slash mirror, '\\' backslash mirror, '#' crystal (absorbs light). "
    "Mirrors are neutral and bend both colors. 'slash' (/): east->north, north->east, west->south, south->west. "
    "'backslash' (\\): east->south, south->east, west->north, north->west. "
    "Each round both players simultaneously submit ONE action: place a mirror on an empty non-protected cell, "
    "flip an existing mirror (any owner), or pass. Protected lens cells (no mirrors): A2,B2,A5,B5,A8,B8,H2,I2,H5,I5,H8,I8. "
    "A mirror placed or flipped in the previous round cannot be flipped this round (see locked_cells). "
    "If both place on the same empty cell, it becomes a crystal. "
    "Round score: number of cells lit ONLY by your color (cells lit by both score nothing). "
    "Scores add up over all rounds; highest total wins."
)


class Match:
    def __init__(self, mid):
        self.id = mid
        self.token = secrets.token_urlsafe(24)
        self.g = E.Game(args.seed, args.rounds)
        self.player_move = None
        self.bot_move = None
        self.cond = asyncio.Condition()
        self.rng = random.Random(args.seed * 7 + 1)
        self.stats = {"tool_calls": {}, "illegal": [], "round_times": []}
        self.round_open_t = time.monotonic()
        self.created_wall = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.start_round()

    def start_round(self):
        if self.g.finished:
            return
        self.round_open_t = time.monotonic()
        self.player_submit_t = None
        d = self.rng.uniform(DMIN, DMAX)
        r = self.g.round
        log("bot_round_open", match=self.id, round=r, bot_delay=round(d, 2))
        asyncio.get_running_loop().create_task(self._bot(r, d))

    async def _bot(self, r, d):
        await asyncio.sleep(d)
        async with self.cond:
            if self.g.round != r or self.g.finished:
                return
            self.bot_move = E.greedy_move(self.g.board, self.g.locked, "blue", self.rng)
            log("bot_moved", match=self.id, round=r, move=E.move_json(self.bot_move))
            self._maybe_resolve()
            self.cond.notify_all()

    def _maybe_resolve(self):
        if self.player_move is None or self.bot_move is None:
            return
        rec = self.g.resolve(self.player_move, self.bot_move)
        el = time.monotonic() - self.round_open_t
        rec["seconds"] = round(el, 2)
        rec["player_submit_after"] = self.player_submit_t
        self.stats["round_times"].append(round(el, 2))
        log("round_resolved", match=self.id, **{k: v for k, v in rec.items() if k not in ("board", "light")})
        self.player_move = None
        self.bot_move = None
        if self.g.finished:
            self.write_record()
        else:
            self.start_round()

    def write_record(self):
        out = {
            "game": "prism_garden_asymlock", "tag": args.tag, "match_id": self.id,
            "created": self.created_wall, "seed": args.seed, "max_rounds": args.rounds,
            "players": {"red": "llm (MCP client)", "blue": "practice bot greedy"},
            "initial_board": self.g.initial_board, "initial_light": E.light_rows(E.init_board(args.seed)),
            "rounds": self.g.history, "final": dict(self.g.total), "winner": self.g.winner(),
            "stats": self.stats,
        }
        path = os.path.join(args.record_dir, f"{args.tag}_{self.id}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        log("record_written", path=os.path.basename(path), final=out["final"], winner=out["winner"])

    def last_resolved(self):
        return self.g.round - 1

    def next_action(self):
        if self.g.finished:
            return "match finished; report the result"
        r = self.g.round
        if self.player_move is None:
            return f"submit_action for round {r} (you may call preview first)"
        return f"call wait_for_round with known_round={self.last_resolved()} until round {r} is resolved"

    def obs(self):
        g = self.g
        b = g.board
        mirrors = [{"cell": E.cellname(i), "mirror": E.MIRROR_WORD[c], "locked": i in g.locked}
                   for i, c in enumerate(b) if c in "/\\"]
        crystals = [E.cellname(i) for i, c in enumerate(b) if c == "#"]
        o = {
            "match_id": self.id,
            "you": "red",
            "finished": g.finished,
            "current_round": None if g.finished else g.round,
            "max_rounds": g.max_rounds,
            "last_resolved_round": self.last_resolved(),
            "you_have_submitted_this_round": self.player_move is not None,
            "next_action": self.next_action(),
            "score": dict(g.total),
            "board": ["  " + E.COLS] + [f"{y + 1} {row}" for y, row in enumerate(E.board_rows(b))],
            "light": ["  " + E.COLS] + [f"{y + 1} {row}" for y, row in enumerate(E.light_rows(b))],
            "legend": "board: . empty, / slash, \\ backslash, # crystal. light: R red only (your points), "
                      "B blue only (opponent points), W both (no points), # crystal, . unlit",
            "mirrors": mirrors,
            "crystals": crystals,
            "locked_cells": sorted(E.cellname(i) for i in g.locked),
            "current_points_if_nobody_moves": dict(zip(("red", "blue"), E.score(b))),
            "last_round": g.history[-1] if g.history else None,
        }
        if o["last_round"]:
            o["last_round"] = {k: v for k, v in o["last_round"].items() if k not in ("board", "light", "player_submit_after")}
        o["gains_history"] = [{"round": h["round"], **h["gained"]} for h in g.history]
        if g.finished:
            o["winner"] = g.winner()
        return o


MATCHES: dict[str, Match] = {}
mcp = MCPServer(name="prism-garden", instructions=RULES + " Flow: create_match -> each round: (optional preview) -> submit_action -> wait_for_round (repeat while it says waiting) -> next round.")


def _get(match_id, player_token) -> Match:
    m = MATCHES.get(match_id)
    if m is None or not secrets.compare_digest(m.token, player_token):
        raise ValueError("unknown match_id or bad player_token")
    return m


def _count(m: Match | None, name):
    if m:
        m.stats["tool_calls"][name] = m.stats["tool_calls"].get(name, 0) + 1


@mcp.tool()
async def create_match(ctx: Context) -> dict:
    """Create a new Prism Garden match against the practice bot. You play RED.
    Returns match_id, a secret player_token (needed for all other calls), the rules and the first observation."""
    mid = secrets.token_hex(4)
    m = Match(mid)
    MATCHES[mid] = m
    _count(m, "create_match")
    log("tool", name="create_match", match=mid)
    return {"match_id": mid, "player_token": m.token, "rules": RULES, "state": m.obs()}


@mcp.tool()
async def get_state(match_id: str, player_token: str, ctx: Context) -> dict:
    """Return the current observation (board, light map, scores, last round, next_action)."""
    m = _get(match_id, player_token)
    _count(m, "get_state")
    log("tool", name="get_state", match=match_id, round=m.g.round)
    return m.obs()


@mcp.tool()
async def preview(match_id: str, player_token: str, action: str, cell: str | None = None,
                  mirror: str | None = None, their_action: str = "pass", their_cell: str | None = None,
                  their_mirror: str | None = None, ctx: Context = None) -> dict:
    """Simulate this round WITHOUT changing anything: your action plus an assumed opponent action
    (default: opponent passes). Returns the resulting board, light map and the points each side would score this round.
    action: 'place' | 'flip' | 'pass'; cell: e.g. 'E4'; mirror: 'slash' or 'backslash' (for place).
    their_action/their_cell/their_mirror: the opponent action you want to assume."""
    m = _get(match_id, player_token)
    _count(m, "preview")
    g = m.g
    mine, err = E.normalize(action, cell, mirror)
    if err is None:
        err = E.check_legal(g.board, g.locked, mine)
    theirs, err2 = E.normalize(their_action, their_cell, their_mirror)
    if err2 is None:
        err2 = E.check_legal(g.board, g.locked, theirs)
    log("tool", name="preview", match=match_id, round=g.round,
        args={"action": action, "cell": cell, "mirror": mirror, "their_action": their_action,
              "their_cell": their_cell, "their_mirror": their_mirror}, err=err, err2=err2)
    if err or err2:
        return {"ok": False, "error_your_action": err, "error_their_action": err2}
    nb, _, coll = E.apply(g.board, mine, theirs)
    r, bl = E.score(nb)
    return {"ok": True, "your_action": E.move_json(mine), "their_action": E.move_json(theirs),
            "collision_crystal": coll,
            "points_this_round": {"red": r, "blue": bl},
            "board": ["  " + E.COLS] + [f"{y + 1} {row}" for y, row in enumerate(E.board_rows(nb))],
            "light": ["  " + E.COLS] + [f"{y + 1} {row}" for y, row in enumerate(E.light_rows(nb))]}


@mcp.tool()
async def submit_action(match_id: str, player_token: str, action: str, cell: str | None = None,
                        mirror: str | None = None, ctx: Context = None) -> dict:
    """Submit your action for the current round (once per round; cannot be changed).
    action: 'place' (needs cell and mirror 'slash'/'backslash'), 'flip' (needs cell) or 'pass'.
    Illegal actions are rejected (not consumed) and you may submit again.
    After a successful submit, call wait_for_round."""
    m = _get(match_id, player_token)
    _count(m, "submit_action")
    async with m.cond:
        g = m.g
        argd = {"action": action, "cell": cell, "mirror": mirror}
        if g.finished:
            return {"accepted": False, "error": "match finished", "next_action": m.next_action()}
        if m.player_move is not None:
            log("tool", name="submit_action", match=match_id, round=g.round, args=argd, result="already")
            m.stats["illegal"].append({"round": g.round, "args": argd, "reason": "already submitted"})
            return {"accepted": False, "error": "already submitted this round",
                    "last_resolved_round": m.last_resolved(), "next_action": m.next_action()}
        mv, err = E.normalize(action, cell, mirror)
        if err is None:
            err = E.check_legal(g.board, g.locked, mv)
        if err:
            log("tool", name="submit_action", match=match_id, round=g.round, args=argd, result="illegal", err=err)
            m.stats["illegal"].append({"round": g.round, "args": argd, "reason": err})
            return {"accepted": False, "error": err, "last_resolved_round": m.last_resolved(),
                    "next_action": f"submit a legal action for round {g.round}"}
        m.player_move = mv
        rnd = g.round
        m.player_submit_t = round(time.monotonic() - m.round_open_t, 2)
        log("tool", name="submit_action", match=match_id, round=rnd, args=argd, result="accepted",
            after=m.player_submit_t)
        m._maybe_resolve()
        m.cond.notify_all()
        return {"accepted": True, "round": rnd, "your_action": E.move_json(mv),
                "last_resolved_round": m.last_resolved(), "next_action": m.next_action()}


@mcp.tool()
async def wait_for_round(match_id: str, player_token: str, known_round: int = 0, ctx: Context = None) -> dict:
    """Wait (up to ~25 s) until a round newer than known_round has been resolved, then return the observation.
    Pass known_round = the last_resolved_round you already know. Read-only; safe to call repeatedly.
    If it returns status 'waiting', call it again with the same known_round."""
    m = _get(match_id, player_token)
    _count(m, "wait_for_round")
    t0 = time.monotonic()
    deadline = t0 + args.wait
    status = "?"
    async with m.cond:
        while True:
            if m.g.finished or m.last_resolved() > known_round:
                status = "finished" if m.g.finished else "new_result"
                break
            if m.player_move is None:
                status = "need_your_action"
                break
            now = time.monotonic()
            if now >= deadline:
                status = "waiting"
                break
            try:
                await asyncio.wait_for(m.cond.wait(), timeout=deadline - now)
            except asyncio.TimeoutError:
                pass
    el = round(time.monotonic() - t0, 2)
    log("tool", name="wait_for_round", match=match_id, known_round=known_round, status=status, waited=el)
    return {"status": status, "waited_seconds": el, **m.obs()}


app = mcp.streamable_http_app(host="127.0.0.1")

if __name__ == "__main__":
    log("server_start", port=args.port, rounds=args.rounds, seed=args.seed, wait=args.wait, tag=args.tag)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
