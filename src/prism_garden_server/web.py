"""観戦の HTTP(一覧・スナップショット・SSE・記録)と静的ファイル、Host と Origin の検査、古い版のセッションの上限。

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
from .netlimits import RateCounter, client_ip, client_ip_from_scope

log = logging.getLogger("prism_garden_server")

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
STATIC_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*\.(html|js|css|svg|png|json|woff2|ico)$")
EVENT_ID_RE = re.compile(r"[0-9]{1,12}")
MODERN_PROTOCOL = "2026-07-28"   # この版からセッションがない

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}
# インラインのスクリプトは許さない(一言・名前は利用者が書いた文なので、画面が誤って HTML として入れても動かないように)
PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'self'; form-action 'none'")


def compile_patterns(allowed: list[str]) -> list[re.Pattern]:
    """許可リストの各項目を正規表現にする。

    - "example.com"            そのまま一致
    - "example.com:*"          ポートは任意(数字)
    - "*.example.com"          1段以上のサブドメイン(example.com 自身は含まない)
    - Origin も同じ形("https://*.example.com"、"http://localhost:*")
    """
    out = []
    for a in allowed:
        a = a.lower()
        port_any = a.endswith(":*")
        body = a[:-2] if port_any else a
        scheme = ""
        m = re.match(r"^([a-z][a-z0-9+.-]*://)(.*)$", body)
        if m:
            scheme, body = m.group(1), m.group(2)
        wild = body.startswith("*.")
        if wild:
            body = body[2:]
        rx = re.escape(scheme) + (r"(?:[a-z0-9-]+\.)+" if wild else "") + re.escape(body)
        if port_any:
            rx += r":[0-9]{1,5}"
        out.append(re.compile(rx))
    return out


def _matches(value: str, patterns: list[re.Pattern]) -> bool:
    return any(p.fullmatch(value) for p in patterns)


class HostOriginMiddleware:
    """すべての HTTP の要求で Host と Origin を許可リストと比べる(DNS リバインディングと他サイトからの呼び出し対策)。

    Origin が無い要求(MCP クライアント、curl)は通す。Origin があるなら許可リスト(自分のオリジンを含む)に限る。
    Host か Origin が2つ以上ある要求は 400。
    """

    def __init__(self, app, allowed_hosts: list[str], allowed_origins: list[str]):
        self.app = app
        self.hosts = compile_patterns(allowed_hosts)
        self.origins = compile_patterns(allowed_origins)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        hosts, origins = [], []
        for k, v in scope.get("headers", []):
            if k == b"host":
                hosts.append(v.decode("latin-1").lower())
            elif k == b"origin":
                origins.append(v.decode("latin-1").lower())
        if len(hosts) > 1 or len(origins) > 1:
            await PlainTextResponse("Duplicate Host or Origin header", status_code=400)(scope, receive, send)
            return
        if not hosts or not _matches(hosts[0], self.hosts):
            log.warning("rejected request: Host not allowed")
            await PlainTextResponse("Invalid Host header", status_code=421)(scope, receive, send)
            return
        if origins and not _matches(origins[0], self.origins):
            log.warning("rejected request: Origin not allowed")
            await PlainTextResponse("Invalid Origin header", status_code=403)(scope, receive, send)
            return
        await self.app(scope, receive, send)


class LegacySessionLimiter:
    """古い版(2026-07-28 より前、セッションあり)の MCP クライアントのセッションを、バケットごとに制限する。

    - 作る速さ: session_rate_limit 本 / session_rate_window 秒。確かめた時点で枠を取り、セッションが
      できなかったら戻す(同時に送られても上限を超えない)
    - 生きている数: max_sessions_per_ip 本(共有の範囲は shared_range_max_sessions)。応答の mcp-session-id で
      足し、DELETE の成功・404(SDK が知らないセッション)で消す。要求が流れている間(GET の SSE を含む)は
      生きているとみなし、最後の要求の終わりから session_idle_timeout を過ぎたら消す
    新しい版はセッションを使わないので数えない。
    """

    def __init__(self, app, arena: Arena, path: str = "/mcp"):
        self.app = app
        self.arena = arena
        self.path = path
        self.counter = RateCounter(arena.clock)
        self.sessions: dict[str, dict] = {}     # session id -> {"key", "last", "open"}
        self.by_key: dict[str, int] = {}        # バケット -> 生きているセッションの数
        self._last_sweep = None

    def live_count(self, key: str) -> int:
        return self.by_key.get(key, 0)

    def _drop(self, sid: str) -> None:
        info = self.sessions.pop(sid, None)
        if info is not None:
            n = self.by_key.get(info["key"], 0) - 1
            if n <= 0:
                self.by_key.pop(info["key"], None)
            else:
                self.by_key[info["key"]] = n

    def _sweep(self) -> None:
        now = self.arena.clock()
        if self._last_sweep is not None and now - self._last_sweep < 1.0:
            return
        self._last_sweep = now
        limit = self.arena.cfg.session_idle_timeout + 5.0
        for sid, info in list(self.sessions.items()):
            if info["open"] <= 0 and now - info["last"] > limit:
                self._drop(sid)
        self.counter.sweep(self.arena.cfg.session_rate_window)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") != self.path:
            await self.app(scope, receive, send)
            return
        self._sweep()
        headers = {k: v for k, v in scope.get("headers", [])}
        sid_raw = headers.get(b"mcp-session-id")
        if sid_raw is not None:
            await self._existing(sid_raw.decode("latin-1"), scope, receive, send)
            return
        version = headers.get(b"mcp-protocol-version", b"").decode("latin-1").strip()
        if scope.get("method") != "POST" or (version and version >= MODERN_PROTOCOL):
            await self.app(scope, receive, send)
            return
        cfg = self.arena.cfg
        key = self.arena.buckets.key(client_ip_from_scope(scope, cfg))
        lim = self.arena.buckets.limits(key)
        if self.live_count(key) >= lim.max_sessions:
            log.warning("rejected request: too many live MCP sessions from one address")
            await PlainTextResponse("Too many open sessions from your address; close one or try again later",
                                    status_code=429)(scope, receive, send)
            return
        # 確かめた時点で枠を取る(同時に送られた要求が、全部この確かめを通らないように)
        if not self.counter.allow(key, lim.session_rate_limit, cfg.session_rate_window, add=True):
            log.warning("rejected request: too many new MCP sessions from one address")
            await PlainTextResponse("Too many new sessions from your address; try again later",
                                    status_code=429)(scope, receive, send)
            return
        self.by_key[key] = self.by_key.get(key, 0) + 1   # 生きている数の枠も先に取る
        made = {"sid": None}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                for k, v in message.get("headers", []):
                    if k.lower() == b"mcp-session-id":
                        made["sid"] = v.decode("latin-1")
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            # 取った枠を、実際にできたセッションに付け替える(できなかったら戻す)
            n = self.by_key.get(key, 0) - 1
            if n <= 0:
                self.by_key.pop(key, None)
            else:
                self.by_key[key] = n
            sid = made["sid"]
            if sid and sid not in self.sessions:
                self.sessions[sid] = {"key": key, "last": self.arena.clock(), "open": 0}
                self.by_key[key] = self.by_key.get(key, 0) + 1
            elif not sid:
                self.counter.remove_last(key)

    async def _existing(self, sid: str, scope, receive, send):
        info = self.sessions.get(sid)
        status = {"code": None}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message.get("status")
            await send(message)

        if info is not None:
            info["open"] += 1
            info["last"] = self.arena.clock()
        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            if info is not None:
                info["open"] -= 1
                info["last"] = self.arena.clock()
            code = status["code"]
            if code == 404 or (scope.get("method") == "DELETE" and code is not None and 200 <= code < 300):
                self._drop(sid)


def _json(data, status=200, download: str | None = None) -> Response:
    headers = dict(SECURITY_HEADERS)
    headers["Cache-Control"] = "no-store"
    if download:
        headers["Content-Disposition"] = 'attachment; filename="%s"' % download
    return JSONResponse(data, status_code=status, headers=headers)


def _json_text(text: str, download: str | None = None) -> Response:
    """作り置きの JSON 文字列をそのまま返す。"""
    headers = dict(SECURITY_HEADERS)
    headers["Cache-Control"] = "no-store"
    if download:
        headers["Content-Disposition"] = 'attachment; filename="%s"' % download
    return Response(text.encode("utf-8"), media_type="application/json", headers=headers)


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


def _page(name: str) -> Response:
    """/ と /watch/{id} で配る HTML。<head> の直後に <base href="/static/"> を入れ、CSS と JS を /static/ から読ませる。"""
    path = os.path.join(STATIC_DIR, name)
    try:
        with open(path, "rb") as f:
            body = f.read()
    except OSError:
        return PlainTextResponse("not found", status_code=404, headers=SECURITY_HEADERS)
    body = body.replace(b"<head>", b'<head>\n<base href="/static/">', 1)
    headers = dict(SECURITY_HEADERS)
    headers["Content-Security-Policy"] = PAGE_CSP
    headers["Cache-Control"] = "no-cache"
    return Response(body, media_type="text/html; charset=utf-8", headers=headers)


NOT_FOUND_HTML = """<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<base href="/static/">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="css/common.css">
<title>試合が見つかりません - プリズム・ガーデン</title></head>
<body><main style="max-width:560px;margin:48px auto;padding:0 16px">
<h1 style="font-size:20px">この試合は見つかりません</h1>
<p>観戦の ID が違うか、終わってから時間がたって消えた試合です(終わった試合は1時間ほどで消えます)。</p>
<p><a href="/">試合の一覧へ戻る</a></p>
</main></body></html>
"""


def _not_found_page() -> Response:
    headers = dict(SECURITY_HEADERS)
    headers["Content-Security-Policy"] = PAGE_CSP
    headers["Cache-Control"] = "no-store"
    return Response(NOT_FOUND_HTML.encode("utf-8"), status_code=404, media_type="text/html; charset=utf-8",
                    headers=headers)


def add_routes(mcp, arena: Arena) -> None:
    """MCPServer に観戦の経路を足す(同じ Starlette のアプリに載る)。"""
    cfg = arena.cfg
    api_counter = RateCounter(arena.clock)

    def ip_of(request: Request) -> str:
        return client_ip(request.headers, request.client.host if request.client else None, cfg)

    def rate_limited(request: Request) -> Response | None:
        """観戦の API の要求の回数を IP ごとに制限する(作り置きでも、際限なく呼ばせない)。"""
        key = arena.buckets.key(ip_of(request))
        api_counter.maybe_sweep(cfg.spectator_rate_window)   # 全部の鍵を回るのは1秒に1回まで(N-1)
        if not api_counter.allow(key, cfg.spectator_rate_limit, cfg.spectator_rate_window):
            return _json({"error": "too many requests; slow down"}, status=429)
        return None

    @mcp.custom_route("/", methods=["GET"])
    async def index(request: Request) -> Response:
        return _page("index.html")

    @mcp.custom_route("/watch/{spectate_id}", methods=["GET"])
    async def watch(request: Request) -> Response:
        if arena.get_series(request.path_params["spectate_id"]) is None:
            return _not_found_page()   # 一覧へのリンクのあるページ
        return _page("watch.html")

    @mcp.custom_route("/favicon.ico", methods=["GET"])
    async def favicon(request: Request) -> Response:
        return _static("favicon.svg")

    @mcp.custom_route("/static/{name:path}", methods=["GET"])
    async def static(request: Request) -> Response:
        return _static(request.path_params["name"])

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(request: Request) -> Response:
        return _json({"ok": True})

    @mcp.custom_route("/api/matches", methods=["GET"])
    async def matches(request: Request) -> Response:
        arena.ensure_ticker()
        return rate_limited(request) or _json(arena.list_matches())

    @mcp.custom_route("/api/matches/{spectate_id}", methods=["GET"])
    async def match_state(request: Request) -> Response:
        arena.ensure_ticker()
        limited = rate_limited(request)
        if limited:
            return limited
        s = arena.get_series(request.path_params["spectate_id"])
        if s is None:
            return _json({"error": "match not found"}, status=404)
        arena.tick()
        return _json_text(arena.spectator_json(s))

    @mcp.custom_route("/api/matches/{spectate_id}/record.json", methods=["GET"])
    async def match_record(request: Request) -> Response:
        limited = rate_limited(request)
        if limited:
            return limited
        s = arena.get_series(request.path_params["spectate_id"])
        if s is None:
            return _json({"error": "match not found"}, status=404)
        arena.tick()
        return _json_text(arena.record_json(s), download="prism_garden_%s.json" % s.spectate_id)

    @mcp.custom_route("/api/matches/{spectate_id}/events", methods=["GET"])
    async def match_events(request: Request) -> Response:
        limited = rate_limited(request)
        if limited:
            return limited
        s = arena.get_series(request.path_params["spectate_id"])
        if s is None:
            return _json({"error": "match not found"}, status=404)
        last = request.headers.get("last-event-id") or request.query_params.get("lastEventId")
        last_id = None
        if last is not None and EVENT_ID_RE.fullmatch(last.strip()):
            last_id = int(last.strip())
        ip = ip_of(request)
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
