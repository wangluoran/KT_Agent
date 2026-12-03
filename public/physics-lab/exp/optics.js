/* 光学：bending-light / optical-tweezers / geometric-optics / lasers / color-vision */
import { DEG, RAD, clamp, snell, C_LIGHT, K_B, rng } from '../_shared/physics.js';

/* ── 1. 光的折射 ───────────────────────────────────────────────── */
const bendingLight = {
  id: 'bending-light',
  title: '光的折射',
  en: 'Bending Light',
  category: '光学',
  topics: ['折射', '斯涅尔定律', '全反射', '临界角', '菲涅耳反射'],
  source: { platform: 'Java', path: 'simulations-java/simulations/bending-light' },
  task: '拖动改变入射角，比较入射角与折射角；把下方介质换成水、玻璃或钻石，找出光不再进入下方介质的临界角。',
  tools: ['protractor'],
  params: [
    { key: 'angle', label: '入射角 i', min: 0, max: 89, step: 1, value: 40, unit: '°', digits: 0 },
    { key: 'n1', label: '上方介质', kind: 'select', value: '1.00', options: [['1.00', '空气 n=1.00'], ['1.33', '水 n=1.33'], ['1.52', '玻璃 n=1.52']] },
    { key: 'n2', label: '下方介质', kind: 'select', value: '1.33', options: [['1.00', '空气 n=1.00'], ['1.33', '水 n=1.33'], ['1.52', '玻璃 n=1.52'], ['2.42', '钻石 n=2.42']] },
    { key: 'showReflect', label: '显示反射光', kind: 'toggle', value: true },
  ],
  create(state) {
    return {
      state,
      calc() {
        const n1 = +state.n1, n2 = +state.n2, i = state.angle;
        const r = snell(n1, n2, i);
        const critical = n1 > n2 ? Math.asin(n2 / n1) * RAD : null;
        const si = Math.sin(i * DEG), st = Math.sin((r ?? 90) * DEG);
        const rs = ((n1 * Math.cos(i * DEG) - n2 * Math.cos(st)) / (n1 * Math.cos(i * DEG) + n2 * Math.cos(st))) ** 2;
        const rp = ((n1 * Math.cos(st) - n2 * Math.cos(i * DEG)) / (n1 * Math.cos(st) + n2 * Math.cos(i * DEG))) ** 2;
        const R = r === null ? 1 : clamp((rs + rp) / 2, 0, 1);
        return { n1, n2, i, r, critical, R };
      },
      readout() {
        const c = this.calc();
        return [
          { label: '入射角 i', value: c.i, unit: '°', digits: 1 },
          { label: '折射角 r', value: c.r === null ? '—（全反射）' : c.r, unit: c.r === null ? '' : '°', digits: 2 },
          { label: '临界角', value: c.critical === null ? '不存在' : c.critical, unit: c.critical === null ? '' : '°', digits: 2 },
          { label: '反射率 R', value: c.R * 100, unit: '%', digits: 1 },
          { label: '下方光速', value: (C_LIGHT / c.n2) / 1e8, unit: '×10⁸ m/s', digits: 3 },
          { label: '关系式', value: 'n₁sin i = n₂sin r' },
        ];
      },
      getState() { return { a: state.angle, n1: state.n1, n2: state.n2 }; },
      setState(s) { if (s) { state.angle = s.a ?? state.angle; state.n1 = s.n1 ?? state.n1; state.n2 = s.n2 ?? state.n2; } },
      reset() { state.angle = 40; state.n1 = '1.00'; state.n2 = '1.33'; },
      hitTest(px, py, W, H) { return py < H * 0.5 + 2 ? 'ray' : null; },
      setFromPointer(px, py, W, H) {
        const cx = W * 0.5, y = H * 0.5;
        const dy = y - py;
        if (dy <= 4) return;
        const a = clamp(Math.atan2(Math.abs(cx - px), dy) * RAD, 0, 89);
        state.angle = Math.round(a);
        const el = document.querySelector('input[data-key="angle"]');
        if (el) { el.value = String(state.angle); el.dispatchEvent(new Event('input', { bubbles: true })); }
      },
      onPointerDown(id, px, py, st, W, H) { this.setFromPointer(px, py, W, H); },
      onPointerMove(id, px, py, st, W, H) { this.setFromPointer(px, py, W, H); },
    };
  },
  relation: {
    xLabel: '入射角 i/°', yLabel: '折射角 r/°',
    series: (state) => {
      const n1 = +state.n1, n2 = +state.n2;
      const pts = [];
      for (let i = 0; i <= 89; i++) { const r = snell(n1, n2, i); if (r !== null) pts.push([i, r]); }
      return [{ label: '折射角', color: '#2563eb', points: pts }];
    },
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const c = m.calc();
    const y = H * 0.5, cx = W * 0.5;
    g.rect(0, 0, W, y, '#f1f5f9');
    g.rect(0, y, W, H - y, c.n2 >= 1.3 ? '#dbeafe' : '#f8fafc');
    g.line(0, y, W, y, theme.muted, 2);
    g.line(cx, 40, cx, H - 40, theme.muted, 1.5, [8, 6]);
    const L = Math.min(W, H) * 0.42;
    const iRad = c.i * DEG, rRad = (c.r ?? 90) * DEG;
    const inX = cx - L * Math.sin(iRad), inY = y - L * Math.cos(iRad);
    g.arrow(inX, inY, cx, y, theme.red, 3, 11);
    if (state.showReflect) g.arrow(cx, y, cx + L * Math.sin(iRad), y - L * Math.cos(iRad), theme.amber, 2, 9);
    if (c.r !== null) g.arrow(cx, y, cx + L * Math.sin(rRad), y + L * Math.cos(rRad), theme.accent, 3, 11);
    const arc = (a0, a1, radius, color) => {
      g.ctx.save(); g.ctx.strokeStyle = color; g.ctx.lineWidth = 1.6;
      g.ctx.beginPath(); g.ctx.arc(cx, y, radius, a0, a1); g.ctx.stroke(); g.ctx.restore();
    };
    arc(-Math.PI / 2 - iRad, -Math.PI / 2, 66, theme.red);
    if (c.r !== null) arc(Math.PI / 2 - rRad, Math.PI / 2, 86, theme.accent);
    g.text(`i = ${c.i.toFixed(0)}°`, cx - 112, y - 62, { color: theme.red, size: 14, weight: '600' });
    if (c.r !== null) g.text(`r = ${c.r.toFixed(1)}°`, cx + 96, y + 76, { color: theme.accent, size: 14, weight: '600' });
    else g.text('全反射', cx + 84, y + 76, { color: theme.violet, size: 15, weight: '700' });
    g.text(`n₁ = ${c.n1.toFixed(2)}（上）`, 18, 30, { color: theme.muted, size: 13 });
    g.text(`n₂ = ${c.n2.toFixed(2)}（下）`, 18, y + 26, { color: theme.muted, size: 13 });
    g.text('法线', cx + 8, 30, { color: theme.muted, size: 12 });
    if (c.critical !== null) {
      g.text(`临界角 ${c.critical.toFixed(1)}°`, W - 18, 30, { color: theme.violet, size: 13, align: 'right' });
      g.line(cx, y, cx + L * Math.sin(c.critical * DEG) * 0.95, y + L * Math.cos(c.critical * DEG) * 0.95, theme.violet, 1.4, [5, 5]);
    }
  },
};

