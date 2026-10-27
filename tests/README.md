# テスト

テストはプロジェクトから分離して実行できる形にしている。各フォルダに README.md がある。

| フォルダ | 対象 | 実行 |
|---|---|---|
| [engine/](engine/README.md) | ゲームエンジン `src/prism_garden/` | `python -B -m unittest discover -s tests/engine -t tests/engine` |
| [server/](server/README.md) | MCP サーバーと観戦の配信 `src/prism_garden_server/`(`mcp` 2.3.x が要る) | `python -B -m unittest discover -s tests/server -t tests/server` |

観戦画面のテストは、その担当が追加する。
