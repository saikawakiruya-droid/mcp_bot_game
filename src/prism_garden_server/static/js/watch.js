// watch.js: 観戦ページの入口。URL を読み、記録(?record=)かライブ(/watch/{id})を選んでプレイヤーにつなぐ。
//
// 1つの観戦 ID は「組」(1試合、または色を入れ替えた2試合)。試合の記録の列(series.records)を持ち、
// 表示する試合(series.sel)を選んでプレイヤーに渡す。ライブは最新の試合だけ。
//
// URL の引数:
//   ?record=<URL>   記録の JSON を読み込んで再生する(エンジンの1試合の記録か、サーバーの組全体の記録)
//   ?id=<観戦 ID>    /watch/{id} の代わり
//   ?game=<1|2>     2試合1組のとき、最初に表示する試合
//   ?round=<n>      最初に表示するラウンド(0 = 開始前)
//   ?speed=<0.5|1|2|4>
//   ?autoplay=<0|1> 自動で再生するか。round を指定しないときの既定は 1(1試合目の開始前から再生)
//   ?layout=stream  配信用(背景を透明、右の欄と操作なし、文字大きめ)
//   ?quality=low    発光をぼかしでなく線の重ねで出す(重い端末向け)

import { Player } from './player.js';
import { checkRecord, lastIndex, parseDeadline, seriesFromRecord, seriesFromSnapshot } from './scene.js';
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
const apiBase = spectateId ? `/api/matches/${encodeURIComponent(spectateId)}` : null;

// 組の状態
const series = {
  records: [], // 試合の記録(1試合目、2試合目)
  pair: null, // pair の元データ
  result: null, // 組の結果
  sel: 0, // 表示中の試合(0 始まり)
  live: false, // ライブの組か(終局したら false)
  snapNames: null, // スナップショットの今の試合の名前
};

// このページの URL(# の前まで)。/watch/{id} では <base href="/static/"> が入るので、
// 「#…」だけのリンクは /static/#… を指してしまう。同じページの中のリンクは必ずこれを前に付ける
function here() { return location.pathname + location.search; }

// HTML に書いた「#…」だけのリンク(スキップリンクなど)を、このページの URL に付け直す
for (const a of document.querySelectorAll('a[href^="#"]')) a.setAttribute('href', here() + a.getAttribute('href'));

function linkFor(game) {
  if (series.records[game.index - 1]) return `${here()}#game=${game.index}`;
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
  onEnded: playNextGame,
  onLive: goLive,
});

function pairFor(i) {
  const p = series.pair;
  if (!p) return null;
  if ('game_number' in p || 'games_in_match' in p) return { ...p, game_number: i + 1 };
  return p;
}

/** 試合 i(0 始まり)を表示する。opts.index: 位置、opts.follow: ライブで最新を追う。 */
function selectGame(i, opts = {}) {
  if (!series.records.length) return;
  i = Math.max(0, Math.min(series.records.length - 1, i));
  const changed = i !== series.sel || player.rec !== series.records[i];
  series.sel = i;
  const latest = i === series.records.length - 1;
  player.mode = series.live && latest ? 'live' : 'record';
  player.follow = player.mode === 'live' && !!opts.follow;
  player.pair = pairFor(i);
  player.seriesResult = series.result;
  player.names = latest && series.live ? series.snapNames : null;
  player.liveAvailable = series.live;
  const rec = series.records[i];
  const index = opts.follow ? lastIndex(rec) : opts.index !== undefined ? opts.index : changed ? lastIndex(rec) : player.index;
  if (changed) player.index = -1; // 試合が変わったら動きを付けない
  player.setRecord(rec, { index });
  setTitle();
}

function setTitle() {
  if (!player.scene) return;
  const n = player.scene.names;
  document.title = `${n.red} 対 ${n.blue}${player.mode === 'live' ? '(ライブ)' : ''} - プリズム・ガーデン`;
}

function playNextGame(p) {
  // 自動再生で1試合目が終わったら、少し置いて2試合目へ(記録の再生のときだけ)
  if (p.mode !== 'record' || series.sel >= series.records.length - 1) return;
  if (series.live && series.sel + 1 === series.records.length - 1) return; // 次はライブの試合: 自動では移らない
  setTimeout(() => {
    selectGame(series.sel + 1, { index: 0 });
    player.play();
  }, 2400 / player.speed);
}

function goLive() {
  if (!series.live) return;
  player.pause();
  selectGame(series.records.length - 1, { follow: true });
}

// ------------------------------------------------------------------ 操作

const ctl = {
  first: $('btn-first'), prev: $('btn-prev'), play: $('btn-play'), next: $('btn-next'), last: $('btn-last'),
  scrub: $('scrub'), pos: $('pos'), speed: $('speed'), live: $('btn-live'), box: $('controls'),
};

let interacted = false; // 利用者が操作するまでは URL を書き換えない
for (const ev of ['click', 'input', 'keydown']) document.addEventListener(ev, () => { interacted = true; }, true);