/* ── 2. 光镊 ──────────────────────────────────────────────────── */
const opticalTweezers = {
  id: 'optical-tweezers',
  title: '光镊',
  en: 'Optical Tweezers',
  category: '光学',
  topics: ['光镊', '光阱刚度', '布朗运动', '朗之万方程', '斯托克斯阻力'],
  source: { platform: 'Java', path: 'simulations-java/simulations/optical-tweezers' },
  task: '改变激光功率、微球半径与温度，观察微球被光阱束缚的抖动幅度；解释功率越大、温度越低时抖动为什么变小。',
  params: [
    { key: 'power', label: '激光功率', min: 5, max: 200, step: 5, value: 100, unit: ' mW', digits: 0 },
    { key: 'radius', label: '微球半径', min: 0.2, max: 2.0, step: 0.1, value: 0.5, unit: ' μm', digits: 1 },
    { key: 'visc', label: '介质黏度 η', min: 0.5, max: 4.0, step: 0.1, value: 1.0, unit: ' mPa·s', digits: 1 },
    { key: 'temp', label: '温度 T', min: 270, max: 330, step: 1, value: 300, unit: ' K', digits: 0 },
  ],
  tools: ['ruler'],
  rulerScale: 40, rulerUnit: 'nm',
  plot: { series: [{ key: 'x', label: 'x(t)/nm', color: '#2563eb' }], yLabel: 'x/nm' },
  create(state) {
    const rand = rng(7);
    let x = 0, yv = 0, trail = [];
    const kT = () => K_B * state.temp;
    const stiffness = () => 4e-4 * (state.power / 100);                    // N/m
    const gamma = () => 6 * Math.PI * state.visc * 1e-3 * state.radius * 1e-6;
    const m = {
      state, x: 0, y: 0, trail,
      step(dt) {
        const k = stiffness(), b = gamma(), kTv = kT();
        const lambda = k / b;                                               // 光阱弛豫率 1/s
        const decay = Math.exp(-lambda * dt);
        const sigma = Math.sqrt(kTv / k) * 1e9;                             // nm
        const noise = sigma * Math.sqrt(Math.max(0, 1 - decay * decay));
        const gauss = () => (rand() + rand() + rand() - 1.5) * 1.41;
        // 过阻尼朗之万方程的 Ornstein–Uhlenbeck 精确解
        x = x * decay + noise * gauss();
        yv = yv * decay + noise * gauss();
        trail.push([x, yv]); if (trail.length > 160) trail.shift();
        m.x = x; m.y = yv;
      },
      readout() {
        const k = stiffness(), b = gamma(), kTv = kT();
        return [
          { label: '光阱刚度 k', value: k / 1e-3, unit: 'pN/nm', digits: 3 },
          { label: '位移 x', value: x, unit: 'nm', digits: 1 },
          { label: '位移 y', value: yv, unit: 'nm', digits: 1 },
          { label: '均方振幅 √(k_BT/k)', value: Math.sqrt(kTv / k) * 1e9, unit: 'nm', digits: 2 },
          { label: '扩散系数 D', value: (kTv / b) * 1e12, unit: 'μm²/s', digits: 2 },
          { label: '弛豫时间 γ/k', value: 1e6 / (k / b), unit: 'μs', digits: 2 },
        ];
      },
      sample() { return { x }; },
      getState() { return { x, y: yv }; },
      setState(s) { if (s) { x = s.x ?? 0; yv = s.y ?? 0; } },
      reset() { x = 0; yv = 0; trail.length = 0; },
    };
    return m;
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.5, cy = H * 0.5;
    const PX = 16;                       // 显示放大：1 nm → 16 px
    g.circle(cx, cy, 96, 'rgba(37,99,235,.05)');
    const ctx = g.ctx;
    const grad = ctx.createLinearGradient(0, 20, 0, H - 20);
    grad.addColorStop(0, 'rgba(239,68,68,.22)');
    grad.addColorStop(1, 'rgba(239,68,68,.03)');
    ctx.save(); ctx.fillStyle = grad;
    ctx.beginPath(); ctx.moveTo(cx - 26, 26); ctx.lineTo(cx + 26, 26);
    ctx.lineTo(cx + 190, H - 30); ctx.lineTo(cx - 190, H - 30);
    ctx.closePath(); ctx.fill(); ctx.restore();
    g.line(cx, 34, cx, H - 34, theme.muted, 1, [7, 6]);
    g.line(cx - 24, 26, cx + 24, 26, theme.red, 4);
    if (m.trail?.length > 1) {
      ctx.save(); ctx.strokeStyle = 'rgba(37,99,235,.3)'; ctx.lineWidth = 1.2; ctx.beginPath();
      m.trail.forEach((p, i) => { const X = cx + p[0] * PX, Y = cy - p[1] * PX; i ? ctx.lineTo(X, Y) : ctx.moveTo(X, Y); });
      ctx.stroke(); ctx.restore();
    }
    const bx = cx + m.x * PX, by = cy - m.y * PX;
    const r = 9 + state.radius * 9;
    g.circle(bx, by, r, '#f1f5f9', theme.ink);
    g.circle(bx - r * 0.32, by - r * 0.32, r * 0.28, 'rgba(255,255,255,.95)');
    g.text('激光焦点（光阱中心）', cx + 12, 42, { color: theme.red, size: 12 });
    g.text('微球', bx + r + 6, by + 4, { size: 12, color: theme.muted });
    g.text('位移放大显示：1 nm → 16 px', 16, H - 18, { size: 12, color: theme.muted });
    g.text(`水中微球 r = ${state.radius.toFixed(1)} μm`, W - 16, H - 18, { size: 12, color: theme.muted, align: 'right' });
  },
};

