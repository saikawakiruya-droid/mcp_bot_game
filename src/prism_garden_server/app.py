"""ASGI アプリを組み立てる: MCP(/mcp)+ 観戦(/、/watch/…、/api/…)+ Host と Origin の検査 + 古い版のセッションの上限。

試合はプロセスのメモリにあるので、複数のワーカー・複数のプロセスでは動かせない。起動時に検査して断る。
"""
from __future__ import annotations

import logging
import multiprocessing
import os
import re
import sys

from mcp.server.transport_security import TransportSecuritySettings

from .arena import Arena
from .config import ServerConfig
from .tools import build_mcp
from .web import HostOriginMiddleware, LegacySessionLimiter, add_routes

# DEBUG にすると、送る SSE の中身(token・招待コードを含む応答)をそのまま書くロガー。設定に関わらず INFO 以上に固定する
SENSITIVE_LOGGERS = ("sse_starlette", "mcp", "httpx", "httpcore")


class MultipleWorkersError(RuntimeError):
    pass


def quiet_sensitive_loggers() -> None:
    for name in SENSITIVE_LOGGERS:
        lg = logging.getLogger(name)
        if lg.level == logging.NOTSET or lg.level < logging.INFO:
            lg.setLevel(logging.INFO)


def _worker_count(argv) -> int | None:
    """コマンドラインの --workers N / --workers=N / -w N / -wN(gunicorn)。"""
    for i, a in enumerate(argv):
        n = None
        if a in ("--workers", "-w") and i + 1 < len(argv):
            n = argv[i + 1]
        elif a.startswith("--workers="):
            n = a.split("=", 1)[1]
        elif re.fullmatch(r"-w[0-9]+", a):
            n = a[2:]
        if n is not None and n.strip().isdigit():
            return int(n)
    return None


def check_single_process(environ=None, argv=None) -> None:
    """複数ワーカーでの起動を断る。

    - 環境変数 WEB_CONCURRENCY(uvicorn・gunicorn が読む)が 2 以上
    - コマンドラインに --workers N / -w N(N >= 2。gunicorn の形を含む)、GUNICORN_CMD_ARGS の中の同じ指定
    - multiprocessing の子プロセスとして動いている(uvicorn --workers の各ワーカーはこれに当たる)
    台数(Fly.io の機械の数など)は検出できないので、手順書で1台に固定する。
    """
    environ = os.environ if environ is None else environ
    argv = sys.argv if argv is None else argv
    wc = environ.get("WEB_CONCURRENCY", "").strip()
    if wc.isdigit() and int(wc) > 1:
        raise MultipleWorkersError("WEB_CONCURRENCY=%s: this server keeps matches in memory and must run as "
                                   "a single process (1 worker)" % wc)
    for source in (list(argv), environ.get("GUNICORN_CMD_ARGS", "").split()):
        n = _worker_count(source)
        if n is not None and n > 1:
            raise MultipleWorkersError("%d workers requested: this server must run as a single process" % n)
    if multiprocessing.parent_process() is not None:
        raise MultipleWorkersError("running inside a worker process: this server must run as a single process")


def create_app(config: ServerConfig | None = None, arena: Arena | None = None, check_workers: bool = True):
    cfg = config or ServerConfig()
    cfg.validate()
    if check_workers:
        check_single_process()
    quiet_sensitive_loggers()
    arena = arena or Arena(cfg)
    mcp = build_mcp(arena)
    add_routes(mcp, arena)
    hosts = cfg.effective_allowed_hosts()
    origins = cfg.effective_allowed_origins()
    if any("*." in h for h in hosts + origins):
        # SDK の検査は "*.example.com" を知らない。自前の HostOriginMiddleware が全経路を先に検査するので、
        # その場合は SDK の検査を切って一本化する
        security = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    else:
        security = TransportSecuritySettings(allowed_hosts=hosts, allowed_origins=origins)
    inner = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=False,            # SSE のまま(長い待ちの間も ping が流れる)
        max_request_body_size=cfg.max_body_bytes,
        max_sessions=cfg.max_sessions,
        session_idle_timeout=cfg.session_idle_timeout,
        transport_security=security,
        host=cfg.host,
    )
    app = HostOriginMiddleware(LegacySessionLimiter(inner, arena), hosts, origins)
    app.arena = arena
    app.mcp = mcp
    return app
