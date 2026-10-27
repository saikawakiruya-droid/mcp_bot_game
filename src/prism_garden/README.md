# prism_garden(ゲームエンジン)

プリズム・ガーデン(ルール v1.0、[docs/rules.md](../../docs/rules.md))のエンジン。Python 3.11 以上の標準ライブラリだけで動き、MCP も観戦画面も知らない。MCP サーバー・観戦画面・練習用ボットの対戦は、これを呼び出して作る。

- 確認した Python: 3.11・3.12・3.14(3.13 はこの PC に無く未確認)
- 正しさの基準: 試算 `experiments/sim_concepts_a/prism.py`(asymlock 版)。同じ seed・同じ手で同じ結果になることをテストで照合している(`tests/engine/`)

## 置き場所と読み込み

`src/` を `sys.path` に入れるか、`PYTHONPATH=src` で使う(パッケージのインストール設定はまだ無い)。

```python
from prism_garden import Match, Bot, play_match, play_pair, pair_result, replay, verify_record
```

## ファイル

| ファイル | 内容 |
|---|---|
| `core.py` | ルールの核(状態を持たない関数): 乱数 mulberry32、初期盤、光の追跡、得点、合法手、1ラウンドの解決、同点決着 |
| `moves.py` | 手の JSON と内部表現の変換、`MoveError` |
| `views.py` | 盤・光の図、鏡・水晶・ロックの一覧、光の経路、凡例 |
| `match.py` | `Match`(1試合の状態と進行、観測、preview、結果)、`RULES_SUMMARY`(英語のルールの要約) |
| `record.py` | 記録の JSON、記録からの再現と照合、保存・読み込み |
| `bots.py` | 練習用ボット(random・greedy・diff・look・look20) |
| `play.py` | ボット同士の1試合、2試合1組と組の勝敗 |

## 1試合の進め方(サーバーから使う形)

```python
m = Match(seed=1234)            # 既定は 15 ラウンド、3回続けて期限切れで不戦敗、両者がそろうと自動で解決、
                                # 一言は相手に見せない(share_comments=False)

obs = m.observation("red")      # プレイヤー視点の JSON(下記)
r = m.submit("red", {"action": "place", "cell": "A2", "mirror": "slash"})
# → {"ok": False, "round": 1, "error": {"code": "protected_cell", "message": "..."}}  手は消費しない。出し直せる
r = m.submit("red", {"action": "place", "cell": "E4", "mirror": "slash"}, comment="opening")
# → {"ok": True, "round": 1, "accepted": {...}, "resolved": False}
r = m.submit("blue", {"action": "flip", "cell": "C3"})
# → 両者がそろったので解決: {"ok": True, ..., "resolved": True, "result": {ラウンドの結果}}

m.resolve_round(expected_round=r)  # 期限切れのタイマー: 出されていない手を pass(状態 "timeout")として解決する。
                                   # そのラウンドが解決済み・終局後なら何もせず None(遅れて届いたタイマーは無視される)
m.forfeit("blue", "resigned")   # 切断・投了など。終局後なら何もせず False を返す
m.annotate_round(1, seconds={"red": 8.5, "blue": 3.0})  # 解決済みのラウンドにサーバーの情報を足す(記録の meta。照合しない)
m.finished, m.round, m.totals, m.result()
```

- `m.has_submitted(color)`: そのラウンドに手を出したか(サーバーの待ちの判定に使う)
- `m.validate(move)` / `m.is_legal(move)`: 状態を変えずに検証する。`validate` は `(内部の手, None)` か `(None, {"code","message"})`
- `m.legal_moves()`: 合法手の全一覧(JSON)。`m.legal_summary()` は短い形
- `m.preview(color, move, opponent_move=None)`: 状態を変えずにそのラウンドの結果を返す。相手の手を省略すると pass と仮定する
- `m.spectator_view()`: 観戦用の今の状態(未提出の手は見せない。誰が出したかだけ)
- `m.rules_summary()`: この試合の設定(ラウンド数・期限切れの不戦敗)を入れた英語のルールの要約
- `m.forfeit_info`: 不戦敗の内容(`loser`・`reason`・`round`、途中の投了なら `unresolved_round`)
- `resolve_round()` を `expected_round` なしで終局後に呼ぶと `MatchFinished`(`RuntimeError` の子)
- 観測・ラウンドの結果・記録は深いコピーで返す。書き換えても試合には影響しない(`m.history` は試合の中身そのものなので書き換えない)
- 信頼できない入力への備え: エラー文に入れる入力は短く切る。断られた手の記録は1ラウンド・1色20件まで(件数は `rejected_count`)。一言は 280 文字で、改行・制御文字を除く
- 待ち(`wait_for_round` など)・期限・トークンはサーバーの担当。エンジンはスレッドに対して安全ではないので、サーバー側で1試合ごとに排他する。期限切れのタイマーは `resolve_round(expected_round=...)` で呼ぶ

### 手の JSON

```json
{"action": "place", "cell": "E5", "mirror": "slash"}
{"action": "flip", "cell": "C3"}
{"action": "pass"}
```

`mirror` は `"slash"` / `"backslash"`(`"/"`・`"\\"`・`"L"` も可)。マス名の小文字も可。文字列 `"pass"` だけでもよい。

### 観測(`observation(color)`)の主な項目

