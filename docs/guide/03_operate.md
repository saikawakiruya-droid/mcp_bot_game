# 03 公開・運営する人向け

サーバーをインターネットに出し、運営する手順。先に [02 手元で動かす](02_local.md) を済ませておく。公開の前に [05 公開前の点検](05_prepublish_check.md) を必ず行う。

この章の手順は、**どれもまだ実際には行っていない**(インターネットへの公開は依頼者が判断するため)。手元で確かめられた部分だけ **[確認済み]** と書いた。

## 0 前提: このサーバーの性質

| 性質 | 運営への影響 |
|---|---|
| 試合はプロセスのメモリにある | **1プロセス・1ワーカー・1台** で動かす。`--workers 2`・`WEB_CONCURRENCY=2` は起動時に断られる。複数台にすると、試合が台ごとに分かれて壊れる(台の数はサーバーが検査できないので、運営者が守る) |
| 再起動で進行中の試合が消える | 配備(デプロイ)も再起動になる。5 章 |
| 認証がない | 誰でも試合を作れる。量の上限と期限で守る。4 章 |
| 応答は SSE で流れることがある | 15 秒を超えるツールの呼び出し(待ち)と観戦の配信は、SSE(`text/event-stream`)で流れる。間に入るプロキシが SSE をためないことが要る |
| 必要な資源 | 試合 50 件が上限の既定。256MB で足りるかは **[未確認: 測っていない]** |

## 1 手元の PC からトンネルで一時的に公開する

目的: claude.ai のカスタムコネクタや Claude Desktop は、Anthropic のクラウドからサーバーにつなぐので、`127.0.0.1` では試せない。配備の前に、手元の PC を HTTPS の URL で一時的に外へ出して、つながるかを確かめる(判定 4.2 の 1・2)。**試し終わったら、すぐにトンネルを止める。**

### 1.1 方法の選び方

| 方法 | 必要なもの | 注意 |
|---|---|---|
| Cloudflare の Quick Tunnel(`trycloudflare.com`) | `cloudflared` だけ(アカウント不要) | **SSE に対応しない**と公式に書かれている(2026-09-30 更新の文書)。長い待ちと観戦のライブが動かない見込み。同時 200 要求まで。URL は毎回変わる。稼働の保証なし |
| Cloudflare の名前付きトンネル | Cloudflare のアカウントと、Cloudflare に載せた自分のドメイン | Quick Tunnel の制限がない。手順が少し長い |
| そのほか(ngrok など) | 各サービスのアカウント | この手順書では調べていない |

**勧め:** 自分のドメインがあれば名前付きトンネル。無ければ Quick Tunnel で、待ちを短くして(下の `--wait-max 12`)「つながるか」だけを確かめ、観戦のライブとロングポーリングの確認は Fly.io に配備してから行う。

### 1.2 Quick Tunnel の手順

1. `cloudflared` を入れる(Cloudflare の公式の配布物から)
2. サーバーより先にトンネルを張り、URL を知る:
   ```
   cloudflared tunnel --url http://127.0.0.1:8781
   ```
   表示される `https://<ランダムな名前>.trycloudflare.com` を控える
3. 別の端末で、そのホスト名を許可してサーバーを起動する(`<名前>` は 2 の URL のもの):
   ```
   prism-garden-server --allowed-hosts <名前>.trycloudflare.com,127.0.0.1:8781 --public-url https://<名前>.trycloudflare.com --client-ip-header CF-Connecting-IP --wait-max 12
   ```
   - `--allowed-hosts`: これが無いと、トンネル経由の要求はすべて 421(Host の検査)になる。許可リストは完全一致・`host:*`(ポートは任意)・`*.example.com`(1段以上のサブドメイン)の形。Quick Tunnel は起動のたびに名前が変わるので、`*.trycloudflare.com` と書けば書き直しは要らない(ただし、ほかの人の Quick Tunnel の名前も通る。Host の検査は DNS リバインディング対策で、名前が分かっても席は取れないので、手元の確認では許容できる)
   - `--client-ip-header CF-Connecting-IP`: 利用者の IP を、Cloudflare が付ける `CF-Connecting-IP` から取る(Cloudflare が上書きするので利用者は偽れない)。`cloudflared` は同じ PC(127.0.0.1)からつなぐので、直接の接続元は全員 127.0.0.1 に見える。これで IP ごとの上限が利用者ごとに効く見込み **[未確認: トンネルを張っていない]**。`X-Forwarded-For` は使わない(左端は利用者が偽れる。サーバーは `--forwarded-allow-ips '*'` を起動時に断る)
   - `--wait-max 12`: 待ちを 15 秒未満にして、応答が SSE に切り替わらないようにする(Quick Tunnel が SSE に対応しないため)
