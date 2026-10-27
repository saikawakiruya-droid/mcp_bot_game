// dom.js: draw.js の木を実際の SVG にし、前の位置からの動きを付ける。
// 動かすもの: 光の芯の線(stroke-dashoffset)、不透明度、鏡・水晶の transform だけ。
// 発光(ぼかし)の層は動かさない(不透明度だけ変える)。

const NS = 'http://www.w3.org/2000/svg';

export function createNode(node) {
  const el = document.createElementNS(NS, node.t);
  for (const [k, v] of Object.entries(node.a)) {
    if (v === null || v === undefined) continue;
    el.setAttribute(k, String(v));
  }
  if (node.text !== undefined) el.textContent = node.text;
  for (const c of node.c) el.appendChild(createNode(c));
  return el;
}

/** svg 要素の中身を木で置き換える(svg 自体の属性も木に合わせる)。 */
export function mountBoard(svg, tree) {
  for (const a of [...svg.attributes]) if (a.name !== 'id' && a.name !== 'class') svg.removeAttribute(a.name);
  for (const [k, v] of Object.entries(tree.a)) {
    if (v === null || v === undefined || k === 'xmlns') continue;
    if (k === 'class') svg.classList.add(...String(v).split(' '));
    else svg.setAttribute(k, String(v));
  }
  const frag = document.createDocumentFragment();
  for (const c of tree.c) frag.appendChild(createNode(c));
  svg.replaceChildren(frag);
}

/** 青の点線のまま伸ばすための stroke-dasharray(点線を len まで並べ、その後に len の空き)。 */
export function growingDash(len, on = 9, off = 6) {
  const out = [];
  let t = 0;
  while (t < len) {
    const a = Math.min(on, len - t);
    out.push(a);
    t += a;
    if (t >= len) break;
    const b = Math.min(off, len - t);
    out.push(b);
    t += b;
  }
  if (out.length % 2 === 1) out.push(0); // 次が空きになるように
  out.push(0, len); // ここから len の空き
  return out.join(' ');
}

const ROT = { slash: 0, backslash: 90 };

/**
 * 盤に動きを付ける。opts.speed: 速さ(1 が標準)。戻り値: 動きの長さ(ms)。
 * 動きは Web Animations API。fill: 'none' なので、止めても終わっても属性の状態(最終形)に戻る。
 */
export function animateBoard(svg, opts = {}) {
  const sp = Math.max(0.25, opts.speed || 1);
  const msPerCell = 34 / sp;
  const maxGrow = 1300 / sp;
  let longest = 0;
  const anims = [];
  const run = (el, kf, o) => {
    if (!el || !el.animate) return;
    anims.push(el.animate(kf, { easing: 'ease-out', ...o }));
  };

  // 光の芯: 発射口から1マスずつ伸びる(速さ一定)
  svg.querySelectorAll('.core').forEach((p) => {
    const len = Number(p.getAttribute('data-len')) || 0;
    if (!len) return;
    const dur = Math.min(maxGrow, (len / 60) * msPerCell + 120 / sp);
    longest = Math.max(longest, dur);
    const blue = p.getAttribute('data-side') === 'blue';
    const dash = blue ? growingDash(len) : `${len} ${len}`;
    // 伸び切るまでは dasharray を差し替え、終わったら元の属性に戻す
    p.style.strokeDasharray = dash;
    run(p, [{ strokeDashoffset: len }, { strokeDashoffset: 0 }], { duration: dur, easing: 'linear' });
    const last = anims[anims.length - 1];
    if (last) last.finished.then(() => { p.style.strokeDasharray = ''; }, () => { p.style.strokeDasharray = ''; });
  });
  const total = Math.max(longest, 500 / sp);

  // 発光の層: 不透明度だけ(ぼかし自体は静的)
  run(svg.querySelector('.glow-layer'), [{ opacity: 0 }, { opacity: 1 }], { duration: total });
  // 前の光: 薄れて消える
  const ghost = svg.querySelector('.ghost-layer');
  if (ghost) {
    ghost.style.opacity = '0';
    run(ghost, [{ opacity: 1 }, { opacity: 0 }], { duration: total * 0.6 });
  }
  // 床の塗り替え
  svg.querySelectorAll('.floor.chg').forEach((r) => run(r, [{ opacity: 0 }, { opacity: 1 }], { duration: total, easing: 'ease-in' }));
  // 鏡: 置いた = 現れる、裏返した = 回る、同時の裏返し = 半回転して元へ
  svg.querySelectorAll('.mirror').forEach((g) => {
    const inner = g.querySelector('.mirror-rot');
    if (!inner) return;
    inner.style.transformOrigin = '0 0';
    inner.style.transformBox = 'view-box';
    const now = ROT[g.getAttribute('data-piece')] || 0;
    if (g.classList.contains('placed')) {
      run(inner, [{ transform: `rotate(${now}deg) scale(.2)`, opacity: 0 }, { transform: `rotate(${now}deg) scale(1)`, opacity: 1 }], { duration: 360 / sp });
    } else if (g.classList.contains('flipped')) {
      const was = ROT[g.getAttribute('data-prev')];
      const from = was === undefined ? now - 90 : was;
      run(inner, [{ transform: `rotate(${from}deg)` }, { transform: `rotate(${now}deg)` }], { duration: 420 / sp, easing: 'cubic-bezier(.3,1.4,.5,1)' });
    } else if (g.classList.contains('same_flip')) {
      run(inner, [{ transform: `rotate(${now}deg)` }, { transform: `rotate(${now + 180}deg)` }], { duration: 600 / sp, easing: 'ease-in-out' });
    }
  });
  // 水晶の誕生
  svg.querySelectorAll('.crystal.born .crystal-in').forEach((g) => {
    g.style.transformOrigin = '0 0';
    g.style.transformBox = 'view-box';
    run(g, [{ transform: 'scale(0)', opacity: 0 }, { transform: 'scale(1.25)', opacity: 1, offset: 0.7 }, { transform: 'scale(1)', opacity: 1 }], { duration: 650 / sp });
  });
  // 直前の手の枠・吹き出し・ロック・出来事: 光の後に現れる
  svg.querySelectorAll('.last, .tag, .lock, .event').forEach((el) => {
    run(el, [{ opacity: 0 }, { opacity: 1 }], { duration: 260 / sp, delay: total * 0.55, fill: 'backwards' });
  });
  return { duration: total, cancel: () => anims.forEach((a) => a.cancel()) };
}
