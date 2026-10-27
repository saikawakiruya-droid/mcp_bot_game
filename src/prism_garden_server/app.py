"""ASGI アプリを組み立てる: MCP(/mcp)+ 観戦(/、/watch/…、/api/…)+ Host と Origin の検査。

試合はプロセスのメモリにあるので、複数のワーカー・複数のプロセスでは動かせない。起動時に検査して断る。
"""
from __future__ import annotations

import multiprocessing
import os
import sys

from mcp.server.transport_security import TransportSecuritySettings

from .arena import Arena
from .config import ServerConfig
from .tools import build_mcp
from .web import HostOriginMiddleware, add_routes


class MultipleWorkersError(RuntimeError):
    pass


def check_single_process(environ=None, argv=None) -> None:
    """複数ワーカーでの起動を断る。

    - 環境変数 WEB_CONCURRENCY(uvicorn・gunicorn が読む)が 2 以上
    - コマンドラインに --workers N(N >= 2)
    - multiprocessing の子プロセスとして動いている(uvicorn --workers の各ワーカーはこれに当たる)
    """
    environ = os.environ if environ is None else environ
    argv = sys.argv if argv is None else argv
    wc = environ.get("WEB_CONCURRENCY", "").strip()
    if wc.isdigit() and int(wc) > 1:
        raise MultipleWorkersError("WEB_CONCURRENCY=%s: this server keeps matches in memory and must run as "
                                   "a single process (1 worker)" % wc)
    for i, a in enumerate(argv):
        n = None
        if a == "--workers" and i + 1 < len(argv):
            n = argv[i + 1]
        elif a.startswith("--workers="):
            n = a.split("=", 1)[1]
        if n is not None and n.strip().isdigit() and int(n) > 1:
            raise MultipleWorkersError("--workers %s: this server must run as a single process" % n)
    if multiprocessing.parent_process() is not None:
        raise MultipleWorkersError("running inside a worker process: this server must run as a single process")


def create_app(config: ServerConfig | None = None, arena: Arena | None = None, check_workers: bool = True):
    cfg = config or ServerConfig()
    cfg.validate()
    if check_workers:
        check_single_process()
    arena = arena or Arena(cfg)
    mcp = build_mcp(arena)
    add_routes(mcp, arena)
    hosts = cfg.effective_allowed_hosts()
    origins = cfg.effective_allowed_origins()
    inner = mcp.streamable_http_app(
        streamable_http_path="/mcp",
        json_response=False,            # SSE のまま(長い待ちの間も ping が流れる)
        max_request_body_size=cfg.max_body_bytes,
        max_sessions=max(10, cfg.max_matches * 4),
        transport_security=TransportSecuritySettings(allowed_hosts=hosts, allowed_origins=origins),
        host=cfg.host,
    )
    app = HostOriginMiddleware(inner, hosts, origins)
    app.arena = arena
    app.mcp = mcp
    return app
