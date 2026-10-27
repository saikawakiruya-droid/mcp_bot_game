// scene.js: 記録(エンジンの JSON)と表示するラウンドから、描くものの一覧を作る純関数。
// DOM・時刻・乱数を使わない。Node でもブラウザでも同じ結果になる(tests/viewer/ で試験する)。
//
// 表示の位置 k: 0 = 初期盤(ラウンド 1 の前)、k = ラウンド k の解決の後(1..rounds.length)。

export const N = 9;
export const COLS = 'ABCDEFGHI';
export const PORT_ROWS = [1, 4, 7]; // 行 2・5・8(0 始まり)
export const PROTECTED = ['A2', 'B2', 'A5', 'B5', 'A8', 'B8', 'H2', 'I2', 'H5', 'I5', 'H8', 'I8'];
const DIRS = { east: [1, 0], west: [-1, 0], north: [0, -1], south: [0, 1] };
const EDGE_DIRS = { right_edge: [1, 0], left_edge: [-1, 0], top_edge: [0, -1], bottom_edge: [0, 1] };

export function parseCell(name) {
  if (typeof name !== 'string' || name.length < 2) return null;
  const x = COLS.indexOf(name[0].toUpperCase());
  const y = Number(name.slice(1)) - 1;
  if (x < 0 || !Number.isInteger(y) || y < 0 || y >= N) return null;
  return { x, y };
}

export function cellName(x, y) {
  return COLS[x] + (y + 1);
}

export const OTHER = { red: 'blue', blue: 'red' };
export const SIDE_MARK = { red: '▲', blue: '●' };
export const SIDE_JA = { red: '赤', blue: '青' };

// ------------------------------------------------------------------ 記録の扱い

/** 記録の形を確かめる。問題があれば日本語の説明、なければ null。 */
export function checkRecord(rec) {
  if (!rec || typeof rec !== 'object') return '記録が空です';
  if (rec.format !== 'prism_garden/record') return 'プリズム・ガーデンの記録ではありません';
  if (!rec.initial || !Array.isArray(rec.initial.board)) return '記録に初期盤がありません';
  if (!Array.isArray(rec.rounds)) return '記録にラウンドの一覧がありません';
  return null;
}

/** 表示できる最後の位置(= 解決済みのラウンドの数)。 */
export function lastIndex(rec) {
  return rec && Array.isArray(rec.rounds) ? rec.rounds.length : 0;
}

export function clampIndex(rec, k) {
  const n = lastIndex(rec);
  if (!Number.isFinite(k)) return n;
  return Math.max(0, Math.min(n, Math.trunc(k)));
}

/** 位置 k の盤の状態(初期盤か、ラウンドの結果)。 */
function stateAt(rec, k) {
  return k === 0 ? rec.initial : rec.rounds[k - 1];
}

// ------------------------------------------------------------------ 光の経路

/** 光の経路を、マスの中心を結ぶ折れ線(マス単位の座標)にする。
 *  始点は発射口(盤の外)、終点は出た辺か、止めた水晶の手前の辺。 */
export function beamPoints(beam) {
  const cells = (beam.cells || []).map(parseCell).filter(Boolean);
  if (!cells.length) return [];
  const d0 = DIRS[beam.direction] || (beam.port && beam.port.startsWith('blue') ? DIRS.west : DIRS.east);
  const first = cells[0];
  const pts = [[first.x - d0[0] * 0.75, first.y - d0[1] * 0.75]];
  for (const c of cells) pts.push([c.x, c.y]);
  // 最後の向き: 最後のマスが鏡なら、そこで曲がってから出る・止まるので、end_at から決める
  const last = cells[cells.length - 1];
  let dl = EDGE_DIRS[beam.end_at] || null;
  if (!dl && beam.end === 'crystal') {
    const cc = parseCell(beam.end_at);
    if (cc) dl = [Math.sign(cc.x - last.x), Math.sign(cc.y - last.y)];
  }
  if (!dl && cells.length >= 2) {
    const a = cells[cells.length - 2];
    dl = [Math.sign(last.x - a.x), Math.sign(last.y - a.y)];
  }
  if (!dl) dl = d0;
  pts.push([last.x + dl[0] * 0.5, last.y + dl[1] * 0.5]);
  return simplify(pts);
}

