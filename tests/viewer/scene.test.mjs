// scene.js(記録 → 描くもの)の試験。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { load, fixture, allRecords } from './_load.mjs';

const S = await load('scene.js');
const RECORDS = allRecords();

test('マス名と座標の変換', () => {
  assert.deepEqual(S.parseCell('A1'), { x: 0, y: 0 });
  assert.deepEqual(S.parseCell('i9'), { x: 8, y: 8 });
  assert.equal(S.parseCell('J1'), null);
  assert.equal(S.parseCell('A10'), null);
  assert.equal(S.parseCell(''), null);
  for (let y = 0; y < 9; y++) for (let x = 0; x < 9; x++) assert.deepEqual(S.parseCell(S.cellName(x, y)), { x, y });
});

test('まっすぐの光: 発射口から反対の辺まで2点', () => {
  const red = S.beamPoints({ port: 'red_row5', direction: 'east', cells: ['A5', 'B5', 'C5', 'D5', 'E5', 'F5', 'G5', 'H5', 'I5'], end: 'exit' });
  assert.deepEqual(red, [[-0.75, 4], [8.5, 4]]);
  const blue = S.beamPoints({ port: 'blue_row2', direction: 'west', cells: ['I2', 'H2', 'G2', 'F2', 'E2', 'D2', 'C2', 'B2', 'A2'], end: 'exit' });
  assert.deepEqual(blue, [[8.75, 1], [-0.5, 1]]);
});

test('水晶で止まる光は、水晶のマスの手前の辺で終わる', () => {
  const pts = S.beamPoints({ port: 'red_row5', direction: 'east', cells: ['A5', 'B5', 'C5'], end: 'crystal', end_at: 'C6' });
  // C5 で南へ曲がり、C6 の水晶の手前(C5 と C6 の境)で終わる
  assert.deepEqual(pts, [[-0.75, 4], [2, 4], [2, 4.5]]);
});

test('すべての記録の光の折れ線: 各区間は縦か横、折れ目は鏡のマス、終点は盤の辺か水晶の手前', () => {
  for (const [name, rec] of RECORDS) {
    for (let k = 0; k <= rec.rounds.length; k++) {
      const st = k === 0 ? rec.initial : rec.rounds[k - 1];
      for (const side of ['red', 'blue']) {
        for (const b of st.beams[side]) {
          const pts = S.beamPoints(b);
          for (let i = 1; i < pts.length; i++) {
            const [a, c] = [pts[i - 1], pts[i]];
            assert.ok(a[0] === c[0] || a[1] === c[1], `${name} k=${k} ${b.port}: 斜めの区間`);
          }
          for (let i = 1; i < pts.length - 1; i++) {
            const [x, y] = pts[i];
            const ch = st.board[y][x];
            assert.ok(ch === '/' || ch === 'L', `${name} k=${k} ${b.port}: 折れ目 ${S.cellName(x, y)} に鏡がない`);
          }
          const [ex, ey] = pts[pts.length - 1];
          if (b.end === 'exit') {
            assert.ok(ex === -0.5 || ex === 8.5 || ey === -0.5 || ey === 8.5, `${name} k=${k} ${b.port}: 盤の辺で終わらない`);
          } else {
            const cc = S.parseCell(b.end_at);
            assert.equal(Math.abs(ex - cc.x) + Math.abs(ey - cc.y), 0.5, `${name} k=${k} ${b.port}: 水晶の手前で終わらない`);
          }
        }
      }
    }
  }
});