/* ── 3. 几何光学 ──────────────────────────────────────────────── */
const geometricOptics = {
  id: 'geometric-optics',
  title: '几何光学',
  en: 'Geometric Optics',
  category: '光学',
  topics: ['凸透镜', '薄透镜公式', '实像', '虚像', '放大率'],
  source: { platform: 'Flash', path: 'simulations-flash/simulations/geometric-optics' },
  task: '移动物体和透镜，找出像距与物距的关系；把物体放到焦点以内，观察虚像与放大率的变化。',
  tools: ['ruler'],
  rulerScale: 8, rulerUnit: 'cm',
  params: [
    { key: 'do', label: '物距 u', min: 5, max: 90, step: 1, value: 40, unit: ' cm', digits: 0 },
    { key: 'f', label: '焦距 f', min: 10, max: 40, step: 1, value: 20, unit: ' cm', digits: 0 },
    { key: 'h', label: '物高', min: 2, max: 12, step: 0.5, value: 6, unit: ' cm', digits: 1 },
  ],
  create(state) {
    return {
      state,
      calc() {
        const u = state.do, f = state.f, h = state.h;
        const denom = 1 / f - 1 / u;
        const v = Math.abs(denom) < 1e-6 ? Infinity : 1 / denom;
        const mag = Number.isFinite(v) ? -v / u : Infinity;
        return { u, f, h, v, mag, real: Number.isFinite(v) && v > 0, hi: Math.abs(mag) * h };
      },
      readout() {
        const c = this.calc();
        return [
          { label: '物距 u', value: c.u, unit: 'cm', digits: 1 },
          { label: '像距 v', value: Number.isFinite(c.v) ? c.v : '∞', unit: Number.isFinite(c.v) ? 'cm' : '', digits: 1 },
          { label: '放大率 m = -v/u', value: Number.isFinite(c.mag) ? c.mag : '∞', unit: '', digits: 2 },
          { label: '像的性质', value: !Number.isFinite(c.v) ? '不成像（平行光）' : c.real ? '倒立实像' : '正立虚像' },
          { label: '像高', value: Number.isFinite(c.hi) ? c.hi : '∞', unit: 'cm', digits: 1 },
        ];
      },
      getState() { return { u: state.do, f: state.f }; },
      setState(s) { if (s) { state.do = s.u ?? state.do; state.f = s.f ?? state.f; } },
      reset() { state.do = 40; state.f = 20; state.h = 6; },
    };
  },
  relation: {
    xLabel: '物距 u/cm', yLabel: '像距 v/cm',
    series: (state) => {
      const f = state.f, pts = [];
      for (let u = f + 1; u <= 120; u += 1) pts.push([u, 1 / (1 / f - 1 / u)]);
      return [{ label: '1/f = 1/u + 1/v', color: '#2563eb', points: pts }];
    },
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const c = m.calc();
    const cy = H * 0.5, cx = W * 0.5;
    const scale = Math.min((W * 0.42) / 95, (H * 0.4) / 34);
    g.line(20, cy, W - 20, cy, theme.muted, 1.4);
    const lensH = Math.min(H * 0.68, 240);
    const ctx = g.ctx;
    ctx.save();
    ctx.strokeStyle = theme.cool; ctx.lineWidth = 8; ctx.globalAlpha = 0.8;
    ctx.beginPath(); ctx.ellipse(cx, cy, 10, lensH / 2, 0, 0, Math.PI * 2); ctx.stroke();
    ctx.restore();
    g.text('凸透镜', cx - 18, cy - lensH / 2 - 10, { size: 12, color: theme.muted });
    for (const s of [-1, 1]) {
      const fx = cx + s * c.f * scale;
      g.line(fx, cy - 9, fx, cy + 9, theme.amber, 2);
      g.text('F', fx - 4, cy + 24, { size: 12, color: theme.amber });
    }
    const ox = cx - c.u * scale, oh = c.h * scale;
    g.arrow(ox, cy, ox, cy - oh, theme.green, 4, 12);
    g.text('物', ox - 8, cy - oh - 8, { size: 12, color: theme.green });
    if (Number.isFinite(c.v) && Math.abs(c.v) < 400) {
      const ix = cx + c.v * scale, ih = -c.mag * c.h * scale;
      g.arrow(ix, cy, ix, cy - ih, theme.red, 4, 12);
      g.text(c.real ? '实像' : '虚像', ix - 12, cy - ih + (c.real ? 18 : -10), { size: 12, color: theme.red });
      g.line(ox, cy - oh, cx, cy - oh, 'rgba(37,99,235,.5)', 1.4, [6, 4]);
      g.line(cx, cy - oh, ix, cy - ih, 'rgba(37,99,235,.75)', 1.4);
      g.line(ox, cy - oh, cx, cy, 'rgba(124,58,237,.5)', 1.4, [6, 4]);
      g.line(cx, cy, ix, cy - ih, 'rgba(124,58,237,.75)', 1.4, [5, 4]);
    } else {
      g.line(ox, cy - oh, cx, cy - oh, 'rgba(37,99,235,.5)', 1.4, [6, 4]);
      g.line(cx, cy - oh, cx + 220, cy - oh, 'rgba(37,99,235,.78)', 2);
      g.text('出射平行光（u = f）', cx + 96, cy - oh - 12, { size: 12, color: theme.accent });
    }
    g.text(`u = ${c.u} cm　f = ${c.f} cm　v = ${Number.isFinite(c.v) ? c.v.toFixed(1) : '∞'} cm`, 18, 28, { size: 13, color: theme.muted });
  },
};

