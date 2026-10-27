# 04 配布と登録: PyPI・uvx・MCP Registry

任意の段。公開サーバー([03](03_operate.md))が動いて、運用が落ち着いてから行う(判定 4.2 の 7)。**PyPI と MCP Registry の登録は取り消しにくい**(Registry は登録を消せず、版のメタデータは変えられない。PyPI も同じ版の番号を二度と使えない)。依頼者の判断で行う。

この章の手順は、wheel のビルドと `uvx` での起動(`--help`)のほかは **[未確認: 外部のサービスに登録しないと決めていたため]**。

## 0 何を配るのか

| 配るもの | 何ができるか | 何ができないか |
|---|---|---|
| 公開サーバーの URL(`https://<公開ホスト>/mcp`) | 誰とでも対戦でき、観戦できる。いちばん大事 | — |
| PyPI のパッケージ `prism-garden` | 誰でも自分の PC でサーバーを立て、練習用ボットと遊んだり、同じ LAN で対戦したりできる | 起動するのは **HTTP のサーバー** で、stdio の MCP サーバーではない。公開サーバーにつなぐための中継でもない |
| MCP Registry の登録 | MCP のカタログに公開サーバーの URL が載り、探してもらえる | — |

このため、Registry の `server.json` には **`remotes`(公開サーバーの URL)だけ** を書き、`packages` に `transport: stdio` の PyPI パッケージを書かない(2026-10-25 のレビューが指摘した矛盾。パッケージは HTTP のサーバーを立てるので stdio ではない)。

## 1 PyPI に出す前に直すこと

今の `pyproject.toml`(ブランチ feature/server の時点)は、手元でビルドでき、wheel に2つのパッケージ(`prism_garden`・`prism_garden_server`)と観戦ページ(`static/*.html`)と入口のコマンドが入ることを **[確認済み]**。レビューが指摘した不足(`[build-system]` が無い、配布名とパッケージ名が違ってビルドできない)は、すでに直っている。

公開の前に、次を決めて直す:

| 項目 | 今 | 直し方 |
|---|---|---|
| ライセンス | `license = { text = "TBD" }` | 依頼者がライセンスを決め、SPDX の形で書く(例 `license = "MIT"`)。`LICENSE` ファイルを置く。決めないまま公開しない |
| PyPI の説明(`readme`) | サーバーの README(`src/prism_garden_server/README.md`)。`../../docs/rules.md` のような相対リンクが PyPI では切れる。内部の決定番号(D-002)なども出る | PyPI 用の短い README を別に作るか、リンクを GitHub の絶対 URL にする |
| Registry の所有の確認 | README に `<!-- mcp-name: (Registry に登録するときに書く) -->` | `<!-- mcp-name: io.github.<GitHubのユーザー名>/prism-garden -->` にする(server.json の `name` と同じ文字列)。HTML のコメントのままでよく、wheel の説明に残ることを確かめた **[確認済み]** |
| 案内の URL | 無い | `[project.urls]` に Homepage(公開サーバー)・Source(GitHub)を足す |
| 分類 | 無い | `classifiers` に Python の版などを足す(任意) |
| 名前 | `prism-garden` | 2026-10-27 に `https://pypi.org/pypi/prism-garden/json` が 404(まだ誰も使っていない)ことを **[確認済み]**。公開の直前にもう一度見る |
| 版 | `0.1.0` | `pyproject.toml` と `server.json` の `version` をそろえる |

## 2 PyPI に出す

1. 先に TestPyPI(`test.pypi.org`)で試す
2. ビルド: `python -m pip wheel . --no-deps -w dist`(wheel だけ)。sdist も出すなら `python -m build` か `uv build`
3. アップロード: GitHub Actions の Trusted Publishing(API トークンを手元に置かない)を勧める。手元からなら `uv publish` か `twine upload dist/*`
4. 確かめる: 新しい環境で
   ```
   uvx --from prism-garden prism-garden-server --help
   ```

**`uvx prism-garden-server` ではない。** `uvx <名前>` は「`<名前>` という配布物のコマンド `<名前>`」を探すので、配布名(`prism-garden`)とコマンド名(`prism-garden-server`)が違うこのパッケージでは `--from` が要る。版を固定するなら `uvx --from prism-garden==0.1.0 prism-garden-server`。

