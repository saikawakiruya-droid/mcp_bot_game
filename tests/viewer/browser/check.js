// 観戦ページのブラウザ内の確認(キーボード操作・動きを減らす設定・読み上げ・文字のエスケープ)。
const out = [];
const frame = document.getElementById('f');
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const ok = (name, cond, info = '') => {
  const line = `${cond ? 'PASS' : 'FAIL'} ${name}${info ? ' (' + info + ')' : ''}`;
  out.push(line);
  console.log('[check] ' + line); // 頭なしのブラウザのログで読めるように
};

function load(url) {
  return new Promise((resolve) => {
    frame.onload = () => resolve();
    frame.src = url;
  });
}

async function until(fn, ms = 4000) {
  const t0 = performance.now();
  while (performance.now() - t0 < ms) {
    try { if (fn()) return true; } catch (_) { /* まだ */ }
    await wait(50);
  }
  return false;
}

async function main() {
  // ---- 1. 再生の操作とキーボード
  await load('/static/watch.html?record=samples/pair_s11_g1.json&round=3&autoplay=0');
  let d = frame.contentDocument, w = frame.contentWindow;
  await until(() => d.querySelector('#board .core'));
  const key = (k, target) => (target || d.body).dispatchEvent(new w.KeyboardEvent('keydown', { key: k, bubbles: true, cancelable: true }));
  const pos = () => Number(d.getElementById('scrub').value);
  const reduced = w.matchMedia('(prefers-reduced-motion: reduce)').matches;
  out.push(`reduced-motion=${reduced}`);

  ok('最初の位置は ?round=3', pos() === 3, String(pos()));
  key('ArrowRight'); await wait(30);
  ok('→ で1ラウンド送る', pos() === 4, String(pos()));
  const anims = d.getAnimations().length;
  if (reduced) ok('動きを減らす設定では動かない', anims === 0, `animations=${anims}`);
  else ok('1ラウンド送ると動きが付く', anims > 0, `animations=${anims}`);
  key('ArrowLeft'); await wait(30);
  ok('← で1ラウンド戻す', pos() === 3);
  ok('戻すときは動かない', d.getAnimations().filter((a) => a.playState === 'running' && a.effect && a.effect.target && a.effect.target.closest && a.effect.target.closest('#board')).length === 0);
  key('End'); await wait(30);
  ok('End で最後へ', pos() === 15);
  key('Home'); await wait(30);
  ok('Home で最初へ', pos() === 0);
  key('+'); await wait(10);
  ok('+ で速く', d.getElementById('speed').value === '2', d.getElementById('speed').value);
  key('-'); key('-'); await wait(10);
  ok('- で遅く', d.getElementById('speed').value === '0.5', d.getElementById('speed').value);
  key('+'); await wait(10);
  key(' '); await wait(30);
  ok('スペースで再生', d.getElementById('btn-play').getAttribute('aria-pressed') === 'true');
  await until(() => pos() >= 1, 4000);
  ok('再生で進む', pos() >= 1, String(pos()));
  key('k'); await wait(30);
  ok('k で停止', d.getElementById('btn-play').getAttribute('aria-pressed') === 'false');
  // ボタンの上のスペースは、ページのキー操作で横取りしない(ボタンそのものを押す)
  const btn = d.getElementById('btn-next');
  const before = d.getElementById('btn-play').getAttribute('aria-pressed');
  key(' ', btn); await wait(30);
  ok('ボタンの上のスペースは再生を切り替えない', d.getElementById('btn-play').getAttribute('aria-pressed') === before);
  // スクラバー
  const sc = d.getElementById('scrub');
  sc.value = '7'; sc.dispatchEvent(new w.Event('input', { bubbles: true })); await wait(30);
  ok('スクラバーで ラウンド 7', d.getElementById('round-label').textContent === 'ラウンド 7');
  ok('操作した後は URL に位置が残る', /round=7/.test(w.location.search) && /autoplay=0/.test(w.location.search), w.location.search);
  // 読み上げ・要約・一覧
  const live = d.getElementById('announce');
  ok('aria-live の文がある', live.getAttribute('aria-live') === 'polite' && live.textContent.includes('ラウンド 7'), live.textContent.slice(0, 40));
  const svg = d.getElementById('board');
  ok('盤は role=img と要約', svg.getAttribute('role') === 'img' && svg.querySelector('desc').textContent.includes('点'));
  ok('座標の一覧が 7 行', d.querySelectorAll('#listing dt').length === 7);
  ok('色以外の区別: 青の光は点線', [...svg.querySelectorAll('.core-blue')].every((p) => p.getAttribute('stroke-dasharray') === '9 6'));
  ok('光の層は独立した <g>', svg.querySelector('g[data-layer="light"]') !== null && svg.querySelector('g[data-layer="light"] .glow-layer') !== null);
  ok('吹き出し 2 つ', svg.querySelectorAll('.tag').length === 2, String(svg.querySelectorAll('.tag').length));
  ok('2試合1組の欄', !d.getElementById('pair-sec').hidden && d.getElementById('pairchip').textContent.includes('1試合目'));

  // ---- 2. 文字のエスケープ(名前・一言に HTML)
  await load('/static/watch.html?record=' + encodeURIComponent('/tests/viewer/fixtures/events.json') + '&round=1&autoplay=0');
  d = frame.contentDocument; w = frame.contentWindow;
  await until(() => d.querySelector('#board .crystal'));
  ok('名前の <script> は文字のまま', d.getElementById('name-blue').textContent === 'beta <script>' && d.querySelectorAll('script').length === 2, `scripts=${d.querySelectorAll('script').length}`);
  ok('一言の <b> は文字のまま', d.querySelector('.cm') && d.querySelector('.cm').textContent.includes('<b>E4</b>') && !d.querySelector('.cm b'));
  ok('水晶になった出来事', d.querySelector('#board .event-crystal') !== null && d.getElementById('moves').textContent.includes('水晶'));
  ok('断られた手を表示', d.getElementById('moves').textContent.includes('断られた手 1 回'));

  // ---- 3. 終局(不戦敗)の表示
  const k = d.getElementById('scrub');
  k.value = k.max; k.dispatchEvent(new w.Event('input', { bubbles: true })); await wait(30);
  ok('不戦敗の結果', !d.getElementById('result').hidden && d.getElementById('result').textContent.includes('不戦敗'), d.getElementById('result').textContent);

  // ---- 4. 配信用
  await load('/static/watch.html?record=samples/comments_s3_look_vs_diff.json&round=4&autoplay=0&layout=stream');
  d = frame.contentDocument; w = frame.contentWindow;
  await until(() => d.querySelector('#board .core'));
  const bg = w.getComputedStyle(d.body).backgroundColor;
  ok('配信用: 背景が透明', bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent', bg);
  ok('配信用: 右の欄と操作を隠す', w.getComputedStyle(d.querySelector('.side')).display === 'none' && w.getComputedStyle(d.getElementById('controls')).display === 'none');
  ok('配信用: 一言の帯', d.getElementById('strip').textContent.includes('「'));

  const fails = out.filter((x) => x.startsWith('FAIL')).length;
  const passes = out.filter((x) => x.startsWith('PASS')).length;
  document.getElementById('out').textContent = out.join('\n');
  document.title = `DONE ${passes}/${passes + fails}`;
  console.log('[check] ' + document.title);
}

main().catch((e) => {
  out.push('ERROR ' + (e && e.stack || e));
  document.getElementById('out').textContent = out.join('\n');
  document.title = 'ERROR';
});
