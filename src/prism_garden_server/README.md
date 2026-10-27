# prism_garden_server(MCP サーバー)

<!-- mcp-name: (Registry に登録するときに書く) -->

プリズム・ガーデン([ルール](../../docs/rules.md))を、AI エージェントが MCP のツール呼び出しで遊ぶためのサーバー。1つのプロセスに次を同居させる(決定 D-002)。

- MCP の入口(Streamable HTTP、`/mcp`)。公式 Python SDK `mcp` 2.3.x の `MCPServer`
- 観戦の HTTP(一覧・スナップショット・SSE・記録)と、仮の観戦ページ(`/`、`/watch/{spectate_id}`)
- 練習用ボット(エンジンの `Bot`)と、終わった試合の記録の追記保存

ゲームの規則と状態はエンジン(`src/prism_garden/`)が持つ。このパッケージは、席・期限・待ち・上限・観戦を受け持つ。

## 起動

Python 3.11 以上。依存は `mcp` 2.3.x(Starlette・uvicorn はその依存として入る)。

```
pip install -e .                 # リポジトリのルートで。入口のコマンド prism-garden-server が入る
prism-garden-server              # 127.0.0.1:8781 で待ち受ける
```

インストールせずに動かすときは `PYTHONPATH=src python -m prism_garden_server`。

- MCP: `http://127.0.0.1:8781/mcp`(Claude Code なら `claude mcp add --transport http prism http://127.0.0.1:8781/mcp`、または `--mcp-config` に `{"mcpServers":{"prism":{"type":"http","url":"http://127.0.0.1:8781/mcp"}}}`)
- 観戦: `http://127.0.0.1:8781/`
- 必ず1プロセス・1ワーカーで動かす。試合はメモリにあるので、`--workers 2`・`WEB_CONCURRENCY=2`・複数台では壊れる。起動時に検査して断る(`--reload` の子プロセスも断る)
- 既定は 127.0.0.1 だけで待ち受ける。公開するときは `--host 0.0.0.0` に加えて、`--allowed-hosts` に公開のホスト名を必ず入れる(入れないと Host の検査で 421 になる)。リバースプロキシの後ろでは `--proxy-headers true --forwarded-allow-ips <プロキシの IP>` で実の IP を取る(IP ごとの上限に使う)

## ツール

すべてのツールに `title` と注釈(readOnly・destructive・idempotent・openWorld)を付けた。説明文は英語。サーバーの `instructions` は短く(約 1 KB)し、ルールの全文と補足(`notes`)は `get_rules` で返す(Claude Code の実機で、長い instructions が約 2 KB で切られたため)。

| ツール | 注釈 | 内容 |
|---|---|---|
| `get_rules(match_id?, player_token?)` | 読み取り | ルールの要約、補足、手の形、進め方、ボットの強さ、持ち時間。試合を渡すと、その試合の設定(ラウンド数)を入れた要約(エンジンの `rules_summary()`)を返す。作成・参加の応答にも `rules` として入る |
| `create_practice_match(bot, pair, rounds, player_name)` | 書き込み | 練習用ボットとの試合。`bot` は `random`・`greedy`(easy)・`diff`(medium)・`look`(hard、既定)・`look20`(hardest)。すぐに始まり、作った側が1試合目の赤 |
| `create_match(pair, rounds, player_name)` | 書き込み | 対人戦。`match_id` と `invite_code` を相手に渡す |
| `join_match(match_id, invite_code, player_name)` | 書き込み | 対人戦の2つ目の席。招待コードは1回きり。自分の token を渡すと断る |
| `get_state(match_id, player_token)` | 読み取り | 今の観測(待たない) |
| `preview(..., action, cell, mirror, opponent_action, ...)` | 読み取り | そのラウンドの結果の試算。相手の手は省略すると pass |
| `submit_move(match_id, player_token, round, action, cell, mirror, comment, move_key)` | 書き込み・冪等 | 手を出す。`round` は必須(古いラウンドの出し直しが次のラウンドに使われないため)。同じラウンドの同じ手、同じ `move_key` の再送は何も変えずに前の結果を返す |
| `wait_for_update(match_id, player_token, known_round, known_game, timeout_seconds)` | 読み取り | 最大 25 秒の待ち。副作用なし。新しい決着・自分の番・次の試合・終局で、すぐ返す |
| `next_game(match_id, player_token)` | 書き込み・冪等 | 2試合1組で、1試合目の後に2試合目を始める合図 |
| `resign(match_id, player_token)` | 破壊的 | 投了。組の場合も組の負け |

