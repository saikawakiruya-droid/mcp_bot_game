# 観戦画面のテスト(tests/viewer)

観戦画面 `src/prism_garden_server/static/` のテスト。観戦画面の外(エンジンやサーバー)には依存しない。記録はあらかじめ作った JSON を読む。

## 実行

リポジトリのルートで(Node 22 以上。Node 24 で確認。外部のパッケージは使わない):

```
node --test "tests/viewer/*.test.mjs"
```

- 観戦画面を別の場所から試すときは、環境変数 `PRISM_VIEWER_STATIC` に `static` フォルダを指定する
- 記録を作り直すとき(エンジンを変えたとき): `python -B tools/make_viewer_samples.py`(見本と `fixtures/` を作り直す)

## ファイル

| ファイル | 内容 |
|---|---|
| `scene.test.mjs` | `scene.js`: マス名、光の折れ線(縦横だけ・折れ目は鏡・終点は辺か水晶の手前)、全部の見本と記録の全ラウンドで床の数・鏡・水晶・ロック・得点が記録と一致、同時の place・同時の flip・期限切れ・断られた手・一言・不戦敗・投了、途中の記録とライブの情報、期限の時刻、2試合1組(見本の形とサーバーの形)、組全体の記録(match_record) |
| `draw.test.mjs` | `draw.js`: 層の順番と独立した `<g>`、光の芯は赤が実線・青が点線でぼかしなし、`quality=low`、前の光の層、床・鏡・水晶・ロック・枠の数、吹き出しが重ならず盤からはみ出さない、文字のエスケープ、`role=img` と要約。`dom.js` の点線を伸ばす dasharray。`list.js` の読み取り |
| `_load.mjs` | 共通部品(観戦画面の JS と記録の読み込み) |
| `fixtures/` | テスト用の記録(`tools/make_viewer_samples.py` で作る): `events`(水晶化・断られた手・HTML を含む一言と名前・期限切れ・同時の裏返し・期限切れの不戦敗)、`partial`(途中)、`resigned`(投了)、`full`(普通の終局) |
| `mock_server.py` | 画面を確かめるための仮のサーバー(標準ライブラリだけ、127.0.0.1)。サーバーの観戦の API の形をまねる: 2試合1組の `live1`(ラウンドが進み、試合の間を置いて2試合目へ)、`wait1`(待ち)、`done1`(終局)。`python -B tests/viewer/mock_server.py --port 8782 --step 6 --start-at 80` |
| `browser/check.html` | ブラウザ内の確認(仮のサーバーから開く): キー操作(← → Home End + − スペース k)、スクラバー、URL に位置が残る、aria-live、`role=img`、座標の一覧、青の点線、光の層、2試合1組、名前と一言のエスケープ、水晶化と断られた手の表示、不戦敗、配信用(背景が透明・欄を隠す・一言の帯)。動きを減らす設定では動きがないこと。結果は `[check]` で console に出て、題名が `DONE n/m` になる |
| `browser/live.html` | ライブの状態を 1 秒ごとに `[live]` で console に書く(`?watch=<ID>&secs=<秒>&actions=1&popup=1`)。本物のサーバーは CSP で iframe を断るので、そのときは `popup=1` |

## 頭なしのブラウザで確かめるとき

- 撮影: `msedge --headless=new --user-data-dir=<作業用の新しいフォルダ> --window-size=1280,720 --virtual-time-budget=3000 --screenshot=<png> <URL>`。390px 幅は Edge のウィンドウが作れないので、390×844 の iframe に入れた HTML を 800×844 で撮って切り出す
- `browser/check.html` は `--virtual-time-budget=30000` で開き、`--enable-logging=stderr --v=0` の出力から `[check]` の行を読む。`--force-prefers-reduced-motion` を足すと動きを減らす設定で試せる
- `--timeout` は撮影を遅らせない(読み込みの直後に撮って終わる)。ライブの確認は、撮影の引数なしで起動して console を読み、決めた時間の後に起動した PID(と子)だけを止める
- 実際のキー入力やマウスの操作は PC に送らない。キーはページ内の JS でイベントを起こして試す