test('すべての記録・すべての位置で、床の数・駒・ロック・得点が記録と一致する', () => {
  for (const [name, rec] of RECORDS) {
    for (let k = 0; k <= rec.rounds.length; k++) {
      const s = S.buildScene(rec, k);
      const st = k === 0 ? rec.initial : rec.rounds[k - 1];
      const at = `${name} k=${k}`;
      assert.equal(s.ok, true, at);
      assert.equal(s.cells.length, 81, at);
      assert.equal(s.counts.R, st.lit.red_only.length, at + ' 赤だけ');
      assert.equal(s.counts.B, st.lit.blue_only.length, at + ' 青だけ');
      assert.equal(s.counts.W, st.lit.both.length, at + ' 両方');
      assert.equal(s.counts.R, st.points.red, at);
      assert.equal(s.counts.B, st.points.blue, at);
      const mir = s.cells.filter((c) => c.piece === 'slash' || c.piece === 'backslash').map((c) => `${c.name}:${c.piece}`).sort();
      assert.deepEqual(mir, st.mirrors.map((m) => `${m.cell}:${m.mirror}`).sort(), at + ' 鏡');
      assert.deepEqual(s.cells.filter((c) => c.piece === 'crystal').map((c) => c.name).sort(), [...st.crystals].sort(), at + ' 水晶');
      assert.deepEqual([...s.locked].sort(), [...st.locked_next].sort(), at + ' ロック');
      assert.equal(s.beams.length, st.beams.red.length + st.beams.blue.length, at);
      assert.equal(s.history.length, k, at);
      if (k > 0) {
        assert.deepEqual(s.totals, rec.rounds[k - 1].total, at);
        assert.deepEqual(s.gained, rec.rounds[k - 1].gained, at);
        assert.equal(s.prevBeams.length, (k === 1 ? rec.initial : rec.rounds[k - 2]).beams.red.length * 2, at);
      } else {
        assert.deepEqual(s.totals, { red: 0, blue: 0 }, at);
        assert.equal(s.moves, null, at);
      }
      assert.ok(s.tug >= 0 && s.tug <= 1, at);
      assert.ok(s.summary.includes(`${s.totals.red} 点`), at + ' 要約に得点');
      assert.equal(s.finished, !!rec.finished && k === rec.rounds.length, at);
    }
  }
});

test('位置は 0..ラウンド数 に収める', () => {
  const rec = fixture('full.json');
  assert.equal(S.buildScene(rec, -3).index, 0);
  assert.equal(S.buildScene(rec, 99).index, rec.rounds.length);
  assert.equal(S.buildScene(rec, NaN).index, rec.rounds.length);
  assert.equal(S.buildScene(rec, 2.7).index, 2);
});

test('同じ入力からは同じ scene(純関数)', () => {
  const rec = fixture('full.json');
  assert.equal(JSON.stringify(S.buildScene(rec, 7)), JSON.stringify(S.buildScene(rec, 7)));
  const copy = JSON.stringify(rec);
  S.buildScene(rec, 7);
  assert.equal(JSON.stringify(rec), copy, '記録を書き換えない');
});