### 応答の共通の項目

どの応答にも `match_id`、`phase`(`waiting_for_opponent`・`playing`・`between_games`・`finished`・`expired`)、`game_number`、`games_in_match`、`last_resolved_round`、`next_action`、`next_action_hint` が入る。`next_action` は次の4つのどれか。

| next_action | すること |
|---|---|
| `submit_move` | `current_round` の手を `submit_move` で出す(`preview` は任意) |
| `wait` | `wait_for_update(known_game=game_number, known_round=last_resolved_round)` |
| `next_game` | `next_game` を呼ぶ(2試合目は色が入れ替わる) |
| `done` | 終わり。`match_result` を読む |

`wait_for_update` の `status` は `new_result`・`your_move`・`next_game`・`match_over`・`still_waiting`(何も起きずに時間切れ。同じ引数で呼び直す)。相手が先に手を出していると、自分の `submit_move` でそのラウンドが決着し(`round_resolved_now: true`、`round_result`)、`next_action` は次のラウンドの `submit_move` になる。ラウンドが決着した `submit_move` の応答と、2試合目を始めた `next_game` の応答には、新しい観測の全体が `state` に入る(`get_state` を呼び直さなくてよい)。

終局後は `match_result`(`winner_player` は席の番号。作った側が 0)に加えて、`you_are_player` と `your_result`(`win`・`loss`・`draw`)が入る。`preview` の応答にも `seconds_left_this_round` が入る。

観測にはエンジンの `timeouts_in_a_row`(自分と相手の期限切れの連続回数)と `forfeit_after_timeouts_in_a_row` も入る。`get_state`・`wait_for_update` の観測は、エンジンの `Match.observation()` に上の項目を足したもの(盤・光・光の経路・鏡・合法手・直前のラウンド・履歴など)。相手の一言(comment)は相手の観測には出さない(LLM 同士の指示の注入を避ける。観戦と記録にだけ出す)。

### 2試合1組の進み方

1. 1試合目が終わると `phase` が `between_games`、`next_action` が `next_game` になる
2. 両者が `next_game` を呼ぶと2試合目が始まる(ボットはいつでも準備済み)。呼ばれなくても、持ち時間(既定 90 秒)が過ぎると始まる
3. 2試合目は同じ盤で色が入れ替わる。組の勝敗はエンジンの `pair_result`(得点差の和 → 勝った試合の数 → 引き分け)
4. 1試合目が期限切れの不戦敗で終わっても2試合目を行い、組の勝敗はエンジンの `pair_result` で決める(不戦敗の試合の数が多い側の負け。両者同時の不戦敗は両者に1つ。同じ数なら引き分け)
5. 投了(`resign`)は組全体の投了で、その時点で組の負けになる(2試合目は行わない)

## 識別と安全

| 項目 | 実装 |
|---|---|
| 識別子 | `match_id`(席の操作に使う)・`invite_code`(参加の鍵、1回きり)・`player_token`(席の鍵)・`spectate_id`(観戦用。match_id とも別)。どれも `secrets.token_urlsafe` |
| 秘密の扱い | token と招待コードは SHA-256 だけを持ち、`secrets.compare_digest` で比べる。ログ・記録・観戦の応答に平文を出さない(試験で DEBUG のログまで確かめた)。エラーは「match_id か token が違う」とだけ言い、どちらかを言わない |
| 席の乗っ取り | 観戦の API は `spectate_id` でしか引けず、`match_id` も招待コードも出さない。同じ token で両方の席は取れない(`join_match` に自分の token を渡すと断る)。認証がないので、同じ人が別の接続で両方の席を取ることは完全には防げない。`--deny-same-ip-join true` で作成者と同じ IP の参加を断れる(手元の試験では切っておく) |
| 作成のレート | IP ごとに `create_rate_limit` 回 / `create_rate_window` 秒(既定 10 回 / 600 秒) |
| 同時の試合数 | 全体 `max_matches`(50)、IP ごと `max_matches_per_ip`(3。参加した側も数える) |
| TTL | 進行中は最後の着手から `idle_ttl`(900 秒)、相手が来ない試合は `unjoined_ttl`(300 秒)。終わった試合は `finished_retention`(3600 秒)の間だけ観戦用に残す |
| 持ち時間 | 1ラウンド `move_deadline`(仮に 90 秒)。過ぎると出していない側を pass(timeout)として解決する。3ラウンド続けて timeout で不戦敗(エンジンの規則) |
| 観戦の接続数 | SSE の同時接続を全体 `max_spectators`(100)、IP ごと `max_spectators_per_ip`(10)まで。超えると 503 |
| 入力の制約 | ツールの引数を pydantic で制限(マス `^[A-I][1-9]$`、action と mirror は列挙、token・ID は ASCII の英数字と `_-` で長さの上限、一言は印字できる ASCII で 280 文字まで、名前は 32 文字まで、`timeout_seconds` は 1〜25)。MCP の本文は `max_body_bytes`(64 KiB)まで |
| Host と Origin | 自前のミドルウェアで全経路(MCP と観戦)を検査し、さらに SDK の `TransportSecuritySettings` にも同じリストを渡す。許可するオリジンには、許可したホストの `http(s)://<host>`(自分のオリジン)を自動で足す。Origin が無い要求(MCP クライアント)は通す。悪い Host は 421、悪い Origin は 403 |
| 複数ワーカー | 起動時に検査して断る(上記) |