function simplify(pts) {
  const out = [pts[0]];
  for (let i = 1; i < pts.length - 1; i++) {
    const p = out[out.length - 1], q = pts[i], r = pts[i + 1];
    const d1 = [Math.sign(q[0] - p[0]), Math.sign(q[1] - p[1])];
    const d2 = [Math.sign(r[0] - q[0]), Math.sign(r[1] - q[1])];
    if (d1[0] !== d2[0] || d1[1] !== d2[1]) out.push(q);
  }
  out.push(pts[pts.length - 1]);
  return out;
}

export function polylineLength(pts) {
  let len = 0;
  for (let i = 1; i < pts.length; i++) len += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  return len;
}

function sceneBeams(state) {
  const out = [];
  const b = state && state.beams;
  if (!b) return out;
  for (const side of ['red', 'blue']) {
    for (const beam of b[side] || []) {
      const pts = beamPoints(beam);
      if (pts.length < 2) continue;
      const m = /row(\d)/.exec(beam.port || '');
      out.push({
        side, port: beam.port || '', row: m ? Number(m[1]) - 1 : pts[0][1],
        points: pts, length: polylineLength(pts),
        end: beam.end, endAt: beam.end_at, cells: beam.cells.length,
      });
    }
  }
  return out;
}

// ------------------------------------------------------------------ 手の説明(日本語)

export function mirrorSymbol(m) {
  return m === 'slash' || m === '/' ? '/' : '\\';
}

/** 手の短い説明(盤の吹き出し用)。 */
export function moveShort(move, status) {
  if (status === 'timeout') return '時間切れ';
  if (!move || move.action === 'pass') return 'パス';
  if (status === 'crystal') return `${move.cell} → 水晶`;
  if (status === 'same_flip') return `${move.cell} 同時に裏返し`;
  if (move.action === 'flip') return `${move.cell} 裏返し`;
  if (move.action === 'place') return `${move.cell} に ${mirrorSymbol(move.mirror)}`;
  return String(move.action || '');
}

/** 手の説明(右の欄用)。prevBoard/board は 9 本の文字列。 */
export function moveLong(move, status, prevBoard, board) {
  if (status === 'timeout') return { text: '時間切れ(パスとして扱う)', cell: null };
  if (!move || move.action === 'pass') return { text: 'パス', cell: null };
  const c = parseCell(move.cell);
  if (status === 'crystal') {
    return { text: `${move.cell} に置こうとして相手と重なり、水晶になった`, cell: move.cell };
  }
  if (move.action === 'flip') {
    const sym = (bd) => (bd && c ? symAt(bd, c.x, c.y) : '');
    const from = sym(prevBoard), to = sym(board);
    if (status === 'same_flip') return { text: `${move.cell} の鏡を両者が同時に裏返し、元のまま`, cell: move.cell };
    return { text: `${move.cell} の鏡を裏返す`, change: from && to ? `${from}→${to}` : '', cell: move.cell };
  }
  if (move.action === 'place') return { text: `${move.cell} に鏡 ${mirrorSymbol(move.mirror)} を置く`, cell: move.cell };
  return { text: String(move.action || ''), cell: null };
}

function symAt(board, x, y) {
  const ch = (board[y] || '')[x];
  if (ch === '/') return '/';
  if (ch === 'L' || ch === '\\') return '\\';
  if (ch === '#') return '水晶';
  return '';
}

const DECIDED_JA = {
  total: '合計点',
  last_round: '同点。最終ラウンドの得点で決着',
  rounds_won: '同点。相手を上回ったラウンドの数で決着',
  draw: '引き分け',
  forfeit: '不戦敗',
};
const FORFEIT_REASON_JA = {
  timeout: '3ラウンド続けて時間切れ',
  resigned: '投了',
  disconnected: '切断',
};

export function playerName(rec, side) {
  const p = rec && rec.players ? rec.players[side] : null;
  if (typeof p === 'string' && p) return p;
  if (p && typeof p === 'object' && p.name) return String(p.name);
  return SIDE_JA[side];
}

/** 結果の説明。result は Match.result() の形。 */
export function resultText(result, names) {
  if (!result) return null;
  const nm = (s) => (names && names[s]) || SIDE_JA[s];
  const sc = result.score || { red: 0, blue: 0 };
  const score = `${sc.red} 対 ${sc.blue}`;
  let headline;
  if (result.winner === 'red' || result.winner === 'blue') {
    headline = `${SIDE_MARK[result.winner]} ${nm(result.winner)} の勝ち`;
  } else {
    headline = '引き分け';
  }
  let how = DECIDED_JA[result.decided_by] || String(result.decided_by || '');
  if (result.decided_by === 'forfeit' && result.forfeit) {
    const r = FORFEIT_REASON_JA[result.forfeit.reason] || String(result.forfeit.reason || '');
    how = result.forfeit.loser ? `${nm(result.forfeit.loser)} の不戦敗(${r})` : `両者の不戦敗(${r})`;
  }
  return { winner: result.winner, headline, score, how };
}