/* ── 4. 激光（归一化三能级速率方程，时间慢放显示） ─────────────── */
const lasers = {
  id: 'lasers',
  title: '激光',
  en: 'Lasers',
  category: '光学',
  topics: ['受激辐射', '粒子数反转', '阈值', '三能级', '谐振腔'],
  source: { platform: 'Java', path: 'simulations-java/simulations/lasers' },
  task: '提高泵浦强度，观察上下能级粒子数如何反转；找出激光起振的阈值，并说明阈值以下为什么只有荧光。',
  params: [
    { key: 'pump', label: '泵浦速率 W', min: 0, max: 4, step: 0.05, value: 1.2, unit: ' /s', digits: 2 },
    { key: 'life', label: '上能级寿命 τ', min: 0.3, max: 4, step: 0.1, value: 1.2, unit: ' s', digits: 1 },
    { key: 'loss', label: '腔损耗 γ', min: 0.1, max: 1.2, step: 0.05, value: 0.4, unit: ' /s', digits: 2 },
  ],
  plot: { series: [{ key: 'n2', label: 'N₂', color: '#dc2626' }, { key: 'q', label: '光子 q', color: '#2563eb' }], yLabel: '布居/光子' },
  create(state) {
    let n2 = 0.02, n1 = 0.98, q = 0;
    const B = 1.6;               // 受激辐射系数（归一化）
    const beta = 1e-3;           // 自发辐射种子
    const m = {
      state, n2, n1, q,
      step(dt) {
        const W = state.pump, tau = state.life, gam = state.loss;
        const dn2 = W * n1 - n2 / tau - B * n2 * q;
        const dn1 = -W * n1 + n2 / tau + B * n2 * q;
        const dq = B * n2 * q - gam * q + beta * n2 / tau;
        n2 = clamp(n2 + dn2 * dt, 0, 1);
        n1 = clamp(n1 + dn1 * dt, 0, 1);
        q = Math.max(0, q + dq * dt);
        m.n2 = n2; m.n1 = n1; m.q = q;
      },
      readout() {
        const inv = n2 - n1;
        const wth = 1 / state.life;
        return [
          { label: '上能级布居 N₂', value: n2 * 100, unit: '%', digits: 1 },
          { label: '下能级布居 N₁', value: n1 * 100, unit: '%', digits: 1 },
          { label: '反转量 ΔN = N₂ - N₁', value: inv, unit: '', digits: 3 },
          { label: '腔内光子数 q', value: q, unit: '', digits: 2 },
          { label: '阈值泵浦 W_th = 1/τ', value: wth, unit: ' /s', digits: 2 },
          { label: '工作状态', value: state.pump > wth && q > 0.05 ? '激光振荡' : '自发辐射（荧光）' },
        ];
      },
      sample() { return { n2: n2 * 100, q }; },
      getState() { return { n2, n1, q }; },
      setState(s) { if (s) { n2 = s.n2 ?? n2; n1 = s.n1 ?? n1; q = s.q ?? q; } },
      reset() { n2 = 0.02; n1 = 0.98; q = 0; },
    };
    return m;
  },
  relation: {
    xLabel: '泵浦 W /s', yLabel: '稳态反转 ΔN',
    series: (state) => {
      const tau = state.life, pts = [];
      const wth = 1 / tau;
      for (let W = 0; W <= 4; W += 0.05) {
        const inv = W * tau <= 1 ? (W * tau - 1) / (W * tau + 1) : 0;
        pts.push([W, Math.max(-1, inv)]);
      }
      return [
        { label: '反转量', color: '#dc2626', points: pts },
        { label: '阈值线', color: '#94a3b8', points: [[wth, -1], [wth, 0.05]] },
      ];
    },
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const left = W * 0.14, right = W * 0.46, top = H * 0.18, bot = H * 0.76;
    g.line(left, top, right, top, theme.red, 4);
    g.line(left, bot, right, bot, theme.muted, 4);
    g.text('上能级 E₂', right + 12, top + 5, { color: theme.red, size: 13 });
    g.text('基态 E₁', right + 12, bot + 5, { color: theme.muted, size: 13 });
    const dots = (n, y, color) => {
      const count = Math.round(clamp(n, 0, 1) * 36);
      for (let i = 0; i < count; i++) {
        const x = left + 12 + (i % 18) * ((right - left - 24) / 17);
        const yy = y - 8 - Math.floor(i / 18) * 12;
        g.circle(x, yy, 4.5, color);
      }
    };
    dots(m.n2, top, theme.red);
    dots(m.n1, bot, theme.muted);
    g.arrow(left + 56, bot - 14, left + 56, top + 16, theme.violet, 3, 10);
    g.text('泵浦', left + 64, (top + bot) / 2, { color: theme.violet, size: 13 });
    const beamLen = clamp(30 + m.q * 60, 0, W * 0.42);
    if (beamLen > 2) g.line(right + 6, (top + bot) / 2, right + 6 + beamLen, (top + bot) / 2, 'rgba(220,38,38,.85)', 8);
    g.text(`腔输出：q = ${m.q.toFixed(2)}`, right + 10, (top + bot) / 2 - 16, { size: 12, color: theme.red });
    const on = state.pump > 1 / state.life && m.q > 0.05;
    g.text(on ? '已超过阈值：激光振荡' : '阈值以下：只有荧光', W - 18, 30, { align: 'right', size: 13, color: on ? theme.green : theme.muted, weight: '600' });
  },
};

