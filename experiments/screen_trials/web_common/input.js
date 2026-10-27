// 入力の試験(ブラウザ側)。キー(→)とクリックを受けた時刻と、その変化を描いた画面が出た時刻を残す。
// 時刻は壁時計(秒): performance.timeOrigin + performance.now()。送り側(inject.py)の time.time() と比べる。
// 「画面が出た時刻」は、変化を描いたフレームの次の requestAnimationFrame の時刻で近似する。
const wall = () => (performance.timeOrigin + performance.now()) / 1000;

export function makeInput(name, { expect = 40, timeout = 45 } = {}) {
  const S = { ev: [], pending: [], cursor: [0, 15], selected: null, done: false };
  const t0 = performance.now();
  S.got = (kind, detail, evTimeStamp) => {
    const r = { kind, t_recv_wall: wall(), detail };
    if (evTimeStamp !== undefined) r.t_event_wall = (performance.timeOrigin + evTimeStamp) / 1000;
    S.ev.push(r); S.pending.push(r);
    if (kind === "key") S.cursor[0] = (S.cursor[0] + 1) % 40;
    else S.selected = [Math.floor(detail[0] / 20), Math.floor(detail[1] / 20)];
  };
  // 変化を含むフレームを描いた直後に呼ぶ
  S.drawn = () => {
    const p = S.pending; S.pending = [];
    if (p.length) requestAnimationFrame(() => { const t = wall(); p.forEach((r) => (r.t_present_wall = t)); });
    if (!S.done && (S.ev.length >= expect || performance.now() - t0 > timeout * 1000)) {
      S.done = true;
      setTimeout(() => fetch("/result", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rows: [], events: S.ev, input_name: name, userAgent: navigator.userAgent }) }), 500);
    }
  };
  S.hud = () => `keys ${S.ev.filter((e) => e.kind === "key").length}  clicks ${S.ev.filter((e) => e.kind === "click").length}`;
  return S;
}
