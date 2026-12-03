/* 波与声：fourier / sound / wave-interference / wave-on-a-string */
import { clamp, sum } from '../_shared/physics.js';

const SRC = (platform, path) => ({ platform, path });
const J = 'simulations-java/simulations/';
const F = 'simulations-flash/simulations/';

/* 1. 傅里叶合成波 */
const fourier = {
  id: 'fourier',
  title: '傅里叶合成波',
  en: 'Fourier: Making Waves',
  category: '波与声',
  topics: ['傅里叶级数', '谐波', '叠加原理', '频谱'],
  source: SRC('Java', J + 'fourier'),
  task: '逐次加入谐波并调节幅度，观察合成波形怎样逼近方波；说明为什么高频分量决定波形的棱角。',
  params: [
    { key: 'a1', label: '1 次谐波幅度', min: 0, max: 1, step: 0.01, value: 1, digits: 2 },
    { key: 'a2', label: '3 次谐波幅度', min: 0, max: 0.6, step: 0.01, value: 0.33, digits: 2 },
    { key: 'a3', label: '5 次谐波幅度', min: 0, max: 0.4, step: 0.01, value: 0.2, digits: 2 },
    { key: 'a4', label: '7 次谐波幅度', min: 0, max: 0.3, step: 0.01, value: 0.14, digits: 2 },
    { key: 'phase', label: '相位差 φ', min: 0, max: 180, step: 5, value: 0, unit: '°', digits: 0 },
  ],
  create(state) {
    const comps = () => [
      { n: 1, a: state.a1 }, { n: 3, a: state.a2 }, { n: 5, a: state.a3 }, { n: 7, a: state.a4 },
    ].filter(c => c.a > 0.001);
    const value = (x, t) => sum(comps().map(c => c.a * Math.sin(c.n * x - c.n * c.n * t * 0.0 + (state.phase * Math.PI / 180) * (c.n > 1 ? 1 : 0))));
    return {
      state,
      comps,
      value,
      step() {},
      readout() {
        const list = comps();
        const rms = Math.sqrt(list.reduce((s, c) => s + c.a * c.a / 2, 0));
        return [
          { label: '参与合成的谐波数', value: list.length, digits: 0 },
          { label: '基频分量', value: state.a1, unit: '', digits: 2 },
          { label: '最高谐波次数', value: list.length ? Math.max(...list.map(c => c.n)) : 0, digits: 0 },
          { label: '合成波峰值', value: list.reduce((s, c) => s + c.a, 0), unit: '', digits: 2 },
          { label: '有效值（RMS）', value: rms, unit: '', digits: 3 },
          { label: '对称性', value: Math.abs(state.a1 - 1) < 0.05 && state.a2 > 0 ? '方波近似' : '一般周期波' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.a1 = 1; state.a2 = 0.33; state.a3 = 0.2; state.a4 = 0.14; state.phase = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const mid = H * 0.45, amp = H * 0.26;
    g.line(40, mid, W - 40, mid, theme.grid, 1.2);
    // 各分量
    const comps = m.comps();
    comps.forEach((c, i) => {
      const color = [theme.accent, theme.green, theme.amber, theme.violet][i % 4];
      g.ctx.save(); g.ctx.strokeStyle = color; g.ctx.globalAlpha = 0.45; g.ctx.lineWidth = 1.6; g.ctx.beginPath();
      for (let px = 0; px <= W - 80; px += 2) {
        const x = (px / (W - 80)) * Math.PI * 4;
        const y = mid - (c.a / 1.6) * amp * Math.sin(c.n * x + (state.phase * Math.PI / 180) * (c.n > 1 ? 1 : 0));
        px ? g.ctx.lineTo(40 + px, y) : g.ctx.moveTo(40 + px, y);
      }
      g.ctx.stroke(); g.ctx.restore();
    });
    // 合成
    g.ctx.save(); g.ctx.strokeStyle = theme.red; g.ctx.lineWidth = 3; g.ctx.beginPath();
    for (let px = 0; px <= W - 80; px += 2) {
      const x = (px / (W - 80)) * Math.PI * 4;
      const y = mid - (m.value(x, 0) / 1.6) * amp;
      px ? g.ctx.lineTo(40 + px, y) : g.ctx.moveTo(40 + px, y);
    }
    g.ctx.stroke(); g.ctx.restore();
    g.text('合成波形', 44, 30, { size: 13, color: theme.red, weight: '600' });
    comps.forEach((c, i) => {
      const color = [theme.accent, theme.green, theme.amber, theme.violet][i % 4];
      g.text(`${c.n} 次谐波`, 44 + i * 108, H - 28, { size: 11, color });
    });
  },
};

/* 2. 声音实验 */
const sound = {
  id: 'sound',
  title: '声音实验',
  en: 'Sound',
  category: '波与声',
  topics: ['声波', '频率', '拍频', '波长', '振幅'],
  source: SRC('Java', J + 'sound'),
  task: '让两个音叉同时发声，听（看）拍的现象；改变频率差，说明拍频与频率差的关系。',
  params: [
    { key: 'f1', label: '音叉 1 频率', min: 200, max: 800, step: 1, value: 440, unit: ' Hz', digits: 0 },
    { key: 'f2', label: '音叉 2 频率', min: 200, max: 800, step: 1, value: 446, unit: ' Hz', digits: 0 },
    { key: 'amp', label: '振幅', min: 0.1, max: 1, step: 0.05, value: 0.8, digits: 2 },
  ],
  plot: { series: [{ key: 'p', label: '声压', color: '#2563eb' }], yLabel: 'p' },
  create(state) {
    let t = 0;
    return {
      state,
      step(dt) { t += dt; this.t = t; },
      readout() {
        const beat = Math.abs(state.f1 - state.f2);
        const c = 343;
        return [
          { label: '音叉 1 频率 f₁', value: state.f1, unit: 'Hz', digits: 0 },
          { label: '音叉 2 频率 f₂', value: state.f2, unit: 'Hz', digits: 0 },
          { label: '拍频 |f₁-f₂|', value: beat, unit: 'Hz', digits: 1 },
          { label: '拍周期', value: beat > 0 ? 1 / beat : Infinity, unit: 's', digits: 3 },
          { label: '波长 λ = c/f', value: c / state.f1, unit: 'm', digits: 3 },
          { label: '音高', value: state.f1 < 300 ? '低音' : state.f1 < 600 ? '中音' : '高音' },
        ];
      },
      sample() { return { p: state.amp * (Math.sin(2 * Math.PI * state.f1 * t) + Math.sin(2 * Math.PI * state.f2 * t)) / 2 }; },
      getState() { return { t }; },
      setState(s) { if (s) t = s.t ?? 0; },
      reset() { t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const t = m.t ?? 0;
    const cy = H * 0.42, amp = H * 0.16;
    const drawWave = (fn, color, y0, width) => {
      g.ctx.save(); g.ctx.strokeStyle = color; g.ctx.lineWidth = 2; g.ctx.beginPath();
      for (let px = 0; px < width; px += 1.5) {
        const tt = t + (px / width) * 0.04;
        const y = y0 - fn(tt) * amp;
        px ? g.ctx.lineTo(60 + px, y) : g.ctx.moveTo(60 + px, y);
      }
      g.ctx.stroke(); g.ctx.restore();
    };
    drawWave(tt => state.amp * Math.sin(2 * Math.PI * state.f1 * tt), theme.accent, cy, W - 140);
    drawWave(tt => state.amp * Math.sin(2 * Math.PI * state.f2 * tt), theme.green, cy + amp * 1.2, W - 140);
    drawWave(tt => state.amp * (Math.sin(2 * Math.PI * state.f1 * tt) + Math.sin(2 * Math.PI * state.f2 * tt)) / 2, theme.red, cy + amp * 3.2, W - 140);
    g.text('音叉 1', 60, cy - amp - 12, { size: 12, color: theme.accent });
    g.text('音叉 2', 60, cy + amp * 0.2, { size: 12, color: theme.green });
    g.text('叠加（拍）', 60, cy + amp * 2.2, { size: 12, color: theme.red });
    const beat = Math.abs(state.f1 - state.f2);
    g.text(`拍频 ${beat.toFixed(1)} Hz`, W - 24, 30, { align: 'right', size: 14, color: beat > 0 ? theme.red : theme.muted, weight: '600' });
  },
};

/* 3. 波的干涉 */
const waveInterference = {
  id: 'wave-interference',
  title: '波的干涉',
  en: 'Wave Interference',
  category: '波与声',
  topics: ['干涉', '相位差', '波程差', '相长与相消'],
  source: SRC('Java', J + 'wave-interference'),
  task: '拖动探测点，找出振幅最大与最小的位置；用波程差解释这些位置差多少个波长。',
  params: [
    { key: 'lambda', label: '波长 λ', min: 20, max: 120, step: 2, value: 60, unit: ' px', digits: 0 },
    { key: 'sep', label: '双源间距 d', min: 40, max: 300, step: 5, value: 160, unit: ' px', digits: 0 },
    { key: 'showLines', label: '显示干涉线', kind: 'toggle', value: true },
  ],
  create(state) {
    let probe = { x: 0.72, y: 0.3 };
    return {
      state,
      probe,
      step() {},
      hitTest(px, py, W, H) {
        const dx = px - probe.x * W, dy = py - probe.y * H;
        return Math.hypot(dx, dy) < 26 ? 'probe' : null;
      },
      onPointerDown() {},
      onPointerMove(id, px, py, st, W, H) { probe = { x: clamp(px / W, 0.05, 0.95), y: clamp(py / H, 0.08, 0.92) }; this.probe = probe; },
      onPointerUp() {},
      geometry(W = 900, H = 560) {
        const s1 = { x: 0.26 * W, y: H / 2 - state.sep / 2 };
        const s2 = { x: 0.26 * W, y: H / 2 + state.sep / 2 };
        const p = { x: probe.x * W, y: probe.y * H };
        const r1 = Math.hypot(p.x - s1.x, p.y - s1.y);
        const r2 = Math.hypot(p.x - s2.x, p.y - s2.y);
        const dphi = ((r2 - r1) / state.lambda) * 2 * Math.PI;
        const amp = Math.abs(2 * Math.cos(dphi / 2));
        return { s1, s2, p, r1, r2, dr: r2 - r1, dphi, amp };
      },
      readout() {
        const gg = this.geometry();
        return [
          { label: '波程差 Δr = r₂-r₁', value: gg.dr, unit: 'px', digits: 1 },
          { label: 'Δr / λ', value: gg.dr / state.lambda, unit: 'λ', digits: 3 },
          { label: '相位差 Δφ', value: ((gg.dphi * 180 / Math.PI) % 360), unit: '°', digits: 1 },
          { label: '合成振幅（相对）', value: gg.amp, unit: '', digits: 3 },
          { label: '干涉类型', value: gg.amp > 1.7 ? '相长（加强）' : gg.amp < 0.3 ? '相消（减弱）' : '中间状态' },
        ];
      },
      getState() { return { probe }; },
      setState(s) { if (s?.probe) probe = s.probe; },
      reset() { probe = { x: 0.72, y: 0.3 }; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const gg = m.geometry(W, H);
    if (state.showLines) {
      const half = gg.s1.x;
      for (let k = -3; k <= 3; k++) {
        const yy = H / 2 + k * state.lambda * 1.4;
        g.line(gg.s1.x, gg.s1.y, W, yy, k % 2 === 0 ? 'rgba(220,38,38,.25)' : 'rgba(37,99,235,.2)', 1.2, [6, 6]);
      }
    }
    for (const s of [gg.s1, gg.s2]) {
      for (let r = 20; r < W; r += state.lambda / 2) {
        g.circle(s.x, s.y, r, null, `rgba(37,99,235,${0.16 - r / (W * 6)})`);
      }
      g.circle(s.x, s.y, 9, theme.accent);
    }
    g.line(gg.p.x, gg.p.y, gg.s1.x, gg.s1.y, theme.amber, 1.6, [5, 4]);
    g.line(gg.p.x, gg.p.y, gg.s2.x, gg.s2.y, theme.amber, 1.6, [5, 4]);
    g.circle(gg.p.x, gg.p.y, 20 + gg.amp * 10, `rgba(220,38,38,${0.12 + gg.amp * 0.25})`);
    g.circle(gg.p.x, gg.p.y, 5, theme.red);
    g.text('拖动我', gg.p.x + 16, gg.p.y - 16, { size: 12, color: theme.red });
    g.text('S₁', gg.s1.x - 24, gg.s1.y + 4, { size: 12, color: theme.accent });
    g.text('S₂', gg.s2.x - 24, gg.s2.y + 4, { size: 12, color: theme.accent });
    g.text(`Δr = ${gg.dr.toFixed(1)} px = ${(gg.dr / state.lambda).toFixed(2)} λ`, 20, 28, { size: 13, color: theme.muted });
  },
};

/* 4. 绳上的波 */
const waveOnString = {
  id: 'wave-on-a-string',
  title: '绳上的波',
  en: 'Wave on a String',
  category: '波与声',
  topics: ['波速', '驻波', '张力', '线密度', '谐频'],
  source: SRC('Flash', F + 'wave-on-a-string'),
  task: '改变张力与线密度，观察波速与波长；调节频率找到驻波，数一数有几个波腹。',
  params: [
    { key: 'tension', label: '张力 T', min: 1, max: 50, step: 0.5, value: 10, unit: ' N', digits: 1 },
    { key: 'mu', label: '线密度 μ', min: 0.002, max: 0.05, step: 0.001, value: 0.01, unit: ' kg/m', digits: 3 },
    { key: 'freq', label: '驱动频率 f', min: 1, max: 60, step: 0.5, value: 12, unit: ' Hz', digits: 1 },
    { key: 'amp', label: '振幅', min: 2, max: 30, step: 1, value: 16, unit: ' px', digits: 0 },
  ],
  create(state) {
    let t = 0;
    return {
      state,
      step(dt) { t += dt; this.t = t; },
      v() { return Math.sqrt(state.tension / state.mu); },
      readout() {
        const v = this.v();
        const lam = v / state.freq;
        const L = 4; // 绳长 4 m
        const n = Math.round((2 * L) / lam);
        return [
          { label: '波速 v = √(T/μ)', value: v, unit: 'm/s', digits: 2 },
          { label: '波长 λ = v/f', value: lam, unit: 'm', digits: 3 },
          { label: '绳长 L', value: 4, unit: 'm', digits: 0 },
          { label: '驻波模式 n', value: n, digits: 0 },
          { label: '波腹数', value: Math.max(0, n), digits: 0 },
          { label: '基频 f₁ = v/2L', value: v / 8, unit: 'Hz', digits: 2 },
          { label: '频率匹配度', value: Math.abs(lam * n - 8) < 0.4 ? '接近共振' : '非共振' },
        ];
      },
      getState() { return { t }; },
      setState(s) { if (s) t = s.t ?? 0; },
      reset() { t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = 60, x1 = W - 60, midY = H * 0.45;
    const v = Math.sqrt(state.tension / state.mu);
    const k = (2 * Math.PI) / (v / state.freq);
    const t = m.t ?? 0;
    g.line(x0 - 20, midY - 46, x0 - 20, midY + 46, theme.ink, 5);
    g.circle(x1 + 10, midY, 12, theme.muted);
    g.ctx.save(); g.ctx.strokeStyle = theme.accent; g.ctx.lineWidth = 3; g.ctx.beginPath();
    for (let px = x0; px <= x1; px += 2) {
      const xm = ((px - x0) / (x1 - x0)) * 4;
      const y = midY - state.amp * Math.sin(k * xm - 2 * Math.PI * state.freq * t);
      px === x0 ? g.ctx.moveTo(px, y) : g.ctx.lineTo(px, y);
    }
    g.ctx.stroke(); g.ctx.restore();
    // 包络
    g.ctx.save(); g.ctx.setLineDash([4, 4]); g.ctx.strokeStyle = 'rgba(220,38,38,.35)'; g.ctx.beginPath();
    for (let px = x0; px <= x1; px += 3) {
      const xm = ((px - x0) / (x1 - x0)) * 4;
      const env = state.amp * Math.abs(Math.sin(k * xm));
      px === x0 ? g.ctx.moveTo(px, midY - env) : g.ctx.lineTo(px, midY - env);
    }
    g.ctx.stroke(); g.ctx.restore();
    g.text(`v = ${v.toFixed(2)} m/s`, 24, 30, { size: 13, color: theme.muted });
    g.text(`λ = ${(v / state.freq).toFixed(3)} m`, 24, 52, { size: 13, color: theme.muted });
  },
};

export default [fourier, sound, waveInterference, waveOnString];
