"""利用者の IP の取り方と、上限を数える単位(バケット)。

- 利用者の IP: 設定 client_ip_header(例 `Fly-Client-IP`、`CF-Connecting-IP`)を指定したら、そのヘッダーだけを読む
  (プロキシが上書きするので利用者は偽れない)。指定がなければ直接の接続元。X-Forwarded-For の左端は信じない
- バケット: IPv4 はアドレスごと、IPv6 は /64(設定 ipv6_prefix)ごと、IPv4 射影アドレスは IPv4 に戻す。
  設定 shared_ranges(例 claude.ai の送信元 `160.79.104.0/21`)に入る IP は、範囲全体で1つの大きな枠にまとめる
"""
from __future__ import annotations

import ipaddress
import time
from collections import deque
from dataclasses import dataclass

from .config import ServerConfig


@dataclass(frozen=True)
class Limits:
    max_matches: int
    max_waiting: int
    create_rate_limit: int
    max_spectators: int
    session_rate_limit: int


def _parse_ip(raw):
    if not isinstance(raw, str):
        return None
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    try:
        addr = ipaddress.ip_address(raw)
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return addr


class Buckets:
    def __init__(self, cfg: ServerConfig):
        self.cfg = cfg
        self.ranges = [ipaddress.ip_network(r, strict=False) for r in cfg.shared_ranges]
        self.ip_limits = Limits(cfg.max_matches_per_ip, cfg.max_waiting_per_ip, cfg.create_rate_limit,
                                cfg.max_spectators_per_ip, cfg.session_rate_limit)
        self.shared_limits = Limits(cfg.shared_range_max_matches, cfg.shared_range_max_waiting,
                                    cfg.shared_range_create_rate_limit, cfg.shared_range_max_spectators,
                                    cfg.shared_range_session_rate_limit)

    def key(self, ip: str) -> str:
        """上限を数える単位の名前。"""
        addr = _parse_ip(ip)
        if addr is None:
            return "other:" + str(ip)[:64]
        for net in self.ranges:
            if addr.version == net.version and addr in net:
                return "range:" + str(net)
        if addr.version == 6:
            return str(ipaddress.ip_network("%s/%d" % (addr, self.cfg.ipv6_prefix), strict=False))
        return str(addr)

    def limits(self, key: str) -> Limits:
        return self.shared_limits if key.startswith("range:") else self.ip_limits


def client_ip(headers, peer: str | None, cfg: ServerConfig) -> str:
    """要求の利用者の IP。headers は小文字の名前で引ける(Starlette の Headers か dict)。"""
    name = cfg.client_ip_header.strip().lower()
    if name:
        v = headers.get(name) if headers is not None else None
        if v:
            addr = _parse_ip(v.split(",")[0])
            if addr is not None:
                return str(addr)
    return peer or "unknown"


def client_ip_from_scope(scope, cfg: ServerConfig) -> str:
    name = cfg.client_ip_header.strip().lower().encode("latin-1")
    if name:
        for k, v in scope.get("headers", []):
            if k == name:
                addr = _parse_ip(v.decode("latin-1").split(",")[0])
                if addr is not None:
                    return str(addr)
                break
    client = scope.get("client")
    return client[0] if client else "unknown"


class RateCounter:
    """バケットごとの「時間の幅の中の回数」。空になった鍵は消す。"""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.q: dict[str, deque] = {}

    def _trim(self, key: str, window: float, now: float) -> deque:
        q = self.q.get(key)
        if q is None:
            return deque()
        while q and now - q[0] >= window:
            q.popleft()
        if not q:
            del self.q[key]
            return deque()
        return q

    def count(self, key: str, window: float) -> int:
        return len(self._trim(key, window, self.clock()))

    def allow(self, key: str, limit: int, window: float, add: bool = True) -> bool:
        now = self.clock()
        if len(self._trim(key, window, now)) >= limit:
            return False
        if add:
            self.q.setdefault(key, deque()).append(now)
        return True

    def add(self, key: str) -> None:
        self.q.setdefault(key, deque()).append(self.clock())

    def sweep(self, window: float) -> None:
        now = self.clock()
        for k in list(self.q):
            self._trim(k, window, now)
