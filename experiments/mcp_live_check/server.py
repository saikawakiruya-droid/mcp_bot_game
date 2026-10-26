"""Minimal MCP long-polling RPS server for live checks with Claude Code.

Listens on 127.0.0.1 only. Logs every HTTP request (headers, JSON-RPC body,
first-byte time, end time, client disconnects) and every tool call to a JSONL file.

Usage:
  python server.py --port 8765 --wait 25 --delays 35,5,12,8,20 --progress 0 --log run1.jsonl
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

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=8765)
ap.add_argument("--wait", type=float, default=25.0, help="max seconds wait_for_turn blocks")
ap.add_argument("--delays", default="", help="comma separated bot delay (s) per round; empty=random 3-15")
ap.add_argument("--progress", type=float, default=0.0, help="send progress every X s during wait (0=off)")
ap.add_argument("--json-response", action="store_true")
ap.add_argument("--log", default="server_log.jsonl")
args = ap.parse_args()

T0 = time.monotonic()
LOGF = open(args.log, "a", encoding="utf-8")


def log(kind: str, **kw):
    rec = {"t": round(time.monotonic() - T0, 3), "wall": time.strftime("%H:%M:%S"), "kind": kind, **kw}
    LOGF.write(json.dumps(rec, ensure_ascii=False) + "\n")
    LOGF.flush()
    print(json.dumps(rec, ensure_ascii=False)[:400], flush=True)


ROUNDS = 5
BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}
DELAYS = [float(x) for x in args.delays.split(",") if x.strip()]


class Match:
    def __init__(self, mid: str):
        self.id = mid
        self.token = secrets.token_urlsafe(24)
        self.round = 1
        self.player_move: str | None = None
        self.bot_move: str | None = None
        self.history: list[dict] = []
        self.score = {"you": 0, "bot": 0, "draw": 0}
        self.cond = asyncio.Condition()
        self.bot_task: asyncio.Task | None = None
        self.start_round()

    @property
    def finished(self) -> bool:
        return self.round > ROUNDS

    def start_round(self):
        if self.finished:
            return
        r = self.round
        d = DELAYS[r - 1] if len(DELAYS) >= r else random.uniform(3, 15)
        self.round_opened = time.monotonic()
        self.bot_task = asyncio.get_running_loop().create_task(self._bot(r, d))
        log("bot_round_open", match=self.id, round=r, bot_delay=d)

    async def _bot(self, r: int, d: float):
        await asyncio.sleep(d)
        async with self.cond:
            if self.round != r:
                return
            self.bot_move = random.choice(list(BEATS))
            log("bot_moved", match=self.id, round=r, move=self.bot_move)
            self._maybe_resolve()
            self.cond.notify_all()

    def _maybe_resolve(self):
        if self.player_move and self.bot_move:
            p, b = self.player_move, self.bot_move
            res = "draw" if p == b else ("you" if BEATS[p] == b else "bot")
            self.score[res] += 1
            self.history.append({"round": self.round, "you": p, "bot": b, "winner": res})
            log("round_resolved", match=self.id, round=self.round, you=p, bot=b, winner=res)
            self.round += 1
            self.player_move = None
            self.bot_move = None
            self.start_round()

    def state(self) -> dict:
        return {
            "match_id": self.id,
            "finished": self.finished,
            "current_round": None if self.finished else self.round,
            "rounds_total": ROUNDS,
            "you_have_moved_this_round": self.player_move is not None,
            "score": self.score,
            "history": self.history,
        }


MATCHES: dict[str, Match] = {}
mcp = MCPServer(
    name="rps-longpoll-check",
    instructions="Rock-paper-scissors vs a practice bot, 5 simultaneous rounds. "
    "Flow: create_match -> submit_move -> wait_for_turn (repeat wait_for_turn while status is 'waiting') -> next round.",
)


def _get(match_id: str, player_token: str) -> Match:
    m = MATCHES.get(match_id)
    if m is None or not secrets.compare_digest(m.token, player_token):
        raise ValueError("unknown match or bad player_token")
    return m


@mcp.tool()
async def create_match(ctx: Context) -> dict:
    """Create a new 5-round rock-paper-scissors match against the practice bot.
    Returns match_id and a secret player_token needed for all other calls."""
    mid = secrets.token_hex(4)
    m = Match(mid)
    MATCHES[mid] = m
    log("tool", name="create_match", match=mid, proto=ctx.protocol_version)
    return {"match_id": mid, "player_token": m.token, "rounds": ROUNDS,
            "how_to_play": "Call submit_move with rock/paper/scissors, then wait_for_turn until the round is resolved."}


@mcp.tool()
async def get_state(match_id: str, player_token: str, ctx: Context) -> dict:
    """Return the current match state (round, score, history)."""
    m = _get(match_id, player_token)
    log("tool", name="get_state", match=match_id)
    return m.state()


@mcp.tool()
async def submit_move(match_id: str, player_token: str, move: str, ctx: Context) -> dict:
    """Submit your move for the current round: 'rock', 'paper' or 'scissors'.
    After submitting, call wait_for_turn to get the round result."""
    m = _get(match_id, player_token)
    move = move.strip().lower()
    if move not in BEATS:
        raise ValueError("move must be rock, paper or scissors")
    async with m.cond:
        if m.finished:
            return {"error": "match finished", **m.state()}
        if m.player_move is not None:
            return {"error": "already moved this round; call wait_for_turn", **m.state()}
        m.player_move = move
        rnd = m.round
        log("tool", name="submit_move", match=match_id, round=rnd, move=move)
        m._maybe_resolve()
        m.cond.notify_all()
    return {"accepted": True, "round": rnd, "next": "call wait_for_turn"}


@mcp.tool()
async def wait_for_turn(match_id: str, player_token: str, ctx: Context) -> dict:
    """Wait until the opponent has moved and the round is resolved (or the match ends).
    Blocks up to a server-defined limit. If it returns status 'waiting', simply call it again."""
    m = _get(match_id, player_token)
    t_start = time.monotonic()
    rid = ctx.request_id
    log("wait_start", match=match_id, request_id=rid, round=m.round, limit=args.wait)
    deadline = t_start + args.wait
    rnd = m.round
    last_prog = t_start
    status = "?"
    try:
        async with m.cond:
            while True:
                if m.finished or m.round != rnd:
                    status = "resolved"
                    break
                if m.player_move is None:
                    status = "your_turn"
                    break
                now = time.monotonic()
                if now >= deadline:
                    status = "waiting"
                    break
                step = deadline - now
                if args.progress > 0:
                    step = min(step, max(0.05, last_prog + args.progress - now))
                try:
                    await asyncio.wait_for(m.cond.wait(), timeout=step)
                except asyncio.TimeoutError:
                    pass
                if args.progress > 0 and time.monotonic() - last_prog >= args.progress - 0.01:
                    last_prog = time.monotonic()
                    el = last_prog - t_start
                    await ctx.report_progress(el, args.wait, f"waiting for opponent ({el:.0f}s)")
                    log("progress_sent", request_id=rid, elapsed=round(el, 2))
    except asyncio.CancelledError:
        log("wait_cancelled", request_id=rid, elapsed=round(time.monotonic() - t_start, 2))
        raise
    el = round(time.monotonic() - t_start, 2)
    log("wait_end", request_id=rid, status=status, elapsed=el)
    out = {"status": status, "waited_seconds": el, **m.state()}
    if status == "waiting":
        out["next"] = "opponent has not moved yet; call wait_for_turn again"
    elif status == "your_turn":
        out["next"] = "submit_move for the current round"
    elif not m.finished:
        out["next"] = "round resolved; submit_move for the next round"
    return out


# ---------- raw HTTP logging middleware ----------
class HttpLog:
    def __init__(self, app):
        self.app = app
        self.n = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        self.n += 1
        hid = self.n
        t = time.monotonic()
        hdrs = {k.decode(): v.decode() for k, v in scope["headers"]}
        body = b""
        msgs = []
        while True:
            msg = await receive()
            msgs.append(msg)
            if msg["type"] == "http.request":
                body += msg.get("body", b"")
                if not msg.get("more_body"):
                    break
            else:
                break
        try:
            jb = json.loads(body) if body else None
        except Exception:
            jb = body[:300].decode(errors="replace")
        log("http_in", hid=hid, method=scope["method"], path=scope["path"],
            headers={k: v for k, v in hdrs.items() if k in (
                "host", "origin", "user-agent", "accept", "mcp-protocol-version", "mcp-session-id",
                "content-type", "authorization", "last-event-id", "referer")},
            body=jb)
        replay = list(msgs)

        async def rcv():
            if replay:
                return replay.pop(0)
            m = await receive()
            if m["type"] == "http.disconnect":
                log("http_client_disconnect", hid=hid, after=round(time.monotonic() - t, 2))
            return m

        state = {"first_body": False}

        async def snd(m):
            if m["type"] == "http.response.start":
                log("http_resp_start", hid=hid, status=m["status"], after=round(time.monotonic() - t, 2),
                    ctype=dict((k.decode(), v.decode()) for k, v in m.get("headers", [])).get("content-type"))
            elif m["type"] == "http.response.body":
                b = m.get("body", b"")
                if b and not state["first_body"]:
                    state["first_body"] = True
                    log("http_first_body", hid=hid, after=round(time.monotonic() - t, 2))
                if b:
                    log("http_body_chunk", hid=hid, after=round(time.monotonic() - t, 2), data=b[:300].decode(errors="replace"))
                if not m.get("more_body"):
                    log("http_resp_end", hid=hid, after=round(time.monotonic() - t, 2))
            await send(m)

        try:
            await self.app(scope, rcv, snd)
        except Exception as e:
            log("http_exc", hid=hid, err=repr(e))
            raise


app = HttpLog(mcp.streamable_http_app(json_response=args.json_response, host="127.0.0.1"))

if __name__ == "__main__":
    log("server_start", wait=args.wait, delays=DELAYS, progress=args.progress, json_response=args.json_response)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
