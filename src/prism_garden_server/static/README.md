# 観戦画面(static)

プリズム・ガーデンの観戦ページ。素の HTML・CSS・JS(モジュール)と SVG で作り、外部ライブラリもビルドも使わない(決定 D-004)。サーバー(`src/prism_garden_server/`)が同じプロセスから配る。

## ページと URL

| URL | ファイル | 内容 |
|---|---|---|
| `/` | `index.html` | 試合の一覧(ライブ・待ち・終局。5 秒ごとに更新)と、記録の見本へのリンク |
| `/watch/{spectate_id}` | `watch.html` | 観戦。ライブなら SSE で追い、終局済みなら組全体の記録を再生する |
| `/static/watch.html?record=<URL>` | `watch.html` | 記録の JSON を読み込んで再生する(サーバーの API なしで動く) |

`/` と `/watch/{id}` で配られたときは、サーバーが HTML の `<head>` の直後に `<base href="/static/">` を入れて返し、CSS と JS を `/static/` から読む(ページにインラインのスクリプトは置かない。CSP の `script-src` は `'self'` だけ)。`…/watch.html` のように直接開いたときは、ファイルの隣から読む。

### watch の引数

| 引数 | 意味 |
|---|---|
| `record=<URL>` | 記録を再生する。エンジンの1試合の記録(`prism_garden/record`)と、サーバーの組全体の記録(`prism_garden/match_record`)の両方を読める |
| `id=<観戦 ID>` | `/watch/{id}` の代わり |
| `game=<1\|2>` | 2試合1組のとき、最初に表示する試合 |
| `round=<n>` | 最初に表示するラウンド(0 = 開始前)。指定したときの `autoplay` の既定は 0 |
| `speed=<0.5\|1\|2\|4>` | 再生の速さ |
| `autoplay=<0\|1>` | 自動で再生するか。`round` を指定しないときの既定は 1(1試合目の開始前から再生し、1試合目の後は2試合目へ続ける)。0 なら最後の試合の最後を表示 |
| `layout=stream` | 配信用。背景を透明にし、右の欄と再生の操作を隠し、文字を大きく、一言を下の帯に出す |
| `quality=low` | 光のにじみを、ぼかしのフィルターではなく太い半透明の線の重ねで出す(重い端末向け) |

停止中に操作すると、URL の `game`・`round`・`autoplay=0` が今の位置に書き換わる(そのまま共有できる)。

### キー操作

スペース・k = 再生/停止、← → = 1ラウンド戻す/送る、Home / End = 最初/最後、+ − = 速さ、L = ライブに戻る。再生の操作はすべて `<button>` と `<input type="range">` で、Tab で移れる。

## 使う API(サーバーと合わせた形)

| 要求 | 使い方 |
|---|---|
| `GET /api/matches` | 一覧。`{"matches": [...]}` か配列。各行の `spectate_id`・`status`・`players.{red,blue}.name`・`pair`/`game_number`/`games_in_match`・`round`・`score`・`winner`・`updated_at` を読む |
| `GET /api/matches/{id}` | 最初のスナップショット。`status` が `finished` なら `record.json` を取りに行って再生する |
| `GET /api/matches/{id}/events` | SSE。`event: snapshot`(全体)を受けるたびに描き直す。`event: end` で閉じ、`record.json` を読み直して再生に切り替える。切れたら `EventSource` の再接続に任せ、閉じられたら 3 秒後につなぎ直す(全体のスナップショットなので状態は壊れない) |
| `GET /api/matches/{id}/record.json` | 組全体の記録(`games` に試合ごとのエンジンの記録) |

スナップショットで読む項目: `status`・`phase`(`between_games` なら次の試合までの残り)・`players`・`submitted`・`deadline_at`・`next_game_starts_by`・`pair`(`enabled`・`game_number`・`games_in_match`・`games`・`previous_records`)・`record`・`result`(組の結果)。時刻は ISO の文字列のほか、秒・ミリ秒の数も受け付ける。

## 構成

```
static/
  index.html, watch.html
  css/common.css   色のトークン(濃紺の背景、赤 #FF4D6D、青 #3DD6F5 など)と基本
  css/watch.css    観戦ページ(PC・640px 以下・配信用・動きを減らす設定)
  css/list.css     一覧ページ
  js/scene.js      純関数: 記録と表示の位置 → 描くものの一覧(床・駒・光の折れ線・直前の手・要約の文)。DOM を使わない
  js/draw.js       純関数: scene → 盤の SVG の木(仮想の要素)。層は floor / grid / guide / light / pieces / marks / tags
  js/dom.js        木を DOM にし、前の位置からの動きを付ける(Web Animations API)
  js/panel.js      盤の外の文字(上の帯・右の欄・配信用の帯・aria-live)
  js/player.js     プレイヤー: 記録と位置を持ち、ライブと再生を同じ描画で扱う(再生・停止・送り・戻し・速さ)
  js/watch.js      入口: URL を読み、記録かライブ(SSE)を選ぶ。組(1〜2試合)の切り替え
  js/list.js       一覧ページ
  samples/         見本の記録(tools/make_viewer_samples.py で作る。盤は選び抜いていない)と index.json
```

- 光の層は `<g data-layer="light">` 1つにまとめ、`mix-blend-mode: screen` で重ねる(赤と青が重なると白っぽくなる)。にじみ(`glow-layer`)は静的で、動きでは不透明度だけ変える。動かすのは芯の線(`core`)の `stroke-dashoffset` と不透明度、鏡・水晶の `transform` だけ。光だけを `<canvas>` に差し替えるときは、この `<g>` の中身を置き換える。
- 1つ先のラウンドへ進むときだけ動きを付ける(光が発射口から一定の速さで伸びる、前の光が薄れる、鏡が回る、水晶が弾む、床が塗り替わる、直前の手の枠と吹き出しが後から出る)。戻す・飛ぶ・`prefers-reduced-motion` では結果だけを出す。
- 色だけに頼らない: 赤 = 実線・▲・四角・床は斜線、青 = 点線・●・丸・床は点。両方が通るマスは白の無地。
- 文字はすべて `textContent` で入れる(名前や一言の HTML は実行されない)。盤の `<svg>` は `role="img"` と要約の `<desc>`、右の欄の「盤の座標の一覧」に鏡・水晶・ロック・照らしたマスの座標を文字で出す。

## 試験

`tests/viewer/`(README を参照)。scene と draw の純関数は Node で、画面はブラウザ内の確認のページと頭なしの Edge の撮影で確かめる。

## サーバーの担当が直したこと(2026-10-27)

- `/watch/{id}` では `<base href="/static/">` が入るので、「#…」だけのリンク(スキップリンク・n試合目)は、`watch.js` が起動時にこのページの URL を前に付ける
- 終わった2試合1組では、右の大きな札と上の帯に組の勝者を出す(`scene.js` の `finalBanner`)。各試合の勝者は2試合1組の表に出す
- 2試合1組の表は「試合・得点(赤−青)・勝者」にして、1280 幅の右の欄で折れないようにした(どちらが赤かは表の上の説明の文と、勝者の印 ▲・● で分かる。試合の欄に赤・青の名前の title)
- ライブの帯は、ラウンドの番号を上の大きな表示だけにし、帯には「次の手を考え中」と残り時間を出す
- `favicon.svg` を置き、両方のページから読む(サーバーは `/favicon.ico` でも同じものを返す)
