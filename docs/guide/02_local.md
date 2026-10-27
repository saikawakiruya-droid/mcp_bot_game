# 02 手元で動かす

自分の PC でサーバーを動かし、Claude Code からつなぎ、テストを走らせる手順。

## 1 用意するもの

| もの | 版 | 備考 |
|---|---|---|
| Python | 3.11 以上 | 手元で確かめたのは **3.14.6** だけ。3.11〜3.13 は **[未確認: この PC に入っていない]** |
| pip | Python に付属 | |
| (任意)uv | 0.12 系 | `uvx` で入れずに動かすとき。手元は 0.12.19 |
| (任意)Claude Code | 2.1 系 | エージェントからつなぐとき |

依存は `mcp`(2.3.x)だけ。`mcp` が Starlette・uvicorn・pydantic を連れてくる。

## 2 インストール

リポジトリのルートで、仮想環境を作って入れる。

Windows(PowerShell):

```
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
```

macOS・Linux:

```
python3 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install -e .
```

入ると、コマンド `prism-garden-server` が使えるようになる。**Windows では、仮想環境を有効にしないとコマンドが見つからない。** 次のどちらかにする。

- 有効にする: `.\.venv\Scripts\Activate.ps1`(実行のポリシーで止められたら、次の書き方にする)
- 仮想環境の exe を直接書く: `.\.venv\Scripts\prism-garden-server.exe`、`.\.venv\Scripts\python.exe`

この手順書の以降のコマンドは、有効にした状態の書き方。有効にしないなら、`prism-garden-server` を `.\.venv\Scripts\prism-garden-server.exe` に、`python` を `.\.venv\Scripts\python.exe` に読み替える。

印: **[確認済み]**(Windows、Python 3.14.6、`pip install .` で mcp 2.3.0・starlette 1.10.0・uvicorn 0.54.0・pydantic 2.14.1 が入った。`-e` なしで確かめた。wheel に観戦画面の `static/` の 20 ファイル(HTML 2・CSS 3・JS 7・見本の記録 6・favicon・README)が入ることも確かめた)

## 3 起動

```
prism-garden-server
```

- 既定は `127.0.0.1:8781` だけで待ち受ける(同じ PC からしかつなげない)
- MCP の入口: `http://127.0.0.1:8781/mcp`
- 観戦: `http://127.0.0.1:8781/`
- 動いているかの確認: `http://127.0.0.1:8781/healthz` が `{"ok":true}` を返す
- 終わった試合の記録: 起動したフォルダの `runs/records/matches-YYYY-MM-DD.jsonl`(リポジトリのルートで起動すれば `runs/` は `.gitignore` 済み)
- 止める: 起動した端末で Ctrl+C
- ポートを変える: `prism-garden-server --port 8790`。設定の全項目は `prism-garden-server --help` と [03 の 3 章](03_operate.md#3-設定)

インストールせずに動かすなら `PYTHONPATH=src python -m prism_garden_server`(PowerShell では `$env:PYTHONPATH="src"; python -m prism_garden_server`)。

印: **[確認済み]**(ポート 8783 で起動し、`/`・`/healthz`・`/api/matches`・`/watch/<id>`・`record.json` が 200、`GET /mcp` はブラウザなどの MCP でない要求なので 400 か 406(`Accept` が無いと 406)を返すこと、Python の MCP クライアントで練習試合(2試合1組)を最後まで遊べること、記録の jsonl が書かれること、ログに token が出ないことを確かめた)

## 4 Claude Code からつなぐ

サーバーを起動したまま、別の端末で:

```
claude mcp add --transport http prism http://127.0.0.1:8781/mcp
```

Claude Code を起動し、`/mcp` で `prism` が connected になっていれば成功。「プリズム・ガーデンの練習試合を greedy 相手に 5 ラウンドで遊んで」と頼む。

設定を残したくないときは、`claude mcp add` の代わりに JSON ファイルを渡す:

```
claude --mcp-config prism.json
```

`prism.json` の中身: `{"mcpServers":{"prism":{"type":"http","url":"http://127.0.0.1:8781/mcp"}}}`

印: `claude mcp add` は **[未確認: 利用者の設定を変えるため、この手順書を書くときには実行していない]**。`--mcp-config` の形は、以前の実機の確認(`docs/research/2026-10-27_server_live_check.md`、Claude Code 2.1.287)で **[確認済み]**。

## 5 uvx で動かす(入れずに試す)

PyPI に公開した後なら、次で動かせる(配布名とコマンド名が違うので `--from` が要る)。

```
uvx --from prism-garden prism-garden-server
```

公開前に手元で試すなら、wheel を作って渡す:

```
python -m pip wheel . --no-deps -w dist
uvx --from dist/prism_garden-0.1.0-py3-none-any.whl prism-garden-server --help
```

印: wheel からの `uvx --from ... prism-garden-server --help` は **[確認済み]**(uv 0.12.19、Python 3.14)。PyPI からは **[未確認: まだ公開していない]**。Windows の管理された PC では、アプリケーション制御が `uvx` の作る実行ファイルを止めることがある([06](06_troubleshooting.md#uvx-や-exe-が止められるwindows-のアプリケーション制御))。

## 6 テストの実行

リポジトリのルートで、`mcp` 2.3.x を入れた Python で(Windows で仮想環境を有効にしていないなら `python` を `.\.venv\Scripts\python.exe` に。システムの Python では `mcp` が無いので、サーバーのテストが import で失敗する):

```
python -B -m unittest discover -s tests/engine -t tests/engine     # エンジン(74 件)
python -B -m unittest discover -s tests/server -t tests/server     # サーバー(73 件)
node --test "tests/viewer/*.test.mjs"                              # 観戦画面(30 件。Node.js 20 以上)
```

- サーバーのテストのうち、`test_http.py` と、`test_review_fixes.py`・`test_rereview_fixes.py` の一部は、127.0.0.1 の空いているポートに本物の uvicorn を立てて確かめる。それ以外は SDK の in-memory のクライアントで、ポートを使わない
- 観戦画面のテストは Node.js だけで動き、サーバーも Python も要らない。ブラウザの中での確認(`tests/viewer/browser/`)は `tests/viewer/README.md` を参照
- 詳しくは `tests/README.md` と各フォルダの README

印: エンジン 74 件・サーバー 73 件・観戦画面 30 件は **[確認済み]**(すべて OK。2026-10-27、Windows、Python 3.14 の仮想環境、Node.js 24)。
