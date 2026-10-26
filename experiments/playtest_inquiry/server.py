"""公開審問(修正版)の MCP サーバー(1局だけの試験用)。127.0.0.1 のみ。

  python server.py --port 8772 --seed 1001 --llm-first 1 --name g1
ツール: create_match / wait_for_turn / query_card / guess_rule / pass_turn / submit_final_answer
wait_for_turn は最大25秒で返す、副作用のない読み取り。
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
ap.add_argument("--port", type=int, default=8772)
ap.add_argument("--seed", type=int, default=1001)
ap.add_argument("--llm-first", type=int, default=1)
ap.add_argument("--wait", type=float, default=25.0)
ap.add_argument("--bot-delay", default="3,6")
ap.add_argument("--name", default="run")
args = ap.parse_args()

T0 = time.monotonic()
LOGF = open(f"logs/{args.name}.server.jsonl", "a", encoding="utf-8")
DLO, DHI = (float(x) for x in args.bot_delay.split(","))


def now():
    return round(time.monotonic() - T0, 3)


def log(kind, **kw):
    rec = {"t": now(), "wall": time.strftime("%H:%M:%S"), "kind": kind, **kw}
    LOGF.write(json.dumps(rec, ensure_ascii=False) + "\n")
    LOGF.flush()


LLM, BOT = (0, 1) if args.llm_first else (1, 0)


class Match:
    def __init__(self):
        self.id = secrets.token_hex(4)
        self.token = secrets.token_urlsafe(24)
        self.g = E.Game(args.seed, first=0)  # 席0が先手
        self.bot = E.Gambler4(args.seed * 7 + 3)
        self.cond = asyncio.Condition()
        self.bot_task = None
        self.created = now()
        self.g.settle()
        self._stamp_from = 0

    def stamp(self):
        for e in self.g.events[self._stamp_from:]:
            e.setdefault("t", now())
        self._stamp_from = len(self.g.events)
        self.save()

    def kick(self):
        g = self.g
        if g.phase == "final" and g.final_answers[BOT] is None:
            g.final_answer(BOT, self.bot.final(g, BOT))
            self.stamp()
        if g.phase == "play" and g.turn == BOT and (self.bot_task is None or self.bot_task.done()):
            self.bot_task = asyncio.get_running_loop().create_task(self._bot_move())

    async def _bot_move(self):
        await asyncio.sleep(random.uniform(DLO, DHI))
        async with self.cond:
            g = self.g
            if g.phase != "play" or g.turn != BOT:
                return
            kind, val = self.bot.act(g, BOT)
            if kind == "query":
                r = g.query(BOT, val)
            elif kind == "guess":
                r = g.guess(BOT, val)
            else:
                r = g.pass_turn(BOT)
            log("bot_move", move_kind=kind, val=val, res=r)
            self.stamp()
            # 修正(g3 で発覚): 相手の休みで続けてボットの手番になる場合、実行中のこのタスクを「終わった」扱いにしてから次を予約する
            self.bot_task = None
            self.kick()
            self.cond.notify_all()

    # ---- 観測(LLM の視点)
    def who(self, s):
        return "you" if s == LLM else "opponent"

    def render_event(self, e):
        t = e["type"]
        w = self.who(e["seat"]) if "seat" in e else None
        if t == "query":
            return f"move {e['move']}: {w} asked {e['card']} -> {'FITS' if e['fits'] else 'does NOT fit'}"
        if t == "guess":
            if e["correct"]:
                return f"move {e['move']}: {w} guessed '{e['rule']}' -> CORRECT"
            return (f"move {e['move']}: {w} guessed '{e['rule']}' -> wrong; counterexample {e['counterexample']} "
                    f"{'FITS' if e['counterexample_fits'] else 'does NOT fit'} (now public); {w} skip(s) the next turn")
        if t == "skipped":
            return f"move {e['move']}: {w} skipped this turn (penalty for a wrong guess)"
        if t == "pass":
            return f"move {e['move']}: {w} passed"
        if t == "forced_pass":
            return f"move {e['move']}: {w} made 3 invalid attempts this turn -> turn passed"
        if t == "illegal":
            return f"{w} invalid attempt (turn not used): {e['reason']}" if w == "you" else None
        if t == "final_phase":
            return f"final-answer phase started ({e['reason']})"
        if t == "final_answer":
            return f"{w} submitted a final answer" + (f" (score {e['score']}/108)" if w == "you" else "")
        if t == "game_over":
            win = e["winner"]
            ws = "draw" if win == "draw" else f"{self.who(win)} won"
            return f"GAME OVER: {ws} ({e['reason']}); secret rule was: {e['secret_rule']}"
        return None

    def status(self):
        g = self.g
        if g.phase == "done":
            return "finished"
        if g.phase == "final":
            return "final_answer_needed" if g.final_answers[LLM] is None else "waiting_for_opponent_final"
        return "your_turn" if g.turn == LLM else "opponent_turn"

    def view(self, since=None):
        g = self.g
        st = self.status()
        if since is None or since < -1:
            since = -1
            for e in g.events:
                if e.get("seat") == LLM and e["type"] in ("query", "guess", "pass", "forced_pass", "final_answer"):
                    since = e["id"]
        new = [x for x in (self.render_event(e) for e in g.events if e["id"] > since) if x]
        pub = []
        for c, fits in sorted(g.revealed.items()):
            info = g.reveal_info.get(c, {})
            src = (f"{self.who(info['by'])} query" if info.get("how") == "query"
                   else f"counterexample to {self.who(info['by'])}'s guess")
            pub.append({"card": E.CARD_NAMES[c], "fits": fits, "source": src})
        v = {
            "status": st,
            "new_events": new,
            "last_event_id": len(g.events) - 1,
            "move_number": g.moves,
            "move_limit": E.MAX_MOVES,
            "your_queries_left": g.queries_left[LLM],
            "opponent_queries_left": g.queries_left[BOT],
            "you_skip_next_turn": g.skip[LLM],
            "opponent_skips_next_turn": g.skip[BOT],
            "your_secret_cards": [{"card": E.CARD_NAMES[c], "fits": bool(g.truth[c])} for c in g.private[LLM]],
            "public_cards": pub,
            "wrong_guesses": [{"by": self.who(w["seat"]), "rule": w["rule"], "counterexample": w["counterexample"],
                               "counterexample_fits": w["counterexample_fits"]} for w in g.wrong_guesses],
        }
        if st == "your_turn":
            v["next_action"] = ("Your turn: call query_card or guess_rule." if g.queries_left[LLM] > 0
                                else "Your turn (no queries left): call guess_rule or pass_turn.")
        elif st == "opponent_turn":
            v["next_action"] = "Opponent's turn: call wait_for_turn (it returns when it is your turn, at most 25 s; if status is still opponent_turn just call it again)."
        elif st == "final_answer_needed":
            v["next_action"] = "No one found the rule. Call submit_final_answer with your best rule; the one matching more of the 108 cards wins."
        elif st == "waiting_for_opponent_final":
            v["next_action"] = "Call wait_for_turn to get the result."
        else:
            win = g.winner
            v["result"] = {"winner": "draw" if win == "draw" else self.who(win), "reason": g.end_reason,
                           "secret_rule": E.RULE_NAMES[g.rule]}
            if g.end_reason == "final_answer":
                v["result"]["final_scores"] = {"you": g.final_answers[LLM]["score"], "opponent": g.final_answers[BOT]["score"]}
            v["next_action"] = "The match is over. Stop calling tools and report the result."
        return v

    def save(self):
        g = self.g
        rec = {
            "game": "open_inquiry_fixed", "variant": {"rule_family": "up to 3 basic conditions ((l1 op l2) op l3), 27-81 fitting cards",
                                                      "n_candidate_rules": E.N_RULES, "secret_cards_each": E.PRIVATE_N,
                                                      "max_queries": E.MAX_QUERIES, "move_limit": E.MAX_MOVES},
            "seed": args.seed, "players": {str(LLM): "llm (claude -p)", str(BOT): "bot gambler4"},
            "first_seat": 0, "secret_rule": E.RULE_NAMES[g.rule],
            "n_fitting_cards": int(g.truth.sum()),
            "secret_cards": {str(s): [{"card": E.CARD_NAMES[c], "fits": bool(g.truth[c])} for c in g.private[s]] for s in (0, 1)},
            "events": g.events, "phase": g.phase, "winner": g.winner, "end_reason": g.end_reason,
            "final_answers": g.final_answers, "moves": g.moves,
        }
        with open(f"logs/{args.name}.record.json", "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)


MATCH: Match | None = None

mcp = MCPServer(
    name="open-inquiry",
    instructions="Open Inquiry: a 2-player rule-guessing duel vs a practice bot. Flow: create_match -> on your turn "
    "query_card or guess_rule -> wait_for_turn until it is your turn again -> ... until status is 'finished'. "
    "Every response has next_action.",
)


def _get(match_id, player_token) -> Match:
    if MATCH is None or match_id != MATCH.id or not secrets.compare_digest(MATCH.token, player_token):
        raise ValueError("unknown match_id or bad player_token")
    return MATCH


def _tool(name, **kw):
    log("tool", name=name, **kw)


@mcp.tool()
async def create_match() -> dict:
    """Create (or return) the match against the practice bot. Returns match_id, a secret player_token, the rules and the first state."""
    global MATCH
    if MATCH is None:
        MATCH = Match()
        MATCH.stamp()
        MATCH.kick()
        _tool("create_match", new=True)
    else:
        _tool("create_match", new=False)
    return {
        "match_id": MATCH.id, "player_token": MATCH.token,
        "you_move_first": LLM == 0,
        "rules": {
            "cards": "108 cards: number 1-9 x color red/blue/green/yellow x shape circle/triangle/square, named like '7-red-circle'.",
            "secret_rule": "The engine holds one secret rule; each card fits it or not. Between 27 and 81 of the 108 cards fit.",
            "your_secret_cards": "You privately know the answer for 2 cards; the opponent knows 2 others.",
            "turn": "On your turn either query_card (ask whether one not-yet-public card fits; the answer becomes public to both; 12 queries each) or guess_rule.",
            "guess": "Correct guess = you win. Wrong guess = the lowest-numbered card where your rule and the secret rule differ becomes public as a counterexample, and you skip your next turn.",
            "rule_syntax": "Basic conditions: number=k (1-9), number>=k (2-9), number<=k (1-8), even, odd, prime (2,3,5,7), color=red|blue|green|yellow, shape=circle|triangle|square. Combine with NOT, AND, OR and parentheses; at most 3 basic conditions; mixing AND and OR needs parentheses. Example: '(color=red AND even) OR number>=8'. Two rules are equal if they agree on all 108 cards.",
            "card_order": "Card numbering for counterexamples: by number, then color (red, blue, green, yellow), then shape (circle, triangle, square).",
            "end": "If nobody is right after both players use all queries and each gets one more turn (or after 40 moves), both submit a final rule; more matching cards out of 108 wins.",
        },
        "state": MATCH.view(),
    }


@mcp.tool()
async def wait_for_turn(match_id: str, player_token: str, since_event: int = -2) -> dict:
    """Read the match state. If it is the opponent's turn, waits up to 25 seconds for it to become your turn
    (no side effects; safe to call repeatedly). Returns status, new_events (what happened since your last move,
    or since since_event if given), public cards, your secret cards and next_action."""
    m = _get(match_id, player_token)
    t0 = time.monotonic()
    async with m.cond:
        while m.status() in ("opponent_turn", "waiting_for_opponent_final"):
            rem = args.wait - (time.monotonic() - t0)
            if rem <= 0:
                break
            try:
                await asyncio.wait_for(m.cond.wait(), timeout=rem)
            except asyncio.TimeoutError:
                pass
        v = m.view(None if since_event == -2 else since_event)
    _tool("wait_for_turn", since=since_event, waited=round(time.monotonic() - t0, 2), status=v["status"])
    return v


async def _move(name, match_id, player_token, fn):
    m = _get(match_id, player_token)
    async with m.cond:
        try:
            r = fn(m.g)
        except E.RuleError as e:
            r = {"ok": False, "error": str(e)}
            m.g.ev(type="illegal", seat=LLM, reason=f"{name}: {e}")
        m.stamp()
        m.kick()
        m.cond.notify_all()
        v = m.view()
    _tool(name, result=r, status=v["status"])
    return {"result": r, **v}


@mcp.tool()
async def query_card(match_id: str, player_token: str, card: str, comment: str = "") -> dict:
    """On your turn: ask whether one card (e.g. '7-red-circle') fits the secret rule. The card must not be public yet.
    The answer is shown to both players. Uses 1 of your 12 queries. comment: optional short note shown only to spectators."""
    return await _move("query_card", match_id, player_token, lambda g: g.query(LLM, card, comment))


@mcp.tool()
async def guess_rule(match_id: str, player_token: str, rule: str, comment: str = "") -> dict:
    """On your turn: guess the secret rule, e.g. '(color=red AND even) OR number>=8'. Correct = you win.
    Wrong = a counterexample card becomes public and you skip your next turn. A syntax error does not use your turn.
    comment: optional short note shown only to spectators."""
    return await _move("guess_rule", match_id, player_token, lambda g: g.guess(LLM, rule, comment))


@mcp.tool()
async def pass_turn(match_id: str, player_token: str) -> dict:
    """On your turn, only after all your queries are used: pass without guessing."""
    return await _move("pass_turn", match_id, player_token, lambda g: g.pass_turn(LLM))


@mcp.tool()
async def submit_final_answer(match_id: str, player_token: str, rule: str) -> dict:
    """Only in the final-answer phase: submit your best rule (same syntax as guess_rule). Scored by how many of the 108 cards it classifies the same as the secret rule."""
    return await _move("submit_final_answer", match_id, player_token, lambda g: g.final_answer(LLM, rule))


app = mcp.streamable_http_app(host="127.0.0.1")

if __name__ == "__main__":
    log("server_start", seed=args.seed, llm_seat=LLM, wait=args.wait)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
