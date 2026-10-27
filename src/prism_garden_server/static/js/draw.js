// draw.js: scene(scene.js の結果)から、盤の SVG の木(仮想の要素)を作る純関数。
// DOM を使わないので Node で試験できる。DOM にするのは dom.js。
//
// 層(上から下の順に描く。どれも独立した <g>):
//   floor(床) / grid(格子) / guide(保護マス・発射口) / light(光: ghost・glow・core) /
//   pieces(鏡・水晶) / marks(直前の手・ロック・出来事) / tags(吹き出し)
// 光の層は <g data-layer="light"> 1つにまとめてあり、ここだけ <canvas> に差し替えられる。
// 発光(にじみ)は静的。動かすのは core の線(stroke-dashoffset)と不透明度だけ(dom.js)。

import { N, PORT_ROWS, SIDE_MARK } from './scene.js';

export const C = 60; // 1マスの大きさ
export const OX = 70; // 盤の左上
export const OY = 46;
export const VIEW_W = OX + N * C + 70;
export const VIEW_H = OY + N * C + 22;

export const COLORS = {
  bg: '#0B1020', red: '#FF4D6D', blue: '#3DD6F5', white: '#F4F6FF', crystal: '#A98BFF', lock: '#FFC857',
  ink: '#E9ECF8', dim: '#5D6690',
};

export const px = (x) => OX + (x + 0.5) * C;
export const py = (y) => OY + (y + 0.5) * C;

/** 仮想の要素。t: タグ、a: 属性、c: 子、text: 文字。 */
export function h(t, a, ...c) {
  const node = { t, a: a || {}, c: [] };
  for (const x of c.flat(Infinity)) {
    if (x === null || x === undefined || x === false) continue;
    if (typeof x === 'string' || typeof x === 'number') node.text = String(x);
    else node.c.push(x);
  }
  return node;
}

const f1 = (v) => Math.round(v * 10) / 10;

export function pathD(points) {
  return 'M' + points.map((p) => `${f1(px(p[0]))} ${f1(py(p[1]))}`).join(' L');
}

// ------------------------------------------------------------------ 定義(模様・グラデーション)