/* ── 5. 色觉与光的颜色 ─────────────────────────────────────────── */
const colorVision = {
  id: 'color-vision',
  title: '色觉与光的颜色',
  en: 'Color Vision',
  category: '光学',
  topics: ['三原色', '加色混合', '视锥细胞', '单色光', '互补色'],
  source: { platform: 'Java', path: 'simulations-java/simulations/color-vision' },
  task: '分别调节红、绿、蓝三束光的强度，观察叠加后的颜色；再切换单色光模式，比较不同波长引起的三色响应。',
  params: [
    { key: 'mode', label: '光源模式', kind: 'select', value: 'rgb', options: [['rgb', '三原色叠加'], ['mono', '单色光']] },
    { key: 'r', label: '红光强度', min: 0, max: 1, step: 0.01, value: 0.8, digits: 2 },
    { key: 'gg', label: '绿光强度', min: 0, max: 1, step: 0.01, value: 0.6, digits: 2 },
    { key: 'b', label: '蓝光强度', min: 0, max: 1, step: 0.01, value: 0.3, digits: 2 },
    { key: 'lambda', label: '单色光波长', min: 380, max: 720, step: 1, value: 520, unit: ' nm', digits: 0 },
  ],
  create(state) {
    const cone = (nm) => {
      const gauss = (x, mu, s1, s2) => Math.exp(-((x - mu) ** 2) / (2 * (x < mu ? s1 : s2) ** 2));
      return { S: gauss(nm, 430, 26, 58), M: gauss(nm, 535, 42, 68), L: gauss(nm, 570, 40, 58) };
    };
    const wl2rgb = (nm) => {
      let R = 0, Gc = 0, B = 0;
      if (nm < 440) { R = -(nm - 440) / 60; B = 1; }
      else if (nm < 490) { Gc = (nm - 440) / 50; B = 1; }
      else if (nm < 510) { Gc = 1; B = -(nm - 510) / 20; }
      else if (nm < 580) { R = (nm - 510) / 70; Gc = 1; }
      else if (nm < 645) { R = 1; Gc = -(nm - 645) / 65; }
      else { R = 1; }
      const f = nm > 700 ? 0.3 + 0.7 * (780 - nm) / 80 : nm < 420 ? 0.3 + 0.7 * (nm - 380) / 40 : 1;
      const ch = v => Math.round(255 * clamp(v * f, 0, 1));
      return `rgb(${ch(R)},${ch(Gc)},${ch(B)})`;
    };
    return {
      state,
      color() {
        if (state.mode === 'mono') return wl2rgb(state.lambda);
        return `rgb(${Math.round(state.r * 255)},${Math.round(state.gg * 255)},${Math.round(state.b * 255)})`;
      },
      cones() {
        if (state.mode === 'mono') return cone(state.lambda);
        return { S: state.b, M: state.gg, L: state.r };
      },
      readout() {
        const c = this.cones();
        const lum = (0.2126 * c.L + 0.7152 * c.M + 0.0722 * c.S) * 100;
        return [
          { label: 'S 视锥（蓝，430nm）', value: c.S * 100, unit: '%', digits: 0 },
          { label: 'M 视锥（绿，535nm）', value: c.M * 100, unit: '%', digits: 0 },
          { label: 'L 视锥（红，570nm）', value: c.L * 100, unit: '%', digits: 0 },
          { label: '感知颜色', value: this.color() },
          { label: '相对亮度', value: lum, unit: '%', digits: 0 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.mode = 'rgb'; state.r = 0.8; state.gg = 0.6; state.b = 0.3; state.lambda = 520; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const ctx = g.ctx;
    const cx = W * 0.42, cy = H * 0.5, R = Math.min(W, H) * 0.24;
    const color = m.color();
    ctx.save();
    ctx.globalCompositeOperation = 'lighter';
    if (state.mode === 'rgb') {
      g.circle(cx - R * 0.42, cy - R * 0.3, R, `rgba(239,68,68,${state.r * 0.85})`);
      g.circle(cx + R * 0.42, cy - R * 0.3, R, `rgba(34,197,94,${state.gg * 0.85})`);
      g.circle(cx, cy + R * 0.44, R, `rgba(59,130,246,${state.b * 0.85})`);
    } else {
      g.circle(cx, cy, R * 1.3, color);
    }
    ctx.restore();
    const ex = W * 0.84, ey = H * 0.5;
    g.circle(ex, ey, 72, '#fef3c7', theme.muted);
    const c = m.cones();
    const cones = [['S', c.S, '37,99,235'], ['M', c.M, '5,150,105'], ['L', c.L, '220,38,38']];
    cones.forEach(([name, v, rgb], i) => {
      const a = (i - 1) * 0.95;
      g.circle(ex + Math.sin(a) * 34, ey + Math.cos(a) * 34 - 6, 8 + v * 10, `rgba(${rgb},${0.25 + v * 0.7})`);
      g.text(name, ex + Math.sin(a) * 34 - 4, ey + Math.cos(a) * 34 + 26, { size: 12, color: theme.muted });
    });
    g.text('视网膜', ex - 20, ey + 92, { size: 12, color: theme.muted });
    g.rect(24, H - 112, 150, 80, color, theme.muted, 10);
    g.text('叠加结果', 32, H - 120, { size: 12, color: theme.muted });
    if (state.mode === 'mono') g.text(`${state.lambda} nm 单色光`, 24, 30, { size: 14, color: theme.muted });
  },
};

export default [bendingLight, opticalTweezers, geometricOptics, lasers, colorVision];
