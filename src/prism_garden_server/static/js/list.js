// list.js: 試合の一覧(GET /api/matches)と記録の見本(samples/index.json)を出す。5 秒ごとに更新。

const $ = (id) => document.getElementById(id);

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = text;
  return e;
}

const STATUS_JA = { playing: 'ライブ', waiting: '待ち', finished: '終局' };
const ORDER = { playing: 0, waiting: 1, finished: 2 };

/** 一覧の1件から表示名を取り出す(players.red が文字列でも {name} でもよい)。 */
export function nameOf(m, side) {
  const p = (m.players || {})[side];
  if (typeof p === 'string') return p;
  if (p && p.name) return String(p.name);
  return side === 'red' ? '赤' : '青';
}

export function pairLabel(m) {
  const p = m.pair;
  // サーバーの一覧: pair は真偽、game_number と games_in_match
  if (p === true || (typeof m.games_in_match === 'number' && m.games_in_match > 1)) {
    return m.game_number ? `2試合1組 ${m.game_number}試合目` : '2試合1組';
  }
  if (p === false) return null;
  if (p && typeof p === 'object') {
    const i = p.index || p.game || p.game_index;
    if (i) return `2試合1組 ${i}試合目`;
  }
  if (typeof m.pair_game === 'number') return `2試合1組 ${m.pair_game}試合目`;
  if (typeof p === 'number') return `2試合1組 ${p}試合目`;
  return null;
}

export function timeAgo(v, now = Date.now()) {
  if (v === null || v === undefined || v === '') return '';
  let t = typeof v === 'number' ? (v < 1e12 ? v * 1000 : v) : Date.parse(v);
  if (!Number.isFinite(t)) return '';
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return `${s} 秒前`;
  if (s < 3600) return `${Math.floor(s / 60)} 分前`;
  if (s < 86400) return `${Math.floor(s / 3600)} 時間前`;
  return `${Math.floor(s / 86400)} 日前`;
}

function card(m) {
  const id = m.spectate_id || m.id;
  const a = el('a', 'card');
  a.href = '/watch/' + encodeURIComponent(id);
  const st = m.status || 'waiting';
  const r1 = el('div', 'row1');
  r1.appendChild(el('span', `st ${st}`, STATUS_JA[st] || st));
  const pl = pairLabel(m);
  if (pl) r1.appendChild(el('span', 'chip', pl));
  a.appendChild(r1);
  const vs = el('div', 'vs');
  const r = el('div', 'side r');
  const mr = el('span', 'mk r', '▲'); mr.setAttribute('aria-hidden', 'true');
  r.append(mr, el('span', 'nm', nameOf(m, 'red')));
  const b = el('div', 'side b');
  const mb = el('span', 'mk b', '●'); mb.setAttribute('aria-hidden', 'true');
  b.append(el('span', 'nm', nameOf(m, 'blue')), mb);
  vs.append(r, el('span', 'vsx', 'VS'), b);
  a.appendChild(vs);
  const r3 = el('div', 'row3');
  let sc = m.score && typeof m.score.red === 'number' ? `${m.score.red} 対 ${m.score.blue}` : '';
  if (st === 'finished' && m.winner) sc = m.winner === 'draw' ? '引き分け' : `勝ち: ${m.winner}`;
  else if (st === 'playing' && m.round) sc = `ラウンド ${m.round}${m.max_rounds ? ' / ' + m.max_rounds : ''}${sc ? '・' + sc : ''}`;
  r3.append(el('span', null, sc), el('span', null, timeAgo(m.updated_at || m.updated)));
  a.appendChild(r3);
  a.setAttribute('aria-label', `${STATUS_JA[st] || st}: ${nameOf(m, 'red')}(赤)対 ${nameOf(m, 'blue')}(青)${pl ? '、' + pl : ''}`);
  return a;
}

async function loadMatches() {
  const box = $('matches');
  try {
    const r = await fetch('/api/matches', { headers: { Accept: 'application/json' }, cache: 'no-store' });
    if (!r.ok) throw new Error(String(r.status));
    const data = await r.json();
    const list = Array.isArray(data) ? data : (data.matches || []);
    list.sort((x, y) => (ORDER[x.status] ?? 3) - (ORDER[y.status] ?? 3) || String(y.updated_at || '').localeCompare(String(x.updated_at || '')));
    box.replaceChildren();
    if (!list.length) box.appendChild(el('p', 'empty', 'いま観戦できる試合はありません。下の見本の記録を再生できます。'));
    for (const m of list) box.appendChild(card(m));
    $('updated').textContent = `更新 ${new Date().toLocaleTimeString('ja-JP')}`;
  } catch (err) {
    box.replaceChildren(el('p', 'empty', 'サーバーから試合の一覧を取れませんでした。下の見本の記録は再生できます。'));
    $('updated').textContent = '';
  }
}

async function loadSamples() {
  const ul = $('samples');
  try {
    const r = await fetch('samples/index.json', { cache: 'no-store' });
    const data = await r.json();
    for (const s of data.samples || []) {
      const li = el('li');
      const a = el('a');
      a.href = 'watch.html?record=' + encodeURIComponent('samples/' + s.file);
      const p = s.players || {};
      a.append(el('span', null, s.title || s.file), el('span', 'who', `▲ ${p.red || '赤'} 対 ● ${p.blue || '青'}`));
      li.appendChild(a);
      ul.appendChild(li);
    }
  } catch (_) {
    ul.appendChild(el('li', 'note', '見本の一覧を読めませんでした。'));
  }
}

if (typeof document !== 'undefined' && $('matches')) {
  loadMatches();
  loadSamples();
  setInterval(loadMatches, 5000);
}