/**
 * 終局の大きな札と上の帯の文字。終わった2試合1組(最後の試合の終局を表示中)なら組の勝者、
 * それ以外はその試合の勝者。終局でなければ null。
 * 返り値: { kind: 'pair' | 'game', headline, sub, side: 'red' | 'blue' | null }
 */
export function finalBanner(s) {
  if (!s || !s.result) return null;
  const p = s.pair;
  if (p && p.result && s.finished && p.index === p.of) {
    const m = p.result.margin;
    const how = p.result.decidedBy === 'margin' && m !== null && m !== undefined ? `2試合の得点差 ${Math.abs(m)}`
      : p.result.decidedBy === 'games_won' ? '得点差が同じで、勝った試合の数'
      : p.result.decidedBy === 'forfeit' ? '不戦敗' : '';
    const sub = [how, `${p.index}試合目は ${s.result.headline}(${s.result.score})`].filter(Boolean).join('・');
    return { kind: 'pair', headline: p.result.text, sub, side: null };
  }
  const side = s.result.winner === 'red' || s.result.winner === 'blue' ? s.result.winner : null;
  return { kind: 'game', headline: s.result.headline, sub: `${s.result.score}・${s.result.how}`, side };
}

export function leadText(red, blue, names) {
  const d = red - blue;
  if (d === 0) return '同点';
  const s = d > 0 ? 'red' : 'blue';
  const nm = (names && names[s]) || SIDE_JA[s];
  return `${SIDE_MARK[s]} ${nm} が ${Math.abs(d)} 点リード`;
}

// ------------------------------------------------------------------ 本体

/**
 * 記録と位置から、描くもの一式を作る。
 * opts.live: {status, submitted:{red,blue}, deadline_at} (ライブで最新の位置を表示しているときだけ)
 * opts.pair: 2試合1組の情報(スナップショットの pair か、記録の meta.pair)
 */
