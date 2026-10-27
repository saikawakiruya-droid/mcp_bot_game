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
    max_sessions: int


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
                                cfg.max_spectators_per_ip, cfg.session_rate_limit, cfg.max_sessions_per_ip)
        self.shared_limits = Limits(cfg.shared_range_max_matches, cfg.shared_range_max_waiting,
                                    cfg.shared_range_create_rate_limit, cfg.shared_range_max_spectators,
                                    cfg.shared_range_session_rate_limit, cfg.shared_range_max_sessions)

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


def _last_value(values) -> str | None:
    """同じヘッダーが複数ある・カンマ区切りのときは、最後の値を採る(プロキシが足すのは最後。前は利用者が書ける)。"""
    parts = []
    for v in values:
        parts += [p.strip() for p in str(v).split(",") if p.strip()]
    return parts[-1] if parts else None


def client_ip(headers, peer: str | None, cfg: ServerConfig) -> str:
    """要求の利用者の IP。headers は小文字の名前で引ける(Starlette の Headers か dict)。"""
    name = cfg.client_ip_header.strip().lower()
    if name and headers is not None:
        if hasattr(headers, "getlist"):
            values = headers.getlist(name)
        else:
            v = headers.get(name)
            values = [v] if v else []
        addr = _parse_ip(_last_value(values))
        if addr is not None:
            return str(addr)
    return peer or "unknown"


def client_ip_from_scope(scope, cfg: ServerConfig) -> str:
    name = cfg.client_ip_header.strip().lower().encode("latin-1")
    if name:
        values = [v.decode("latin-1") for k, v in scope.get("headers", []) if k == name]
        addr = _parse_ip(_last_value(values))
        if addr is not None:
            return str(addr)
    client = scope.get("client")
    return client[0] if client else "unknown"


class RateCounter:
    """バケットごとの「時間の幅の中の回数」。空になった鍵は消す。

    掃除(sweep)はすべての鍵を回るので、要求ごとには呼ばず、maybe_sweep で1秒に1回までにする。
    鍵の数は max_keys まで(超えると、掃除しても空かなければ新しい鍵を断る)。
    """

    def __init__(self, clock=time.monotonic, max_keys: int = 100_000):
        self.clock = clock
        self.q: dict[str, deque] = {}
        self.max_keys = max_keys
        self._last_sweep = None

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
            if not self._room_for(key, window):
                return False
            self.q.setdefault(key, deque()).append(now)
        return True

    def _room_for(self, key: str, window: float) -> bool:
        if key in self.q or len(self.q) < self.max_keys:
            return True
        self.sweep(window)
        return len(self.q) < self.max_keys

    def add(self, key: str) -> None:
        self.q.setdefault(key, deque()).append(self.clock())

    def remove_last(self, key: str) -> None:
        """先に取った枠を戻す(確かめた時点で数え、使わなかったとき)。"""
        q = self.q.get(key)
        if q:
            q.pop()
            if not q:
                del self.q[key]

    def sweep(self, window: float) -> None:
        now = self.clock()
        self._last_sweep = now
        for k in list(self.q):
            self._trim(k, window, now)

    def maybe_sweep(self, window: float, every: float = 1.0) -> None:
        now = self.clock()
        if self._last_sweep is None or now - self._last_sweep >= every:
            self.sweep(window)
