// panel.js: 盤の外の文字(上の帯・右の欄・配信用の帯・読み上げ)を scene から書く。
// 文字はすべて textContent で入れる(名前や一言に HTML が含まれても実行しない)。

import { SIDE_MARK, SIDE_JA, finalBanner } from './scene.js';

const $ = (id) => document.getElementById(id);

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}

const SVGNS = 'http://www.w3.org/2000/svg';
function svgEl(tag, attrs, parent) {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) e.setAttribute(k, String(v));
  if (parent) parent.appendChild(e);
  return e;
}

const REJECT_JA = {
  bad_format: '形式の誤り', bad_action: '形式の誤り', bad_cell: 'マスの誤り', bad_mirror: '鏡の向きの誤り',
  protected_cell: '保護マス', cell_not_empty: '空きでないマス', no_mirror: '鏡のないマス', locked: 'ロック中',
  already_submitted: '二重の提出', match_finished: '終局後',
};

export function updateHeader(s) {
  $('name-red').textContent = s.names.red;
  $('name-blue').textContent = s.names.blue;
  $('name-red').title = s.names.red;
  $('name-blue').title = s.names.blue;
  $('score-red').textContent = s.totals.red;
  $('score-blue').textContent = s.totals.blue;
  $('gain-red').textContent = s.round > 0 ? '+' + s.gained.red : '-';
  $('gain-blue').textContent = s.round > 0 ? '+' + s.gained.blue : '-';
  $('round-label').textContent = s.roundLabel;
  $('round-max').textContent = `/ ${s.maxRounds}`;
  $('tug-red').style.width = (s.tug * 100).toFixed(1) + '%';
  $('tug').setAttribute('aria-label', `優劣のバー: 赤 ${s.totals.red} 点、青 ${s.totals.blue} 点`);
  const lead = $('lead');
  const fb = finalBanner(s);
  if (fb) {
    lead.textContent = fb.kind === 'pair' ? fb.headline : `${s.result.headline}(${s.result.how})`;
    lead.classList.add('final');
  } else {
    lead.textContent = s.lead;
    lead.classList.remove('final');
  }
  // 2試合1組
  const chip = $('pairchip');
  if (s.pair && s.pair.index) {
    chip.hidden = false;
    chip.textContent = `2試合1組 ${s.pair.index}試合目`;
  } else {
    chip.hidden = true;
  }
}

/** ライブの状態(提出したか・残り時間)。now は ms。 */
export function updateLive(s, now, connection, extra) {
  const bar = $('livebar');
  const sr = $('state-red'), sb = $('state-blue');
  sr.textContent = ''; sb.textContent = '';
  sr.className = sb.className = 'sub-state';
  if (!s.live && !connection) { bar.hidden = true; return; }
  bar.hidden = false;
  bar.replaceChildren();
  const dot = el('span', 'dot' + (connection === 'live' ? '' : ' off'));
  dot.setAttribute('aria-hidden', 'true');
  bar.appendChild(dot);
  let text;
  if (connection === 'reconnecting') text = '再接続中…';
  else if (connection === 'waiting' || (s.live && s.live.status === 'waiting')) text = 'ライブ: 対戦相手を待っています';
  else if (connection === 'ended') text = '終局しました';
  else if (extra && extra.phase === 'between_games') {
    text = `ライブ: ${s.pair ? s.pair.index : 1}試合目が終わりました。次の試合を待っています`;
    if (extra.nextGameAt) text += ` ・ 残り ${Math.max(0, Math.ceil((extra.nextGameAt - now) / 1000))} 秒`;
  }
  else if (s.finished) text = '終局しました';
  else if (s.live) {
    text = s.round > 0 ? `ライブ ・ 次の手を考え中(ラウンド ${s.round} まで表示)` : 'ライブ ・ 最初の手を考え中';
    if (s.live.deadlineAt) {
      const left = Math.max(0, Math.ceil((s.live.deadlineAt - now) / 1000));
      text += ` ・ 残り ${left} 秒`;
    }
  } else text = 'ライブ(過去のラウンドを表示中)';
  bar.appendChild(document.createTextNode(text));
  if (s.live && s.live.status !== 'waiting') {
    for (const [side, node] of [['red', sr], ['blue', sb]]) {
      const done = s.live.submitted[side];
      node.textContent = done ? '提出済み' : '考え中';
      node.classList.add(done ? 'done' : 'think');
    }
  }
}

