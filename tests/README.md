# テスト

テストはプロジェクトから分離して実行できる形にしている。各フォルダに README.md がある。

| フォルダ | 対象 | 実行 |
|---|---|---|
| [engine/](engine/README.md) | ゲームエンジン `src/prism_garden/` | `python -B -m unittest discover -s tests/engine -t tests/engine` |
| [viewer/](viewer/README.md) | 観戦画面 `src/prism_garden_server/static/` | `node --test "tests/viewer/*.test.mjs"`(画面はブラウザ内の確認のページと頭なしの Edge。README を参照) |

MCP サーバーのテストは、その担当が追加する。