test('出来事: 同時の place で水晶、断られた手、一言、期限切れ、同時の flip、期限切れの不戦敗', () => {
  const rec = fixture('events.json');
  const r1 = S.buildScene(rec, 1);
  assert.equal(r1.moves.red.status, 'crystal');
  assert.equal(r1.moves.red.short, 'E4 → 水晶');
  assert.deepEqual(r1.events, [{ type: 'crystal', cell: 'E4' }]);
  assert.equal(r1.cells.find((c) => c.name === 'E4').changed, 'crystallized');
  assert.equal(r1.cells.find((c) => c.name === 'E4').piece, 'crystal');
  assert.deepEqual(r1.moves.red.rejected, ['protected_cell']);
  assert.deepEqual(r1.comments.map((c) => [c.side, c.text]), [['red', '<b>E4</b> & "go"'], ['blue', '同じマス?']]);
  assert.ok(r1.announce.includes('E4 が水晶になった'));

  const r2 = S.buildScene(rec, 2);
  assert.equal(r2.cells.find((c) => c.name === 'D2').changed, 'placed');
  assert.equal(r2.moves.red.text, 'D2 に鏡 \\ を置く');
  assert.deepEqual(r2.locked.sort(), ['D2', 'F8']);

  const r3 = S.buildScene(rec, 3);
  assert.equal(r3.moves.blue.status, 'timeout');
  assert.equal(r3.moves.blue.short, '時間切れ');
  assert.equal(r3.moves.red.short, 'パス');
  assert.deepEqual(r3.moves.red.rejected, ['locked']);
  assert.equal(r3.comments.length, 0);

  const r4 = S.buildScene(rec, 4);
  assert.equal(r4.moves.red.status, 'same_flip');
  assert.equal(r4.cells.find((c) => c.name === 'D2').changed, 'same_flip');
  assert.equal(r4.cells.find((c) => c.name === 'D2').piece, 'backslash', '同時の裏返しは元のまま');
  assert.deepEqual(r4.locked, ['D2']);

  const last = S.buildScene(rec, rec.rounds.length);
  assert.equal(last.finished, true);
  assert.equal(last.result.winner, 'red');
  assert.ok(last.result.how.includes('3ラウンド続けて時間切れ'), last.result.how);
  assert.equal(last.names.blue, 'beta <script>');
  // 途中の位置では結果を出さない
  assert.equal(S.buildScene(rec, 3).result, null);
});

test('裏返した鏡は、前の向きを持つ(回る動きに使う)', () => {
  const rec = fixture('full.json');
  for (let k = 1; k <= rec.rounds.length; k++) {
    const s = S.buildScene(rec, k);
    for (const c of s.cells.filter((x) => x.changed === 'flipped')) {
      assert.ok(c.prevPiece && c.prevPiece !== c.piece, `k=${k} ${c.name}`);
      const m = s.moves.red.cell === c.name ? s.moves.red : s.moves.blue;
      assert.match(m.change, /^[/\\]→[/\\]$/);
    }
  }
});

test('投了の結果', () => {
  const rec = fixture('resigned.json');
  const s = S.buildScene(rec, rec.rounds.length);
  assert.equal(s.result.winner, 'blue');
  assert.ok(s.result.how.includes('投了'));
  assert.ok(s.result.headline.includes('stayer'));
});

test('途中の記録とライブの情報: 最新の位置だけに出す', () => {
  const rec = fixture('partial.json');
  assert.equal(rec.finished, false);
  const live = { status: 'playing', submitted: { red: true, blue: false }, deadline_at: '2026-10-27T12:00:30Z' };
  const s = S.buildScene(rec, rec.rounds.length, { live });
  assert.equal(s.finished, false);
  assert.equal(s.result, null);
  assert.deepEqual(s.live.submitted, { red: true, blue: false });
  assert.equal(s.live.deadlineAt, Date.parse('2026-10-27T12:00:30Z'));
  assert.equal(S.buildScene(rec, 2, { live }).live, null);
});

test('期限の時刻: ISO・秒・ミリ秒', () => {
  assert.equal(S.parseDeadline(1761566430), 1761566430000);
  assert.equal(S.parseDeadline(1761566430123), 1761566430123);
  assert.equal(S.parseDeadline('1761566430'), 1761566430000);
  assert.equal(S.parseDeadline('2026-10-27T12:00:30Z'), Date.parse('2026-10-27T12:00:30Z'));
  assert.equal(S.parseDeadline(null), null);
  assert.equal(S.parseDeadline('later'), null);
});

test('表示名: スナップショットの名前を優先し、なければ記録の名前', () => {
  const rec = fixture('full.json');
  assert.deepEqual(S.buildScene(rec, 0).names, { red: 'look', blue: 'diff' });
  assert.deepEqual(S.buildScene(rec, 0, { names: { red: 'KESTREL', blue: null } }).names, { red: 'KESTREL', blue: 'diff' });
});