4. 外から確かめる: `https://<名前>.trycloudflare.com/healthz` が `{"ok":true}`
5. つなぐ: claude.ai・Desktop・Claude Code に `https://<名前>.trycloudflare.com/mcp` を入れる([01](01_play.md))
6. 終わったら、`cloudflared` とサーバーを Ctrl+C で止める。claude.ai のコネクタも消しておく

印: 3 の起動の形(許可ホストを公開のホスト名にし、`--public-url` を https にする)は、127.0.0.1:8783 で Host ヘッダーを差し替えて **[確認済み]**(許可したホストは 200、許可していない `localhost:8783` は 421、自分のオリジン `https://<ホスト>` の Origin は 200、ほかの Origin は 403、`watch_url` が `https://<ホスト>/watch/...` になる)。トンネルそのものは **[未確認: インターネットに公開しないと決めていたため張っていない]**。`cloudflared` が元の Host をそのまま渡すかも **[未確認]**(421 になったら [06](06_troubleshooting.md#421-invalid-host-header))。

### 1.3 名前付きトンネルの手順(自分のドメインがあるとき)

Cloudflare の文書(2026-10-13 更新)の手順。`play.example.com` を自分のサブドメインに置き換える。

```
cloudflared tunnel login
cloudflared tunnel create prism-garden
cloudflared tunnel route dns prism-garden play.example.com
```

`~/.cloudflared/config.yml`:

```yaml
tunnel: <トンネルの UUID>
credentials-file: <create で作られた <UUID>.json の場所>
ingress:
  - hostname: play.example.com
    service: http://127.0.0.1:8781
  - service: http_status:404
```

```
prism-garden-server --allowed-hosts play.example.com,127.0.0.1:8781 --public-url https://play.example.com --client-ip-header CF-Connecting-IP
cloudflared tunnel run prism-garden
```

印: **[資料で確認]**(コマンドは Cloudflare の「Create a locally-managed tunnel」2026-10-13 更新。`ingress` の書き方は同じ文書群の設定ファイルの頁による)。**[未確認: 実行していない。SSE がためられずに届くかも未確認]**

### 1.4 トンネルで確かめること(判定 4.2 の 1・2)

- [ ] claude.ai のカスタムコネクタでつながるか。ツールの一覧が出るか
- [ ] claude.ai が `Origin` ヘッダーを送るか(送ってきて 403 になるなら、サーバーのログに `rejected request: Origin not allowed` が出る。[06](06_troubleshooting.md#403-invalid-origin-header))
- [ ] ツールを呼ぶたびに承認が出るか
- [ ] 練習試合を最後まで遊べるか
- [ ] Claude Desktop のコネクタでも同じか
- [ ] 確かめたことを `docs/research/` に記録する

## 2 Fly.io に1台で配備する

判定(D-002)で公開の本命にした配備先。1台に固定でき、止めなければメモリの試合が消えない。

### 2.1 費用と前提

- 最小の `shared-cpu-1x`・256MB で月 約 2.19 USD、ボリュームを足して約 2.4 USD(2026-10-25 時点の調査。`docs/research/2026-10-25_research_mcp_publishing.md`)。新しい組織に無料枠はない。**[資料で確認(2026-10-25 の調査)。この手順書では読み直していない]**
- クレジットカードの登録が要る
- `flyctl`(`fly` コマンド)を入れ、`fly auth login`

### 2.2 リポジトリのファイル

| ファイル | 中身 |
|---|---|
| `Dockerfile` | `python:3.14-slim` に `pip install .`。サーバーは非 root の利用者 `app` で動く。設定は環境変数 `PRISM_*`(既定: `0.0.0.0:8080`、記録は `/data/records`)。1ワーカー |
| `docker-entrypoint.sh` | root で起動して、記録のフォルダ(ボリュームは root の持ち物で作られることが多い)を `app` が書けるようにしてから、`setpriv` で `app` に切り替えてサーバーを起動する |
| `.dockerignore` | `.git`・`docs`・`tests`・`runs` などを入れない(記録や個人の情報を像に入れない) |
| `fly.toml` | 1台、`auto_stop_machines = "off"`、`min_machines_running = 1`、HTTPS への転送、TCP のヘルスチェック、ボリューム `/data`、256MB |

印: Dockerfile は **[未確認: この PC で Docker のデーモンが動いていない(Docker Desktop が起動していない)ため、ビルドも起動もしていない]**。`setpriv` が `python:3.14-slim` に入っていること(Debian の util-linux)も **[未確認]**。`fly.toml` は TOML として読めることだけ **[確認済み]**、キーの名前と値は Fly の設定の文書(docs.fly.io/reference/configuration、2026-10-27 に閲覧)で **[資料で確認]**。

### 2.3 手順

1. `fly.toml` の `REPLACE-ME-prism-garden`(5 か所。先頭の説明の2行を含む)を、自分のアプリ名に置き換える。アプリ名は `<アプリ名>.fly.dev` になる。地域 `primary_region` も選ぶ(`nrt` は東京)
2. アプリを作る(`fly launch` は `fly.toml` を書き換えるので使わない):
   ```
   fly apps create <アプリ名>
   ```
3. 記録のボリュームを作る(1GB):
   ```
   fly volumes create prism_records --size 1 --region nrt
   ```
4. 配備する。**必ず1台**:
   ```
   fly deploy --ha=false
   ```
5. 確かめる:
   ```
   fly status                 # マシンが 1 台で started
   fly scale show             # count が 1
   curl https://<アプリ名>.fly.dev/healthz
   ```
6. 観戦の一覧 `https://<アプリ名>.fly.dev/` を開き、[01](01_play.md) の手順で `https://<アプリ名>.fly.dev/mcp` につなぐ

印: **[未確認: Fly.io のアカウントを使わないと決めていたため、どのコマンドも実行していない]**。`fly deploy --ha=false` で1台になること、ボリュームのあるアプリで2台目が作られないことは、配備のときに 5 で必ず確かめる。

### 2.4 Fly.io で気をつけること

- **ヘルスチェックは TCP にした。** Fly の HTTP のチェックは、アプリの内部の網から届き、Host がどうなるかが文書に書かれていない。公開のホスト名でない Host だと、このサーバーは 421 を返してチェックが落ちる。HTTP のチェック(`/healthz`)にしたいときは、`[http_service.checks.headers]` で `Host = "<アプリ名>.fly.dev"` を付ける案があるが **[未確認]**
- **利用者の IP。** Fly のプロキシは `Fly-Client-IP` を付ける(利用者が送った同じ名前のヘッダーはプロキシが上書きする)。`fly.toml` では `PRISM_CLIENT_IP_HEADER=Fly-Client-IP` にして、サーバーはこのヘッダーだけを読む。`X-Forwarded-For` は読まない(`PRISM_PROXY_HEADERS` は `false` のまま)。`X-Forwarded-For` の左端は利用者が偽れるので、サーバーは `PRISM_FORWARDED_ALLOW_IPS=*` を起動時に断る。Fly の機械にはプロキシを通らずには届かない前提 **[未確認: 配備していない。配備したら、偽の `Fly-Client-IP` を付けた要求で上限が外れないことを確かめる]**
- **無通信での切断。** 2023 年に Fly が TCP の無通信の制限を撤廃したと告知している(レビュー 2.3)。このサーバーは待ちを 25 秒で返し、SSE では 15 秒ごとに ping を送るので、影響しない見込み **[未確認]**
- **SSE がためられずに届くか** は、配備して観戦のライブで確かめる **[未確認]**

### 2.5 代わりの配備先

| 配備先 | Fly.io との違い | このサーバーで変えること |
|---|---|---|
| Railway(Hobby、月 5 USD) | データが流れていれば 1 要求 最大 15 分、無通信 5 分で切断、要求の間 60 秒のアイドル(公式、2026-10-25 のレビューで確認)。待ちは 25 秒・ping は 15 秒なので収まる見込み。台数は 1 に固定する | サーバーは Railway が渡す `PORT` を読む(`PRISM_PORT` があればそちらが優先)。`PRISM_HOST=0.0.0.0` と、`PRISM_ALLOWED_HOSTS` を Railway のドメインにする。利用者の IP のヘッダーは Railway の文書で確かめてから `PRISM_CLIENT_IP_HEADER` に入れる **[未確認]**。記録を残すならボリュームを付ける |
| Render(Free) | 15 分アクセスが無いと眠り、復帰に約 1 分。いつでも再起動されうる。**眠ると進行中の試合が消える** のでデモ専用。ディスクは消える | サーバーは Render が渡す `PORT`(既定 10000)を読む。`PRISM_HOST=0.0.0.0`、`PRISM_ALLOWED_HOSTS` を `<名前>.onrender.com` に。SSE がためられないかは公式に記載なし |
| Google Cloud Run | 最大1台を保証できず、無料枠は最小0台のときだけで、メモリの状態と両立しない(レビュー 2.3) | 第一にしない。状態を外(Redis など)に出す段階で再検討 |

印: 数値は 2026-10-25 の調査とレビューのまま **[資料で確認(2026-10-25)。この手順書では読み直していない]**。どれも **[未確認: 配備していない]**。

## 3 設定

優先順位は「コマンドラインの引数 > 環境変数 > 既定値」。環境変数は `PRISM_` + 大文字(例 `--move-deadline 60` = `PRISM_MOVE_DEADLINE=60`)。リストはカンマ区切り。全項目は `src/prism_garden_server/README.md` の「設定」と `prism-garden-server --help`。

公開で触る項目:

| 項目(引数 / 環境変数) | 既定 | 公開のときの値 |
|---|---|---|
| `--host` / `PRISM_HOST` | `127.0.0.1` | コンテナでは `0.0.0.0`(Dockerfile で設定済み)。トンネルなら `127.0.0.1` のまま |
| `--port` / `PRISM_PORT` | `8781` | 配備先が決めるポート(Fly は `fly.toml` の `internal_port` = 8080)。`PRISM_PORT` が無く `PORT` があれば `PORT` を使う(Render・Railway) |
| `--allowed-hosts` / `PRISM_ALLOWED_HOSTS` | `<host>:<port>`・`localhost:<port>`・`127.0.0.1:<port>` | **公開のホスト名を必ず入れる**(例 `play.example.com`)。入れないと 421。複数のドメインならカンマで並べる。ポートが付いて届くなら `play.example.com:*`。サブドメインをまとめて許すなら `*.example.com`(`example.com` 自身は含まない。Origin も `https://*.example.com` を自動で許す)。`*.com` のように `*.` の後ろのラベルが1つだけの指定は、広すぎるので起動時に断る |
| `--allowed-origins` / `PRISM_ALLOWED_ORIGINS` | 許可ホストの `http(s)://` を自動で足す | 通常は空でよい。ブラウザの別のサイト(例えば別ドメインの観戦画面)から呼ばせるときだけ足す |
| `--public-url` / `PRISM_PUBLIC_URL` | `http://<最初の許可ホスト>` | `https://play.example.com`(`watch_url` が https になる) |
| `--client-ip-header` / `PRISM_CLIENT_IP_HEADER` | 空(直接の接続元) | **プロキシの後ろでは必ず入れる。** プロキシが上書きするヘッダーの名前: Fly は `Fly-Client-IP`、Cloudflare(トンネルを含む)は `CF-Connecting-IP`。入れないと、全員がプロキシの IP に見え、IP ごとの上限が全員の合計にかかる。同じヘッダーが複数ある・カンマ区切りのときは、最後の値(プロキシが足した値)を使う。`X-Forwarded-For`・`Forwarded`・`X-Real-IP` は利用者が書けるので、指定すると起動時に断る |
| `--proxy-headers` / `PRISM_PROXY_HEADERS` | `false` | 通常は `false` のまま(上の `--client-ip-header` を使う)。uvicorn に `X-Forwarded-For` を解釈させるときだけ `true` |
| `--forwarded-allow-ips` / `PRISM_FORWARDED_ALLOW_IPS` | `127.0.0.1` | `--proxy-headers true` のときに信じるプロキシの IP。`*` と `0.0.0.0/0`・`::/0` は起動時に断る(左端は利用者が偽れる) |
| `--move-deadline` | 90 秒 | 1ラウンドの持ち時間 |
| `--wait-max` | 25 秒 | 待ちの1回の上限。60 秒未満にする(Claude Code が最初のバイトを 60 秒待つため)。SSE を通さない経路では 12 |
| `--max-matches` / `--max-matches-per-ip` | 50 / 3 | 同時に進む試合の数(全体 / IP ごと)。IPv6 は `--ipv6-prefix`(既定 56。家庭の回線は /56 か /48 を持つことが多い)の範囲ごとに数える |
| `--max-practice-matches` / `--max-pvp-matches` | 35 / 15 | 練習試合と対人戦(相手待ちを含む)の全体の枠を分ける。片方を埋められても、もう片方は作れる |
| `--max-waiting-matches` / `--max-waiting-per-ip` | 10 / 1 | 相手待ちの対人戦の数(全体 / IP ごと)。練習試合の枠は食わない |
| `--create-rate-limit` / `--create-rate-window` | 10 回 / 600 秒 | IP ごとの作成の速さ |
| `--idle-ttl` / `--unjoined-ttl` / `--finished-retention` | 900 / 120 / 3600 秒 | 放置された試合・相手が来ない試合・終わった試合を消すまで |
| `--max-spectators` / `--max-spectators-per-ip` | 100 / 10 | 観戦の SSE の同時接続 |
| `--spectator-rate-limit` / `--spectator-rate-window` | 120 回 / 60 秒 | 観戦の API(一覧・スナップショット・記録・SSE の接続)の要求の回数(IP ごと)。超えると 429 |
| `--shared-ranges` と `--shared-range-*` | 空 | 下の「claude.ai の利用者」を参照 |
| `--session-idle-timeout` / `--max-sessions` / `--session-rate-limit` / `--session-rate-window` / `--max-sessions-per-ip` | 120 秒 / 200 / 30 回 / 600 秒 / 10 | 古い版(2026-07-28 より前、セッションあり)の MCP クライアントのセッション。新しいセッションを作る速さと、生きているセッションの数を IP ごとに制限する(超えると 429)。新しい版のクライアントは数えない |
| `--deny-same-ip-join` | `false` | `true` で、作った人と同じ IP からの参加を断る(自作自演を減らす)。同じ家・同じ会社の友だち同士も断られるので、既定は切ってある |
| `--records-dir` / `PRISM_RECORDS_DIR` | `runs/records` | 記録の追記先。コンテナでは `/data/records`(ボリューム) |
| `--log-level` | `info` | `debug` でも token と招待コードは出ない。応答の中身を書くロガー(`sse_starlette`・`mcp` など)は、設定に関わらず INFO 以上に固定している(古い版のクライアントでもサーバーのテストで確認済み) |

**claude.ai の利用者は同じ IP に見える。** claude.ai と Claude Desktop のコネクタは、Anthropic のクラウド(調査時点で `160.79.104.0/21`)からつなぐ。つまり、claude.ai から遊ぶ人は全員、少数の同じ IP に見え、IP ごとの上限(同時 3 試合、10 分に 10 回の作成)を **claude.ai の利用者全員で分け合う** ことになる。そこで、範囲ごとに大きな枠を設ける設定がある。

| 項目 | 既定 | 勧める値(claude.ai を入口にするとき) |
|---|---|---|
| `--shared-ranges` | 空(使わない) | `160.79.104.0/21` |
| `--shared-range-max-matches` | 30 | 全体の上限(`--max-matches`、既定 50)の半分ほど。30 のまま |
| `--shared-range-max-waiting` | 5 | 5(相手待ちの対人戦) |
| `--shared-range-create-rate-limit` | 100(600 秒あたり) | 100 |
| `--shared-range-max-spectators` | 50 | 観戦は利用者のブラウザから来るので、通常は効かない。50 のまま |
| `--shared-range-session-rate-limit` | 300(600 秒あたり) | 300 |

範囲に入る IP は、範囲全体で1つの枠として数える(IP ごとの上限の代わり)。広すぎる範囲(IPv4 で /16 より短い、IPv6 で /32 より短い。`0.0.0.0/0` など)は、書き間違いとみなして起動時に断る。範囲の中の1人が範囲の枠を埋められることは、認証のない設計の限界として残る。範囲を名乗れないよう、利用者の IP は偽れない形(直接の接続元か `--client-ip-header`)で取っていることが前提。範囲の中では、全体の上限・持ち時間・相手待ちの TTL で守る。**[未確認: claude.ai が実際にどの IP からつないでくるかは、実際の接続で確かめる。範囲は Anthropic の文書で最新の値を確かめる]**

印: `PORT` の読み込み・`--client-ip-header`・`*.example.com`・`--shared-ranges`・相手待ちの上限・古い版のセッションの上限・`*` の拒否は、サーバーのテスト(`tests/server/test_review_fixes.py`)で **[確認済み]**。環境変数での設定(`PRISM_PORT`・`PRISM_ALLOWED_HOSTS`・`PRISM_PUBLIC_URL`・`PRISM_RECORDS_DIR`・`PRISM_PROXY_HEADERS`・`PRISM_FORWARDED_ALLOW_IPS`)が効くことは **[確認済み]**(起動のログの許可ホスト、Host と Origin の検査、`watch_url`、記録の書き出し先で)。

## 4 安全の確認リスト

公開の前と、設定を変えたときに見る。

### 4.1 認証がないことの影響

- [ ] 誰でも試合を作れ、誰でも観戦できることを、案内の文に書いた
- [ ] 同じ人が別の接続で両方の席を取る(自作自演)は完全には防げない。順位表を作らないうちは害が小さい。順位表を作るなら OAuth で利用者を識別する(判定 4.1)
- [ ] 最初は URL を知っている人だけに知らせる(招待制)。運用を見てから一般に案内する

### 4.2 席の乗っ取り

- [ ] 観戦の URL(`/watch/<spectate_id>`)と一覧の API に、`match_id`・`invite_code`・`player_token` が出ないこと。サーバーの作りでそうなっている(テストで確認済み)。観戦画面を差し替えたときにもう一度見る
- [ ] 招待コードは1回きり。`match_id` と `invite_code` は、対戦相手にだけ渡すよう案内した
- [ ] 遊ぶ人に「`player_token` は会話の記録に残る。共有しない」と案内した([01 の 0 章](01_play.md#0-先に知っておくこと))

### 4.3 大量作成・資源の食いつぶし

- [ ] `--max-matches`・`--max-matches-per-ip`・`--max-waiting-matches`・`--create-rate-limit`・`--unjoined-ttl`・`--idle-ttl`・`--max-spectators`・`--spectator-rate-limit` を、公開の規模に合わせて決めた
- [ ] 利用者の実の IP が取れていることを確かめた(`--client-ip-header`。トンネル: 1.2、Fly: 2.4)。取れていないと、IP ごとの上限が全員の合計にかかる。偽の `Fly-Client-IP`(または `CF-Connecting-IP`)を**2つ**付けた要求でも、上限が外れないことを確かめた
- [ ] claude.ai の利用者が同じ IP に見えることを踏まえ、`--shared-ranges` と範囲の枠を決めた(3 章)
- [ ] **配備先(Cloudflare・Fly など)のレート制限を必ず使う。** このサーバーの上限は1台のメモリの中で数えるだけで、IPv6 の範囲や多数の IPv4 を使われると、全体の枠(練習試合 35・対人戦 15)を埋められる。配備先の WAF・レート制限で、1つの接続元からの `/mcp` と `/api/` への要求の回数を絞る **[未確認: 配備していない。配備先の設定の手順は、各社の文書で確かめる]**
- [ ] 配備先の台数が 1 であること(`fly scale show`)

### 4.4 ログに token を出さない

- [ ] サーバーのログには token と招待コードを出さない作り(テストで DEBUG まで確かめてある。手元でも、練習試合2回のあと、ログに `token` を含む行が 0 だったことを **[確認済み]**)
- [ ] 前にリバースプロキシ・CDN・ログの収集を足したとき、要求の本文を記録しない設定にした(MCP の本文に token が入っている)
- [ ] 配備先のログの保存期間と、見られる人を確かめた

### 4.5 記録に個人情報を入れない

- [ ] 記録(`matches-YYYY-MM-DD.jsonl`・`record.json`)には、表示名・一言(280 文字まで)・手が入る。token と招待コードは入らない(テストで確認済み)。IP アドレスも入らない
- [ ] 表示名(英数字と `_` `-` の 16 文字まで)と一言(日本語など何語でも、280 文字まで。制御文字と改行は空白にする)は誰でも自由に書ける。個人情報を書かないよう案内し、観戦画面と記録で公開されることを書いた。どちらも相手の LLM には届かない(観戦と記録だけ)
- [ ] 記録のファイルは日ごとに追記するだけで、大きさの上限も古いものの整理もない。ディスクの使用量を見て、古い日のファイルを消す手順を決めた
- [ ] 記録をどこまで残すか(保存期間・消す手順・頼まれたら消すか)を決めた。消すときは jsonl の該当の行を消す
- [ ] 記録のファイルをリポジトリに入れない(`runs/` は `.gitignore` 済み、`.dockerignore` でも除外)

## 5 監視と再起動

### 5.1 見るもの

| 見るもの | 方法 |
|---|---|
| 生きているか | `GET /healthz` が `{"ok":true}`(外形監視のサービスに登録してもよい)。Fly では `fly status` |
| 進行中の試合 | `GET /api/matches` の `status`(`waiting`・`playing`・`finished`) |
| エラー・拒否 | ログの `rejected request: Host not allowed`(421)・`Origin not allowed`(403)、ツールの失敗(INFO)、予期しない例外(ERROR) |
| 記録 | `/data/records/matches-*.jsonl` の大きさ。Fly では `fly ssh console` で見る、`fly ssh sftp get` で取り出す |
| メモリ | Fly のダッシュボード。256MB で足りなければ `fly.toml` の `memory` を上げる |

### 5.2 再起動したとき

- **進行中の試合はすべて消える**(メモリにあるため)。遊んでいた人には `unknown_match_or_token` が返り、サーバーの説明に従って新しい試合を作り直す
- **終わった試合の記録は残る**(ボリュームに追記してあるため)。ただし、終わる前に再起動した試合は記録されない
- 配備(`fly deploy`)も再起動になる。配備の前に `GET /api/matches` で `playing` の試合が無いことを確かめるか、空いている時間に行う。予定を事前に知らせる
- 配備先は予告なしに再起動しうる(どの PaaS でも)。案内の文に「試合が途中で消えることがある」と書いておく

印: 再起動で試合が消えることは作りから明らか(ログの `match ... ended` の行がない試合は記録されない)。実際の配備先での再起動は **[未確認]**。
