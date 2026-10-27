"""入口のコマンド `prism-garden-server`。"""
from __future__ import annotations

import logging
import sys

import uvicorn

from .app import MultipleWorkersError, create_app
from .config import load_config


def main(argv=None) -> int:
    cfg = load_config(argv)
    logging.basicConfig(level=cfg.log_level.upper(), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        app = create_app(cfg)
    except MultipleWorkersError as e:
        print("refusing to start: %s" % e, file=sys.stderr)
        return 2
    log = logging.getLogger("prism_garden_server")
    log.info("listening on http://%s:%d (MCP at /mcp, spectators at /); allowed hosts: %s",
             cfg.host, cfg.port, ", ".join(cfg.effective_allowed_hosts()))
    if cfg.host not in ("127.0.0.1", "localhost", "::1"):
        log.warning("listening on a non-loopback address (%s); make sure this is intended", cfg.host)
    uvicorn.run(app, host=cfg.host, port=cfg.port, workers=1, log_level=cfg.log_level.lower(),
                proxy_headers=cfg.proxy_headers, forwarded_allow_ips=cfg.forwarded_allow_ips)
    return 0


if __name__ == "__main__":
    sys.exit(main())
