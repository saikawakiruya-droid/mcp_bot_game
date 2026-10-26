"""試合の記録(JSON)と、記録からの再現。

記録は観戦画面がそのまま再生できる形にする: 初期盤と、各ラウンドの両者の手・結果・盤・光の経路。
ただし試合そのものは seed と手の列だけで決まる(replay で作り直せる)。
"""
from __future__ import annotations

import json

from . import views
from .match import COLORS, RULES_VERSION, Match, _snapshot

RECORD_FORMAT = "prism_garden/record"
RECORD_VERSION = 1


def make_record(m: Match, players: dict | None = None, meta: dict | None = None) -> dict:
    return {
        "format": RECORD_FORMAT,
        "format_version": RECORD_VERSION,
        "rules_version": RULES_VERSION,
        "seed": m.seed,
        "max_rounds": m.max_rounds,
        "timeout_forfeit": m.timeout_forfeit,
        "players": dict(players or {}),
        "meta": dict(meta or {}),
        "legend": {"board": views.LEGEND["board"], "light": views.LEGEND["light"]},
        "initial": _snapshot(m.initial_board, frozenset()),
        "rounds": [dict(h) for h in m.history],
        "forfeit": dict(m._forfeit) if m._forfeit else None,
        "finished": m.finished,
        "result": m.result(),
    }


def replay(record: dict) -> Match:
    """記録の seed と手の列から試合を作り直す(盤・得点・光は記録に頼らず計算し直す)。"""
    if record.get("format") != RECORD_FORMAT:
        raise ValueError("not a prism_garden record")
    m = Match(record["seed"], rounds=record["max_rounds"], timeout_forfeit=record.get("timeout_forfeit"),
              auto_resolve=False)
    for h in record["rounds"]:
        for rj in h.get("rejected", []):
            res = m.submit(rj["color"], rj["move"])
            if res["ok"]:
                raise ValueError("round %d: a move recorded as rejected was legal on replay" % h["round"])
        for c in COLORS:
            if h["status"][c] == "timeout":
                continue
            res = m.submit(c, h["moves"][c], comment=h.get("comments", {}).get(c))
            if not res["ok"]:
                raise ValueError("round %d: %s move is illegal on replay: %s" % (h["round"], c, res["error"]["message"]))
        m.resolve_round()
    fo = record.get("forfeit")
    if fo and not m.finished and fo.get("loser"):
        m.forfeit(fo["loser"], fo.get("reason", "resigned"))
    return m


def verify_record(record: dict) -> list[str]:
    """記録を再現して、記録の中身と一致するか確かめる。食い違いの説明の一覧(空なら一致)。"""
    m = replay(record)
    again = make_record(m, players=record.get("players"), meta=record.get("meta"))
    # JSON を通した形で比べる(タプルとリストの違いを消す)
    a = json.loads(json.dumps(record))
    b = json.loads(json.dumps(again))
    diffs = []
    for k in sorted(set(a) | set(b)):
        if a.get(k) != b.get(k):
            if k == "rounds" and isinstance(a.get(k), list) and isinstance(b.get(k), list):
                for i, (x, y) in enumerate(zip(a[k], b[k])):
                    if x != y:
                        keys = [kk for kk in set(x) | set(y) if x.get(kk) != y.get(kk)]
                        diffs.append("round %d differs in %s" % (i + 1, ",".join(sorted(keys))))
                if len(a[k]) != len(b[k]):
                    diffs.append("number of rounds differs")
            else:
                diffs.append("%s differs" % k)
    return diffs


def save_record(record: dict, path) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)


def load_record(path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)