export function buildScene(rec, k, opts = {}) {
  const err = checkRecord(rec);
  if (err) return emptyScene(err, opts);
  k = clampIndex(rec, k);
  const n = lastIndex(rec);
  const maxRounds = rec.max_rounds || 15;
  const st = stateAt(rec, k);
  const prev = k > 0 ? stateAt(rec, k - 1) : null;
  const rd = k > 0 ? rec.rounds[k - 1] : null;
  const names = pickNames(rec, opts);

  const board = st.board || [];
  const light = st.light || [];
  const locked = new Set(k > 0 ? (rd.locked_next || []) : []);
  const prot = new Set(PROTECTED);

  // 直前の手で変わったマス
  const changed = new Map();
  if (rd) {
    for (const side of ['red', 'blue']) {
      const mv = rd.moves && rd.moves[side];
      const status = rd.status && rd.status[side];
      if (!mv || !mv.cell || status === 'timeout' || mv.action === 'pass') continue;
      if (status === 'crystal') changed.set(mv.cell, 'crystallized');
      else if (status === 'same_flip') changed.set(mv.cell, 'same_flip');
      else if (mv.action === 'flip') changed.set(mv.cell, 'flipped');
      else if (mv.action === 'place') changed.set(mv.cell, 'placed');
    }
  }

  const prevLight = prev ? prev.light || [] : null;
  const cells = [];
  const counts = { R: 0, B: 0, W: 0 };
  for (let y = 0; y < N; y++) {
    for (let x = 0; x < N; x++) {
      const name = cellName(x, y);
      const b = (board[y] || '')[x] || '.';
      const l = (light[y] || '')[x] || '.';
      let piece = null;
      if (b === '/') piece = 'slash';
      else if (b === 'L' || b === '\\') piece = 'backslash';
      else if (b === '#') piece = 'crystal';
      const floor = l === 'R' || l === 'B' || l === 'W' ? l : '.';
      if (floor !== '.') counts[floor]++;
      const pl = prevLight ? (prevLight[y] || '')[x] || '.' : null;
      const pb = prev ? ((prev.board || [])[y] || '')[x] || '.' : null;
      cells.push({
        x, y, name, piece, floor,
        locked: locked.has(name) && (piece === 'slash' || piece === 'backslash'),
        protected: prot.has(name),
        changed: changed.get(name) || null,
        floorChanged: pl !== null && normFloor(pl) !== floor,
        prevPiece: pb === null ? null : pb === '/' ? 'slash' : (pb === 'L' || pb === '\\') ? 'backslash' : pb === '#' ? 'crystal' : null,
      });
    }
  }

  // 直前の手
  let moves = null;
  if (rd) {
    moves = {};
    for (const side of ['red', 'blue']) {
      const mv = (rd.moves && rd.moves[side]) || { action: 'pass' };
      const status = (rd.status && rd.status[side]) || 'applied';
      const long = moveLong(mv, status, prev && prev.board, board);
      moves[side] = {
        side, move: mv, status, short: moveShort(mv, status), text: long.text, change: long.change || '',
        cell: long.cell, gained: (rd.gained || {})[side] || 0,
        rejected: (rd.rejected || []).filter((r) => r.color === side).map((r) => (r.error && r.error.code) || 'rejected'),
        rejectedCount: rd.rejected_count && typeof rd.rejected_count[side] === 'number' ? rd.rejected_count[side] : (rd.rejected || []).filter((r) => r.color === side).length,
      };
    }
  }

  // 一言(そのラウンドに添えられたもの)
  const comments = [];
  if (rd && rd.comments) {
    for (const side of ['red', 'blue']) {
      const t = rd.comments[side];
      if (typeof t === 'string' && t.trim()) comments.push({ side, name: names[side], text: t.trim() });
    }
  }

  const totals = k > 0 ? { ...rd.total } : { red: 0, blue: 0 };
  const gained = k > 0 ? { ...rd.gained } : { red: 0, blue: 0 };
  const history = rec.rounds.slice(0, k).map((r) => ({ round: r.round, gained: { ...r.gained }, total: { ...r.total } }));

  const finishedHere = !!(rec.finished && k === n);
  const result = finishedHere ? resultText(rec.result, names) : null;

  const scene = {
    ok: true,
    index: k,
    lastIndex: n,
    round: k,
    maxRounds,
    roundLabel: k === 0 ? '開始前' : `ラウンド ${k}`,
    names,
    cells,
    beams: sceneBeams(st),
    prevBeams: prev ? sceneBeams(prev) : [],
    counts,
    totals,
    gained,
    tug: tugRatio(totals.red, totals.blue),
    lead: leadText(totals.red, totals.blue, names),
    moves,
    events: rd ? (rd.events || []).map((e) => ({ type: e.type, cell: e.cell })) : [],
    locked: [...locked].filter((c) => cells.some((x) => x.name === c && x.locked)),
    comments,
    history,
    finished: finishedHere,
    result,
    live: opts.live && k === n && !rec.finished ? normLive(opts.live) : null,
    pair: normPair(opts.pair || (rec.meta && rec.meta.pair), names, opts.seriesResult),
    note: rec.meta && typeof rec.meta.note === 'string' ? rec.meta.note : null,
  };
  scene.summary = summaryText(scene);
  scene.listing = coordinateListing(scene);
  scene.announce = announceText(scene);
  return scene;
}

function normFloor(ch) {
  return ch === 'R' || ch === 'B' || ch === 'W' ? ch : '.';
}

export function tugRatio(red, blue) {
  const s = red + blue;
  return s > 0 ? red / s : 0.5;
}

function normLive(live) {
  return {
    status: live.status || 'playing',
    submitted: { red: !!(live.submitted && live.submitted.red), blue: !!(live.submitted && live.submitted.blue) },
    deadlineAt: parseDeadline(live.deadline_at),
  };
}

/** deadline_at を ms の時刻にする(ISO の文字列、秒、ミリ秒を受け付ける)。読めなければ null。 */
export function parseDeadline(v) {
  if (v === null || v === undefined || v === '') return null;
  if (typeof v === 'number' && Number.isFinite(v)) return v < 1e12 ? v * 1000 : v;
  if (typeof v === 'string') {
    const t = Date.parse(v);
    if (Number.isFinite(t)) return t;
    const f = Number(v);
    if (Number.isFinite(f)) return f < 1e12 ? f * 1000 : f;
  }
  return null;
}