export function updateMoves(s) {
  const box = $('moves');
  box.replaceChildren();
  if (!s.moves) {
    box.appendChild(el('p', 'note', s.ok ? 'まだ手はありません(開始前の盤)。' : 'まだ記録がありません。'));
    $('roundnote').textContent = '';
    return;
  }
  for (const side of ['red', 'blue']) {
    const m = s.moves[side];
    const row = el('div', `mv ${side === 'red' ? 'r' : 'b'}`);
    const k = el('span', 'k', SIDE_MARK[side]);
    k.setAttribute('aria-hidden', 'true');
    row.appendChild(k);
    const body = el('span');
    body.appendChild(el('span', 'sr-only', `${SIDE_JA[side]} ${s.names[side]}: `));
    const t = el('span', null, m.text);
    body.appendChild(t);
    if (m.change) body.appendChild(el('span', 'mono', ' ' + m.change));
    if (m.rejectedCount) {
      const why = [...new Set(m.rejected.map((c) => REJECT_JA[c] || c))].join('・');
      body.appendChild(el('span', 'x warn', `断られた手 ${m.rejectedCount} 回${why ? `(${why})` : ''}`));
    }
    if (m.status === 'timeout') body.appendChild(el('span', 'x warn', '期限までに手が出なかった'));
    row.appendChild(body);
    row.appendChild(el('span', 'p', '+' + m.gained));
    box.appendChild(row);
  }
  const note = $('roundnote');
  note.replaceChildren();
  note.appendChild(document.createTextNode(`赤だけ ${s.counts.R} マス・青だけ ${s.counts.B} マス・両方(無得点)${s.counts.W} マス。`));
  if (s.locked.length) {
    note.appendChild(el('span', 'lk', ' ロック'));
    note.appendChild(document.createTextNode(`: ${s.locked.join('・')}(次のラウンドは裏返せない)`));
  }
}

export function updateComments(s) {
  const box = $('comments');
  box.replaceChildren();
  if (!s.comments.length) {
    box.appendChild(el('p', 'note', s.round === 0 ? '手と一緒に届いた一言をここに出します。' : 'このラウンドの一言はありません。'));
    return;
  }
  for (const c of s.comments) {
    const d = el('div', `cm ${c.side === 'red' ? 'r' : 'b'}`);
    d.appendChild(el('span', 'who', `${SIDE_MARK[c.side]} ${c.name}`));
    d.appendChild(document.createTextNode(c.text));
    box.appendChild(d);
  }
}

export function updateResult(s) {
  const box = $('result');
  if (!s.result) { box.hidden = true; return; }
  box.hidden = false;
  const fb = finalBanner(s);
  box.className = 'result ' + (fb.side || (fb.kind === 'pair' ? 'pair' : ''));
  box.replaceChildren(el('div', 'big', fb.headline), el('div', 'sm', fb.sub));
}

