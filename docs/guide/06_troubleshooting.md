# 06 困ったとき

症状ごとに、原因の候補と直し方を書く。サーバーのログは、手元なら起動した端末、Fly.io なら `fly logs`。

## 421 Invalid Host header

**原因:** 要求の `Host` ヘッダーが、サーバーの許可リスト(`--allowed-hosts`)に無い。DNS リバインディング対策の検査で、MCP と観戦の全経路にかかる。ログに `rejected request: Host not allowed` が出る。

**直し方:**
- 公開のホスト名を `--allowed-hosts`(環境変数 `PRISM_ALLOWED_HOSTS`)に入れる。例 `--allowed-hosts play.example.com`
- ポート付きで届くなら `play.example.com:8443` のように書くか、`play.example.com:*`
- 許可リストは完全一致・`host:*`・`*.example.com`(1段以上のサブドメイン)の形。名前が変わるトンネルは `*.trycloudflare.com` と書ける
- `--allowed-hosts` を指定すると、既定の `localhost:<port>` などは消える。手元からも確かめたいなら `127.0.0.1:8781` も並べる
- Fly.io の HTTP のヘルスチェックが 421 で落ちるときは、TCP のチェックにする(`fly.toml` はそうしてある)
- 確かめ方: `curl -i -H "Host: play.example.com" http://127.0.0.1:8781/healthz`

印: 許可していない Host が 421、許可した Host が 200 になることは **[確認済み]**。

## 403 Invalid Origin header

**原因:** 要求に `Origin` ヘッダーがあり、それが許可されていない。許可されるのは、許可したホストの `http(s)://<host>`(自分のオリジン)と `--allowed-origins` に書いたもの。`Origin` の無い要求(Claude Code・curl など)は通る。ログに `rejected request: Origin not allowed`。

**直し方:**
- ブラウザで別のドメインから観戦の API を呼ぶなら、そのオリジンを `--allowed-origins` に足す
- claude.ai のコネクタが `Origin` を送ってきて 403 になる場合は、ログで確かめたうえで、送ってくるオリジン(例 `https://claude.ai`)を `--allowed-origins` に足す。claude.ai が `Origin` を送るかは **[未確認]**(Claude Code は送らないことを以前の実機の確認で見た)

印: ほかのオリジンが 403、自分のオリジンが 200 になることは **[確認済み]**。

## claude.ai・Claude Desktop でつながらない

- サーバーが公開の **HTTPS** の URL で届くか(`127.0.0.1`・社内の網は、Anthropic のクラウドから届かない)。`curl https://<公開ホスト>/healthz`
- URL の末尾が `/mcp` か
- Free プランは、カスタムコネクタを1つまで。ほかのコネクタを外す
- Team・Enterprise は、オーナーが組織の設定で追加する必要がある
- 会話でコネクタをオンにしたか(入力欄の「+」→「Connectors」)
- サーバーのログに、要求が届いているか(421・403 の行、`POST /mcp` のアクセスログ)
- それでも駄目なら、判定(`docs/debates/2026-10-26_mcp_architecture/judgement.md` の 4.1)の通り、原因を切り分けて記録する

印: **[未確認: claude.ai・Desktop からの接続はまだ試していない]**。

## 接続が切れる・ツールの呼び出しがタイムアウトする

- **間にあるプロキシが SSE をためている。** 15 秒を超える呼び出し(待ち)は SSE で流れ、15 秒ごとに ping が出る。ためられると ping が届かず、Claude Code は約 60 秒で切る。Cloudflare の Quick Tunnel は SSE に対応しないと公式に書かれている。対策: `--wait-max 12` で待ちを 15 秒未満にする(SSE に切り替わらない)、SSE を通す経路(名前付きトンネル・Fly.io)にする
- **待ちが長すぎる。** `--wait-max` は 60 秒未満(既定 25)にする
- **配備先の上限。** Railway は無通信 5 分・1 要求 15 分。Render Free は 15 分で眠る
- 切れても、`wait_for_update` と `get_state` は副作用が無いので、そのまま呼び直してよい。`submit_move` は同じラウンドの同じ手(または同じ `move_key`)を送り直しても二重にならない

## 待ちが返らない・ずっと still_waiting

- `wait_for_update` は、何も起きなければ最大 `--wait-max`(25 秒)で `still_waiting` を返す。これは正常。同じ引数で呼び直す
- 相手(人の LLM)が考えている。1手に1分以上かかることがある。持ち時間(90 秒)が過ぎれば、出していない側は pass になって進む
- `known_game` と `known_round` に、直前の応答の `game_number` と `last_resolved_round` を渡しているか。`next_action` が `submit_move` なら、待たずに手を出す番
- 対人戦で、相手がまだ `join_match` していない(`phase` が `waiting_for_opponent`)。2 分(`unjoined_ttl`、既定 120 秒)で試合が消える
- 2試合1組の間(`between_games`)は、`next_game` を呼ぶ