test('2試合1組: 見本の meta.pair を読む', () => {
  const [, g1] = RECORDS.find(([n]) => n === 'samples/pair_s11_g1.json');
  const [, g2] = RECORDS.find(([n]) => n === 'samples/pair_s11_g2.json');
  const p1 = S.buildScene(g1, 3).pair;
  assert.equal(p1.index, 1);
  assert.equal(p1.aSide, 'red');
  assert.equal(p1.result, null, '1試合目の時点では組の結果を持たない');
  const p2 = S.buildScene(g2, 3).pair;
  assert.equal(p2.index, 2);
  assert.equal(p2.aSide, 'blue');
  assert.ok(p2.result.text.startsWith('組の'));
  assert.equal(p2.games.length, 2);
  assert.ok(p2.games[0].result);
  // スナップショットの形が違っても落ちない
  assert.equal(S.normPair(null), null);
  assert.equal(S.normPair({ game: 2 }).index, 2);
});

test('記録でないものは ok=false の空の盤', () => {
  for (const bad of [null, {}, { format: 'other' }, { format: 'prism_garden/record' }]) {
    const s = S.buildScene(bad, 0);
    assert.equal(s.ok, false);
    assert.equal(s.cells.length, 81);
    assert.equal(s.beams.length, 0);
  }
});

test('結果の説明: 同点の決着と引き分け', () => {
  const names = { red: 'R', blue: 'B' };
  assert.equal(S.resultText({ winner: 'draw', decided_by: 'draw', score: { red: 5, blue: 5 } }, names).headline, '引き分け');
  assert.ok(S.resultText({ winner: 'red', decided_by: 'last_round', score: { red: 5, blue: 5 } }, names).how.includes('最終ラウンド'));
  assert.ok(S.resultText({ winner: 'draw', decided_by: 'forfeit', forfeit: { loser: null, reason: 'timeout' }, score: { red: 1, blue: 1 } }, names).how.includes('両者の不戦敗'));
  assert.equal(S.leadText(10, 4, names), '▲ R が 6 点リード');
  assert.equal(S.leadText(4, 4, names), '同点');
});

// ---- サーバーの形(組全体の記録・スナップショットの pair)
function serverPair(g1, g2, gameNo) {
  const names = (rec) => ({ red: { name: rec.players.red, kind: 'bot' }, blue: { name: rec.players.blue, kind: 'bot' } });
  const games = [{ game: 1, players: names(g1), result: g1.result }];
  if (gameNo === 2) games.push({ game: 2, players: names(g2), result: g2.result });
  return { enabled: true, game_number: gameNo, games_in_match: 2, games, previous_records: gameNo === 2 ? [g1] : [] };
}

test('サーバーの組全体の記録(match_record)を試合の列にする', () => {
  const [, g1] = RECORDS.find(([n]) => n === 'samples/pair_s11_g1.json');
  const [, g2] = RECORDS.find(([n]) => n === 'samples/pair_s11_g2.json');
  const result = { winner: 'look', winner_player: 0, decided_by: 'margin', margin_player0: 227 };
  const x = { format: 'prism_garden/match_record', pair: true, games: [g1, g2], result };
  const sr = S.seriesFromRecord(x);
  assert.equal(sr.records.length, 2);
  assert.equal(sr.pair.games_in_match, 2);
  const p = S.buildScene(sr.records[1], 15, { pair: { ...sr.pair, game_number: 2 }, seriesResult: sr.result }).pair;
  assert.equal(p.index, 2);
  assert.equal(p.games[1].redName, 'diff');
  assert.equal(p.games[1].blueName, 'look');
  assert.equal(p.result.text, '組の勝ち: look');
  assert.equal(p.result.margin, 227);
  // 1試合だけの組
  const single = S.seriesFromRecord({ format: 'prism_garden/match_record', pair: false, games: [g1], result: null });
  assert.equal(single.records.length, 1);
  assert.equal(single.pair, null);
  // エンジンの記録はそのまま1つ
  assert.equal(S.seriesFromRecord(g1).records[0], g1);
  assert.equal(S.seriesFromRecord({ format: 'x' }).records.length, 0);
});