/** 2試合1組の欄。linkFor(game) は他の試合へのリンク(なければ null)。 */
export function updatePair(s, linkFor) {
  const sec = $('pair-sec');
  if (!s.pair) { sec.hidden = true; return; }
  sec.hidden = false;
  const p = s.pair;
  const box = $('pair');
  box.replaceChildren();
  if (p.a && p.b) {
    box.appendChild(el('p', 'note', `同じ盤で色を入れ替えて2試合。1試合目は ${p.a} が赤、2試合目は ${p.a} が青。2試合の得点差の合計で組の勝ちを決める。`));
  }
  if (p.games.length) {
    // 列は「試合・得点(赤−青)・勝者」だけにして、1280 幅の右の欄で折れないようにする。
    // どちらが赤かは上の説明の文と、勝者の印(▲ 赤 / ● 青)で分かる
    const tbl = el('table', 'pairtbl');
    const head = el('tr');
    for (const t of ['試合', '得点(赤−青)', '勝者']) head.appendChild(el('th', null, t));
    const thead = el('thead'); thead.appendChild(head); tbl.appendChild(thead);
    const tb = el('tbody');
    for (const g of p.games) {
      const tr = el('tr');
      const redName = g.redName || (g.index === 1 ? p.a : p.b);
      const blueName = g.blueName || (g.index === 1 ? p.b : p.a);
      const first = el('td', g.index === p.index ? 'cur' : null);
      const href = g.index !== p.index && linkFor ? linkFor(g) : null;
      if (href) { const a = el('a', null, `${g.index}試合目`); a.href = href; first.appendChild(a); }
      else first.textContent = `${g.index}試合目`;
      if (g.index === p.index) first.setAttribute('aria-current', 'true');
      first.title = `赤 ${redName || '-'} / 青 ${blueName || '-'}`;
      tr.appendChild(first);
      let score = g.status === 'playing' ? '対戦中' : g.status === 'waiting' ? 'これから' : '-';
      let winner = '-';
      if (g.result && g.result.score) {
        score = `${g.result.score.red} − ${g.result.score.blue}`;
        const w = g.result.winner;
        winner = w === 'red' ? `${SIDE_MARK.red} ${redName}` : w === 'blue' ? `${SIDE_MARK.blue} ${blueName}` : '引き分け';
      }
      // 先の結果は見せない: この試合の結果は表示中の位置が終局のときだけ、後の試合の結果は出さない
      if (g.index === p.index && !s.finished) { score = s.live ? '対戦中' : '-'; winner = '-'; }
      if (g.index > p.index && g.result) { score = '-'; winner = '-'; }
      tr.appendChild(el('td', 'num', score));
      tr.appendChild(el('td', 'win', winner));
      tb.appendChild(tr);
    }
    tbl.appendChild(tb);
    box.appendChild(tbl);
  }
  if (p.result && s.finished && p.index === p.of) {
    const m = p.result.margin;
    const how = p.result.decidedBy === 'margin' && m !== null ? `(2試合の得点差 ${Math.abs(m)})`
      : p.result.decidedBy === 'games_won' ? '(得点差が同じで、勝った試合の数)'
      : p.result.decidedBy === 'forfeit' ? '(不戦敗)' : '';
    box.appendChild(el('p', 'pairres', p.result.text + how));
  }
}

export function updateChart(s) {
  const svg = $('chart');
  svg.replaceChildren();
  const W = 300, H = 84, L = 22, R = 6, T = 6, B = 16;
  const n = Math.max(s.maxRounds, 1);
  const mx = Math.max(30, ...s.history.map((h) => Math.max(h.gained.red, h.gained.blue)));
  const X = (r) => L + ((r - 1) * (W - L - R)) / Math.max(n - 1, 1);
  const Y = (v) => H - B - (v / mx) * (H - T - B);
  for (let r = 1; r <= n; r++) svgEl('line', { x1: X(r), y1: T, x2: X(r), y2: H - B, stroke: r === s.round ? 'rgba(255,200,87,.5)' : 'rgba(255,255,255,.05)', 'vector-effect': 'non-scaling-stroke' }, svg);
  svgEl('line', { x1: L, y1: H - B, x2: W - R, y2: H - B, stroke: 'rgba(255,255,255,.15)', 'vector-effect': 'non-scaling-stroke' }, svg);
  const lbl = (x, y, t, anchor) => { const e = svgEl('text', { x, y, 'font-size': 9, fill: '#5D6690', 'text-anchor': anchor || 'middle' }, svg); e.textContent = t; };
  lbl(X(1), H - 4, '1'); lbl(X(n), H - 4, String(n)); lbl(L - 4, Y(mx) + 3, String(mx), 'end'); lbl(L - 4, H - B + 3, '0', 'end');
  if (!s.history.length) return;
  for (const [side, col, dash] of [['red', '#FF4D6D', null], ['blue', '#3DD6F5', '4 3']]) {
    const pts = s.history.map((h) => `${X(h.round).toFixed(1)},${Y(h.gained[side]).toFixed(1)}`).join(' ');
    svgEl('polyline', { points: pts, fill: 'none', stroke: col, 'stroke-width': 2, 'stroke-dasharray': dash, 'vector-effect': 'non-scaling-stroke', 'stroke-linejoin': 'round' }, svg);
    // 最新の点(1ラウンド目だけでも見えるように)。赤は四角、青は丸
    const h = s.history[s.history.length - 1];
    const x = X(h.round), y = Y(h.gained[side]);
    if (side === 'red') svgEl('rect', { x: x - 2.5, y: y - 2.5, width: 5, height: 5, fill: col }, svg);
    else svgEl('circle', { cx: x, cy: y, r: 2.8, fill: col }, svg);
  }
  const last = s.history[s.history.length - 1];
  svg.setAttribute('aria-label', `ラウンドごとの得点。ラウンド ${last.round} は 赤 ${last.gained.red}、青 ${last.gained.blue}。`);
}