| 項目 | 内容 |
|---|---|
| `you`, `opponent`, `round`, `max_rounds`, `rounds_left`, `finished`, `you_submitted_this_round` | 進行 |
| `timeouts_in_a_row`, `forfeit_after_timeouts_in_a_row` | 期限切れの連続回数(`{"you", "opponent"}`)と、何回続くと不戦敗か |
| `score`, `score_lead` | 合計点と、自分 − 相手 |
| `board`, `light` | 見出しつきの図(`"  A B C ..."`, `"1 . . / ..."`)。`\` は使わず `L`。`legend` に凡例 |
| `mirrors`, `crystals`, `locked_cells`, `protected_cells` | 座標の配列 |
| `beams` | 発射口ごとの光の経路 `{"port": "red_row5", "enters_at": "A5", "cells": [...], "end": "exit"/"crystal", "end_at": ...}` |
| `points_if_both_pass` | 今の盤のままの1ラウンドの得点 |
| `last_round` | 直前のラウンドの両者の手と状態(`applied`/`pass`/`crystal`/`same_flip`/`timeout`)、出来事、断られた回数、得点。相手の一言は `share_comments=True` のときだけ `opponent_comment: {"untrusted_text_from_opponent": ...}` として入る |
| `history` | これまでの手(`"place E4 slash"` の形)と得点 |
| `legal_moves` | `{"pass": true, "place_cells": [...], "place_mirrors": [...], "flip_cells": [...], "count": n}`(`include_legal_list=True` で全一覧 `all` も) |
| `result` | 終局後のみ |

大きさは JSON で約 3〜6 KB(手が進んで鏡と光の経路が増えると大きくなる)。

### ラウンドの結果(`history` の1件、記録の `rounds` の1件)

`round`, `moves`(両者の手)、`status`、`events`(水晶化・同時の裏返し)、`rejected`(断られた手と理由。1色20件まで)、`rejected_count`(断られた回数)、`comments`(観戦・記録用。既定では相手に見せない)、`gained`、`total`、`board`(9本の文字列、記号は `. / L #`)、`light`(`R B W . #`)、`mirrors`、`crystals`、`locked_next`(次のラウンドに裏返せない鏡)、`beams`、`lit`(`red_only`・`blue_only`・`both` のマスの一覧)、`points`。`annotate_round` で足した `meta` があればそれも。

### 結果(`result()`)

`{"winner": "red"/"blue"/"draw", "decided_by": "total"/"last_round"/"rounds_won"/"draw"/"forfeit", "score": {...}, "rounds_played": n}`。不戦敗なら `forfeit: {"loser", "reason", "round", ("unresolved_round")}` も入る。

## 記録と再現

```python
rec = m.to_record(players={"red": "alice-bot", "blue": "look"}, meta={"match_id": "..."})
save_record(rec, "match.json"); rec = load_record("match.json")
m2 = replay(rec)            # seed と受け付けた手の列から作り直す(断られた手は出し直さず記録の内容を写す)
verify_record(rec)          # 作り直した結果と記録の中身の食い違いの一覧(空なら一致)。players・meta・各ラウンドの meta は照合しない
```

記録の最上位の項目: `format`・`format_version`・`rules_version`・`seed`・`max_rounds`・`timeout_forfeit`・`share_comments`・`players`・`meta`・`legend`・`initial`・`rounds`・`forfeit`・`finished`・`result`。

記録には `initial`(初期盤の一式)と全ラウンドの結果が入り、観戦画面は記録だけで再生できる。15 ラウンドで約 40 KB。

## 練習用ボット

```python
bot = Bot("look", rng_seed=1)
move = bot.choose(m, "blue")          # JSON の手
g = play_match(seed=7, red="look", blue="diff")
p = play_pair(seed=7, a="look", b="diff")   # {"winner": "A"/"B"/"draw", "decided_by", "margin_a", "games_won", "games"}
pair_result(game1.result(), game2.result())  # 1試合目は A が赤、2試合目は A が青
```

| 名前 | 1手の時間(実測、Python 3.14) | 考え方 |
|---|---|---|
| `random` | 1 ms 未満 | 合法手から一様に |
| `greedy` | 約 2 ms | 相手は pass と仮定し、自分の得点が最大 |
| `diff` | 約 2 ms | 相手は pass と仮定し、自分 − 相手が最大 |
| `look` | 約 5 ms(最大 8 ms) | 両者の候補(diff の上位 10 手+pass)の差の表で、最悪の場合が最大の手 |
| `look20` | 約 9 ms(最大 14 ms) | look の候補を 20 手に |

ボットの乱数の種を同じにすると、試算のボットと同じ手を選ぶ(`play_match` の既定の種は試算と同じ 赤 `seed*7919+1`・青 `seed*7919+2`)。公開のサーバーでは、試合ごとに別の種を使うとよい(同じ種だと、同じ盤で毎回同じ手になる)。

## 英語のルールの要約

`m.rules_summary()` は MCP のツールの説明などに使える英語の要約。総ラウンド数・同じ鏡の同時の裏返し・ロックの「前のラウンド」・3回連続の期限切れで不戦敗を明記している。定数 `RULES_SUMMARY`(`{rounds}` を置き換える。不戦敗の文は含まない)も従来どおり使える。

```python
m.rules_summary()
RULES_SUMMARY.format(rounds=m.max_rounds)
```
