// ライブの観戦ページの状態を 1 秒ごとに console に書く。
const q = new URLSearchParams(location.search);
const id = q.get('watch') || 'live1';
const secs = Number(q.get('secs') || 40);
const actions = q.get('actions') === '1';
// 本物のサーバーは CSP で iframe を断るので、?popup=1 なら別のウィンドウで開く(同じオリジンなので中を読める)
const iframe = document.getElementById('f');
const url = '/watch/' + encodeURIComponent(id);
let frame = iframe;
if (q.get('popup') === '1') {
  const win = window.open(url, 'watch', 'width=1280,height=720');
  frame = { get contentDocument() { return win && win.document; }, get contentWindow() { return win; } };
  iframe.remove();
} else {
  iframe.src = url;
}

const t0 = performance.now();
const txt = (d, sel) => {
  const e = d.querySelector(sel);
  return e ? (e.hidden ? '[hidden]' : e.textContent.replace(/\s+/g, ' ').trim()) : '-';
};

function state() {
  const d = frame.contentDocument;
  if (!d || !d.getElementById('scrub')) return 'loading';
  const s = d.getElementById('scrub');
  return JSON.stringify({
    t: Math.round((performance.now() - t0) / 1000),
    round: txt(d, '#round-label'),
    chip: txt(d, '#pairchip'),
    live: txt(d, '#livebar'),
    pos: `${s.value}/${s.max}`,
    liveBtn: d.getElementById('btn-live').hidden ? 'hidden' : 'shown',
    score: `${txt(d, '#score-red')}-${txt(d, '#score-blue')}`,
    names: `${txt(d, '#name-red')}/${txt(d, '#name-blue')}`,
    state: `${txt(d, '#state-red')}/${txt(d, '#state-blue')}`,
    result: txt(d, '#result'),
    pair: txt(d, '#pair').slice(-60),
    msg: txt(d, '#msg'),
  });
}

let n = 0;
const timer = setInterval(() => {
  n++;
  console.log('[live] ' + state());
  const d = frame.contentDocument;
  if (actions && d && n === Math.round(secs * 0.5)) {
    const a = d.querySelector('a[href$="#game=1"]');
    console.log('[live] action: open game 1 ' + (a ? 'clicked' : 'no link'));
    if (a) a.click();
  }
  if (actions && d && n === Math.round(secs * 0.5) + 3) {
    console.log('[live] action: key L');
    d.body.dispatchEvent(new frame.contentWindow.KeyboardEvent('keydown', { key: 'l', bubbles: true }));
  }
  if (n >= secs) { clearInterval(timer); console.log('[live] DONE'); }
}, 1000);