test('スナップショットから試合の列: 前の試合の記録 + 今の試合', () => {
  const [, g1] = RECORDS.find(([n]) => n === 'samples/pair_s11_g1.json');
  const [, g2] = RECORDS.find(([n]) => n === 'samples/pair_s11_g2.json');
  const snap = { status: 'playing', pair: serverPair(g1, g2, 2), record: g2 };
  const sr = S.seriesFromSnapshot(snap);
  assert.equal(sr.records.length, 2);
  assert.equal(sr.records[0], g1);
  // 1試合目の途中: 2試合目は「これから」、組の結果はない
  const p1 = S.normPair(serverPair(g1, g2, 1), null, null);
  assert.equal(p1.index, 1);
  assert.equal(p1.games.length, 2);
  assert.equal(p1.games[1].status, 'waiting');
  assert.equal(p1.games[1].redName, 'diff', '2試合目は色を入れ替える');
  assert.equal(p1.result, null);
  // 待ち(記録なし)と、1試合だけ
  assert.equal(S.seriesFromSnapshot({ status: 'waiting', pair: { enabled: true, game_number: 0, games_in_match: 2, games: [] }, record: null }).records.length, 0);
  assert.equal(S.normPair({ enabled: false, game_number: 1, games_in_match: 1, games: [] }), null);
  // 終わっていない組の結果は出さない
  assert.equal(S.normPair(serverPair(g1, g2, 2), null, { decided_by: 'unfinished', winner: null }).result, null);
  assert.equal(S.normPair(serverPair(g1, g2, 2), null, { decided_by: 'draw', winner: 'draw' }).result.text, '組は引き分け');
});

test('断られた手の数は rejected_count を使う(一覧は上限で切られることがある)', () => {
  const rec = JSON.parse(JSON.stringify(fixture('events.json')));
  rec.rounds[0].rejected_count = { red: 12, blue: 0 };
  assert.equal(S.buildScene(rec, 1).moves.red.rejectedCount, 12);
  delete rec.rounds[0].rejected_count;
  assert.equal(S.buildScene(rec, 1).moves.red.rejectedCount, 1);
});
test('終局の札: 終わった2試合1組では組の勝者、各試合の終局ではその試合の勝者', () => {
  const [, g1] = RECORDS.find(([n]) => n === 'samples/pair_s11_g1.json');
  const [, g2] = RECORDS.find(([n]) => n === 'samples/pair_s11_g2.json');
  const result = { winner: 'look', winner_player: 0, decided_by: 'margin', margin_player0: 227 };
  const sr = S.seriesFromRecord({ format: 'prism_garden/match_record', pair: true, games: [g1, g2], result });
  const last2 = S.lastIndex(sr.records[1]);
  const s2 = S.buildScene(sr.records[1], last2, { pair: { ...sr.pair, game_number: 2 }, seriesResult: sr.result });
  const fb = S.finalBanner(s2);
  assert.equal(fb.kind, 'pair');
  assert.equal(fb.headline, '組の勝ち: look');
  assert.ok(fb.sub.includes('2試合の得点差 227'));
  assert.ok(fb.sub.includes('2試合目は'));
  assert.equal(fb.side, null);
  // 1試合目の終局を見ているときは、その試合の勝者
  const last1 = S.lastIndex(sr.records[0]);
  const s1 = S.buildScene(sr.records[0], last1, { pair: { ...sr.pair, game_number: 1 }, seriesResult: sr.result });
  const fb1 = S.finalBanner(s1);
  assert.equal(fb1.kind, 'game');
  assert.equal(fb1.headline, s1.result.headline);
  // 単発の試合、終局前
  const s0 = S.buildScene(g1, last1, {});
  assert.equal(S.finalBanner(s0).kind, 'game');
  assert.equal(S.finalBanner(S.buildScene(g1, 0, {})), null);
});