/**
 * 2試合1組の情報を表示用にそろえる。形が分からなければ null。
 * 受け付ける形: (1) サーバーのスナップショットの pair
 *   {enabled, game_number, games_in_match, games: [{game, players: {red: {name}, blue: {name}}, result}]}
 *   組の結果はスナップショットの result(seriesResult: {winner: 名前|"draw", decided_by, margin_player0})
 * (2) 見本の記録の meta.pair {index, of, a, b, games: [{index, record, result}], result: pair_result}
 */
export function normPair(p, names, seriesResult) {
  if (!p || typeof p !== 'object') return null;
  if ('game_number' in p || 'games_in_match' in p || 'enabled' in p) return normServerPair(p, seriesResult);
  const index = Number(p.index || p.game || p.game_index || 0) || null;
  const of = Number(p.of || p.games_total || 2) || 2;
  const a = p.a || (p.players && p.players.a) || null;
  const b = p.b || (p.players && p.players.b) || null;
  const games = Array.isArray(p.games) ? p.games.map((g, i) => {
    const idx = Number(g.index || i + 1);
    return {
      index: idx,
      redName: idx === 1 ? a : b,
      blueName: idx === 1 ? b : a,
      spectateId: g.spectate_id || null,
      record: g.record || null,
      status: g.status || (g.result ? 'finished' : null),
      result: g.result || null,
    };
  }) : [];
  let pairResult = null;
  if (p.result && p.result.winner) {
    const w = p.result.winner;
    const wn = w === 'A' ? a : w === 'B' ? b : null;
    pairResult = {
      winner: w,
      text: w === 'draw' ? '組は引き分け' : `組の勝ち: ${wn || w}`,
      margin: typeof p.result.margin_a === 'number' ? p.result.margin_a : null,
      decidedBy: p.result.decided_by || null,
    };
  }
  // A がこの試合で赤か青か(1試合目は A が赤、2試合目は A が青)
  let aSide = null;
  if (a && names) aSide = names.red === a ? 'red' : names.blue === a ? 'blue' : null;
  if (!aSide && index) aSide = index === 1 ? 'red' : 'blue';
  return { pairId: p.pair_id || null, index, of, a, b, aSide, games, result: pairResult };
}

function normServerPair(p, sr) {
  const of = Number(p.games_in_match || 1);
  if (p.enabled === false || of < 2) return null;
  const index = Number(p.game_number || 1);
  const nm = (g, side) => (g && g.players && g.players[side] && g.players[side].name) || null;
  const games = [];
  for (let i = 1; i <= of; i++) {
    const g = (p.games || []).find((x) => Number(x.game) === i) || null;
    games.push({
      index: i, redName: nm(g, 'red'), blueName: nm(g, 'blue'), spectateId: null, record: null,
      status: g ? (g.result ? 'finished' : 'playing') : 'waiting', result: g ? g.result || null : null,
    });
  }
  const a = games[0].redName, b = games[0].blueName;
  if (games[1] && !games[1].redName) { games[1].redName = b; games[1].blueName = a; }
  let result = null;
  if (sr && sr.decided_by && sr.decided_by !== 'unfinished' && sr.decided_by !== 'cancelled') {
    const draw = !sr.winner || sr.winner === 'draw';
    result = {
      winner: draw ? 'draw' : sr.winner,
      text: draw ? '組は引き分け' : `組の勝ち: ${sr.winner}`,
      margin: typeof sr.margin_player0 === 'number' ? sr.margin_player0 : null,
      decidedBy: sr.decided_by,
    };
  }
  return { pairId: null, index, of, a, b, aSide: index === 1 ? 'red' : 'blue', games, result };
}

/**
 * 記録の JSON(エンジンの1試合の記録か、サーバーの組全体の記録)を、試合の記録の列にする。
 * 戻り値: {records: [試合の記録...], pair: pair の元データ|null, result: 組の結果|null}
 */
export function seriesFromRecord(x) {
  if (x && x.format === 'prism_garden/match_record') {
    const records = (x.games || []).filter((g) => !checkRecord(g));
    const n = x.pair ? 2 : 1;
    const pair = x.pair ? {
      enabled: true, game_number: records.length, games_in_match: n,
      games: records.map((g, i) => ({
        game: i + 1, result: g.result || null,
        players: { red: { name: playerName(g, 'red') }, blue: { name: playerName(g, 'blue') } },
      })),
    } : null;
    return { records, pair, result: x.result || null };
  }
  if (checkRecord(x)) return { records: [], pair: null, result: null };
  return { records: [x], pair: (x.meta && x.meta.pair) || null, result: null };
}

