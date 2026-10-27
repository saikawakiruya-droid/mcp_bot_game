"""サーバーのテストの共通部品。

- src/ を import できるようにする(環境変数 PRISM_GARDEN_SRC で場所を変えられる)
- MCP の結果を dict にする、in-memory のクライアント、実際の uvicorn をスレッドで動かす部品
"""
import asyncio
import json
import logging
import os
import socket
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("PRISM_GARDEN_SRC") or os.path.normpath(os.path.join(HERE, "..", "..", "src"))
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from mcp import Client  # noqa: E402

from prism_garden_server import Arena, ServerConfig  # noqa: E402
from prism_garden_server.tools import build_mcp  # noqa: E402

logging.getLogger("prism_garden_server").setLevel(logging.INFO)


def fast_config(**kw) -> ServerConfig:
    """試験用の短い期限の設定。記録は一時フォルダに書く。"""
    base = dict(bot_delay_min=0.0, bot_delay_max=0.05, tick_interval=0.05, move_deadline=30.0,
                records_dir=tempfile.mkdtemp(prefix="pg_records_"), max_matches_per_ip=50, create_rate_limit=100,
                max_waiting_per_ip=50, max_waiting_matches=50, spectator_rate_limit=10000)
    base.update(kw)
    cfg = ServerConfig(**base)
    cfg.validate()
    return cfg


class ToolFailed(Exception):
    pass


def data(res) -> dict:
    """ツールの結果を dict にする。is_error なら ToolFailed。"""
    text = res.content[0].text if res.content else ""
    if res.is_error:
        raise ToolFailed(text)
    if res.structured_content is not None:
        return res.structured_content
    return json.loads(text)


async def call(client, name, **args) -> dict:
    return data(await client.call_tool(name, args))


async def play_until_done(client, mid, tok, first_state, choose=None, max_steps=400, log=None):
    """next_action に従って最後まで遊ぶ(LLM の代わり)。choose(state) は手の dict を返す(既定は pass)。"""
    st = first_state
    steps = 0
    while st["next_action"] != "done":
        steps += 1
        if steps > max_steps:
            raise AssertionError("too many steps; last state: %s" % st.get("next_action_hint"))
        na = st["next_action"]
        if log is not None:
            log.append(na)
        if na == "submit_move":
            if "legal_moves" not in st:  # submit_move・next_game の応答は短いので、盤を読み直す
                st = await call(client, "get_state", match_id=mid, player_token=tok)
            mv = choose(st) if choose else {"action": "pass"}
            r = await call(client, "submit_move", match_id=mid, player_token=tok, round=st["current_round"], **mv)
            if not r["ok"]:
                raise AssertionError("submit failed: %s" % r["error"])
            st = r
        elif na == "next_game":
            st = await call(client, "next_game", match_id=mid, player_token=tok)
        else:
            st = await call(client, "wait_for_update", match_id=mid, player_token=tok,
                            known_round=st["last_resolved_round"], known_game=max(1, st["game_number"]))
    return st


def first_legal_place(st) -> dict:
    """観測から、置ける最初のマスに slash を置く手。"""
    cells = st["legal_moves"]["place_cells"]
    return {"action": "place", "cell": cells[0], "mirror": "slash"}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LiveServer:
    """実際の uvicorn を 127.0.0.1 の空きポートでスレッドに立てる。"""

    def __init__(self, **cfg_kw):
        import uvicorn

        from prism_garden_server.app import create_app

        self.port = free_port()
        self.cfg = fast_config(port=self.port, **cfg_kw)
        self.app = create_app(self.cfg, check_workers=False)
        self.arena = self.app.arena
        config = uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="debug",
                                lifespan="on", access_log=True, log_config=None)
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    @property
    def url(self) -> str:
        return "http://127.0.0.1:%d" % self.port

    def __enter__(self):
        self.thread.start()
        t0 = time.time()
        while not self.server.started:
            if time.time() - t0 > 20:
                raise RuntimeError("server did not start")
            time.sleep(0.05)
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(timeout=20)


class LogCapture(logging.Handler):
    """サーバー側のすべてのロガーの出力を DEBUG から集める(token が出ていないかを調べる)。

    試験の中の MCP クライアント(同じプロセスで動く)は、DEBUG で送る要求をそのままログに出すので除く。
    これは利用者の手元のクライアントのログで、サーバーのログではない。
    """

    CLIENT_PREFIXES = ("mcp.client", "httpx", "httpcore", "httpx2")

    def __init__(self):
        super().__init__(level=logging.DEBUG)
        self.lines = []
        self.names = set()

    def emit(self, record):
        if record.name.startswith(self.CLIENT_PREFIXES):
            return
        self.names.add(record.name)
        try:
            self.lines.append(record.getMessage())
        except Exception:
            self.lines.append(str(record.msg))
        if record.exc_info:
            import traceback
            self.lines.append("".join(traceback.format_exception(*record.exc_info)))

    def __enter__(self):
        root = logging.getLogger()
        self._old = root.level
        root.setLevel(logging.DEBUG)
        root.addHandler(self)
        return self

    def __exit__(self, *exc):
        root = logging.getLogger()
        root.removeHandler(self)
        root.setLevel(self._old)

    def text(self) -> str:
        return "\n".join(self.lines)


__all__ = ["Arena", "Client", "LiveServer", "LogCapture", "ServerConfig", "ToolFailed", "asyncio", "build_mcp",
           "call", "data", "fast_config", "first_legal_place", "free_port", "play_until_done"]