function defs(opts) {
  return h('defs', {},
    h('pattern', { id: 'pg-fr', width: 9, height: 9, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' },
      h('rect', { width: 9, height: 9, fill: 'rgba(255,77,109,.13)' }),
      h('rect', { width: 3, height: 9, fill: 'rgba(255,77,109,.34)' })),
    h('pattern', { id: 'pg-fb', width: 10, height: 10, patternUnits: 'userSpaceOnUse' },
      h('rect', { width: 10, height: 10, fill: 'rgba(61,214,245,.12)' }),
      h('circle', { cx: 5, cy: 5, r: 1.9, fill: 'rgba(61,214,245,.6)' })),
    h('linearGradient', { id: 'pg-mir', x1: 0, y1: 0, x2: 1, y2: 1 },
      h('stop', { offset: 0, 'stop-color': '#ffffff' }),
      h('stop', { offset: 0.5, 'stop-color': '#9aa6c8' }),
      h('stop', { offset: 1, 'stop-color': '#e8ecff' })),
    h('radialGradient', { id: 'pg-cry', cx: 0.4, cy: 0.35, r: 0.8 },
      h('stop', { offset: 0, 'stop-color': '#E4D9FF' }),
      h('stop', { offset: 0.45, 'stop-color': '#A98BFF' }),
      h('stop', { offset: 1, 'stop-color': '#5531c9' })),
    opts.quality === 'low' ? null :
      h('filter', { id: 'pg-glow', x: '-50%', y: '-50%', width: '200%', height: '200%' },
        h('feGaussianBlur', { stdDeviation: 5 })));
}

// ------------------------------------------------------------------ 各層

function floorLayer(s) {
  const fill = { R: 'url(#pg-fr)', B: 'url(#pg-fb)', W: 'rgba(255,255,255,.11)', '.': 'rgba(255,255,255,.015)' };
  return h('g', { 'data-layer': 'floor' },
    // 盤の下地(通常は見えない。配信用で背景が透明なときに盤を読めるようにする)
    h('rect', { x: OX - 44, y: OY - 34, width: N * C + 44 + 70, height: N * C + 34 + 14, rx: 14, class: 'board-base', fill: COLORS.bg }),
    s.cells.map((c) => h('rect', {
      x: OX + c.x * C, y: OY + c.y * C, width: C, height: C, fill: fill[c.floor],
      class: `floor floor-${c.floor === '.' ? 'none' : c.floor}${c.floorChanged ? ' chg' : ''}`,
      'data-cell': c.name,
    })));
}

function gridLayer() {
  const lines = [];
  for (let k = 0; k <= N; k++) {
    lines.push(h('line', { x1: OX + k * C, y1: OY, x2: OX + k * C, y2: OY + N * C }));
    lines.push(h('line', { x1: OX, y1: OY + k * C, x2: OX + N * C, y2: OY + k * C }));
  }
  return h('g', { 'data-layer': 'grid' },
    h('g', { stroke: 'rgba(255,255,255,.07)' }, lines),
    h('rect', { x: OX, y: OY, width: N * C, height: N * C, fill: 'none', stroke: 'rgba(255,255,255,.18)', 'stroke-width': 1.5, rx: 4 }));
}

function guideLayer(s, opts) {
  const K = opts.textScale || 1;
  const out = [];
  // 列・行の見出し
  for (let x = 0; x < N; x++) {
    out.push(h('text', { x: px(x), y: OY - 14, 'text-anchor': 'middle', 'font-size': 14 * K, fill: COLORS.dim, class: 'lbl' }, 'ABCDEFGHI'[x]));
  }
  for (let y = 0; y < N; y++) {
    out.push(h('text', { x: OX + N * C + 56, y: py(y) + 5, 'text-anchor': 'middle', 'font-size': 13 * K, fill: '#4a5380', class: 'lbl' }, String(y + 1)));
  }
  // 保護マス(発射口から2マス)
  for (const y of PORT_ROWS) {
    for (const [x, col] of [[0, COLORS.red], [1, COLORS.red], [7, COLORS.blue], [8, COLORS.blue]]) {
      out.push(h('rect', { x: OX + x * C + 4, y: OY + y * C + 4, width: C - 8, height: C - 8, rx: 8, fill: 'none', stroke: col, 'stroke-opacity': 0.24, 'stroke-dasharray': '2 4' }));
    }
  }
  // 発射口: 赤 = 三角(左)、青 = 丸(右)
  for (const y of PORT_ROWS) {
    const wait = s.live && s.live.status !== 'finished';
    out.push(h('path', { d: `M${OX - 36} ${py(y) - 13} L${OX - 12} ${py(y)} L${OX - 36} ${py(y) + 13} Z`, fill: COLORS.red, class: 'port port-red' + (wait && !s.live.submitted.red ? ' thinking' : '') }));
    out.push(h('circle', { cx: OX + N * C + 22, cy: py(y), r: 12, fill: COLORS.blue, class: 'port port-blue' + (wait && !s.live.submitted.blue ? ' thinking' : '') }));
  }
  return h('g', { 'data-layer': 'guide', 'aria-hidden': 'true' }, out);
}

function blueDash() {
  return '9 6';
}

function lightLayer(s, opts) {
  const low = opts.quality === 'low';
  const ghost = [];
  if (opts.animate) {
    for (const b of s.prevBeams) {
      ghost.push(h('path', { d: pathD(b.points), fill: 'none', stroke: b.side === 'red' ? COLORS.red : COLORS.blue, 'stroke-width': 4, 'stroke-opacity': 0.55, 'stroke-linejoin': 'round', 'stroke-dasharray': b.side === 'blue' ? blueDash() : null, class: 'ghost' }));
    }
  }
  const glow = [];
  const core = [];
  for (const b of s.beams) {
    const d = pathD(b.points);
    const col = b.side === 'red' ? COLORS.red : COLORS.blue;
    if (low) {
      glow.push(h('path', { d, fill: 'none', stroke: col, 'stroke-width': 16, 'stroke-opacity': 0.12, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
      glow.push(h('path', { d, fill: 'none', stroke: col, 'stroke-width': 9, 'stroke-opacity': 0.2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
    } else {
      glow.push(h('path', { d, fill: 'none', stroke: col, 'stroke-width': 14, 'stroke-opacity': 0.35, filter: 'url(#pg-glow)', 'stroke-linejoin': 'round' }));
    }
    core.push(h('path', {
      d, fill: 'none', stroke: col, 'stroke-width': 4.5, 'stroke-linejoin': 'round',
      'stroke-linecap': b.side === 'red' ? 'round' : 'butt',
      'stroke-dasharray': b.side === 'blue' ? blueDash() : null,
      class: `core core-${b.side}`, 'data-side': b.side, 'data-port': b.port, 'data-len': f1(b.length * C),
    }));
  }
  return h('g', { 'data-layer': 'light', class: 'light', style: 'mix-blend-mode:screen' },
    ghost.length ? h('g', { class: 'ghost-layer' }, ghost) : null,
    h('g', { class: 'glow-layer' }, glow),
    h('g', { class: 'core-layer' }, core));
}

function mirrorNode(c, cx, cy) {
  const hh = C * 0.36;
  // 局所の座標で slash を描き、backslash は 90° 回す(裏返しの動きを transform で出せる)
  const rot = c.piece === 'backslash' ? 90 : 0;
  const cls = 'mirror' + (c.changed ? ` ${c.changed}` : '');
  return h('g', { class: cls, transform: `translate(${f1(cx)} ${f1(cy)})`, 'data-cell': c.name, 'data-piece': c.piece, 'data-prev': c.prevPiece || '' },
    h('g', { class: 'mirror-rot', transform: `rotate(${rot})` },
      h('line', { x1: -hh, y1: hh, x2: hh, y2: -hh, stroke: COLORS.bg, 'stroke-width': 10, 'stroke-linecap': 'round' }),
      h('line', { x1: -hh, y1: hh, x2: hh, y2: -hh, stroke: 'url(#pg-mir)', 'stroke-width': 6, 'stroke-linecap': 'round' })));
}

function crystalNode(c, cx, cy) {
  const r = C * 0.33;
  const pts = [];
  for (let k = 0; k < 6; k++) {
    const a = (Math.PI / 3) * k + Math.PI / 6;
    pts.push([f1(r * Math.cos(a)), f1(r * Math.sin(a))]);
  }
  return h('g', { class: 'crystal' + (c.changed === 'crystallized' ? ' born' : ''), transform: `translate(${f1(cx)} ${f1(cy)})`, 'data-cell': c.name, 'data-piece': 'crystal' },
    h('g', { class: 'crystal-in' },
      h('polygon', { points: pts.map((p) => p.join(',')).join(' '), fill: 'url(#pg-cry)', stroke: '#E4D9FF', 'stroke-width': 1.2 }),
      h('path', { d: `M0 ${-r} L0 ${r} M${pts[0][0]} ${pts[0][1]} L${pts[3][0]} ${pts[3][1]} M${pts[2][0]} ${pts[2][1]} L${pts[5][0]} ${pts[5][1]}`, stroke: 'rgba(255,255,255,.35)', 'stroke-width': 1, fill: 'none' })));
}

function piecesLayer(s) {
  const out = [];
  for (const c of s.cells) {
    if (c.piece === 'slash' || c.piece === 'backslash') out.push(mirrorNode(c, px(c.x), py(c.y)));
    else if (c.piece === 'crystal') out.push(crystalNode(c, px(c.x), py(c.y)));
  }
  return h('g', { 'data-layer': 'pieces' }, out);
}

function lockNode(c, K = 1) {
  // スマホ幅では錠前を大きく(マスの右上の角を基準に拡大)
  const sc = Math.min(1.5, Math.max(1, 1 + (K - 1) * 0.6));
  const ax = OX + c.x * C + C - 2, ay = OY + c.y * C + 2;
  const lx = ax - 15, ly = ay + 2;
  return h('g', { class: 'lock', 'data-cell': c.name, transform: sc === 1 ? null : `translate(${f1(ax)} ${f1(ay)}) scale(${f1(sc)}) translate(${f1(-ax)} ${f1(-ay)})` },
    h('rect', { x: lx - 3, y: ly - 2, width: 18, height: 18, rx: 4, fill: COLORS.bg, stroke: COLORS.lock, 'stroke-width': 1.3 }),
    h('path', { d: `M${lx + 2} ${ly + 7} v-2.7 a4 4 0 0 1 8 0 v2.7`, fill: 'none', stroke: COLORS.lock, 'stroke-width': 1.7 }),
    h('rect', { x: lx + 0.5, y: ly + 7, width: 11, height: 7, rx: 1.3, fill: COLORS.lock }));
}

function marksLayer(s, opts = {}) {
  const out = [];
  const cellOf = (name) => s.cells.find((c) => c.name === name);
  if (s.moves) {
    const same = s.moves.red.cell && s.moves.red.cell === s.moves.blue.cell;
    for (const side of ['red', 'blue']) {
      const m = s.moves[side];
      if (!m.cell) continue;
      const c = cellOf(m.cell);
      if (!c) continue;
      const inset = same && side === 'blue' ? 7 : 2; // 同じマスなら青の枠を内側に
      out.push(h('rect', {
        x: OX + c.x * C + inset, y: OY + c.y * C + inset, width: C - 2 * inset, height: C - 2 * inset, rx: 9,
        fill: 'none', stroke: side === 'red' ? COLORS.red : COLORS.blue, 'stroke-width': 3,
        'stroke-dasharray': side === 'blue' ? '5 4' : null, class: `last last-${side}`, 'data-cell': c.name,
      }));
    }
  }
  for (const e of s.events) {
    const c = cellOf(e.cell);
    if (!c) continue;
    out.push(h('circle', { cx: px(c.x), cy: py(c.y), r: C * 0.47, fill: 'none', stroke: e.type === 'crystal' ? COLORS.crystal : COLORS.white, 'stroke-width': 2, 'stroke-dasharray': '3 3', class: `event event-${e.type}`, 'data-cell': c.name }));
  }
  for (const c of s.cells) if (c.locked) out.push(lockNode(c, opts.textScale || 1));
  return h('g', { 'data-layer': 'marks' }, out);
}

/** 文字の幅の目安(全角 1、半角 0.6)。 */
export function textWidth(text, size) {
  let w = 0;
  for (const ch of text) w += ch.charCodeAt(0) > 0xff ? 1 : 0.6;
  return w * size;
}

function tagBox(text, cell, below, K) {
  const fs = 12.5 * K;
  const w = textWidth(text, fs) + 20 * K;
  const hgt = 24 * K;
  let cx = px(cell.x);
  cx = Math.max(OX + w / 2 + 2, Math.min(OX + N * C - w / 2 - 2, cx));
  const cy = below ? py(cell.y) + C * 0.5 + hgt / 2 + 2 : py(cell.y) - C * 0.5 - hgt / 2 - 2;
  return { x: cx - w / 2, y: cy - hgt / 2, w, h: hgt, cx, cy, fs };
}

const overlap = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

export function layoutTags(s, K = 1) {
  if (!s.moves) return [];
  const cellOf = (name) => s.cells.find((c) => c.name === name);
  const r = s.moves.red, b = s.moves.blue;
  const tags = [];
  if (r.cell && r.cell === b.cell) {
    const c = cellOf(r.cell);
    const text = `▲● ${r.short}`;
    tags.push({ side: 'both', text, box: tagBox(text, c, c.y < N - 1, K) });
    return tags;
  }
  for (const m of [r, b]) {
    if (!m.cell) continue;
    const c = cellOf(m.cell);
    if (!c) continue;
    const text = `${SIDE_MARK[m.side]} ${m.short}`;
    tags.push({ side: m.side, text, cell: c, box: tagBox(text, c, c.y < N - 1, K) });
  }
  if (tags.length === 2 && overlap(tags[0].box, tags[1].box)) {
    // 2つ目の吹き出しを、反対側 → 同じ側でさらに外 → 反対側でさらに外、の順に試す
    const t = tags[1];
    const below = t.cell.y < N - 1;
    const away = (bx, down) => ({ ...bx, y: bx.y + (down ? 1 : -1) * (bx.h + 4), cy: bx.cy + (down ? 1 : -1) * (bx.h + 4) });
    const opp = tagBox(t.text, t.cell, !below, K);
    const cands = [opp, away(t.box, below), away(opp, !below)];
    const inside = (bx) => bx.y >= 0 && bx.y + bx.h <= VIEW_H;
    const ok = cands.find((bx) => inside(bx) && !overlap(tags[0].box, bx));
    if (ok) t.box = ok;
  }
  return tags;
}

function tagsLayer(s, opts) {
  const K = opts.textScale || 1;
  const col = { red: COLORS.red, blue: COLORS.blue, both: COLORS.white };
  return h('g', { 'data-layer': 'tags' },
    layoutTags(s, K).map((t) => h('g', { class: `tag tag-${t.side}` },
      h('rect', { x: f1(t.box.x), y: f1(t.box.y), width: f1(t.box.w), height: f1(t.box.h), rx: f1(t.box.h / 2), fill: COLORS.bg, stroke: col[t.side], 'stroke-width': 1.5, 'stroke-dasharray': t.side === 'blue' ? '5 3' : null }),
      h('text', { x: f1(t.box.cx), y: f1(t.box.cy + t.box.fs * 0.36), 'text-anchor': 'middle', 'font-size': f1(t.box.fs), fill: COLORS.ink, 'font-weight': 600 }, t.text))));
}

// ------------------------------------------------------------------ 本体

/**
 * 盤の SVG の木を作る。
 * opts.animate: 前の位置からの動きを付けるか(ghost の層を入れる)
 * opts.quality: 'low' なら偽のにじみ(ぼかしなし)
 * opts.textScale: 盤の中の文字の倍率(スマホ幅で大きく)
 */
export function boardTree(s, opts = {}) {
  return h('svg', {
    xmlns: 'http://www.w3.org/2000/svg', viewBox: `0 0 ${VIEW_W} ${VIEW_H}`, role: 'img',
    'aria-labelledby': 'pg-board-title pg-board-desc', class: 'board',
  },
  h('title', { id: 'pg-board-title' }, 'プリズム・ガーデンの盤'),
  h('desc', { id: 'pg-board-desc' }, s.summary),
  defs(opts),
  floorLayer(s),
  gridLayer(),
  guideLayer(s, opts),
  lightLayer(s, opts),
  piecesLayer(s),
  marksLayer(s, opts),
  tagsLayer(s, opts));
}

/** 木を SVG の文字列にする(試験・書き出し用)。 */
export function toSVGString(node) {
  const esc = (v) => String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  const attrs = Object.entries(node.a).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) => ` ${k}="${esc(v)}"`).join('');
  const inner = (node.text !== undefined ? esc(node.text) : '') + node.c.map(toSVGString).join('');
  return `<${node.t}${attrs}>${inner}</${node.t}>`;
}

/** 木の中から条件に合う要素を集める(試験用)。 */
export function findAll(node, pred, out = []) {
  if (pred(node)) out.push(node);
  for (const c of node.c) findAll(c, pred, out);
  return out;
}