GitHub から直接なら `uvx --from git+https://github.com/<ユーザー名>/<リポジトリ>@v0.1.0 prism-garden-server` **[未確認: 書式はレビューでも試していない]**。

印: 2 のビルドと、wheel を渡した `uvx --from <wheel> prism-garden-server --help` は **[確認済み]**(uv 0.12.19)。PyPI・TestPyPI への公開は **[未確認]**。

## 3 MCP Registry に登録する

公式の手順(modelcontextprotocol.io/registry/quickstart、2026-10-27 に閲覧)。Registry は **プレビュー中** で、破壊的な変更やデータの消去がありうる。

1. 公開サーバーが HTTPS で動いていること(Registry の `remotes` は https で、localhost は不可)
2. リポジトリの `server.json` の仮の値を置き換える:

   | 仮の値 | 置き換える先 |
   |---|---|
   | `REPLACE-WITH-GITHUB-USER`(2 か所) | GitHub のユーザー名(名前空間 `io.github.<ユーザー名>`。GitHub でログインして登録するとき、名前はこれで始まる必要がある) |
   | `REPLACE-WITH-REPO` | 公開用のリポジトリの名前([05](05_prepublish_check.md) で作るもの) |
   | `REPLACE-WITH-PUBLIC-HOST`(2 か所) | 公開のホスト名(例 `<アプリ名>.fly.dev` か自分のドメイン) |
   | `version` | 今の版(PyPI に出すなら `pyproject.toml` とそろえる) |

   - `description` は 100 文字まで(今は 81 文字)
   - 自分のドメインの名前空間(`com.example/...`)にするなら、DNS の TXT か `/.well-known/mcp-registry-auth` で所有を示す(このサーバーには `/.well-known/` の経路が無いので DNS を使う)
3. `mcp-publisher` を入れる。Windows(PowerShell):
   ```
   $arch = if ([System.Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture -eq "Arm64") { "arm64" } else { "amd64" }; Invoke-WebRequest -Uri "https://github.com/modelcontextprotocol/registry/releases/latest/download/mcp-publisher_windows_$arch.tar.gz" -OutFile "mcp-publisher.tar.gz"; tar xf mcp-publisher.tar.gz mcp-publisher.exe; rm mcp-publisher.tar.gz
   ```
   macOS・Linux は `brew install mcp-publisher` など。2026-10-25 の調査時点の最新は v1.8.4(2026-10-23)
4. ログイン: `mcp-publisher login github`(表示されるコードを `https://github.com/login/device` に入れる)
5. 登録: リポジトリのルートで `mcp-publisher publish`
6. 確かめる:
   ```
   curl "https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.<ユーザー名>/prism-garden"
   ```
7. 自動化するなら、GitHub Actions で `mcp-publisher login github-oidc`(`permissions: id-token: write`)

印: `server.json` がスキーマ 2025-12-11 に通ることは **[確認済み]**(jsonschema で検証、エラー 0)。手順は **[資料で確認]**(2026-10-27 に閲覧)。登録は **[未確認]**。

### 3.1 パッケージも載せるか

`server.json` には `remotes` と `packages` を並べて書ける。ただしこのパッケージは「手元に HTTP のサーバーを立てるもの」なので、`packages` に書くなら `transport` は stdio ではなく `streamable-http`(URL は `http://localhost:8781/mcp`)になる。手元のサーバーでは練習試合しかできず、利用者が別に起動する必要がある。初版では書かない(判定 3.5)。書くなら先に PyPI に出し、README に `mcp-name` を入れておく **[未確認]**。

## 4 そのほかの登録先

- Anthropic の Connectors Directory: 有料プランから申請でき、審査がある(各ツールの title と読み取り・破壊の注釈、テスト用アカウント、公開の文書が求められる。このサーバーは title と注釈を付けてある)。初版では申請しない(判定 3.5)
- Glama などの集約サイトは、公式の Registry や GitHub から集めている。登録の手順は調べていない
