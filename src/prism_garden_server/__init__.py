"""プリズム・ガーデンの MCP サーバー(Streamable HTTP)と観戦の配信。使い方は README.md を参照。"""
from .arena import Arena, ArenaError
from .config import ServerConfig, load_config

__all__ = ["Arena", "ArenaError", "ServerConfig", "load_config", "create_app"]


def create_app(*args, **kwargs):
    from .app import create_app as _create_app
    return _create_app(*args, **kwargs)
