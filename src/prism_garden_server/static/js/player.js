// player.js: ライブ(SSE のスナップショット)と再生(記録)を同じ描画で扱うプレイヤー。
// 記録(部分でもよい)と表示の位置 index を持ち、位置が変わるたびに scene → 盤と欄を描き直す。
// 1つ先へ進んだときだけ動きを付ける(戻す・飛ぶ・動きを減らす設定では、結果だけを出す)。

import { buildScene, clampIndex, lastIndex } from './scene.js';
import { boardTree } from './draw.js';
import { mountBoard, animateBoard } from './dom.js';
import * as panel from './panel.js';

export const SPEEDS = [0.5, 1, 2, 4];
const STEP_MS = 2100; // 速さ 1 のときの、1ラウンドの表示の間隔

export class Player {
  constructor(opts) {
    this.svg = opts.svg;
    this.quality = opts.quality || 'high';
    this.textScale = opts.textScale || (() => 1);
    this.reducedMotion = opts.reducedMotion || (() => false);
    this.linkFor = opts.linkFor || null;
    this.onChange = opts.onChange || (() => {});
    this.onEnded = opts.onEnded || null; // 自動再生が最後まで進んだとき
    this.onLive = opts.onLive || null; // ライブに戻る(試合の切り替えを含む)
    this.rec = null;
    this.index = 0;
    this.speed = 1;
    this.playing = false;
    this.mode = 'record'; // 'record' | 'live'
    this.follow = false; // ライブで最新を追うか
    this.live = null; // {status, submitted, deadline_at}
    this.names = null;
    this.pair = null;
    this.seriesResult = null; // 組の結果(サーバーの result)
    this.liveAvailable = false; // ライブの試合があり、そこへ戻れる
    this.liveExtra = null; // {phase, nextGameAt}
    this.connection = null; // 'live' | 'reconnecting' | 'waiting' | 'ended' | null
    this.timer = null;
    this.anim = null;
    this.scene = null;
    this.lastAnnounce = 0;
  }

  get last() {
    return lastIndex(this.rec);
  }

  /** 記録を差し替える。opts.index があればそこへ、なければ今の位置を保つ。 */
  setRecord(rec, opts = {}) {
    const prevLast = this.last;
    const prevIndex = this.index;
    this.rec = rec;
    let k = opts.index !== undefined ? opts.index : this.index;
    let animate = false;
    if (this.mode === 'live' && this.follow) {
      k = this.last;
      animate = k === prevIndex + 1 && prevLast === prevIndex;
    }
    if (opts.light && this.scene && clampIndex(rec, k) === prevIndex && this.last === prevLast) {
      this.refreshLive(); // ラウンドは変わらず、提出の状態だけが変わった: 盤を描き直さない(動きを切らない)
      return;
    }
    this.go(k, { animate: animate || !!opts.animate, force: true });
  }

  refreshLive() {
    const s = this.sceneFor(this.index);
    this.scene = s;
    panel.updateLive(s, Date.now(), this.mode === 'live' ? this.connection : null, this.liveExtra);
    const wait = s.live && s.live.status !== 'finished';
    for (const side of ['red', 'blue']) {
      const on = !!(wait && !s.live.submitted[side]);
      this.svg.querySelectorAll(`.port-${side}`).forEach((p) => p.classList.toggle('thinking', on));
    }
    this.onChange(this);
  }

  setLiveInfo(info) {
    this.live = info;
  }

  sceneFor(k) {
    const liveHere = this.mode === 'live' && this.live && k === this.last ? this.live : null;
    return buildScene(this.rec, k, { live: liveHere, pair: this.pair, names: this.names, seriesResult: this.seriesResult });
  }

  /** 位置 k を表示する。opts.animate: 動きを付ける(1つ先へ進むときだけ意味がある)。 */
  go(k, opts = {}) {
    const target = this.rec ? clampIndex(this.rec, k) : 0;
    if (!opts.force && target === this.index && this.scene) return;
    const animate = !!opts.animate && !this.reducedMotion() && target === this.index + 1;
    this.index = target;
    if (this.mode === 'live') this.follow = target === this.last;
    this.draw(animate);
    if (this.playing && this.index >= this.last) this.pause();
    this.onChange(this);
  }

  /** 今の位置を描く。 */
  draw(animate = false) {
    const s = this.sceneFor(this.index);
    this.scene = s;
    if (this.anim) { this.anim.cancel(); this.anim = null; }
    const tree = boardTree(s, { animate, quality: this.quality, textScale: this.textScale() });
    mountBoard(this.svg, tree);
    if (animate) this.anim = animateBoard(this.svg, { speed: this.speed });
    panel.updateHeader(s);
    panel.updateLive(s, Date.now(), this.mode === 'live' ? this.connection : null, this.liveExtra);
    panel.updateMoves(s);
    panel.updateComments(s);
    panel.updateResult(s);
    panel.updatePair(s, this.linkFor);
    panel.updateChart(s);
    panel.updateListing(s);
    panel.updateStrip(s);
    this.say(s);
  }

  say(s) {
    // 速い自動再生の間は読み上げを間引く(2 秒に 1 回まで)
    const now = Date.now();
    if (this.playing && this.speed > 1 && now - this.lastAnnounce < 2000) return;
    this.lastAnnounce = now;
    panel.announce(s.announce);
  }

  tick() {
    // ライブの残り時間だけを描き直す
    if (this.scene) panel.updateLive(this.scene, Date.now(), this.mode === 'live' ? this.connection : null, this.liveExtra);
  }

  step(d) {
    this.pause();
    this.go(this.index + d, { animate: d === 1 });
  }

  first() { this.pause(); this.go(0); }
  end() { this.pause(); this.go(this.last); }

  play() {
    if (!this.rec || this.last === 0) return;
    if (this.index >= this.last) this.go(0);
    this.playing = true;
    this.onChange(this);
    this.schedule(350);
  }

  schedule(ms) {
    clearTimeout(this.timer);
    this.timer = setTimeout(() => {
      if (!this.playing) return;
      if (this.index >= this.last) { this.pause(); if (this.onEnded) this.onEnded(this); return; }
      this.go(this.index + 1, { animate: true });
      if (!this.playing && this.index >= this.last && this.onEnded) { this.onEnded(this); return; }
      if (this.playing) this.schedule(STEP_MS / this.speed);
    }, ms);
  }

  pause() {
    if (!this.playing) return;
    this.playing = false;
    clearTimeout(this.timer);
    this.onChange(this);
  }

  toggle() { if (this.playing) this.pause(); else this.play(); }

  setSpeed(v) {
    const sp = Number(v);
    if (!SPEEDS.includes(sp)) return;
    this.speed = sp;
    if (this.playing) this.schedule(STEP_MS / this.speed);
    this.onChange(this);
  }

  faster(d) {
    const i = SPEEDS.indexOf(this.speed);
    const j = Math.max(0, Math.min(SPEEDS.length - 1, (i < 0 ? 1 : i) + d));
    this.setSpeed(SPEEDS[j]);
  }

  toLive() {
    if (this.onLive) { this.onLive(this); return; }
    if (this.mode !== 'live') return;
    this.pause();
    this.follow = true;
    this.go(this.last, { animate: this.index + 1 === this.last });
  }
}
