"""対戦の場(MCP を知らない)。試合の作成・参加・席の確認・進行・期限・TTL・上限・観戦の状態。

- 1つの「試合」(Series)は、1試合だけの単発か、色を入れ替えた2試合1組。match_id は公開してよい ID
  (観戦にも使う)。参加の鍵(invite_code)と席の鍵(player_token)は別の秘密
- 秘密はハッシュ(SHA-256)だけを持ち、比べるときは secrets.compare_digest を使う。平文はログにも記録にも出さない
- asyncio の1つのループの中だけで使う(エンジンはスレッドに対して安全ではない)。状態を変える処理は
  すべて同期で、途中に await を挟まない。待つ側は「変化のたびに set して取り替える Event」を使い、
  Event を取ってから条件を確かめるので、起床を取りこぼさない
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import random
import re
import secrets
import unicodedata
import time
from dataclasses import dataclass, field

from prism_garden import BOT_NAMES, Bot, Match, pair_result

from .config import ServerConfig
from .netlimits import Buckets, RateCounter

log = logging.getLogger("prism_garden_server")

ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
OTHER = {"red": "blue", "blue": "red"}

# 練習用ボットの強さ(別名も受け付ける)
BOT_ALIASES = {"easy": "greedy", "medium": "diff", "hard": "look", "hardest": "look20"}

ACTIVE_PHASES = ("waiting_for_opponent", "playing", "between_games")


class ArenaError(Exception):
    """利用者に見せてよいエラー(秘密を含めない)。"""

    def __init__(self, code: str, message: str):
        super().__init__("%s: %s" % (code, message))
        self.code = code
        self.message = message


def _hash(secret: str) -> bytes:
    return hashlib.sha256(secret.encode("ascii")).digest()


def _secret_ok(given: str | None, stored: bytes | None) -> bool:
    if stored is None or not isinstance(given, str) or not given.isascii() or not ID_RE.match(given):
        # 長さに依らず比べる時間をそろえる
        secrets.compare_digest(b"\0" * 32, b"\1" * 32)
        return False
    return secrets.compare_digest(_hash(given), stored)


@dataclass
class Player:
    name: str
    kind: str                      # "mcp" または "bot"
    ip: str = ""
    token_hash: bytes | None = None
    bot: Bot | None = None
    ready_next: bool = False
    # (game_no, round) -> {"key": move_key, "move": 受け付けた手の JSON}
    accepted: dict = field(default_factory=dict)


@dataclass
class Series:
    match_id: str
    mode: str                      # "practice" または "pvp"
    pair: bool
    rounds: int
    seed: int
    players: list
    created_at: float
    invite_hash: bytes | None = None
    games: list = field(default_factory=list)
    phase: str = "waiting_for_opponent"
    last_activity: float = 0.0
    round_opened_at: float = 0.0
    phase_deadline: float = 0.0
    bot_due: float | None = None
    deadline_round: int = 0
    submitted_after: dict = field(default_factory=dict)
    version: int = 0
    result: dict | None = None
    end_reason: str | None = None
    ended_at: float | None = None
    created_wall: str = ""
    updated_wall: str = ""
    spectate_id: str = ""
    changed: asyncio.Event | None = None

    @property
    def game(self) -> Match | None:
        return self.games[-1] if self.games else None

    @property
    def game_no(self) -> int:
        return len(self.games)

    def color_of(self, p: int, game_no: int | None = None) -> str:
        g = self.game_no if game_no is None else game_no
        g = max(g, 1)
        red_player = 0 if g == 1 else 1
        return "red" if p == red_player else "blue"

    def player_of(self, color: str, game_no: int | None = None) -> int:
        return 0 if self.color_of(0, game_no) == color else 1

    @property
    def active(self) -> bool:
        return self.phase in ACTIVE_PHASES


class Arena:
    def __init__(self, config: ServerConfig | None = None, clock=time.monotonic, rng: random.Random | None = None):
        self.cfg = config or ServerConfig()
        self.clock = clock
        self.rng = rng or random.SystemRandom()
        self.series: dict[str, Series] = {}
        self.by_spectate: dict[str, str] = {}   # spectate_id -> match_id
        self.buckets = Buckets(self.cfg)
        self._creates = RateCounter(clock)      # バケットごとの作成の回数
        self._snap_cache: dict[str, tuple] = {}  # spectate_id -> (version, スナップショットの JSON)
        self._rec_cache: dict[str, tuple] = {}   # spectate_id -> (version, 記録の JSON)
        self.spectators_total = 0
        self.spectators_by_ip: dict[str, int] = {}
        self._ticker: asyncio.Task | None = None
        self._ticker_loop = None

    # ================================================================ 見回り
    def ensure_ticker(self) -> None:
        """期限・TTL・ボットを見回るタスクを、今のループで動かす(なければ始める)。"""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if self._ticker is not None and not self._ticker.done() and self._ticker_loop is loop:
            return
        self._ticker_loop = loop
        self._ticker = loop.create_task(self._tick_loop())

    async def _tick_loop(self) -> None:
        while True:
            try:
                self.tick()
            except Exception:  # 見回りは止めない
                log.exception("tick failed")
            await asyncio.sleep(self.cfg.tick_interval)

    async def aclose(self) -> None:
        t, self._ticker = self._ticker, None
        if t is not None and not t.done():
            t.cancel()
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass

    def tick(self) -> None:
        now = self.clock()
        for s in list(self.series.values()):
            if s.active:
                try:
                    self._tick_series(s, now)
                except Exception:
                    # 1つの試合の不具合で、ほかの試合と全体の見回りを止めない。その試合は閉じる
                    log.exception("match %s failed; closing it", s.match_id)
                    try:
                        self._end_series(s, "error", now, save=True)
                    except Exception:
                        log.exception("could not close match %s", s.match_id)
                        s.phase = "finished"
                        s.end_reason = "error"
                        s.ended_at = now
        self._drop_old_finished(now)
        self._creates.maybe_sweep(self.cfg.create_rate_window)   # 空になった鍵を消す(L-4)。1秒に1回まで

    def _tick_series(self, s: Series, now: float) -> None:
        if s.phase == "waiting_for_opponent":
            if now - s.created_at >= self.cfg.unjoined_ttl:
                self._end_series(s, "expired_unjoined", now, save=False)
            return
        if now - s.last_activity >= self.cfg.idle_ttl:
            self._end_series(s, "expired_idle", now, save=True)
            return
        if s.phase == "playing":
            g = s.game
            # 練習用ボットの手
            if s.bot_due is not None and now >= s.bot_due:
                s.bot_due = None
                for p, pl in enumerate(s.players):
                    color = s.color_of(p)
                    if pl.kind == "bot" and not g.has_submitted(color):
                        mv = pl.bot.choose(g, color)
                        res = g.submit(color, mv)
                        s.submitted_after[color] = round(now - s.round_opened_at, 2)
                        if not res["ok"]:  # 起きないはず
                            log.error("bot made an illegal move in %s: %s", s.match_id, res["error"])
                            continue
                        self._bump(s)
                        if res.get("resolved"):
                            self._after_resolve(s, now)
                            return
            # 持ち時間切れ: 出していない側を pass(timeout)として解決する
            if s.phase == "playing" and now >= s.round_opened_at + self.cfg.move_deadline:
                rec = g.resolve_round(expected_round=s.deadline_round)
                if rec is None:
                    # 期限を仕掛けたラウンドは解決済み(起きないはず)。今のラウンドの期限を数え直す
                    log.warning("match %s game %d: stale deadline for round %d ignored",
                                s.match_id, s.game_no, s.deadline_round)
                    if not g.finished:
                        self._open_round(s, now)
                    return
                log.info("match %s game %d: round deadline passed", s.match_id, s.game_no)
                self._after_resolve(s, now)
        elif s.phase == "between_games":
            if now >= s.phase_deadline:
                self._start_game(s, now)

    def _drop_old_finished(self, now: float) -> None:
        done = [s for s in self.series.values() if not s.active]
        for s in done:
            if s.ended_at is not None and now - s.ended_at >= self.cfg.finished_retention:
                self._forget(s)
        done = sorted((s for s in self.series.values() if not s.active), key=lambda s: s.ended_at or 0)
        while len(done) > self.cfg.max_finished_kept:
            old = done.pop(0)
            self._forget(old)

    def _forget(self, s: Series) -> None:
        self.series.pop(s.match_id, None)
        self.by_spectate.pop(s.spectate_id, None)
        self._snap_cache.pop(s.spectate_id, None)
        self._rec_cache.pop(s.spectate_id, None)

    # ================================================================ 変化の通知
    def _bump(self, s: Series) -> None:
        s.version += 1
        s.updated_wall = _iso(time.time())
        ev = s.changed
        s.changed = asyncio.Event()
        if ev is not None:
            ev.set()

    def _event(self, s: Series) -> asyncio.Event:
        if s.changed is None:
            s.changed = asyncio.Event()
        return s.changed

    # ================================================================ 作成・参加
    def _check_create_limits(self, key: str, now: float, waiting: bool = False, mode: str | None = None) -> None:
        """key はバケット(netlimits.Buckets.key)。mode は作る試合の種類("practice" / "pvp")。"""
        lim = self.buckets.limits(key)
        if self._creates.count(key, self.cfg.create_rate_window) >= lim.create_rate_limit:
            raise ArenaError("rate_limited", "too many matches created from your address; try again later")
        self._check_active_limits(key, waiting=waiting, mode=mode)
        self._creates.add(key)

    def _check_active_limits(self, key: str, waiting: bool = False, mode: str | None = None) -> None:
        lim = self.buckets.limits(key)
        active = [s for s in self.series.values() if s.active]
        if len(active) >= self.cfg.max_matches:
            raise ArenaError("server_full", "the server has too many matches in progress; try again later")
        # 練習試合と対人戦は全体の枠を分ける(片方を埋めても、もう片方は作れる)
        if mode == "practice" and sum(1 for s in active if s.mode == "practice") >= self.cfg.max_practice_matches:
            raise ArenaError("server_full", "too many practice matches are in progress; try again later")
        if mode == "pvp" and sum(1 for s in active if s.mode == "pvp") >= self.cfg.max_pvp_matches:
            raise ArenaError("server_full", "too many two-player matches are in progress; try again later "
                                            "or play a practice match")
        mine = sum(1 for s in active if any(pl.ip == key and pl.kind == "mcp" for pl in s.players))
        if mine >= lim.max_matches:
            raise ArenaError("too_many_matches",
                             "your address already has %d matches in progress; finish or resign one first" % mine)
        if waiting:
            open_ = [s for s in active if s.phase == "waiting_for_opponent"]
            if len(open_) >= self.cfg.max_waiting_matches:
                raise ArenaError("server_full", "too many matches are waiting for an opponent; try again later "
                                                "or play a practice match")
            if sum(1 for s in open_ if s.players[0].ip == key) >= lim.max_waiting:
                raise ArenaError("too_many_matches", "your address already has a match waiting for an opponent; "
                                                     "wait for it, or resign it first")

    def _new_match_id(self) -> str:
        while True:
            mid = secrets.token_urlsafe(9)
            if mid not in self.series:
                return mid

    def _check_rounds(self, rounds: int | None) -> int:
        if rounds is None:
            return self.cfg.max_rounds
        if not isinstance(rounds, int) or isinstance(rounds, bool) or not (1 <= rounds <= self.cfg.max_rounds):
            raise ArenaError("bad_rounds", "rounds must be an integer from 1 to %d" % self.cfg.max_rounds)
        return rounds

    @staticmethod
    def _check_name(name: str | None, default: str) -> str:
        if name is None or name == "":
            return default
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,16}", name):
            raise ArenaError("bad_name", "player_name must be 1-16 ASCII letters, digits, '_' or '-'")
        return name

    def _new_series(self, mode, pair, rounds, players, now) -> Series:
        s = Series(match_id=self._new_match_id(), mode=mode, pair=bool(pair), rounds=rounds,
                   seed=self.rng.randrange(0, 2 ** 32), players=players, created_at=now, last_activity=now,
                   created_wall=_iso(time.time()))
        s.updated_wall = s.created_wall
        while True:
            sid = secrets.token_urlsafe(9)
            if sid not in self.by_spectate:
                break
        s.spectate_id = sid
        s.changed = None
        self.series[s.match_id] = s
        self.by_spectate[sid] = s.match_id
        return s

    def create_practice(self, ip: str, bot: str = "look", pair: bool = False, rounds: int | None = None,
                        player_name: str | None = None) -> dict:
        self.tick()
        now = self.clock()
        name = BOT_ALIASES.get(bot, bot)
        if name not in BOT_NAMES:
            raise ArenaError("bad_bot", "bot must be one of: %s" % ", ".join(list(BOT_NAMES) + list(BOT_ALIASES)))
        rounds = self._check_rounds(rounds)
        pname = self._check_name(player_name, "player")
        key = self.buckets.key(ip)
        self._check_create_limits(key, now, mode="practice")
        token = secrets.token_urlsafe(24)
        me = Player(name=pname, kind="mcp", ip=key, token_hash=_hash(token))
        botp = Player(name="bot:" + name, kind="bot", bot=Bot(name, rng_seed=self.rng.randrange(2 ** 32)),
                      ready_next=True)
        s = self._new_series("practice", pair, rounds, [me, botp], now)
        self._start_game(s, now)
        log.info("practice match %s created (bot=%s pair=%s rounds=%d)", s.match_id, name, s.pair, rounds)
        return {"match_id": s.match_id, "player_token": token, "player": 0}

    def create_pvp(self, ip: str, pair: bool = False, rounds: int | None = None,
                   player_name: str | None = None) -> dict:
        self.tick()
        now = self.clock()
        rounds = self._check_rounds(rounds)
        pname = self._check_name(player_name, "player1")
        key = self.buckets.key(ip)
        self._check_create_limits(key, now, waiting=True, mode="pvp")
        token = secrets.token_urlsafe(24)
        invite = secrets.token_urlsafe(16)
        me = Player(name=pname, kind="mcp", ip=key, token_hash=_hash(token))
        s = self._new_series("pvp", pair, rounds, [me], now)
        s.invite_hash = _hash(invite)
        log.info("pvp match %s created (pair=%s rounds=%d)", s.match_id, s.pair, rounds)
        return {"match_id": s.match_id, "player_token": token, "invite_code": invite, "player": 0}

    def join(self, ip: str, match_id: str, invite_code: str, player_name: str | None = None,
             player_token: str | None = None) -> dict:
        self.tick()
        now = self.clock()
        s = self.series.get(match_id) if isinstance(match_id, str) else None
        # 試合が無い・鍵が違う・もう埋まっている、を区別しない(席の探り出しを防ぐ)
        if s is None or s.phase != "waiting_for_opponent" or not _secret_ok(invite_code, s.invite_hash):
            raise ArenaError("cannot_join", "no open seat for this match_id and invite_code")
        if player_token is not None and _secret_ok(player_token, s.players[0].token_hash):
            raise ArenaError("already_seated", "you already hold the other seat of this match; "
                                               "one client cannot play both sides")
        key = self.buckets.key(ip)
        if self.cfg.deny_same_ip_join and s.players[0].ip == key:
            raise ArenaError("already_seated", "the creator's address cannot also take the second seat")
        self._check_active_limits(key)
        pname = self._check_name(player_name, "player2")
        token = secrets.token_urlsafe(24)
        s.players.append(Player(name=pname, kind="mcp", ip=key, token_hash=_hash(token)))
        s.invite_hash = None  # 招待は1回きり
        self._start_game(s, now)
        log.info("match %s joined", s.match_id)
        return {"match_id": s.match_id, "player_token": token, "player": 1}

    def auth(self, match_id: str, player_token: str) -> tuple[Series, int]:
        """match_id と player_token から席を確かめる。違えば、どちらが違うかを言わずに断る。"""
        s = self.series.get(match_id) if isinstance(match_id, str) else None
        if s is not None:
            for i, pl in enumerate(s.players):
                if pl.kind == "mcp" and _secret_ok(player_token, pl.token_hash):
                    return s, i
        else:
            _secret_ok(player_token, None)
        raise ArenaError("unknown_match_or_token",
                         "unknown match_id or wrong player_token (finished matches are removed after a while; "
                         "create a new match if needed)")

    # ================================================================ 進行
    def _start_game(self, s: Series, now: float) -> None:
        s.games.append(Match(s.seed, rounds=s.rounds, timeout_forfeit=3))
        s.phase = "playing"
        for pl in s.players:
            pl.ready_next = pl.kind == "bot"
        s.last_activity = now
        self._open_round(s, now)
        self._bump(s)

    def _open_round(self, s: Series, now: float) -> None:
        s.round_opened_at = now
        s.deadline_round = s.game.round   # 期限の解決は、このラウンドにだけ効く
        s.submitted_after = {}
        if any(pl.kind == "bot" for pl in s.players):
            s.bot_due = now + self.rng.uniform(self.cfg.bot_delay_min, self.cfg.bot_delay_max)
        else:
            s.bot_due = None

    def _after_resolve(self, s: Series, now: float) -> None:
        g = s.game
        # 観戦の「考えた時間」用に、ラウンドの所要秒数を記録に足す(照合の対象外の meta)
        if g.history:
            try:
                g.annotate_round(len(g.history), seconds=round(now - s.round_opened_at, 2),
                                 submitted_after=dict(s.submitted_after), resolved_at=_iso(time.time()))
            except Exception:
                log.exception("annotate_round failed")
        self._bump(s)
        if not g.finished:
            self._open_round(s, now)
            return
        r = g.result()
        if s.pair and s.game_no == 1 and not (r["decided_by"] == "forfeit" and r["forfeit"]["reason"] == "resigned"):
            s.phase = "between_games"
            s.phase_deadline = now + self.cfg.move_deadline
            s.bot_due = None
            for pl in s.players:
                pl.ready_next = pl.kind == "bot"
            self._bump(s)
            return
        self._end_series(s, "completed", now, save=True)

    def _series_result(self, s: Series, resigned: int | None = None) -> dict:
        names = [pl.name for pl in s.players]
        games = []
        for i, g in enumerate(s.games, start=1):
            r = g.result()
            games.append({"game": i, "red": names[s.player_of("red", i)] if len(names) > 1 else names[0],
                          "blue": names[s.player_of("blue", i)] if len(names) > 1 else None, "result": r})
        out = {"games": games}
        if s.end_reason == "cancelled":
            out.update(winner_player=None, decided_by="cancelled", winner=None)
            return out
        if resigned is not None:
            winner = 1 - resigned
            out.update(winner_player=winner, decided_by="forfeit", reason="resigned")
        elif s.pair and len(s.games) == 2 and all(g.finished for g in s.games):
            # 組の勝敗はエンジンの pair_result(不戦敗の数 → 得点差 → 勝った試合の数)
            pr = pair_result(s.games[0].result(), s.games[1].result())
            w = {"A": 0, "B": 1}.get(pr["winner"])
            out.update(winner_player=w, decided_by=pr["decided_by"], margin_player0=pr["margin_a"],
                       games_won={"player0": pr["games_won"]["A"], "player1": pr["games_won"]["B"]})
            if pr["decided_by"] == "forfeit":
                out["reason"] = "forfeits"
        elif not s.pair and s.games and s.games[0].finished and s.games[0].result()["decided_by"] == "forfeit":
            fo = s.games[0].result()["forfeit"]
            loser_color = fo["loser"]
            if loser_color is None:
                out.update(winner_player=None, decided_by="forfeit", reason=fo["reason"])
            else:
                out.update(winner_player=1 - s.player_of(loser_color, 1), decided_by="forfeit", reason=fo["reason"])
        elif len(s.games) == 1 and s.games[0].finished and not s.pair:
            r = s.games[0].result()
            w = None if r["winner"] == "draw" else s.player_of(r["winner"], 1)
            out.update(winner_player=w, decided_by=r["decided_by"])
        else:
            out.update(winner_player=None, decided_by="unfinished")
        w = out.get("winner_player")
        out["winner"] = names[w] if w is not None and w < len(names) else ("draw" if out["decided_by"] != "unfinished" else None)
        return out

    def _end_series(self, s: Series, reason: str, now: float, save: bool, resigned: int | None = None) -> None:
        s.phase = "expired" if reason.startswith("expired") else "finished"
        s.end_reason = reason
        s.ended_at = now
        s.bot_due = None
        s.invite_hash = None
        s.result = self._series_result(s, resigned=resigned)
        self._bump(s)
        log.info("match %s ended (%s)", s.match_id, reason)
        if save and s.games:
            self._save_record(s)

    # ---------------------------------------------------------------- 手
    def submit(self, s: Series, p: int, round_no: int, move: dict, comment: str | None = None,
               move_key: str | None = None, game_no: int | None = None) -> dict:
        self.tick()
        now = self.clock()
        pl = s.players[p]
        key_game = s.game_no if game_no is None else game_no
        prev = pl.accepted.get((key_game, round_no))
        if move_key is not None and (prev is None or prev["key"] != move_key):
            # 別のラウンド・別の試合で使った鍵: 黙って「出したこと」にはしない
            used = next(((gk, rk) for (gk, rk), v in pl.accepted.items()
                         if v["key"] == move_key and (gk, rk) != (key_game, round_no)), None)
            if used is not None:
                cur_round = s.game.round if s.game is not None else 1
                return self._err(s, p, "move_key_reused",
                                 "this move_key was already used for game %d round %d; nothing was submitted now. "
                                 "Use a new move_key for each move (for example g%dr%d)."
                                 % (used[0], used[1], s.game_no, cur_round))
        if (prev is not None and move_key is not None and prev["key"] is None
                and _same_move(prev["move"], move)):
            prev["key"] = move_key   # 以後はこの鍵での出し直しも同じ扱い
        if prev is not None and (move_key is not None and prev["key"] == move_key or
                                 move_key is None and _same_move(prev["move"], move)):
            out = {"ok": True, "duplicate": True, "game_number": key_game, "round": round_no,
                   "accepted": prev["move"],
                   "note": "this move was already accepted earlier; nothing changed"}
            out.update(self._progress_fields(s, p))
            return out
        if s.phase == "waiting_for_opponent":
            return self._err(s, p, "not_started", "the opponent has not joined yet; call wait_for_update")
        if s.phase == "between_games":
            return self._err(s, p, "between_games", "game %d is over; call next_game to start game %d"
                             % (s.game_no, s.game_no + 1))
        if not s.active:
            return self._err(s, p, "match_finished", "the match is over")
        g = s.game
        if key_game != s.game_no:
            return self._err(s, p, "game_mismatch", "the current game is game %d" % s.game_no)
        if round_no != g.round:
            return self._err(s, p, "round_mismatch",
                             "the current round is %d (you sent round %d)" % (g.round, round_no))
        color = s.color_of(p)
        if prev is not None or g.has_submitted(color):
            return self._err(s, p, "already_submitted",
                             "you already submitted a different move for round %d; it cannot be changed" % round_no)
        res = g.submit(color, move, comment=clean_comment(comment))
        if not res["ok"]:
            return self._err(s, p, res["error"]["code"], res["error"]["message"], retry=True)
        pl.accepted[(s.game_no, round_no)] = {"key": move_key, "move": res["accepted"]}
        s.submitted_after[color] = round(now - s.round_opened_at, 2)
        s.last_activity = now
        out = {"ok": True, "game_number": s.game_no, "round": round_no, "accepted": res["accepted"],
               "round_resolved_now": bool(res.get("resolved"))}
        if res.get("resolved"):
            h = res["result"]
            out["round_result"] = {"your_move": h["moves"][color], "opponent_move": h["moves"][OTHER[color]],
                                   "status": h["status"], "events": h["events"], "gained": h["gained"],
                                   "total": h["total"]}
            self._after_resolve(s, now)
        else:
            self._bump(s)
        out.update(self._progress_fields(s, p))
        if res.get("resolved"):
            # 決着したら、次の手を考えるための盤もそのまま返す(get_state を呼び直さなくてよいように)
            out["state"] = self.state(s, p)
        return out

    def _err(self, s: Series, p: int, code: str, message: str, retry: bool = False) -> dict:
        out = {"ok": False, "error": {"code": code, "message": message}}
        if retry:
            out["error"]["hint"] = "the move was rejected and not used; you may submit another move for this round"
        out.update(self._progress_fields(s, p))
        return out

    def next_game(self, s: Series, p: int) -> dict:
        self.tick()
        now = self.clock()
        if s.phase == "between_games":
            s.players[p].ready_next = True
            s.last_activity = now
            if all(pl.ready_next for pl in s.players):
                self._start_game(s, now)
            else:
                self._bump(s)
            out = {"ok": True}
        elif s.phase == "playing" and s.game_no == 2:
            out = {"ok": True, "note": "game 2 has already started"}
        else:
            out = {"ok": False, "error": {"code": "no_next_game", "message": "there is no next game to start now"}}
        out.update(self._progress_fields(s, p))
        if s.phase == "playing" and out["ok"]:
            out["state"] = self.state(s, p)
        return out

    def resign(self, s: Series, p: int) -> dict:
        self.tick()
        now = self.clock()
        if not s.active:
            out = {"ok": False, "error": {"code": "match_finished", "message": "the match is already over"}}
        elif s.phase == "waiting_for_opponent":
            self._end_series(s, "cancelled", now, save=False)
            out = {"ok": True, "note": "the match was cancelled before an opponent joined"}
        else:
            if s.phase == "playing" and not s.game.forfeit(s.color_of(p), "resigned"):
                log.info("match %s: resign arrived after the game ended", s.match_id)
            self._end_series(s, "resigned", now, save=True, resigned=p)
            out = {"ok": True}
        out.update(self._progress_fields(s, p))
        return out

    def preview(self, s: Series, p: int, move: dict, opponent_move: dict | None) -> dict:
        self.tick()
        if s.phase != "playing":
            return {"ok": False, "error": {"code": "not_playing", "message": "no game is in progress"}}
        out = json.loads(json.dumps(s.game.preview(s.color_of(p), move, opponent_move)))
        out["game_number"] = s.game_no
        out["seconds_left_this_round"] = round(max(0.0, s.round_opened_at + self.cfg.move_deadline - self.clock()), 1)
        return out

    # ---------------------------------------------------------------- 観測
    def _next_action(self, s: Series, p: int) -> tuple[str, str]:
        if s.phase == "waiting_for_opponent":
            return "wait", ("Waiting for an opponent to join with the invite code. "
                            "Call wait_for_update(known_game=0, known_round=0).")
        if s.phase == "playing":
            g = s.game
            if not g.has_submitted(s.color_of(p)):
                return "submit_move", ("Submit your move for game %d round %d: submit_move(round=%d, ...). "
                                       "You may call preview first." % (s.game_no, g.round, g.round))
            return "wait", ("Your move for round %d is in. Call wait_for_update(known_game=%d, known_round=%d) "
                            "until the round is resolved." % (g.round, s.game_no, len(g.history)))
        if s.phase == "between_games":
            if not s.players[p].ready_next:
                return "next_game", ("Game 1 of 2 is over. Call next_game to start game 2; you will play %s."
                                     % s.color_of(p, 2))
            return "wait", ("Waiting for the opponent to start game 2. Call wait_for_update(known_game=%d, "
                            "known_round=%d); it returns when game 2 starts." % (s.game_no, len(s.game.history)))
        return "done", "The match is over. Report the result."

    def _progress_fields(self, s: Series, p: int) -> dict:
        na, hint = self._next_action(s, p)
        g = s.game
        out = {"match_id": s.match_id, "phase": s.phase, "game_number": s.game_no,
               "games_in_match": 2 if s.pair else 1,
               "last_resolved_round": len(g.history) if g else 0,
               "next_action": na, "next_action_hint": hint}
        if s.phase == "playing":
            out["current_round"] = g.round
            out["you"] = s.color_of(p)
            out["seconds_left_this_round"] = round(max(0.0, s.round_opened_at + self.cfg.move_deadline - self.clock()), 1)
        elif s.phase == "between_games":
            out["seconds_left_to_start_next_game"] = round(max(0.0, s.phase_deadline - self.clock()), 1)
        if not s.active:
            out["match_result"] = self._player_result(s, p)
            # 結果を「あなた」から見た言葉でも返す(player0/player1 の対応を考えなくてよいように)
            w = s.result.get("winner_player") if s.result else None
            if s.result and s.result.get("decided_by") in ("unfinished", "cancelled"):
                out["your_result"] = s.result["decided_by"]
            else:
                out["your_result"] = "draw" if w is None else ("win" if w == p else "loss")
            out["you_are_player"] = p
        return out

    def _player_result(self, s: Series, p: int) -> dict | None:
        """プレイヤーに返す結果。表示名を入れず、席の番号と色で表す。"""
        r = s.result
        if r is None:
            return None
        out = {k: v for k, v in r.items() if k not in ("games", "winner")}
        out["games"] = [{"game": x["game"], "you_were": s.color_of(p, x["game"]), "result": x["result"]}
                        for x in r.get("games", [])]
        return out

    def state(self, s: Series, p: int) -> dict:
        self.tick()
        out = {}
        g = s.game
        if g is not None:
            color = s.color_of(p)
            out.update(json.loads(json.dumps(g.observation(color))))  # エンジンの dict を切り離す
            out["game_finished"] = out.pop("finished")
            out.pop("round", None)  # current_round と重なるので消す(手番の外では current_round も出さない)
            if out["game_finished"]:
                out.pop("points_if_both_pass", None)  # 終わった試合では意味がない
            # 相手の一言は相手に見せない(LLM 同士の指示の注入を防ぐ。観戦と記録にだけ出す)
            if isinstance(out.get("last_round"), dict):
                out["last_round"].pop("opponent_comment", None)
        # 相手の表示名は入れない(相手が書いた文なので、一言と同じく観戦と記録にだけ出す)
        out["opponent_kind"] = (("bot" if s.players[1 - p].kind == "bot" else "human")
                                if len(s.players) > 1 else None)
        if len(s.games) > 1:
            out["previous_games"] = [{"game": i + 1, "you_were": s.color_of(p, i + 1), "result": gg.result()}
                                     for i, gg in enumerate(s.games[:-1])]
        out.update(self._progress_fields(s, p))
        out["spectate_id"] = s.spectate_id
        out["watch_url"] = self.watch_url(s)
        return out

    def rules_for(self, s: Series) -> str:
        """この試合の設定(ラウンド数・不戦敗)を入れたルールの要約。"""
        g = s.game or Match(s.seed, rounds=s.rounds, timeout_forfeit=3)
        return g.rules_summary()

    def watch_url(self, s: Series) -> str:
        return "%s/watch/%s" % (self.cfg.effective_public_url(), s.spectate_id)

    def _wait_status(self, s: Series, p: int, known_game: int, known_round: int) -> str | None:
        if not s.active:
            return "match_over"
        g = s.game
        cur = (s.game_no, len(g.history) if g else 0)
        if s.phase == "between_games" and s.players[p].ready_next:
            return None   # 準備済み: 2試合目が始まる(phase が変わる)まで待つ
        if cur != (known_game, known_round) and s.phase != "waiting_for_opponent":
            return "new_result"
        if s.phase == "playing" and not g.has_submitted(s.color_of(p)):
            return "your_move"
        if s.phase == "between_games" and not s.players[p].ready_next:
            return "next_game"
        return None

    async def wait(self, s: Series, p: int, known_round: int, known_game: int | None = None,
                   timeout: float | None = None) -> dict:
        """読み取りだけの待ち。新しく決着したラウンドがある・自分の番・試合の終わりで、すぐ返す。"""
        self.ensure_ticker()
        limit = self.cfg.wait_max if timeout is None else max(0.0, min(float(timeout), self.cfg.wait_max))
        start = self.clock()
        end = start + limit
        if known_game is None:
            known_game = max(s.game_no, 1)
        while True:
            self.tick()
            ev = self._event(s)          # 先に Event を取ってから条件を見る(取りこぼし防止)
            status = self._wait_status(s, p, known_game, known_round)
            if status is not None:
                break
            remaining = end - self.clock()
            if remaining <= 0:
                status = "still_waiting"
                break
            try:
                # 見回りが止まっていても期限を見逃さないよう、1秒ごとに見直す
                await asyncio.wait_for(ev.wait(), timeout=min(remaining, 1.0))
            except asyncio.TimeoutError:
                pass
        out = self.state(s, p)
        out["status"] = status
        out["waited_seconds"] = round(self.clock() - start, 2)
        if status == "still_waiting":
            out["next_action_hint"] = ("Nothing new yet. Call wait_for_update again with the same "
                                       "known_game=%d and known_round=%d." % (known_game, known_round))
        return out

    # ================================================================ 観戦
    def get_series(self, spectate_id: str) -> Series | None:
        """観戦 ID から試合を探す(match_id では探さない。観戦の URL に match_id を出さないため)。"""
        if not isinstance(spectate_id, str) or not ID_RE.match(spectate_id):
            return None
        mid = self.by_spectate.get(spectate_id)
        return self.series.get(mid) if mid else None

    @staticmethod
    def public_status(s: Series) -> str:
        """観戦の API の状態: waiting / playing / finished。"""
        if s.phase == "waiting_for_opponent":
            return "waiting"
        if s.phase in ("playing", "between_games"):
            return "playing"
        return "finished"

    def list_matches(self) -> dict:
        self.tick()

        def summary(s: Series) -> dict:
            g = s.game
            return {"spectate_id": s.spectate_id, "status": self.public_status(s), "phase": s.phase,
                    "mode": s.mode, "players": self._color_names(s),
                    "player_names": [pl.name for pl in s.players],
                    "pair": s.pair, "game_number": s.game_no, "games_in_match": 2 if s.pair else 1,
                    "round": (g.round if g and not g.finished else (len(g.history) if g else 0)),
                    "max_rounds": s.rounds, "score": dict(g.totals) if g else None,
                    "created_at": s.created_wall, "updated_at": s.updated_wall,
                    "winner": s.result["winner"] if s.result else None}
        rows = sorted(self.series.values(), key=lambda x: x.updated_wall, reverse=True)
        return {"matches": [summary(s) for s in rows]}

    def _color_names(self, s: Series, game_no: int | None = None) -> dict:
        out = {}
        for color in ("red", "blue"):
            p = s.player_of(color, game_no)
            pl = s.players[p] if p < len(s.players) else None
            out[color] = {"name": pl.name if pl else None, "kind": pl.kind if pl else None}
        return out

    def _game_record(self, s: Series, i: int) -> dict:
        """1試合のエンジンの記録(決着したラウンドだけ)。エンジンの dict は書き換えない。"""
        g = s.games[i - 1]
        names = self._color_names(s, i)
        rec = g.to_record(players={c: names[c]["name"] for c in names},
                          meta={"spectate_id": s.spectate_id, "game_number": i})
        return json.loads(json.dumps(rec))  # 共有されている部分を切り離す

    def spectator_state(self, s: Series) -> dict:
        """観戦のスナップショット。まだ決着していないラウンドの手・一言・断られた手と、秘密は入れない。"""
        g = s.game
        out = {"spectate_id": s.spectate_id, "status": self.public_status(s), "phase": s.phase,
               "version": s.version, "updated_at": s.updated_wall, "server_time": _iso(time.time()),
               "mode": s.mode, "players": self._color_names(s),
               "submitted": ({c: g.has_submitted(c) for c in ("red", "blue")} if g and s.phase == "playing"
                             else {"red": False, "blue": False}),
               "deadline_at": None, "round": None, "max_rounds": s.rounds}
        if s.phase == "playing":
            out["round"] = g.round
            left = s.round_opened_at + self.cfg.move_deadline - self.clock()
            out["deadline_at"] = _iso(time.time() + max(0.0, left))
        elif s.phase == "between_games":
            left = s.phase_deadline - self.clock()
            out["next_game_starts_by"] = _iso(time.time() + max(0.0, left))
        out["pair"] = {
            "enabled": s.pair, "game_number": s.game_no, "games_in_match": 2 if s.pair else 1,
            "games": [{"game": i, "players": self._color_names(s, i), "result": s.games[i - 1].result()}
                      for i in range(1, s.game_no + 1)],
            "previous_records": [self._game_record(s, i) for i in range(1, s.game_no)],
        }
        out["record"] = self._game_record(s, s.game_no) if g is not None else None
        if not s.active:
            out["result"] = s.result
            out["end_reason"] = s.end_reason
        return out

    def spectator_json(self, s: Series) -> str:
        """スナップショットの JSON 文字列。版(version)が変わったときだけ作り直す(観戦の数で CPU を使わせない)。"""
        c = self._snap_cache.get(s.spectate_id)
        if c is not None and c[0] == s.version:
            return self._with_time(c[1])
        snap = self.spectator_state(s)
        snap.pop("server_time", None)
        text = json.dumps(snap, ensure_ascii=False, separators=(",", ":"))
        self._snap_cache[s.spectate_id] = (s.version, text)
        return self._with_time(text)

    @staticmethod
    def _with_time(body: str) -> str:
        """作り置きの JSON(オブジェクト)の先頭に、今の server_time を付ける。"""
        return '{"server_time":"%s",%s' % (_iso(time.time()), body[1:])

    def record_json(self, s: Series) -> str:
        c = self._rec_cache.get(s.spectate_id)
        if c is not None and c[0] == s.version:
            return c[1]
        text = json.dumps(self.series_record(s), ensure_ascii=False, separators=(",", ":"))
        self._rec_cache[s.spectate_id] = (s.version, text)
        return text

    def series_record(self, s: Series) -> dict:
        """組全体の記録(JSON)。秘密は含めない。決着したラウンドだけが入る。"""
        return {"format": "prism_garden/match_record", "format_version": 1, "spectate_id": s.spectate_id,
                "mode": s.mode, "pair": s.pair, "rounds": s.rounds, "seed": s.seed, "created_at": s.created_wall,
                "ended_at": s.updated_wall if not s.active else None,
                "players": [{"name": pl.name, "kind": pl.kind} for pl in s.players],
                "status": self.public_status(s), "phase": s.phase, "end_reason": s.end_reason,
                "result": s.result, "games": [self._game_record(s, i) for i in range(1, s.game_no + 1)]}

    def _save_record(self, s: Series) -> None:
        try:
            d = self.cfg.records_dir
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, "matches-%s.jsonl" % time.strftime("%Y-%m-%d", time.gmtime()))
            line = json.dumps(self.series_record(s), ensure_ascii=False, separators=(",", ":"))
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(line + "\n")
        except OSError:
            log.exception("could not save the record of match %s", s.match_id)

    # ---------------------------------------------------------------- 観戦の接続数
    def spectator_can_enter(self, ip: str) -> bool:
        key = self.buckets.key(ip)
        return (self.spectators_total < self.cfg.max_spectators
                and self.spectators_by_ip.get(key, 0) < self.buckets.limits(key).max_spectators)

    def spectator_enter(self, ip: str) -> bool:
        if not self.spectator_can_enter(ip):
            return False
        key = self.buckets.key(ip)
        self.spectators_total += 1
        self.spectators_by_ip[key] = self.spectators_by_ip.get(key, 0) + 1
        return True

    def spectator_leave(self, ip: str) -> None:
        key = self.buckets.key(ip)
        self.spectators_total = max(0, self.spectators_total - 1)
        n = self.spectators_by_ip.get(key, 0) - 1
        if n <= 0:
            self.spectators_by_ip.pop(key, None)
        else:
            self.spectators_by_ip[key] = n

    async def spectate(self, s: Series, last_event_id: int | None, ping_every: float = 15.0):
        """SSE の中身を順に返す(文字列)。各イベントは状態の全体なので、再接続では最新だけ送ればよい。"""
        self.ensure_ticker()
        yield "retry: 3000\n\n"
        sent = last_event_id if last_event_id is not None else -1
        last_out = self.clock()
        while True:
            self.tick()
            ev = self._event(s)          # 先に Event を取ってから版を見る(取りこぼし防止)
            if s.version != sent:
                sent = s.version
                data = self.spectator_json(s)
                yield "id: %d\nevent: snapshot\ndata: %s\n\n" % (sent, data)
                last_out = self.clock()
            if not s.active:
                yield "event: end\ndata: {}\n\n"
                return
            try:
                # 見回りが止まっていても期限を見逃さないよう、1秒ごとに見直す
                await asyncio.wait_for(ev.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                if self.clock() - last_out >= ping_every:
                    last_out = self.clock()
                    yield ": ping\n\n"


# 空白に見える文字(ハングルの埋め字など)。分類は「文字」なので、名指しで消す
_INVISIBLE_LETTERS = {"\u115f", "\u1160", "\u3164", "\uffa0", "\u2800"}
_MAX_COMBINING = 3    # 1文字に続けてよい結合文字(アクセント・異体字セレクタなど)の数
_ZWJ = "\u200d"


def clean_comment(text: str | None) -> str | None:
    """一言を、観戦画面に安全に出せる形にする。HTML としては扱わない(画面は文字として入れる)。

    - 制御文字(Cc)・改行・段落の区切り(Zl・Zp)は空白にする
    - 書式の文字(Cf: ゼロ幅・書字方向の制御・タグ文字 U+E0000〜E007F・単語結合子・ソフトハイフンなど)、私用(Co)、
      未割り当て(Cn)、サロゲート(Cs)、空白に見える埋め字は消す。ゼロ幅接合子(ZWJ)だけは、絵文字の間なら残す
    - 結合文字(Mn・Me)は1文字につき3個まで
    - 空白をまとめ、280 文字までにする
    """
    if text is None:
        return None
    out = []
    combining = 0
    chars = list(text)
    for i, ch in enumerate(chars):
        cat = unicodedata.category(ch)
        if cat == "Cc" or cat in ("Zl", "Zp"):
            out.append(" ")
            combining = 0
            continue
        if ch == _ZWJ:
            prev_c = out[-1] if out else ""
            next_c = chars[i + 1] if i + 1 < len(chars) else ""
            if prev_c and next_c and unicodedata.category(prev_c) in ("So", "Mn") and \
                    unicodedata.category(next_c) == "So":
                out.append(ch)
            continue
        if cat in ("Cf", "Co", "Cn", "Cs") or ch in _INVISIBLE_LETTERS:
            continue
        if cat in ("Mn", "Me"):
            combining += 1
            if combining > _MAX_COMBINING or not out or out[-1] == " ":
                continue
        else:
            combining = 0
        out.append(ch)
    cleaned = re.sub(r"\s+", " ", "".join(out)).strip()
    return cleaned[:280] or None


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ts)) + ".%03dZ" % int((ts % 1) * 1000)


def _same_move(a: dict, b) -> bool:
    """受け付けた手(正規化済みの JSON)と、新しく送られた手が同じか。"""
    from prism_garden import parse_move, MoveError
    from prism_garden.moves import move_to_json
    try:
        return move_to_json(parse_move(b)) == a
    except MoveError:
        return False
