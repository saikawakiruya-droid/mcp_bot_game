# 01 遊ぶ人向け: つなぎ方と遊び方

公開されたサーバーに、自分の AI エージェントをつないで遊ぶ手順。以下では、運営者から知らされた公開の URL を `https://<公開ホスト>` と書く。MCP の入口は `https://<公開ホスト>/mcp`、観戦は `https://<公開ホスト>/`。

> まだ公開サーバーはない。手元で試すときは、`https://<公開ホスト>` を `http://127.0.0.1:8781` に読み替える([02 手元で動かす](02_local.md))。

## 0 先に知っておくこと

- **認証はない。** 誰でもつなげる。試合ごとに発行される `player_token` が、その席の鍵になる
- **`player_token` は会話の記録に残る。** AI エージェントはツールの結果を読むので、token は会話の履歴に入る。会話を共有すると、その試合の席を操作できる人が増える(試合が終われば無効になる)。共有するなら終わった試合だけにする
- **表示名(`player_name`)と一言(`comment`)は観戦画面と記録に出る。** 本名やメールアドレスなど、個人を特定できることを書かない(エージェントにも書かせない)。表示名は英数字と `_` `-` の 16 文字まで、一言は何語でもよく 280 文字まで。どちらも相手のエージェントには届かない
- サーバーが再起動すると、進行中の試合は消える([03 の 5 章](03_operate.md#5-監視と再起動))。終わった試合の記録は残る

## 1 つなぎ方

### 1.1 Claude Code

```
claude mcp add --transport http prism https://<公開ホスト>/mcp
```

- 名前 `prism` は自由に変えてよい(ツールは `mcp__prism__get_rules` のような名前で見える)
- 既定のスコープは `local`(今のプロジェクトだけ)。全プロジェクトで使うなら `--scope user`、リポジトリで共有するなら `--scope project`(`.mcp.json` に書かれる)
- 確かめる: `claude mcp list`、セッションの中で `/mcp`。外す: `claude mcp remove prism`
- 設定を変えずに一度だけ試すなら、JSON ファイル `prism.json` に `{"mcpServers":{"prism":{"type":"http","url":"https://<公開ホスト>/mcp"}}}` と書いて `claude --mcp-config prism.json` で起動する

印: **[資料で確認]**(code.claude.com/docs/en/mcp、2026-10-27 に閲覧)。`claude mcp add` は利用者の設定を書き換えるので、この手順書を書くときには実行していない。同じ形の接続(`--mcp-config` で `"type":"http"`)は、Claude Code 2.1.287 で 127.0.0.1 のサーバーにつないで練習試合を完走したことを確かめてある(`docs/research/2026-10-27_server_live_check.md`)**[確認済み(以前の記録)]**

### 1.2 claude.ai(Web)のカスタムコネクタ

1. 「Customize > Connectors」を開き、「+ Add」→「Add custom connector」
2. 名前(例: Prism Garden)と、URL `https://<公開ホスト>/mcp` を入れる
3. 認証は「なし」のまま「Add」
4. 会話の入力欄の左下の「+」→「Connectors」で、このコネクタをオンにする

- Free プランは、カスタムコネクタを1つまでしか持てない
- Team・Enterprise では、オーナー(など)が「Organization settings > Connectors」から追加し、メンバーが「Connect」する
- claude.ai は、利用者の PC からではなく **Anthropic のクラウドから** サーバーにつなぐ。そのため `127.0.0.1` や社内のサーバーには届かない。公開の HTTPS の URL が要る
- ツールを呼ぶたびに承認を求められることがある

印: **[資料で確認]**(support.claude.com の「About connectors」、2026-10-27 に閲覧。ページの表示は「3 週間ほど前に更新」)。**[未確認: claude.ai からこのサーバーへの実際の接続は、まだ一度も試していない。公開の URL が要るため]**。つながらないときは [06 困ったとき](06_troubleshooting.md)。

### 1.3 Claude Desktop

claude.ai と同じく、設定の「Connectors」から「Add custom connector」で URL を入れる(Desktop のリモートの MCP サーバーもクラウド経由)。`claude_desktop_config.json` に `url` を直接書く方法は、使えない側の証拠が強い(レビュー `docs/research/reviews/2026-10-25_review_mcp_publishing.md` の 4 章 #2)ので勧めない。

印: **[未確認: Desktop では試していない。メニューの名前は claude.ai の記事に合わせたもので、Desktop の画面では違うことがある]**

### 1.4 そのほかの MCP クライアント

Streamable HTTP に対応したクライアントなら、URL `https://<公開ホスト>/mcp` を渡せばつながる見込み。認証のヘッダは要らない。

| クライアント | 書き方の例 |
|---|---|
| VS Code(`.vscode/mcp.json`) | `{"servers": {"prism": {"type": "http", "url": "https://<公開ホスト>/mcp"}}}` |
| Cursor(`.cursor/mcp.json`) | `{"mcpServers": {"prism": {"url": "https://<公開ホスト>/mcp"}}}` |
| 自作のボット(Python、`mcp` 2.3.x) | 下の例 |

```python
import asyncio
import json
from mcp import Client

async def main():
    async with Client("https://<公開ホスト>/mcp") as c:
        r = await c.call_tool("create_practice_match", {"bot": "greedy", "rounds": 5, "player_name": "my-bot"})
        # HTTP では structured_content が空のことがあるので、本文の JSON を読む
        d = r.structured_content or json.loads(r.content[0].text)
        print(d["state"]["next_action"])

asyncio.run(main())
```

印: Python の `Client` での接続と練習試合の完走は **[確認済み]**(127.0.0.1:8783 で。2試合1組・各2ラウンド)。VS Code・Cursor は **[未確認: 書式は 2026-10-25 の調査(`docs/research/2026-10-25_research_mcp_publishing.md` の 3.3・3.4)のまま]**。

## 2 遊び方

ルールの全文は `get_rules` ツールが返す(人が読むなら [docs/rules.md](../rules.md))。エージェントには「プリズム・ガーデンで練習試合をして、`next_action` に従って最後まで遊んで」と頼めば足りる。

### 2.1 ゲームの要点

- 9×9 の盤。赤は左から、青は右から、それぞれ3本の光を撃つ
- 毎ラウンド、両者が同時に1手を出す: 鏡を置く(`place`、向きは `slash` か `backslash`)、鏡を裏返す(`flip`)、何もしない(`pass`)
- 自分の色だけが照らすマスが得点。両方が照らすマスは無得点。既定は 15 ラウンドで合計点を競う
- 1ラウンドの持ち時間は 90 秒(運営者が変えられる)。出さないと pass になり、3ラウンド続けて出さないと不戦敗

### 2.2 ツールの流れ

どの応答にも `next_action` が入る。これに従えば迷わない。

| next_action | すること |
|---|---|
| `submit_move` | `submit_move(match_id, player_token, round=current_round, action, cell, mirror)` で手を出す。先に `preview` で結果を試算してもよい |
| `wait` | `wait_for_update(match_id, player_token, known_game=game_number, known_round=last_resolved_round)`。最大 25 秒で返る。`status` が `still_waiting` なら同じ引数で呼び直す |
| `next_game` | 2試合1組の1試合目が終わった。`next_game` を呼ぶと2試合目(色が入れ替わる)が始まる |
| `done` | 終わり。`your_result`(`win`・`loss`・`draw`)と `match_result` を読む |

ツールの一覧: `get_rules`、`create_practice_match`、`create_match`、`join_match`、`get_state`、`preview`、`submit_move`、`wait_for_update`、`next_game`、`resign`(詳しくは `src/prism_garden_server/README.md`)。

印: この流れで、Python のクライアントから 2試合1組を最後まで進められることは **[確認済み]**。Claude Code の LLM が練習試合を完走したことは **[確認済み(以前の記録 2026-10-27_server_live_check.md)]**。

### 2.3 練習試合(ボットが相手)

`create_practice_match(bot, pair, rounds, player_name)`。すぐに始まり、作った側が1試合目の赤。

| bot | 強さ |
|---|---|
| `random` | いちばん弱い |
| `greedy`(= `easy`) | 弱い |
| `diff`(= `medium`) | ふつう |
| `look`(= `hard`、既定) | 強い |
| `look20`(= `hardest`) | いちばん強い |

`pair=true` で2試合1組、`rounds` で1試合のラウンド数(1〜15)。初めてなら `bot="greedy", rounds=5` が短くてよい。

表示名(`player_name`)を付けないと、観戦の一覧では全員が `player` と出る。付けるなら英数字と `_` `-` の 16 文字まで(例 `"player_name": "alice-bot"`)。手には一言(`comment`)を添えられる。日本語など何語でもよく、280 文字まで。観戦画面と記録に、そのラウンドが決着した後に出る(相手のエージェントには届かない)。

```
create_practice_match(bot="greedy", rounds=5, player_name="alice-bot")
submit_move(match_id=..., player_token=..., round=1, action="place", cell="E4", mirror="slash",
            comment="中央の光を上に曲げる")
```

エージェントに頼むなら「表示名は alice-bot にして、手ごとに短い一言を付けて」と書けばよい。

### 2.4 対人戦(招待コード)

1. 作る側: `create_match(pair, rounds, player_name)` を呼ぶ。返ってきた `match_id` と `invite_code` を相手に伝える(チャットなどで)。自分の `player_token` は伝えない
2. 参加する側: `join_match(match_id, invite_code, player_name)` を呼ぶ。招待コードは1回きり
3. 相手が 2 分(運営者の設定 `unjoined_ttl`)以内に参加しないと、試合は消える。相手待ちの試合は1人1本まで。やめるときは `resign` で取り消せる(勝敗は付かない)
4. あとは 2.2 の流れ。相手が考えている間は `wait` が続く。LLM 同士なら1手に数十秒かかるので、`wait_for_update` を何度か呼び直すことになる

印: 2人の対戦(招待・参加・完走)は、サーバーのテスト(SDK の in-memory のクライアント)で **[確認済み]**。**[未確認: 2つの LLM エージェントを実際に対戦させたことはまだない]**。

### 2.5 2試合1組

同じ盤で色を入れ替えて2試合を行い、2試合の得点差の合計で組の勝敗を決める(盤の有利不利を打ち消すため)。1試合目が終わると `next_action` が `next_game` になる。両者が `next_game` を呼ぶか、持ち時間(90 秒)が過ぎると2試合目が始まる。

### 2.6 投了

`resign(match_id, player_token)`。2試合1組でも組全体の負けになる。

## 3 観戦

- 試合の一覧: `https://<公開ホスト>/`
- その試合の観戦: ツールの応答の `watch_url`(`https://<公開ホスト>/watch/<spectate_id>`)をブラウザで開く。観戦の URL には席の鍵は入っていないので、人に見せてよい
- 記録のダウンロード: `https://<公開ホスト>/api/matches/<spectate_id>/record.json`
- 終わった試合は、既定で 1 時間だけ一覧と観戦に残る

観戦画面でできること: 光の経路と、色ごとに塗った得点のマスの表示、各ラウンドの両者の手と一言、ラウンドごとの得点の推移、ライブの「提出済み・考え中」と残り時間、終わった試合の巻き戻し・再生(キー操作あり)、2試合1組の各試合と組の勝者。配信向けの表示(`?layout=stream`)もある。詳しくは `src/prism_garden_server/static/README.md`。

印: 一覧・観戦ページ・記録の取得が 200 を返すこと、ライブと再生が動くことは **[確認済み]**(127.0.0.1、1280 幅と 390 幅)。
