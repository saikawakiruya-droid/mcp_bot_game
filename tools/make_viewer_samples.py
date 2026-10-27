"""観戦画面の見本の記録と、観戦画面のテスト用の記録を作る。

使い方(リポジトリのルートで):
    python -B tools/make_viewer_samples.py

作るもの:
- src/prism_garden_server/static/samples/*.json   観戦画面で再生できる見本(エンジンの記録そのもの)
- src/prism_garden_server/static/samples/index.json  見本の一覧(一覧ページが読む)
- tests/viewer/fixtures/*.json                       テスト用(同時の place・同時の flip・期限切れ・
                                                     断られた手・一言・投了・途中の記録)

見本の盤は選び抜かない: seed は下の SAMPLES に固定で書いたもの(seed 11 は見本の比較で
「代表的な盤」とされたもの、ほかは 1・2・3)をそのまま使い、結果を見て選び直していない。
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.dont_write_bytecode = True

from prism_garden import Bot, Match, pair_result, play_match  # noqa: E402
from prism_garden.record import verify_record  # noqa: E402

SAMPLES_DIR = os.path.join(ROOT, "src", "prism_garden_server", "static", "samples")
FIXTURES_DIR = os.path.join(ROOT, "tests", "viewer", "fixtures")


def dump(obj, path):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")


def record_of(m, red, blue, meta):
    rec = m.to_record(players={"red": red, "blue": blue}, meta=meta)
    diffs = verify_record(rec)
    if diffs:
        raise SystemExit("record does not verify: %s" % diffs)
    return rec


# ---------------------------------------------------------------- 一言つきの試合
def mirror_sym(m):
    return "/" if m.get("mirror") == "slash" else "\\"


def scripted_comment(move, gained_self, gained_opp):
    """スクリプトが書く一言(LLM の一言の代わり。見本であることを meta.note に書く)。"""
    a = move.get("action")
    if a == "place":
        head = "%s に %s を置く。" % (move["cell"], mirror_sym(move))
    elif a == "flip":
        head = "%s を裏返す。" % move["cell"]
    else:
        return "様子見でパス。"
    if gained_self > gained_opp:
        tail = "この形なら +%d の見込み。" % gained_self
    elif gained_self < gained_opp:
        tail = "相手の光を少しでも削りたい。"
    else:
        tail = "五分の形を保つ。"
    return head + tail


def play_with_comments(seed, red, blue):
    """ボット同士の試合に、手の効果(相手 pass の仮定での preview)から作った一言を添える。"""
    bots = {"red": Bot(red, seed * 7919 + 1), "blue": Bot(blue, seed * 7919 + 2)}
    m = Match(seed)
    while not m.finished:
        for c in ("red", "blue"):
            mv = bots[c].choose(m, c)
            pv = m.preview(c, mv)
            other = "blue" if c == "red" else "red"
            cm = scripted_comment(pv["your_move"], pv["gained"][c], pv["gained"][other]) if pv.get("ok") else None
            res = m.submit(c, mv, comment=cm)
            if not res["ok"]:
                raise RuntimeError(res)
    return m


# ---------------------------------------------------------------- 見本
SAMPLES = [
    # (ファイル名, seed, 赤, 青, 説明)
    ("single_s1_look20_vs_look.json", 1, "look20", "look", "1試合だけの対戦(seed 1)"),
    ("single_s2_diff_vs_greedy.json", 2, "diff", "greedy", "1試合だけの対戦(seed 2)"),
]


def make_samples():
    os.makedirs(SAMPLES_DIR, exist_ok=True)
    index = []

    for fname, seed, red, blue, title in SAMPLES:
        m = play_match(seed, red, blue)
        rec = record_of(m, red, blue, {"sample": True, "title": title,
                                       "note": "練習用ボット同士の試合。盤は選び抜いていない"})
        dump(rec, os.path.join(SAMPLES_DIR, fname))
        index.append({"file": fname, "title": title, "players": rec["players"], "seed": seed,
                      "result": rec["result"]})

    # 2試合1組(seed 11: 見本の比較で「代表的な盤」とされた seed)
    seed, a, b = 11, "look", "diff"
    g1 = play_match(seed, a, b)
    g2 = play_match(seed, b, a)
    pr = pair_result(g1.result(), g2.result())
    f1, f2 = "pair_s11_g1.json", "pair_s11_g2.json"
    pid = "sample-s11-look-diff"
    pair1 = {"pair_id": pid, "index": 1, "of": 2, "a": a, "b": b,
             "games": [{"index": 1, "record": f1, "result": None}, {"index": 2, "record": f2, "result": None}],
             "result": None}
    pair2 = {"pair_id": pid, "index": 2, "of": 2, "a": a, "b": b,
             "games": [{"index": 1, "record": f1, "result": g1.result()},
                       {"index": 2, "record": f2, "result": g2.result()}],
             "result": pr}
    note = "練習用ボット同士の2試合1組。2試合目は色を入れ替える。盤は選び抜いていない"
    r1 = record_of(g1, a, b, {"sample": True, "title": "2試合1組の1試合目(seed 11)", "note": note, "pair": pair1})
    r2 = record_of(g2, b, a, {"sample": True, "title": "2試合1組の2試合目(seed 11)", "note": note, "pair": pair2})
    dump(r1, os.path.join(SAMPLES_DIR, f1))
    dump(r2, os.path.join(SAMPLES_DIR, f2))
    index.append({"file": f1, "title": r1["meta"]["title"], "players": r1["players"], "seed": seed,
                  "result": r1["result"]})
    index.append({"file": f2, "title": r2["meta"]["title"], "players": r2["players"], "seed": seed,
                  "result": r2["result"]})

    # 一言つき(seed 3)。一言はスクリプトが書いた仮の文
    m = play_with_comments(3, "look", "diff")
    rec = record_of(m, "look", "diff", {
        "sample": True, "title": "一言つきの試合(seed 3)",
        "note": "練習用ボット同士の試合。一言は LLM ではなく、見本を作るスクリプトが手の効果から書いた仮の文"})
    fname = "comments_s3_look_vs_diff.json"
    dump(rec, os.path.join(SAMPLES_DIR, fname))
    index.append({"file": fname, "title": rec["meta"]["title"], "players": rec["players"], "seed": 3,
                  "result": rec["result"]})

    dump({"samples": index}, os.path.join(SAMPLES_DIR, "index.json"))
    return index


# ---------------------------------------------------------------- テスト用
def make_fixtures():
    os.makedirs(FIXTURES_DIR, exist_ok=True)

    # 1) いろいろな出来事: 同時の place(水晶)、断られた手、一言(HTML の文字を含む)、同時の flip、
    #    期限切れ、pass。最後は期限切れ3回で不戦敗
    m = Match(5, auto_resolve=False)
    # R1: 両者 E4 に置く → 水晶
    m.submit("red", {"action": "place", "cell": "A2", "mirror": "slash"})  # 断られる(保護マス)
    m.submit("red", {"action": "place", "cell": "E4", "mirror": "slash"}, comment="<b>E4</b> & \"go\"")
    m.submit("blue", {"action": "place", "cell": "E4", "mirror": "backslash"}, comment="同じマス?")
    m.resolve_round()
    # R2: 赤 D2 に \、青 F8 に /
    m.submit("red", {"action": "place", "cell": "D2", "mirror": "backslash"})
    m.submit("blue", {"action": "place", "cell": "F8", "mirror": "slash"})
    m.resolve_round()
    # R3: 赤は D2 を裏返そうとしてロックで断られ、pass。青は期限切れ
    m.submit("red", {"action": "flip", "cell": "D2"})  # locked
    m.submit("red", {"action": "pass"})
    m.resolve_round()
    # R4: 両者が D2 を裏返す → same_flip
    m.submit("red", {"action": "flip", "cell": "D2"})
    m.submit("blue", {"action": "flip", "cell": "D2"})
    m.resolve_round()
    # R5〜R7: 青が3回続けて期限切れ → 不戦敗(R3 の期限切れは R4 で数え直し)
    for cell in ("C4", "C6", "G4"):
        if m.finished:
            break
        m.submit("red", {"action": "place", "cell": cell, "mirror": "slash"})
        m.resolve_round()
    rec = record_of(m, "alpha", "beta <script>", {"fixture": "events"})
    dump(rec, os.path.join(FIXTURES_DIR, "events.json"))

    # 2) 途中の記録(ライブの途中、6 ラウンドまで)
    m = Match(7)
    bots = {"red": Bot("look", 1), "blue": Bot("diff", 2)}
    for _ in range(6):
        for c in ("red", "blue"):
            m.submit(c, bots[c].choose(m, c))
    rec = m.to_record(players={"red": "look", "blue": "diff"}, meta={"fixture": "partial"})
    dump(rec, os.path.join(FIXTURES_DIR, "partial.json"))

    # 3) 投了(2 ラウンドの後に赤が投了)
    m = Match(9)
    for _ in range(2):
        for c in ("red", "blue"):
            m.submit(c, "pass")
    m.forfeit("red", "resigned")
    rec = record_of(m, "quitter", "stayer", {"fixture": "resigned"})
    dump(rec, os.path.join(FIXTURES_DIR, "resigned.json"))

    # 4) 終局した普通の試合(seed 11、look 対 diff)
    m = play_match(11, "look", "diff")
    dump(record_of(m, "look", "diff", {"fixture": "full"}), os.path.join(FIXTURES_DIR, "full.json"))


if __name__ == "__main__":
    idx = make_samples()
    make_fixtures()
    for s in idx:
        r = s["result"]
        print("%-36s %s %d-%d (%s)" % (s["file"], r["winner"], r["score"]["red"], r["score"]["blue"], r["decided_by"]))
