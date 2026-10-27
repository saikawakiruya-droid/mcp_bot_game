// draw.js(scene → 盤の SVG の木)と、DOM を使わない補助関数の試験。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { load, fixture, allRecords } from './_load.mjs';

const S = await load('scene.js');
const D = await load('draw.js');
const DOM = await load('dom.js');
const L = await load('list.js');
const RECORDS = allRecords();

const layers = (tree) => D.findAll(tree, (n) => n.a['data-layer']).map((n) => n.a['data-layer']);
const byClass = (tree, cls) => D.findAll(tree, (n) => String(n.a.class || '').split(' ').includes(cls));

test('層は決まった順に、独立した <g> で並ぶ', () => {
  const s = S.buildScene(fixture('full.json'), 5);
  assert.deepEqual(layers(D.boardTree(s)), ['floor', 'grid', 'guide', 'light', 'pieces', 'marks', 'tags']);
  const light = D.findAll(D.boardTree(s), (n) => n.a['data-layer'] === 'light')[0];
  assert.equal(light.t, 'g');
  assert.ok(String(light.a.style).includes('mix-blend-mode:screen'));
});

test('光: 芯の線は 6 本、赤は実線・青は点線、発光は別の層', () => {
  const s = S.buildScene(fixture('full.json'), 9);
  const t = D.boardTree(s);
  const cores = byClass(t, 'core');
  assert.equal(cores.length, 6);
  for (const c of cores) {
    assert.ok(Number(c.a['data-len']) > 0);
    if (c.a['data-side'] === 'blue') assert.equal(c.a['stroke-dasharray'], '9 6');
    else assert.equal(c.a['stroke-dasharray'], null);
    assert.equal(c.a.filter, undefined, '芯の線にはぼかしを掛けない');
  }
  const glow = byClass(t, 'glow-layer')[0];
  assert.equal(glow.c.length, 6);
  assert.ok(glow.c.every((p) => p.a.filter === 'url(#pg-glow)'));
});

test('quality=low では、ぼかしのフィルターを使わない', () => {
  const s = S.buildScene(fixture('full.json'), 9);
  const svg = D.toSVGString(D.boardTree(s, { quality: 'low' }));
  assert.ok(!svg.includes('feGaussianBlur'));
  assert.ok(!svg.includes('filter='));
});

test('前の光(ghost)は動きを付けるときだけ入る', () => {
  const s = S.buildScene(fixture('full.json'), 4);
  assert.equal(byClass(D.boardTree(s), 'ghost').length, 0);
  assert.equal(byClass(D.boardTree(s, { animate: true }), 'ghost').length, 6);
});

test('床・鏡・水晶・ロック・直前の手の数が scene と一致する', () => {
  for (const [name, rec] of RECORDS) {
    for (let k = 0; k <= rec.rounds.length; k++) {
      const s = S.buildScene(rec, k);
      const t = D.boardTree(s);
      const at = `${name} k=${k}`;
      assert.equal(byClass(t, 'floor').length, 81, at);
      assert.equal(byClass(t, 'floor-R').length, s.counts.R, at);
      assert.equal(byClass(t, 'floor-B').length, s.counts.B, at);
      assert.equal(byClass(t, 'floor-W').length, s.counts.W, at);
      const mirrors = byClass(t, 'mirror');
      assert.equal(mirrors.length, s.cells.filter((c) => c.piece === 'slash' || c.piece === 'backslash').length, at);
      for (const m of mirrors) {
        const rot = m.c[0].a.transform;
        assert.equal(rot, m.a['data-piece'] === 'backslash' ? 'rotate(90)' : 'rotate(0)', at);
      }
      assert.equal(byClass(t, 'crystal').length, s.cells.filter((c) => c.piece === 'crystal').length, at);
      assert.equal(byClass(t, 'lock').length, s.locked.length, at);
      const moved = s.moves ? ['red', 'blue'].filter((x) => s.moves[x].cell).length : 0;
      assert.equal(byClass(t, 'last').length, moved, at);
    }
  }
});

test('吹き出しは重ならず、盤の左右からはみ出さない', () => {
  for (const K of [1, 1.6]) {
    for (const [name, rec] of RECORDS) {
      for (let k = 1; k <= rec.rounds.length; k++) {
        const tags = D.layoutTags(S.buildScene(rec, k), K);
        for (const t of tags) {
          assert.ok(t.box.x >= D.OX - 0.01 && t.box.x + t.box.w <= D.OX + 9 * D.C + 0.01, `${name} k=${k} K=${K} はみ出し`);
          assert.ok(t.box.y >= 0 && t.box.y + t.box.h <= D.VIEW_H, `${name} k=${k} K=${K} 上下`);
        }
        if (tags.length === 2) {
          const [a, b] = tags.map((t) => t.box);
          const ov = a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
          assert.ok(!ov, `${name} k=${k} K=${K} 重なり`);
        }
      }
    }
  }
});

test('文字は SVG の文字列で必ずエスケープされる', () => {
  const rec = fixture('events.json');
  const s = S.buildScene(rec, rec.rounds.length);
  const svg = D.toSVGString(D.boardTree(s));
  assert.ok(!svg.includes('<script>'));
  assert.ok(svg.includes('beta &lt;script&gt;'));
});

test('盤は role=img で、要約の desc を持つ', () => {
  const s = S.buildScene(fixture('full.json'), 6);
  const t = D.boardTree(s);
  assert.equal(t.a.role, 'img');
  const desc = D.findAll(t, (n) => n.t === 'desc')[0];
  assert.equal(desc.text, s.summary);
});

test('青の点線のまま伸ばす dasharray: 点と空きの合計が len、最後に len の空き', () => {
  for (const len of [5, 9, 15, 100, 333.3, 2400]) {
    const arr = DOM.growingDash(len).split(' ').map(Number);
    assert.equal(arr.length % 2, 0, '偶数個(点・空きの組)');
    assert.equal(arr[arr.length - 1], len);
    const body = arr.slice(0, -2);
    assert.ok(Math.abs(body.reduce((a, b) => a + b, 0) - len) < 1e-6, `len=${len}`);
  }
});

test('一覧: 名前・組・経過時間の読み取り', () => {
  assert.equal(L.nameOf({ players: { red: { name: 'A' }, blue: 'B' } }, 'red'), 'A');
  assert.equal(L.nameOf({ players: { red: { name: 'A' }, blue: 'B' } }, 'blue'), 'B');
  assert.equal(L.nameOf({}, 'blue'), '青');
  assert.equal(L.pairLabel({ pair: { index: 2, of: 2 } }), '2試合1組 2試合目');
  assert.equal(L.pairLabel({ pair_game: 1 }), '2試合1組 1試合目');
  assert.equal(L.pairLabel({}), null);
  assert.equal(L.pairLabel({ pair: true, game_number: 2, games_in_match: 2 }), '2試合1組 2試合目');
  assert.equal(L.pairLabel({ pair: false, game_number: 1, games_in_match: 1 }), null);
  const now = Date.parse('2026-10-27T12:00:00Z');
  assert.equal(L.timeAgo('2026-10-27T11:59:30Z', now), '30 秒前');
  assert.equal(L.timeAgo(now / 1000 - 120, now), '2 分前');
  assert.equal(L.timeAgo('x', now), '');
});
