"""観戦の HTTP(一覧・スナップショット・SSE・記録)と静的ファイル、Host と Origin の検査。

経路(観戦画面の担当と合わせた形):
- GET /api/matches                          試合の一覧
- GET /api/matches/{spectate_id}            スナップショット
- GET /api/matches/{spectate_id}/events     SSE(event: snapshot、id: 連番、Last-Event-ID で再接続、終局で event: end)
- GET /api/matches/{spectate_id}/record.json  組全体の記録
- GET /  と  GET /watch/{spectate_id}        static/index.html と static/watch.html
- GET /static/{path}                        static/ の中のファイル
観戦の応答には、まだ決着していないラウンドの手と、player_token・invite_code・match_id を入れない。
"""
from __future__ import annotations

import logging
import mimetypes
import os
import re

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse

from .arena import Arena

log = logging.getLogger("prism_garden_server")

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
STATIC_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*\.(html|js|css|svg|png|json|woff2|ico)$")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}
PAGE_CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; font-src 'self'; connect-src 'self'")


class HostOriginMiddleware:
    """すべての HTTP の要求で Host と Origin を許可リストと比べる(DNS リバインディングと他サイトからの呼び出し対策)。

    Origin が無い要求(MCP クライアント、curl)は通す。Origin があるなら許可リスト(自分のオリジンを含む)に限る。
    """

    def __init__(self, app, allowed_hosts: list[str], allowed_origins: list[str]):
        self.app = app
        self.hosts = [h.lower() for h in allowed_hosts]
        self.origins = [o.lower() for o in allowed_origins]

    @staticmethod
    def _match(value: str, allowed: list[str]) -> bool:
        if value in allowed:
            return True
        for a in allowed:
            if a.endswith(":*") and value.startswith(a[:-2] + ":") and value[len(a) - 1:].isdigit():
                return True
        return False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        host = origin = None
        for k, v in scope.get("headers", []):
            if k == b"host":
                host = v.decode("latin-1").lower()
            elif k == b"origin":
                origin = v.decode("latin-1").lower()
        if host is None or not self._match(host, self.hosts):
            log.warning("rejected request: Host not allowed")
            await PlainTextResponse("Invalid Host header", status_code=421)(scope, receive, send)
            return
        if origin is not None and not self._match(origin, self.origins):
            log.warning("rejected request: Origin not allowed")
            await PlainTextResponse("Invalid Origin header", status_code=403)(scope, receive, send)
            return
        await self.app(scope, receive, send)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _json(data, status=200, download: str | None = None) -> Response:
    headers = dict(SECURITY_HEADERS)
    headers["Cache-Control"] = "no-store"
    if download:
        headers["Content-Disposition"] = 'attachment; filename="%s"' % download
    return JSONResponse(data, status_code=status, headers=headers)


def _static(name: str) -> Response:
    if not STATIC_NAME_RE.match(name):
        return PlainTextResponse("not found", status_code=404, headers=SECURITY_HEADERS)
    path = os.path.normpath(os.path.join(STATIC_DIR, *name.split("/")))
    if not path.startswith(STATIC_DIR + os.sep) or not os.path.isfile(path):
        return PlainTextResponse("not found", status_code=404, headers=SECURITY_HEADERS)
    headers = dict(SECURITY_HEADERS)
    if name.endswith(".html"):
        headers["Content-Security-Policy"] = PAGE_CSP
        headers["Cache-Control"] = "no-cache"
    media = mimetypes.guess_type(path)[0] or "application/octet-stream"
    if name.endswith(".js"):
        media = "text/javascript"
    return FileResponse(path, media_type=media, headers=headers)


def add_routes(mcp, arena: Arena) -> None:
    """MCPServer に観戦の経路を足す(同じ Starlette のアプリに載る)。"""

    @mcp.custom_route("/", methods=["GET"])
    async def index(request: Request) -> Response:
        return _static("index.html")

    @mcp.custom_route("/watch/{spectate_id}", methods=["GET"])
    async def watch(request: Request) -> Response:
        if arena.get_series(request.path_params["spectate_id"]) is None:
            return PlainTextResponse("match not found", status_code=404, headers=SECURITY_HEADERS)
        return _static("watch.html")

    @mcp.custom_route("/static/{name:path}", methods=["GET"])
    async def static(request: Request) -> Response:
        return _static(request.path_params["name"])

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(request: Request) -> Response:
        return _json({"ok": True})

    @mcp.custom_route("/api/matches", methods=["GET"])
    async def matches(request: Request) -> Response:
        arena.ensure_ticker()
        return _json(arena.list_matches())

    @mcp.custom_route("/api/matches/{spectate_id}", methods=["GET"])
    async def match_state(request: Request) -> Response:
        arena.ensure_ticker()
        s = arena.get_series(request.path_params["spectate_id"])
        if s is None:
            return _json({"error": "match not found"}, status=404)
        arena.tick()
        return _json(arena.spectator_state(s))

    @mcp.custom_route("/api/matches/{spectate_id}/record.json", methods=["GET"])
    async def match_record(request: Request) -> Response:
        s = arena.get_series(request.path_params["spectate_id"])
        if s is None:
            return _json({"error": "match not found"}, status=404)
        arena.tick()
        return _json(arena.series_record(s), download="prism_garden_%s.json" % s.spectate_id)

    @mcp.custom_route("/api/matches/{spectate_id}/events", methods=["GET"])
    async def match_events(request: Request) -> Response:
        s = arena.get_series(request.path_params["spectate_id"])
        if s is None:
            return _json({"error": "match not found"}, status=404)
        last = request.headers.get("last-event-id") or request.query_params.get("lastEventId")
        last_id = None
        if last is not None:
            last = last.strip()
            if last.isdigit() and len(last) <= 12:
                last_id = int(last)
        ip = _client_ip(request)
        if not arena.spectator_can_enter(ip):
            return _json({"error": "too many spectators; try again later"}, status=503)

        async def body():
            # 数えるのは本文を流し始めてから(始まらずに終わった接続を数え残さないため)
            if not arena.spectator_enter(ip):
                yield b'event: error\ndata: {"error":"too many spectators"}\n\n'
                return
            try:
                async for chunk in arena.spectate(s, last_id):
                    yield chunk.encode("utf-8")
            finally:
                arena.spectator_leave(ip)

        headers = dict(SECURITY_HEADERS)
        headers.update({"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
        return StreamingResponse(body(), media_type="text/event-stream", headers=headers)