function syncControls(p) {
  const n = p.last;
  ctl.scrub.max = String(n);
  ctl.scrub.value = String(Math.max(0, p.index));
  ctl.scrub.setAttribute('aria-valuetext', p.index <= 0 ? '開始前' : `ラウンド ${p.index} / ${n}`);
  ctl.pos.textContent = `${Math.max(0, p.index)} / ${n}`;
  ctl.first.disabled = ctl.prev.disabled = p.index <= 0;
  ctl.next.disabled = ctl.last.disabled = p.index >= n;
  ctl.play.disabled = n === 0;
  ctl.play.textContent = p.playing ? '❚❚' : '▶';
  ctl.play.setAttribute('aria-label', p.playing ? '停止(スペース)' : '再生(スペース)');
  ctl.play.setAttribute('aria-pressed', p.playing ? 'true' : 'false');
  ctl.speed.value = String(p.speed);
  const following = p.mode === 'live' && p.follow;
  ctl.live.hidden = !p.liveAvailable || following;
  ctl.box.classList.toggle('live-follow', following && p.liveAvailable);
  if (interacted && !p.playing && p.rec && !series.live) {
    // 停止中は URL に位置を残す(そのまま共有できる)
    const q = new URLSearchParams(location.search);
    if (series.records.length > 1) q.set('game', String(series.sel + 1));
    q.set('round', String(Math.max(0, p.index)));
    q.set('autoplay', '0');
    history.replaceState(null, '', location.pathname + '?' + q.toString());
  }
}

ctl.first.addEventListener('click', () => player.first());
ctl.prev.addEventListener('click', () => player.step(-1));
ctl.next.addEventListener('click', () => player.step(1));
ctl.last.addEventListener('click', () => player.end());
ctl.play.addEventListener('click', () => player.toggle());
ctl.live.addEventListener('click', () => goLive());
ctl.speed.addEventListener('change', () => player.setSpeed(ctl.speed.value));
ctl.scrub.addEventListener('input', () => { player.pause(); player.go(Number(ctl.scrub.value)); });

// 2試合1組の欄の「n試合目」: 同じページの中で試合を切り替える
document.addEventListener('click', (e) => {
  const a = e.target.closest && e.target.closest('a[href*="#game="]');
  if (!a) return;
  e.preventDefault();
  player.pause();
  const href = a.getAttribute('href');
  selectGame(Number(href.slice(href.indexOf('#game=') + 6)) - 1, {});
});