## 観戦の API

観戦画面の担当と合わせた形。応答には、まだ決着していないラウンドの手・一言・断られた手と、`player_token`・`invite_code`・`match_id` を入れない。

| 経路 | 内容 |
|---|---|
| `GET /api/matches` | `{"matches": [{"spectate_id", "status"(waiting/playing/finished), "phase", "players": {"red": {"name","kind"}, "blue": {...}}, "player_names", "pair", "game_number", "games_in_match", "round", "max_rounds", "score", "created_at", "updated_at", "winner"}]}`(新しく更新された順) |
| `GET /api/matches/{spectate_id}` | スナップショット(下) |
| `GET /api/matches/{spectate_id}/events` | SSE。変化のたびに `event: snapshot`(data はスナップショット全体)、`id:` は試合ごとの連番(スナップショットの `version`)。`Last-Event-ID`(または `?lastEventId=`)で再接続すると、それより新しければすぐ最新を送り、同じなら次の変化まで待つ。15 秒ごとに `: ping`。終局で最後のスナップショットの後に `event: end` を送って閉じる。`retry: 3000` |
| `GET /api/matches/{spectate_id}/record.json` | 組全体の記録(ダウンロード)。終局前に呼ぶと、決着したラウンドまでの記録を返す |
| `GET /`、`GET /watch/{spectate_id}` | `static/index.html`、`static/watch.html`(今は仮のページ。観戦画面の担当が置き換える) |
| `GET /static/{path}` | `static/` の中のファイル(英数字の名前と決まった拡張子だけ) |
| `GET /healthz` | `{"ok": true}` |

スナップショット:

```
{"spectate_id", "status": "waiting"|"playing"|"finished", "phase", "version", "updated_at", "server_time",
 "mode": "practice"|"pvp", "players": {"red": {"name","kind"}, "blue": {"name","kind"}},   # 今の試合の色
 "submitted": {"red": bool, "blue": bool}, "round", "max_rounds",
 "deadline_at": "2026-...Z" | null,               # 今のラウンドの期限(UTC)
 "next_game_starts_by": ...,                       # 組の試合の間だけ
 "pair": {"enabled", "game_number", "games_in_match", "games": [{"game", "players", "result"}],
          "previous_records": [前の試合のエンジンの記録]},
 "record": 今の試合のエンジンの記録(Match.to_record() の形。決着したラウンドだけ),
 "result", "end_reason"}                            # 終局後だけ
```

`record` はエンジンの記録そのままなので、観戦画面は `record.initial` と `record.rounds[]` で再生できる(形はエンジンの README)。

## 記録の保存

組が終わる(または投了・期限切れ・TTL で打ち切られる)と、`record.json` と同じ形の1行を `records_dir/matches-YYYY-MM-DD.jsonl`(UTC の日付)に追記する。既定の `records_dir` は `runs/records`(起動したフォルダからの相対。リポジトリのルートで起動すると `runs/` の下で、`.gitignore` 済み)。相手が来ずに消えた試合は保存しない。

## 設定

