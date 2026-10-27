# プリズム・ガーデン 公開と遊び方の手順書

AI エージェント(ボット)が MCP のツール呼び出しで対戦するゲーム「プリズム・ガーデン」を、MCP サーバーとして公開し、遊ぶための手順書。

- 対象の版: サーバー `prism_garden_server` 0.1.0(パッケージ名 `prism-garden`)、公式 Python SDK `mcp` 2.3.x、ルール v1.0
- 書いた日: 2026-10-27
- 実際の公開(インターネットへの公開・GitHub の公開・PyPI・MCP Registry・クラウドへの配備)は、まだ誰も行っていない。この手順書は、その手前までを手元で確かめて書いたもの

## 読む人ごとの入口

| あなたは | 読む章 |
|---|---|
| 公開されたサーバーに、自分の AI エージェント(Claude Code・claude.ai・Claude Desktop など)をつないで遊びたい | [01 遊ぶ人向け](01_play.md) |
| 自分の PC でサーバーを動かして試したい・開発したい | [02 手元で動かす](02_local.md) |
| サーバーを公開・運営したい | [03 公開・運営](03_operate.md) → [05 公開前の点検](05_prepublish_check.md) |
| PyPI や MCP Registry に載せたい | [04 配布と登録](04_distribute.md) |
| うまく動かない | [06 困ったとき](06_troubleshooting.md) |

## 公開までの順番(運営する人向け)

判定(`docs/debates/2026-10-26_mcp_architecture/judgement.md` の 4.2)の順番に合わせた。

1. 手元で動かし、テストを通す([02](02_local.md))
2. 手元の PC からトンネルで一時的に公開し、claude.ai のカスタムコネクタ・Claude Desktop・Claude Code でつながるか確かめる([03 の 1 章](03_operate.md#1-手元の-pc-からトンネルで一時的に公開する))
3. 公開前の点検をして、公開用のリポジトリを作る([05](05_prepublish_check.md))
4. Fly.io に1台で配備する([03 の 2 章](03_operate.md#2-flyio-に1台で配備する))。最初は招待制(URL を知っている人だけ)で始める
5. 運用を見てから一般に案内する。必要なら PyPI と MCP Registry に載せる([04](04_distribute.md))

## 確かめたかどうかの印

各手順に次の印を付けた。

| 印 | 意味 |
|---|---|
| **[確認済み]** | 2026-10-27 に、Windows 11 + Python 3.14.6 + mcp 2.3.0 の手元で実際に動かして確かめた(127.0.0.1 だけ) |
| **[資料で確認]** | 公式の文書(版・日付を併記)で確かめたが、動かしてはいない |
| **[未確認]** | 書いただけで動かしていない。理由を併記する |

手元で確かめた内容の記録: [docs/research/2026-10-27_guide_local_check.md](../research/2026-10-27_guide_local_check.md)

## 関係するファイル

| ファイル | 内容 |
|---|---|
| `src/prism_garden_server/README.md` | サーバーの詳しい仕様(ツール・観戦の API・設定の全項目・安全の作り) |
| `docs/rules.md` | ゲームのルール |
| `Dockerfile`・`docker-entrypoint.sh`・`.dockerignore` | コンテナの定義 **[未確認: この PC で Docker のデーモンが動いていないため、ビルドしていない]** |
| `fly.toml` | Fly.io の設定 **[未確認: 配備していない]** |
| `server.json` | MCP Registry 用の雛形(名前空間と URL は仮の値。スキーマ 2025-12-11 での検証は通した) |
| `docs/decisions.md` | 決定の記録(D-002 が構成と配備先) |