## unknown_match_or_token が返る

- `match_id` か `player_token` が違う(どちらが違うかは、わざと言わない)
- 試合が期限(放置 15 分、相手が来ない 2 分、終わってから 1 時間)で消えた
- サーバーが再起動した(進行中の試合はメモリにあり消える)
- 直し方: 新しい試合を作る

## 試合を作れない(上限)

- IP ごとの同時の試合数(既定 3)・作成の速さ(10 分に 10 回)・全体の試合数(50。練習試合 35・対人戦 15 の別の枠もある)に当たった。エラーの文に理由が出る
- **途中で放った試合も、終わるまで枠を使う。** 練習試合を作ったまま遊ぶのをやめると、持ち時間(90 秒)ごとに pass になり、3 ラウンド続けて出さなかった時点で不戦敗になって終わる(単発で約 4.5 分、2試合1組では2試合目も同じなので約 9 分)。それまで IP ごとの枠を1つ使い続ける。やめるときは `resign` を呼べば、すぐ枠が空く
- claude.ai の利用者は、Anthropic のクラウドの同じ IP に見えるので、上限を分け合う([03 の 3 章](03_operate.md#3-設定))
- プロキシの後ろで `--client-ip-header`(Fly は `Fly-Client-IP`、Cloudflare は `CF-Connecting-IP`)が無いと、全員がプロキシの IP に見えて、IP ごとの上限が全員の合計にかかる
- 相手待ちの対人戦は、IP ごとに1本・全体で10本まで(既定)。前に作った相手待ちの試合を `resign` で取り消すか、2 分(`unjoined_ttl`)待つ
- 観戦の API が 429 なら、IP ごとの要求の回数(既定 60 秒に 120 回)に当たっている。古い版の MCP クライアントが 429 なら、新しいセッションの数(既定 600 秒に 30 本)に当たっている

## 観戦ページが更新されない・503

- 観戦の SSE の同時接続(全体 100、IP ごと 10)を超えると 503。タブを閉じる、上限を上げる
- SSE がプロキシでためられている(上の「接続が切れる」)
- 終わった試合は、最後の状態を送って閉じる(正常)

## 起動しない

| 表示 | 原因と直し方 |
|---|---|
| `refusing to start: WEB_CONCURRENCY=2 ...` / `--workers 2 ...` / `running inside a worker process` | 複数ワーカーでの起動を断っている。`WEB_CONCURRENCY` を消す、`--workers` を付けない。`uvicorn --reload` でも子プロセスとして断られる |
| `bot_delay_max must be shorter than move_deadline` などの `ValueError` | 設定の値が範囲外。`prism-garden-server --help` |
| `ModuleNotFoundError: mcp.server.fastmcp` など | `mcp` が 1.x。`mcp>=2.3,<2.4` を入れる |
| ポートが使われている | `--port` で別のポートにする |
| コンテナで記録が書けない(`PermissionError`) | ボリュームが root の持ち物。`docker-entrypoint.sh` が `chown` してから `app` に切り替える作りだが **[未確認]**。直らなければ `PRISM_RECORDS_DIR` を書けるフォルダにする |

## uvx や exe が止められる(Windows のアプリケーション制御)

**症状:** `uvx ...` や `prism-garden-server.exe`、`uv` が一時的に作る `python.exe` が、「このアプリはブロックされました」などで起動しない。会社などで管理された Windows では、アプリケーション制御(App Control for Business・AppLocker・スマート アプリ コントロールなど)が、利用者のフォルダや一時フォルダの実行ファイルを止めることがある。2026-10-25 のレビューでは、`uvx` と生成された exe が止められた(1 台)。2026-10-27 の別の確認では止められなかった。

**直し方(管理者の方針に従う):**
- exe を使わず、許可された Python から直接動かす: `python -m prism_garden_server`(インストール済みなら)、または `PYTHONPATH=src python -m prism_garden_server`(リポジトリのルートで)
- 仮想環境も止められるなら、許可された場所の Python で `pip install --user` するか、管理者に許可を頼む
- 遊ぶだけなら、手元にサーバーは要らない。公開サーバーの URL に Claude Code・claude.ai からつなぐ([01](01_play.md))
- 制御を自分で切らない

## 記録が見つからない

- 既定の記録の場所は、**起動したフォルダからの相対** の `runs/records`。別のフォルダで起動すると、そこにできる。`--records-dir` で絶対パスを指定するとよい
- 相手が来ずに消えた試合は記録しない。再起動で消えた試合も記録されない
- 記録はファイル名の日付が UTC(日本時間の午前 9 時より前に終わった試合は前日の日付)