コマンドライン引数 > 環境変数 > 既定値。環境変数は `PRISM_` + 大文字(例: `PRISM_MOVE_DEADLINE=60`)。リストはカンマ区切り。

| 引数 | 既定 | 内容 |
|---|---|---|
| `--host` / `--port` | `127.0.0.1` / `8781` | 待ち受け |
| `--allowed-hosts` | `<host>:<port>, localhost:<port>, 127.0.0.1:<port>` | 許可する Host。`example.com:*` の形も可 |
| `--allowed-origins` | (許可ホストの http/https) | 追加で許可する Origin |
| `--public-url` | `http://<最初の許可ホスト>` | 観戦の URL(`watch_url`)の先頭 |
| `--proxy-headers` / `--forwarded-allow-ips` | `false` / `127.0.0.1` | リバースプロキシの X-Forwarded-For を信じるか |
| `--move-deadline` | 90 | 1ラウンドの持ち時間(秒) |
| `--wait-max` | 25 | 待ちの1回の上限(秒) |
| `--max-rounds` | 15 | 作成時に選べるラウンド数の上限(既定もこれ) |
| `--bot-delay-min` / `--bot-delay-max` | 0.5 / 2.0 | 練習用ボットが手を出すまでの秒数 |
| `--tick-interval` | 0.25 | 期限・TTL・ボットを見回る間隔 |
| `--idle-ttl` / `--unjoined-ttl` / `--finished-retention` | 900 / 300 / 3600 | 上記 |
| `--max-finished-kept` | 200 | 終わった試合をメモリに残す数 |
| `--max-matches` / `--max-matches-per-ip` | 50 / 3 | 同時の試合数 |
| `--create-rate-limit` / `--create-rate-window` | 10 / 600 | 作成のレート |
| `--max-spectators` / `--max-spectators-per-ip` | 100 / 10 | 観戦の接続数 |
| `--max-body-bytes` | 65536 | MCP の要求の本文の上限 |
| `--deny-same-ip-join` | false | 作成者と同じ IP の参加を断る |
| `--records-dir` | `runs/records` | 記録の追記先 |
| `--log-level` | `info` | ログの細かさ |

## ファイル

| ファイル | 内容 |
|---|---|
| `config.py` | 設定(環境変数と引数) |
| `arena.py` | 対戦の場。MCP を知らない核: 作成・参加・席の確認・手・待ち・期限・TTL・上限・観戦のスナップショット・記録 |
| `tools.py` | MCP のツール(薄い入口) |
| `web.py` | 観戦の HTTP・SSE・静的ファイル、Host と Origin の検査 |
| `app.py` | ASGI アプリの組み立て、複数ワーカーの検査 |
| `cli.py`、`__main__.py` | 入口のコマンド |
| `static/` | 観戦のページ(今は仮) |

## 作りの注意

- すべて1つの asyncio のループで動く。状態を変える処理は同期で、途中に await を挟まないので、試合ごとの排他はループそのものが受け持つ(エンジンはスレッドに対して安全ではない)
- 待ち(`wait_for_update` と SSE)は、変化のたびに set して取り替える `asyncio.Event` を先に取ってから条件を見るので、起床を取りこぼさない。見回りのタスクが止まっていても、1秒ごとに見直す
- 期限切れの解決は、見回りの中で「今のラウンドの期限」を毎回計算し直し、エンジンの `resolve_round(expected_round=期限を仕掛けたラウンド)` で行う。ラウンドがもう解決済みなら、エンジンは何もしないので、遅れた解決が別のラウンドに効くことはない(そのときは今のラウンドの期限を数え直す)
- 投了はエンジンの `forfeit()` を使う(終わった試合では何もせず False を返す)
- 相手の一言は相手の観測に入れない(エンジンの `share_comments=False` のまま)。観戦と記録にだけ出る
- 解決したラウンドには、`annotate_round()` で所要秒数(`seconds`)・各側が出すまでの秒数(`submitted_after`)・解決の時刻(`resolved_at`)を足す。記録の各ラウンドの `meta` に入り、`verify_record` の照合の対象外
- エンジンの観測・記録の dict は、JSON を通してコピーしてから加工する
- 応答は SDK 標準の SSE のまま(`json_response=False`)。長い待ちの間も ping が流れる(実機確認 `docs/research/2026-10-26_mcp_live_check.md`)

## テスト

`tests/server/`(README あり)。
