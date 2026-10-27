// watch.js: 観戦ページの入口。URL を読み、記録(?record=)かライブ(/watch/{id})を選んでプレイヤーにつなぐ。
//
// URL の引数:
//   ?record=<URL>   記録の JSON を読み込んで再生する(サーバーなしで確かめる用)
//   ?id=<観戦 ID>    /watch/{id} の代わり
//   ?round=<n>      最初に表示するラウンド(0 = 開始前)
//   ?speed=<0.5|1|2|4>
//   ?autoplay=<0|1> 自動で再生するか。round を指定しないときの既定は 1(開始前から再生)
//   ?layout=stream  配信用(背景を透明、右の欄と操作なし、文字大きめ)
//   ?quality=low    発光をぼかしでなく線の重ねで出す(重い端末向け)

import { Player } from './player.js';
import { checkRecord } from './scene.js';
import * as panel from './panel.js';

const params = new URLSearchParams(location.search);
const stream = params.get('layout') === 'stream';
if (stream) document.body.classList.add('stream');

const mqPhone = matchMedia('(max-width: 640px)');
const mqReduce = matchMedia('(prefers-reduced-motion: reduce)');

const $ = (id) => document.getElementById(id);

function spectateIdFromPath() {
  const m = /\/watch\/([^/?#]+)\/?$/.exec(location.pathname);
  if (m && !m[1].endsWith('.html')) return decodeURIComponent(m[1]);
  return params.get('id');
}

const recordParam = params.get('record');
const spectateId = recordParam ? null : spectateIdFromPath();
const recordBase = recordParam ? new URL(recordParam, location.href) : null;

function linkFor(game) {
  if (game.spectateId) return '/watch/' + encodeURIComponent(game.spectateId) + (stream ? '?layout=stream' : '');
  if (game.record && recordBase) {
    const u = new URL(game.record, recordBase);
    const q = new URLSearchParams();
    q.set('record', u.origin === location.origin ? u.pathname + u.search : u.href);
    if (stream) q.set('layout', 'stream');
    return 'watch.html?' + q.toString();
  }
  return null;
}

const player = new Player({
  svg: $('board'),
  quality: params.get('quality') === 'low' ? 'low' : 'high',
  textScale: () => (stream ? 1 : mqPhone.matches ? 1.6 : 1),
  reducedMotion: () => mqReduce.matches,
  linkFor,
  onChange: syncControls,
});

// ------------------------------------------------------------------ 操作

const ctl = {
  first: $('btn-first'), prev: $('btn-prev'), play: $('btn-play'), next: $('btn-next'), last: $('btn-last'),
  scrub: $('scrub'), pos: $('pos'), speed: $('speed'), live: $('btn-live'), box: $('controls'),
};

function syncControls(p) {
  const n = p.last;
  ctl.scrub.max = String(n);
  ctl.scrub.value = String(p.index);
  ctl.scrub.setAttribute('aria-valuetext', p.index === 0 ? '開始前' : `ラウンド ${p.index} / ${n}`);
  ctl.pos.textContent = `${p.index} / ${n}`;
  ctl.first.disabled = ctl.prev.disabled = p.index <= 0;
  ctl.next.disabled = ctl.last.disabled = p.index >= n;
  ctl.play.disabled = n === 0;
  ctl.play.textContent = p.playing ? '❚❚' : '▶';
  ctl.play.setAttribute('aria-label', p.playing ? '停止(スペース)' : '再生(スペース)');
  ctl.play.setAttribute('aria-pressed', p.playing ? 'true' : 'false');
  ctl.speed.value = String(p.speed);
  const isLive = p.mode === 'live' && p.connection !== 'ended';
  ctl.live.hidden = !isLive || p.follow;
  ctl.box.classList.toggle('live-follow', isLive && p.follow);
  if (interacted && !p.playing && p.rec && p.mode === 'record') {
    // 停止中は URL に位置を残す(そのまま共有できる)
    const q = new URLSearchParams(location.search);
    q.set('round', String(p.index));
    q.set('autoplay', '0');
    history.replaceState(null, '', location.pathname + '?' + q.toString() + location.hash);
  }
}

let interacted = false; // 利用者が操作するまでは URL を書き換えない
for (const ev of ['click', 'input', 'keydown']) document.addEventListener(ev, () => { interacted = true; }, true);

ctl.first.addEventListener('click', () => player.first());
ctl.prev.addEventListener('click', () => player.step(-1));
ctl.next.addEventListener('click', () => player.step(1));
ctl.last.addEventListener('click', () => player.end());
ctl.play.addEventListener('click', () => player.toggle());
ctl.live.addEventListener('click', () => player.toLive());
ctl.speed.addEventListener('change', () => player.setSpeed(ctl.speed.value));
ctl.scrub.addEventListener('input', () => { player.pause(); player.go(Number(ctl.scrub.value)); });

document.addEventListener('keydown', (e) => {
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  const t = e.target;
  const tag = t && t.tagName;
  if (tag === 'SELECT' || tag === 'TEXTAREA' || (tag === 'INPUT' && t.type !== 'range')) return;
  const onButton = tag === 'BUTTON' || tag === 'SUMMARY';
  const onRange = tag === 'INPUT';
  switch (e.key) {
    case ' ': case 'k': case 'K':
      if (onButton && e.key === ' ') return; // ボタンの上のスペースはボタンを押す
      e.preventDefault(); player.toggle(); break;
    case 'ArrowRight': if (onRange) return; e.preventDefault(); player.step(1); break;
    case 'ArrowLeft': if (onRange) return; e.preventDefault(); player.step(-1); break;
    case 'Home': if (onRange) return; e.preventDefault(); player.first(); break;
    case 'End': if (onRange) return; e.preventDefault(); player.end(); break;
    case '+': case '=': player.faster(1); break;
    case '-': case '_': player.faster(-1); break;
    case 'l': case 'L': player.toLive(); break;
    default: return;
  }
});

// スマホ幅・動きの設定が変わったら描き直す
mqPhone.addEventListener('change', () => player.scene && player.draw(false));
mqReduce.addEventListener('change', () => player.scene && player.draw(false));
setInterval(() => player.tick(), 1000);

// ------------------------------------------------------------------ 読み込み

async function getJSON(url) {
  const r = await fetch(url, { headers: { Accept: 'application/json' }, cache: 'no-store' });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json();
}

function startIndex(rec) {
  const n = rec.rounds.length;
  const rp = params.get('round');
  if (rp !== null && rp !== '' && Number.isFinite(Number(rp))) return { index: Number(rp), autoplay: params.get('autoplay') === '1' };
  const ap = params.get('autoplay');
  const autoplay = ap === null ? true : ap === '1';
  return autoplay ? { index: 0, autoplay: n > 0 } : { index: n, autoplay: false };
}

function startRecord(rec) {
  const bad = checkRecord(rec);
  if (bad) { panel.setMessage(`記録を読めません: ${bad}`); player.draw(false); return; }
  player.mode = 'record';
  player.pair = rec.meta && rec.meta.pair ? rec.meta.pair : null;
  const sp = params.get('speed');
  if (sp) player.setSpeed(sp);
  const st = startIndex(rec);
  player.setRecord(rec, { index: st.index });
  if (rec.meta && rec.meta.note) panel.setNote('この記録について: ' + rec.meta.note);
  document.title = `${player.scene.names.red} 対 ${player.scene.names.blue} - プリズム・ガーデン`;
  if (st.autoplay) player.play();
}

async function loadRecordParam() {
  panel.setMessage('記録を読み込んでいます…');
  try {
    const rec = await getJSON(recordBase.href);
    panel.setMessage(null);
    startRecord(rec);
  } catch (err) {
    player.draw(false);
    panel.setMessage(`記録を読み込めませんでした(${err.message})`);
  }
}

// ---- ライブ

function applySnapshot(snap, light) {
  const players = snap.players || {};
  const nm = (s) => (players[s] && (players[s].name || (typeof players[s] === 'string' ? players[s] : null))) || null;
  player.names = { red: nm('red'), blue: nm('blue') };
  player.pair = snap.pair || null;
  player.setLiveInfo({ status: snap.status, submitted: snap.submitted || {}, deadline_at: snap.deadline_at });
  if (snap.status === 'waiting') player.connection = player.connection === 'reconnecting' ? 'reconnecting' : 'waiting';
  else if (player.connection === 'waiting') player.connection = 'live';
  const rec = snap.record;
  if (rec && !checkRecord(rec)) {
    panel.setMessage(null);
    player.setRecord(rec, { light });
  } else {
    player.rec = null;
    player.draw(false);
    panel.setMessage(snap.status === 'waiting' ? '対戦相手を待っています' : '盤の準備中です');
    syncControls(player);
  }
  document.title = `${player.scene.names.red} 対 ${player.scene.names.blue}(ライブ)- プリズム・ガーデン`;
}

async function finishLive() {
  player.connection = 'ended';
  try {
    const rec = await getJSON(`/api/matches/${encodeURIComponent(spectateId)}/record.json`);
    if (!checkRecord(rec)) player.setRecord(rec, {});
  } catch (_) {
    player.draw(false); // 記録が取れなくても、最後のスナップショットのまま表示する
  }
  syncControls(player);
}

let es = null;
let retryTimer = null;

function openEvents() {
  if (es) es.close();
  es = new EventSource(`/api/matches/${encodeURIComponent(spectateId)}/events`);
  es.addEventListener('open', () => {
    if (player.connection !== 'waiting') player.connection = 'live';
    player.tick();
  });
  es.addEventListener('snapshot', (ev) => {
    try { applySnapshot(JSON.parse(ev.data), true); } catch (err) { console.error('snapshot', err); }
  });
  es.addEventListener('end', (ev) => {
    try { if (ev.data) applySnapshot(JSON.parse(ev.data), true); } catch (_) { /* 終局の通知に中身がなくてもよい */ }
    es.close();
    es = null;
    finishLive();
  });
  es.addEventListener('error', () => {
    if (!es) return;
    if (es.readyState === EventSource.CLOSED) {
      // 自動の再接続が止まった: 少し待って最初からつなぎ直す(全体のスナップショットなので状態は壊れない)
      es = null;
      clearTimeout(retryTimer);
      retryTimer = setTimeout(openEvents, 3000);
    }
    player.connection = 'reconnecting';
    player.tick();
  });
}

async function loadLive() {
  panel.setMessage('試合を読み込んでいます…');
  let snap;
  try {
    snap = await getJSON(`/api/matches/${encodeURIComponent(spectateId)}`);
  } catch (err) {
    player.draw(false);
    panel.setMessage(String(err.message).startsWith('404') ? 'この観戦 ID の試合は見つかりませんでした' : `試合を読み込めませんでした(${err.message})`);
    return;
  }
  panel.setMessage(null);
  const sp = params.get('speed');
  if (sp) player.setSpeed(sp);
  if (snap.status === 'finished') {
    // 終局済み: 完全な記録を再生する
    player.names = null;
    let rec = snap.record;
    try { rec = await getJSON(`/api/matches/${encodeURIComponent(spectateId)}/record.json`); } catch (_) { /* スナップショットの記録を使う */ }
    if (!rec) { player.draw(false); panel.setMessage('記録がありません'); return; }
    if (!rec.meta) rec.meta = {};
    if (snap.pair && !rec.meta.pair) rec.meta.pair = snap.pair;
    startRecord(rec);
    return;
  }
  player.mode = 'live';
  player.follow = true;
  player.connection = snap.status === 'waiting' ? 'waiting' : 'live';
  const rp = params.get('round');
  applySnapshot(snap, false);
  if (rp !== null && rp !== '' && player.rec) player.go(Number(rp));
  openEvents();
}

panel.renderLegend();
if (recordParam) loadRecordParam();
else if (spectateId) loadLive();
else {
  player.draw(false);
  syncControls(player);
  const m = $('msg');
  m.hidden = false;
  m.replaceChildren(document.createTextNode('観戦する試合が指定されていません。'), document.createElement('br'));
  const a = document.createElement('a');
  a.href = location.pathname.endsWith('.html') ? 'index.html' : '/';
  a.textContent = '試合の一覧へ';
  m.appendChild(a);
}
