"""サーバーの設定。環境変数(PRISM_*)とコマンドライン引数で変えられる。

優先順位: コマンドライン引数 > 環境変数 > 既定値。
"""
from __future__ import annotations

import argparse
import os
from dataclasses import dataclass, field, fields

ENV_PREFIX = "PRISM_"


@dataclass
class ServerConfig:
    # 待ち受け
    host: str = "127.0.0.1"
    port: int = 8781
    # 許可する Host(空なら host:port と localhost:port)。"example.com" や "example.com:*" の形
    allowed_hosts: list[str] = field(default_factory=list)
    # 許可する Origin。許可した Host の http(s)://<host> (自分のオリジン)は自動で足す
    allowed_origins: list[str] = field(default_factory=list)
    # 観戦ページの URL の先頭(空なら http://<最初の許可ホスト>)
    public_url: str = ""
    # リバースプロキシの X-Forwarded-For を信じるか(配備先でだけ有効にする)
    proxy_headers: bool = False
    forwarded_allow_ips: str = "127.0.0.1"

    # 進行
    move_deadline: float = 90.0        # 1ラウンドの持ち時間(秒)。過ぎると出していない側は pass(timeout)
    wait_max: float = 25.0             # wait_for_update の1回の最大の待ち(秒)
    max_rounds: int = 15               # 作成時に選べるラウンド数の上限(既定もこれ)
    bot_delay_min: float = 0.5         # 練習用ボットが手を出すまでの秒数(下限)
    bot_delay_max: float = 2.0         # 同(上限)
    tick_interval: float = 0.25        # 期限・TTL・ボットを見回る間隔(秒)

    # 安全の上限
    idle_ttl: float = 900.0            # 進行中の試合: 最後の着手からこの秒数で打ち切り
    unjoined_ttl: float = 300.0        # 相手が参加していない試合の寿命
    finished_retention: float = 3600.0  # 終わった試合を観戦用にメモリに残す秒数
    max_finished_kept: int = 200       # 終わった試合をメモリに残す数の上限
    max_matches: int = 50              # 同時に進行できる試合の数(全体)
    max_matches_per_ip: int = 3        # 同(IP ごと)
    create_rate_limit: int = 10        # IP ごとの作成の回数の上限
    create_rate_window: float = 600.0  # 上の回数を数える時間の幅(秒)
    max_spectators: int = 100          # 観戦の SSE の同時接続数(全体)
    max_spectators_per_ip: int = 10    # 同(IP ごと)
    max_body_bytes: int = 65536        # MCP の要求の本文の上限
    deny_same_ip_join: bool = False    # 作成者と同じ IP からの参加を断るか(手元の試験では切る)

    # 記録
    records_dir: str = "runs/records"  # 終わった試合の記録を追記する場所(相対パスは起動したフォルダから)
    log_level: str = "info"

    def effective_allowed_hosts(self) -> list[str]:
        if self.allowed_hosts:
            return list(self.allowed_hosts)
        out = []
        for h in ("%s:%d" % (self.host, self.port), "localhost:%d" % self.port, "127.0.0.1:%d" % self.port):
            if h not in out:
                out.append(h)
        return out

    def effective_allowed_origins(self) -> list[str]:
        out = list(self.allowed_origins)
        for h in self.effective_allowed_hosts():
            for scheme in ("http://", "https://"):
                o = scheme + h
                if o not in out:
                    out.append(o)
        return out

    def effective_public_url(self) -> str:
        if self.public_url:
            return self.public_url.rstrip("/")
        h = self.effective_allowed_hosts()[0].replace(":*", "")
        return "http://" + h

    def validate(self) -> None:
        if not (1 <= self.port <= 65535):
            raise ValueError("port must be 1..65535")
        if self.move_deadline <= 0 or self.wait_max <= 0:
            raise ValueError("move_deadline and wait_max must be positive")
        if self.bot_delay_min < 0 or self.bot_delay_max < self.bot_delay_min:
            raise ValueError("bot delay must satisfy 0 <= min <= max")
        if self.bot_delay_max >= self.move_deadline:
            raise ValueError("bot_delay_max must be shorter than move_deadline")
        if not (1 <= self.max_rounds <= 15):
            raise ValueError("max_rounds must be 1..15")
        for name in ("max_matches", "max_matches_per_ip", "create_rate_limit", "max_spectators",
                     "max_spectators_per_ip", "max_finished_kept"):
            if getattr(self, name) < 1:
                raise ValueError("%s must be at least 1" % name)


def _convert(kind, raw: str):
    if kind is bool:
        v = raw.strip().lower()
        if v in ("1", "true", "yes", "on"):
            return True
        if v in ("0", "false", "no", "off", ""):
            return False
        raise ValueError("not a boolean: %r" % raw)
    if kind is int:
        return int(raw)
    if kind is float:
        return float(raw)
    if kind == "list":
        return [x.strip() for x in raw.split(",") if x.strip()]
    return raw


def _kind(f):
    t = f.type if isinstance(f.type, str) else getattr(f.type, "__name__", str(f.type))
    if t.startswith("list"):
        return "list"
    return {"bool": bool, "int": int, "float": float}.get(t, str)


def from_env(environ=None) -> ServerConfig:
    environ = os.environ if environ is None else environ
    cfg = ServerConfig()
    for f in fields(cfg):
        key = ENV_PREFIX + f.name.upper()
        if key in environ:
            setattr(cfg, f.name, _convert(_kind(f), environ[key]))
    return cfg


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="prism-garden-server",
        description="Prism Garden MCP server (Streamable HTTP at /mcp, spectator pages at /).")
    for f in fields(ServerConfig):
        kind = _kind(f)
        opt = "--" + f.name.replace("_", "-")
        env = ENV_PREFIX + f.name.upper()
        if kind is bool:
            p.add_argument(opt, dest=f.name, default=None, type=lambda s: _convert(bool, s),
                           metavar="true|false", help="env %s" % env)
        elif kind == "list":
            p.add_argument(opt, dest=f.name, default=None, type=lambda s: _convert("list", s),
                           metavar="A,B", help="comma separated; env %s" % env)
        else:
            p.add_argument(opt, dest=f.name, default=None, type=kind, help="env %s" % env)
    return p


def load_config(argv=None, environ=None) -> ServerConfig:
    cfg = from_env(environ)
    args = build_parser().parse_args(argv)
    for f in fields(cfg):
        v = getattr(args, f.name)
        if v is not None:
            setattr(cfg, f.name, v)
    cfg.validate()
    return cfg