document.addEventListener('keydown', (e) => {
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  const t = e.target;
  const tag = t && t.tagName;
  if (tag === 'SELECT' || tag === 'TEXTAREA' || (tag === 'INPUT' && t.type !== 'range')) return;
  const onButton = tag === 'BUTTON' || tag === 'SUMMARY' || tag === 'A';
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
    case 'l': case 'L': goLive(); break;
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

/** 記録(1試合か組全体)を再生する。 */
function startSeries(x) {
  const sr = seriesFromRecord(x);
  if (!sr.records.length) {
    player.draw(false);
    panel.setMessage(`記録を読めません: ${checkRecord(x) || '試合の記録がありません'}`);
    return;
  }
  series.records = sr.records;
  series.pair = sr.pair;
  series.result = sr.result;
  series.live = false;
  const sp = params.get('speed');
  if (sp) player.setSpeed(sp);
  const rp = params.get('round');
  const gp = Number(params.get('game'));
  const hasRound = rp !== null && rp !== '' && Number.isFinite(Number(rp));
  const ap = params.get('autoplay');
  const autoplay = hasRound ? ap === '1' : ap === null ? true : ap === '1';
  let game = gp >= 1 ? gp - 1 : autoplay && !hasRound ? 0 : sr.records.length - 1;
  game = Math.max(0, Math.min(sr.records.length - 1, game));
  const rec = sr.records[game];
  const index = hasRound ? Number(rp) : autoplay ? 0 : lastIndex(rec);
  series.sel = -1;
  selectGame(game, { index });
  const note = rec.meta && typeof rec.meta.note === 'string' ? rec.meta.note : null;
  panel.setNote(note ? 'この記録について: ' + note : null);
  if (autoplay && lastIndex(rec) > 0) player.play();
}

async function loadRecordParam() {
  panel.setMessage('記録を読み込んでいます…');
  try {
    const x = await getJSON(recordBase.href);
    panel.setMessage(null);
    startSeries(x);
  } catch (err) {
    player.draw(false);
    panel.setMessage(`記録を読み込めませんでした(${err.message})`);
  }
}

// ---- ライブ

function namesOf(snap) {
  const players = snap.players || {};
  const nm = (s) => (players[s] && (typeof players[s] === 'string' ? players[s] : players[s].name)) || null;
  return { red: nm('red'), blue: nm('blue') };
}

function applySnapshot(snap) {
  if (!snap || typeof snap !== 'object' || !('status' in snap)) return; // 中身のない通知(終局の end など)
  const prevCount = series.records.length;
  const wasFollowing = prevCount === 0 || (player.mode === 'live' && player.follow);
  const sr = seriesFromSnapshot(snap);
  series.snapNames = namesOf(snap);
  series.pair = sr.pair;
  series.result = sr.result;
  if (snap.status === 'finished') series.live = false;
  player.setLiveInfo({ status: snap.status, submitted: snap.submitted || {}, deadline_at: snap.deadline_at });
  player.liveExtra = { phase: snap.phase || null, nextGameAt: parseDeadline(snap.next_game_starts_by) };
  if (snap.status === 'waiting') player.connection = player.connection === 'reconnecting' ? 'reconnecting' : 'waiting';
  else if (player.connection === 'waiting') player.connection = 'live';
  if (!sr.records.length) {
    series.records = [];
    player.rec = null;
    player.names = series.snapNames;
    player.liveAvailable = series.live;
    player.draw(false);
    panel.setMessage(snap.status === 'waiting' ? '対戦相手を待っています' : '盤の準備中です');
    syncControls(player);
    setTitle();
    return;
  }
  panel.setMessage(null);
  const sameGame = series.records.length === sr.records.length;
  series.records = sr.records;
  const latest = sr.records.length - 1;
  if (!sameGame && wasFollowing) {
    selectGame(latest, { follow: true }); // 新しい試合が始まった(または最初の受信)
  } else if (series.sel === latest && player.mode === 'live') {
    player.pair = pairFor(latest);
    player.seriesResult = series.result;
    player.names = series.snapNames;
    player.setRecord(sr.records[latest], { light: true });
  } else {
    // 前の試合を見ている: 表示はそのまま。前の試合の記録だけ差し替える(同じ内容)
    series.records[series.sel] = sr.records[series.sel] || series.records[series.sel];
    player.liveAvailable = series.live;
    syncControls(player);
  }
  setTitle();
}

async function finishLive() {
  player.connection = 'ended';
  series.live = false;
  const following = player.mode === 'live' && player.follow;
  try {
    const x = await getJSON(`${apiBase}/record.json`);
    const sr = seriesFromRecord(x);
    if (sr.records.length) {
      series.records = sr.records;
      if (sr.pair) series.pair = sr.pair;
      series.result = sr.result || series.result;
    }
  } catch (_) {
    // 記録が取れなくても、最後のスナップショットのまま表示する
  }
  // 最後のラウンドの動きを切らないよう、少し待ってから記録の再生に切り替える
  setTimeout(() => {
    const sel = following ? series.records.length - 1 : series.sel;
    const keep = player.index;
    series.sel = -1;
    selectGame(sel, { index: following ? lastIndex(series.records[sel]) : keep });
    syncControls(player);
  }, following && !mqReduce.matches ? 1800 / player.speed : 0);
}

let es = null;
let retryTimer = null;

function openEvents() {
  if (es) es.close();
  es = new EventSource(`${apiBase}/events`);
  es.addEventListener('open', () => {
    if (player.connection !== 'waiting' && player.connection !== 'ended') player.connection = 'live';
    player.tick();
  });
  es.addEventListener('snapshot', (ev) => {
    try { applySnapshot(JSON.parse(ev.data)); } catch (err) { console.error('snapshot', err); }
  });
  es.addEventListener('end', (ev) => {
    try { if (ev.data) applySnapshot(JSON.parse(ev.data)); } catch (_) { /* 終局の通知に中身がなくてもよい */ }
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
    snap = await getJSON(apiBase);
  } catch (err) {
    player.draw(false);
    panel.setMessage(String(err.message).startsWith('404') ? 'この観戦 ID の試合は見つかりませんでした' : `試合を読み込めませんでした(${err.message})`);
    return;
  }
  panel.setMessage(null);
  if (snap.status === 'finished') {
    // 終局済み: 組全体の記録を再生する
    let x = null;
    try { x = await getJSON(`${apiBase}/record.json`); } catch (_) { /* スナップショットから作る */ }
    if (!x || !seriesFromRecord(x).records.length) {
      const sr = seriesFromSnapshot(snap);
      x = sr.records.length ? { format: 'prism_garden/match_record', pair: !!sr.pair, games: sr.records, result: sr.result } : null;
    }
    if (!x) { player.draw(false); panel.setMessage('記録がありません'); return; }
    startSeries(x);
    return;
  }
  const sp = params.get('speed');
  if (sp) player.setSpeed(sp);
  series.live = true;
  player.connection = snap.status === 'waiting' ? 'waiting' : 'live';
  applySnapshot(snap);
  const rp = params.get('round');
  const gp = Number(params.get('game'));
  const hasRound = rp !== null && rp !== '' && Number.isFinite(Number(rp));
  if (series.records.length && ((gp >= 1 && gp - 1 !== series.sel) || hasRound)) {
    // ?game= と ?round= で前の試合・前のラウンドを開く(「ライブへ」で戻れる)
    const g = gp >= 1 ? Math.min(gp, series.records.length) - 1 : series.sel;
    selectGame(g, { index: hasRound ? Number(rp) : lastIndex(series.records[g]) });
  }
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