export function renderLegend() {
  const items = [
    ['<svg width="26" height="8" aria-hidden="true"><line x1="0" y1="4" x2="26" y2="4" stroke="#FF4D6D" stroke-width="3"/></svg>', '赤の光(実線)'],
    ['<svg width="26" height="8" aria-hidden="true"><line x1="0" y1="4" x2="26" y2="4" stroke="#3DD6F5" stroke-width="3" stroke-dasharray="5 3"/></svg>', '青の光(点線)'],
    ['<svg width="16" height="16" aria-hidden="true"><rect width="16" height="16" fill="rgba(255,77,109,.22)"/><path d="M0 16L16 0M-4 8L8 -4M8 20L20 8" stroke="rgba(255,77,109,.8)" stroke-width="2"/></svg>', '赤だけ = 赤の得点(斜線)'],
    ['<svg width="16" height="16" aria-hidden="true"><rect width="16" height="16" fill="rgba(61,214,245,.2)"/><circle cx="4" cy="4" r="1.6" fill="#3DD6F5"/><circle cx="12" cy="12" r="1.6" fill="#3DD6F5"/><circle cx="12" cy="4" r="1.6" fill="#3DD6F5"/><circle cx="4" cy="12" r="1.6" fill="#3DD6F5"/></svg>', '青だけ = 青の得点(点)'],
    ['<svg width="16" height="16" aria-hidden="true"><rect width="16" height="16" fill="rgba(255,255,255,.3)"/></svg>', '両方 = 無得点(白)'],
    ['<svg width="16" height="16" aria-hidden="true"><polygon points="8,1 14,4.5 14,11.5 8,15 2,11.5 2,4.5" fill="#A98BFF"/></svg>', '水晶(光を止める)'],
    ['<svg width="16" height="16" aria-hidden="true"><line x1="2" y1="14" x2="14" y2="2" stroke="#dfe4f7" stroke-width="3" stroke-linecap="round"/></svg>', '鏡(光を直角に曲げる)'],
    ['<svg width="16" height="16" aria-hidden="true"><rect x="1" y="1" width="14" height="14" rx="3" fill="none" stroke="#FFC857" stroke-width="1.3"/><rect x="4" y="7" width="8" height="6" rx="1" fill="#FFC857"/><path d="M5.5 7v-2a2.5 2.5 0 0 1 5 0v2" fill="none" stroke="#FFC857" stroke-width="1.5"/></svg>', 'ロック(次は裏返せない)'],
  ];
  // 中身は固定の文字列だけ(外からの文字は入らない)
  $('legend').innerHTML = items.map(([i, t]) => `<span>${i}${t}</span>`).join('');
}

export function updateListing(s) {
  $('summary').textContent = s.summary;
  const dl = $('listing');
  dl.replaceChildren();
  for (const row of s.listing) {
    dl.appendChild(el('dt', null, `${row.label}(${row.items.length})`));
    dl.appendChild(el('dd', 'mono', row.items.length ? row.items.join(' ') : 'なし'));
  }
}

export function updateStrip(s) {
  const strip = $('strip');
  strip.replaceChildren();
  if (!s.moves) return;
  for (const side of ['red', 'blue']) {
    const c = s.comments.find((x) => x.side === side);
    const m = s.moves[side];
    const t = `${SIDE_MARK[side]} ${m.short} +${m.gained}${c ? ` 「${c.text}」` : ''}`;
    strip.appendChild(el('div', `s ${side === 'red' ? 'r' : 'b'}`, t));
  }
}

export function setMessage(text) {
  const m = $('msg');
  if (!text) { m.hidden = true; m.textContent = ''; return; }
  m.hidden = false;
  m.textContent = text;
}

export function setNote(text) {
  const n = $('samplenote');
  n.hidden = !text;
  n.textContent = text || '';
}

export function announce(text) {
  const a = $('announce');
  if (a.textContent === text) a.textContent = '';
  a.textContent = text;
}
