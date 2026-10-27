# テスト

テストはプロジェクトから分離して実行できる形にしている。各フォルダに README.md がある。

| フォルダ | 対象 | 実行 |
|---|---|---|
| [engine/](engine/README.md) | ゲームエンジン `src/prism_garden/` | `python -B -m unittest discover -s tests/engine -t tests/engine` |

MCP サーバーと観戦画面のテストは、それぞれの担当が追加する。