/** スナップショットから試合の記録の列を作る(前の試合の記録 + 今の試合の記録)。 */
export function seriesFromSnapshot(snap) {
  const p = snap && snap.pair;
  const prev = p && Array.isArray(p.previous_records) ? p.previous_records : [];
  const records = [...prev, snap && snap.record].filter((r) => r && !checkRecord(r));
  const pair = p && p.enabled !== false && Number(p.games_in_match || 1) > 1 ? p : null;
  return { records, pair, result: (snap && snap.result) || null };
}

// ------------------------------------------------------------------ 文字の要約(アクセシビリティ)

export function summaryText(s) {
  const parts = [];
  parts.push(`プリズム・ガーデンの盤(9×9)。${s.round === 0 ? '開始前' : `ラウンド ${s.round} / ${s.maxRounds} の後`}。`);
  parts.push(`合計 赤 ${s.names.red} ${s.totals.red} 点、青 ${s.names.blue} ${s.totals.blue} 点。${s.lead}。`);
  if (s.round > 0) {
    parts.push(`このラウンドの光: 赤だけ ${s.counts.R} マス、青だけ ${s.counts.B} マス、両方 ${s.counts.W} マス。`);
  }
  const mirrors = s.cells.filter((c) => c.piece === 'slash' || c.piece === 'backslash').length;
  const crystals = s.cells.filter((c) => c.piece === 'crystal').length;
  parts.push(`鏡 ${mirrors} 枚、水晶 ${crystals} 個。`);
  if (s.locked.length) parts.push(`ロック中: ${s.locked.join('・')}。`);
  if (s.result) parts.push(`終局: ${s.result.headline}(${s.result.score}、${s.result.how})。`);
  return parts.join('');
}

export function announceText(s) {
  if (s.round === 0) return `開始前。${s.names.red} 対 ${s.names.blue}。`;
  const mv = s.moves;
  const one = (side) => `${SIDE_JA[side]} ${mv[side].short} +${mv[side].gained}`;
  let t = `ラウンド ${s.round}: ${one('red')}、${one('blue')}。合計 ${s.totals.red} 対 ${s.totals.blue}、${s.lead}。`;
  for (const e of s.events) {
    if (e.type === 'crystal') t += `${e.cell} が水晶になった。`;
    if (e.type === 'same_flip') t += `${e.cell} を両者が同時に裏返した。`;
  }
  if (s.result) t += `終局。${s.result.headline}、${s.result.score}。`;
  return t;
}

export function coordinateListing(s) {
  const by = (pred) => s.cells.filter(pred).map((c) => c.name);
  return [
    { label: '鏡 /', items: by((c) => c.piece === 'slash') },
    { label: '鏡 \\', items: by((c) => c.piece === 'backslash') },
    { label: '水晶', items: by((c) => c.piece === 'crystal') },
    { label: 'ロック中', items: s.locked.slice() },
    { label: '赤だけが照らす', items: by((c) => c.floor === 'R') },
    { label: '青だけが照らす', items: by((c) => c.floor === 'B') },
    { label: '両方が照らす', items: by((c) => c.floor === 'W') },
  ];
}

function pickNames(rec, opts) {
  const o = (opts && opts.names) || {};
  const f = (s) => (typeof o[s] === 'string' && o[s] ? o[s] : rec ? playerName(rec, s) : SIDE_JA[s]);
  return { red: f('red'), blue: f('blue') };
}

function emptyScene(error, opts = {}) {
  const cells = [];
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    cells.push({ x, y, name: cellName(x, y), piece: null, floor: '.', locked: false, protected: PROTECTED.includes(cellName(x, y)), changed: null, floorChanged: false, prevPiece: null });
  }
  const names = pickNames(null, opts);
  return {
    ok: false, error, index: 0, lastIndex: 0, round: 0, maxRounds: 15, roundLabel: '開始前', names, cells,
    beams: [], prevBeams: [], counts: { R: 0, B: 0, W: 0 }, totals: { red: 0, blue: 0 }, gained: { red: 0, blue: 0 },
    tug: 0.5, lead: '同点', moves: null, events: [], locked: [], comments: [], history: [], finished: false, result: null,
    live: opts.live ? normLive(opts.live) : null, pair: null, note: null,
    summary: 'プリズム・ガーデンの盤(9×9)。まだ記録がありません。', listing: [], announce: '',
  };
}
