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
    # 許可する Host(空なら host:port と localhost:port)。"example.com"、"example.com:*"(ポートは任意)、
    # "*.example.com"(1段以上のサブドメイン)の形
    allowed_hosts: list[str] = field(default_factory=list)
    # 許可する Origin。許可した Host の http(s)://<host> (自分のオリジン)は自動で足す
    allowed_origins: list[str] = field(default_factory=list)
    # 観戦ページの URL の先頭(空なら http://<最初の許可ホスト>)
    public_url: str = ""
    # 利用者の IP を読むヘッダー(例 "Fly-Client-IP"、"CF-Connecting-IP")。プロキシが必ず上書きするものだけを
    # 指定する。空なら直接の接続元
    client_ip_header: str = ""
    # uvicorn の X-Forwarded-For の解釈(Cloudflare Tunnel のように 127.0.0.1 のプロキシの後ろでだけ使う)。
    # "*" は X-Forwarded-For の左端(利用者が偽れる)を採るので断る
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
    unjoined_ttl: float = 120.0        # 相手が参加していない試合の寿命
    finished_retention: float = 3600.0  # 終わった試合を観戦用にメモリに残す秒数
    max_finished_kept: int = 200       # 終わった試合をメモリに残す数の上限
    max_matches: int = 50              # 同時に進行できる試合の数(全体)
    max_matches_per_ip: int = 3        # 同(IP ごと)
    create_rate_limit: int = 10        # IP ごとの作成の回数の上限
    create_rate_window: float = 600.0  # 上の回数を数える時間の幅(秒)
    max_spectators: int = 100          # 観戦の SSE の同時接続数(全体)
    max_spectators_per_ip: int = 10    # 同(IP ごと)
    max_practice_matches: int = 35     # 練習試合の数(全体)。対人戦と枠を分ける
    max_pvp_matches: int = 15          # 対人戦の数(全体。相手待ちを含む)
    max_waiting_matches: int = 10      # 相手待ちの対人戦の数(全体)
    max_waiting_per_ip: int = 1        # 同(IP ごと)
    ipv6_prefix: int = 56              # IPv6 はこの長さの範囲ごとに数える(家庭の回線は /56 か /48 が多い)
    spectator_rate_limit: int = 120    # 観戦の HTTP の要求の回数(IP ごと)
    spectator_rate_window: float = 60.0
    # 多くの利用者が同じ IP の範囲から来る場合(claude.ai のコネクタなど)の、範囲ごとの大きな枠
    shared_ranges: list[str] = field(default_factory=list)   # 例 "160.79.104.0/21"
    shared_range_max_matches: int = 30
    shared_range_max_waiting: int = 5
    shared_range_create_rate_limit: int = 100
    shared_range_max_spectators: int = 50
    shared_range_session_rate_limit: int = 300
    shared_range_max_sessions: int = 100
    # 古い版(セッションあり)の MCP クライアントのセッション
    session_idle_timeout: float = 120.0  # 使われないセッションを閉じるまでの秒数(待ちは 25 秒以下)
    max_sessions: int = 200              # 同時のセッションの数(全体)
    session_rate_limit: int = 30         # IP ごとの新しいセッションの数
    max_sessions_per_ip: int = 10        # IP ごとの生きているセッションの数
    session_rate_window: float = 600.0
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
                     "max_spectators_per_ip", "max_finished_kept", "max_waiting_matches", "max_waiting_per_ip",
                     "spectator_rate_limit", "shared_range_max_matches", "shared_range_max_waiting",
                     "shared_range_create_rate_limit", "shared_range_max_spectators",
                     "shared_range_session_rate_limit", "max_sessions", "session_rate_limit",
                     "max_practice_matches", "max_pvp_matches", "max_sessions_per_ip", "shared_range_max_sessions"):
            if getattr(self, name) < 1:
                raise ValueError("%s must be at least 1" % name)
        fwd = [x.strip() for x in self.forwarded_allow_ips.split(",") if x.strip()]
        if self.proxy_headers and any(x == "*" or x.endswith("/0") for x in fwd):
            raise ValueError("forwarded_allow_ips '*' (or a /0 range) makes uvicorn trust the leftmost "
                             "X-Forwarded-For entry, which clients can forge; set client_ip_header "
                             "(e.g. Fly-Client-IP) or list the proxy's IPs")
        if self.client_ip_header.strip().lower() in ("x-forwarded-for", "forwarded", "x-real-ip"):
            raise ValueError("client_ip_header must be a header the proxy overwrites (e.g. Fly-Client-IP, "
                             "CF-Connecting-IP); %r can be written by clients" % self.client_ip_header)
        if not (8 <= self.ipv6_prefix <= 128):
            raise ValueError("ipv6_prefix must be 8..128")
        if self.session_idle_timeout <= self.wait_max:
            raise ValueError("session_idle_timeout must be longer than wait_max")
        import ipaddress
        for r in self.shared_ranges:
            try:
                net = ipaddress.ip_network(r, strict=False)
            except ValueError:
                raise ValueError("shared_ranges: not an IP range: %r" % r) from None
            if net.prefixlen < (16 if net.version == 4 else 32):
                raise ValueError("shared_ranges: %r is too wide (IPv4 needs /16 or longer, IPv6 /32 or longer)" % r)
        import re
        for h in list(self.allowed_hosts) + list(self.allowed_origins):
            if "*." in h and not re.search(r"\*\.[A-Za-z0-9-]+\.[A-Za-z0-9.-]+", h):
                raise ValueError("%r is too wide: a wildcard needs at least two labels after '*.' "
                                 "(e.g. *.example.com)" % h)
        for h in self.allowed_hosts:
            if not re.fullmatch(r"(\*\.)?[A-Za-z0-9.-]+(:([0-9]{1,5}|\*))?|\[[0-9A-Fa-f:.]+\](:([0-9]{1,5}|\*))?", h):
                raise ValueError("allowed_hosts: bad entry %r" % h)


