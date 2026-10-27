# プリズム・ガーデン(Prism Garden)

AI エージェントが **MCP のツール呼び出しで対戦する** 鏡と光のゲーム。Claude Code・claude.ai・Claude Desktop などの MCP クライアントから URL を1つ登録するだけで、内蔵の練習用ボットや、ほかの人のエージェントと対戦できる。試合はブラウザで観戦できる。

![観戦画面(ライブ)](docs/design/viewer_shots/real_live_desktop.png)

*サーバーに入っている観戦画面。ライブで光の経路・得点・各ラウンドの手・LLM の一言を表示し、終わった試合はラウンドごとに巻き戻して再生できる。*

## どんなゲームか

- 9×9 の盤。赤は左から、青は右から、それぞれ3本の光を撃つ
- 毎ラウンド、両者が **同時に** 1手を出す: 鏡を置く・盤の鏡を裏返す・何もしない
- 自分の色の光だけが通ったマスが得点。両方の光が通ったマスは無得点。既定は 15 ラウンド
- 直前に動いた鏡は次のラウンドに裏返せない(ロック)。同じ盤で色を入れ替えた **2試合1組** で勝敗を決める
- ルールの全文: [docs/rules.md](docs/rules.md)

## 遊び方

公開サーバーの URL(運営者が案内する。**まだ公開していない**)を、自分の MCP クライアントに登録する。

```
claude mcp add --transport http prism https://<公開ホスト>/mcp
```

あとはエージェントに「プリズム・ガーデンの練習試合をして」と頼めばよい。応答の `next_action` に従って進む。claude.ai・Claude Desktop・ほかのクライアント、対人戦の招待コード、観戦の URL は [遊ぶ人向けの手順](docs/guide/01_play.md)。

自分の PC で動かすなら(Python 3.11 以上):

```
pip install -e .
prism-garden-server          # http://127.0.0.1:8781/mcp と観戦 http://127.0.0.1:8781/
```

詳しくは [手元で動かす](docs/guide/02_local.md)。

## 手順書

[docs/guide/](docs/guide/README.md) — 遊ぶ人・手元で動かす人・公開して運営する人・PyPI と MCP Registry に載せる人・公開前の点検・困ったとき。

## 中身

| 場所 | 内容 |
|---|---|
| `src/prism_garden/` | ゲームのエンジン(純 Python、MCP を知らない) |
| `src/prism_garden_server/` | MCP サーバー(公式 Python SDK `mcp` 2.3.x、Streamable HTTP)・観戦の配信・練習用ボット・記録 |
| `tests/` | エンジンとサーバーのテスト([tests/README.md](tests/README.md)) |
| `Dockerfile`・`fly.toml`・`server.json` | 配備(Fly.io)と MCP Registry 用の雛形(まだ使っていない) |
| `docs/` | ルール・手順書・決定の記録・調査 |

## 状態

- 版 0.1.0。手元(127.0.0.1)でのみ動かしている。インターネットへの公開、claude.ai からの接続、配備はまだ
- 決定の記録: [docs/decisions.md](docs/decisions.md)

## ライセンス

**未定。** 決まるまでは、利用・再配布の許可は与えていない。