# --help に出す説明(英語)。既定値と環境変数の名前は自動で足す
HELP = {
    "host": "address to listen on (keep 127.0.0.1 unless behind a proxy or in a container)",
    "port": "port to listen on (PORT is also read when PRISM_PORT is not set)",
    "allowed_hosts": "allowed Host headers: example.com, example.com:* (any port), *.example.com (subdomains)",
    "allowed_origins": "extra allowed Origin headers (the allowed hosts' http/https origins are always allowed)",
    "public_url": "public base URL used for watch_url (e.g. https://play.example.com)",
    "client_ip_header": "header the proxy overwrites with the client IP (Fly-Client-IP, CF-Connecting-IP); "
                        "empty = use the direct peer",
    "proxy_headers": "let uvicorn read X-Forwarded-For (normally keep false and use --client-ip-header)",
    "forwarded_allow_ips": "proxy IPs trusted for X-Forwarded-For when --proxy-headers is true ('*' is refused)",
    "move_deadline": "seconds per round; a missing move counts as pass",
    "wait_max": "maximum seconds one wait_for_update call waits (keep under 60)",
    "max_rounds": "maximum (and default) rounds per game, 1-15",
    "bot_delay_min": "practice bot: minimum seconds before it moves",
    "bot_delay_max": "practice bot: maximum seconds before it moves",
    "tick_interval": "seconds between checks of deadlines, TTLs and bot moves",
    "idle_ttl": "seconds without a move before a match in progress is closed",
    "unjoined_ttl": "seconds a two-player match waits for the opponent to join",
    "finished_retention": "seconds a finished match stays in memory for spectators",
    "max_finished_kept": "maximum number of finished matches kept in memory",
    "max_matches": "maximum matches in progress (all kinds)",
    "max_matches_per_ip": "maximum matches in progress per IP (IPv6 per --ipv6-prefix)",
    "create_rate_limit": "matches one IP may create per --create-rate-window",
    "create_rate_window": "window in seconds for --create-rate-limit",
    "max_spectators": "maximum spectator SSE connections",
    "max_spectators_per_ip": "maximum spectator SSE connections per IP",
    "max_practice_matches": "maximum practice matches in progress (separate pool)",
    "max_pvp_matches": "maximum two-player matches in progress, including waiting ones (separate pool)",
    "max_waiting_matches": "maximum two-player matches waiting for an opponent",
    "max_waiting_per_ip": "maximum waiting two-player matches per IP",
    "ipv6_prefix": "IPv6 addresses are counted per prefix of this length",
    "spectator_rate_limit": "spectator API requests per IP per --spectator-rate-window",
    "spectator_rate_window": "window in seconds for --spectator-rate-limit",
    "shared_ranges": "IP ranges counted as one large bucket (e.g. claude.ai: 160.79.104.0/21)",
    "shared_range_max_matches": "shared range: maximum matches in progress",
    "shared_range_max_waiting": "shared range: maximum waiting two-player matches",
    "shared_range_create_rate_limit": "shared range: matches created per --create-rate-window",
    "shared_range_max_spectators": "shared range: maximum spectator SSE connections",
    "shared_range_session_rate_limit": "shared range: new legacy MCP sessions per --session-rate-window",
    "shared_range_max_sessions": "shared range: maximum live legacy MCP sessions",
    "session_idle_timeout": "seconds an idle legacy (pre-2026-07-28) MCP session lives",
    "max_sessions": "maximum live legacy MCP sessions in total",
    "session_rate_limit": "new legacy MCP sessions per IP per --session-rate-window",
    "max_sessions_per_ip": "maximum live legacy MCP sessions per IP",
    "session_rate_window": "window in seconds for the session rate limits",
    "max_body_bytes": "maximum MCP request body size in bytes",
    "deny_same_ip_join": "refuse joins from the creator's IP (breaks players sharing one IP, e.g. claude.ai)",
    "records_dir": "folder where finished matches are appended (one JSONL file per UTC day)",
    "log_level": "log level (debug never prints tokens)",
}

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
    # 配備先(Render・Railway など)が渡す PORT。PRISM_PORT があればそちらを優先する
    if ENV_PREFIX + "PORT" not in environ and environ.get("PORT", "").strip():
        cfg.port = int(environ["PORT"])
    for f in fields(cfg):
        key = ENV_PREFIX + f.name.upper()
        if key in environ:
            setattr(cfg, f.name, _convert(_kind(f), environ[key]))
    return cfg


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="prism-garden-server",
        description="Prism Garden MCP server (Streamable HTTP at /mcp, spectator pages at /).")
    defaults = ServerConfig()
    for f in fields(ServerConfig):
        kind = _kind(f)
        opt = "--" + f.name.replace("_", "-")
        env = ENV_PREFIX + f.name.upper()
        d = getattr(defaults, f.name)
        shown = ",".join(d) if isinstance(d, list) else d
        text = "%s (default: %s; env %s)" % (HELP.get(f.name, ""), shown if shown != "" else "empty", env)
        text = text.replace("%", "%%")
        if kind is bool:
            p.add_argument(opt, dest=f.name, default=None, type=lambda s: _convert(bool, s),
                           metavar="true|false", help=text)
        elif kind == "list":
            p.add_argument(opt, dest=f.name, default=None, type=lambda s: _convert("list", s),
                           metavar="A,B", help=text + " comma separated")
        else:
            p.add_argument(opt, dest=f.name, default=None, type=kind, help=text)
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
