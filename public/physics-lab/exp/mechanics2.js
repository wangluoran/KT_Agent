/* 力学 B：lunar-lander / fluid-pressure-and-flow / ladybug-motion-2d / vector-addition /
   collision-lab / collision-lab-air / moving-man / mass-spring-lab / rotation /
   motion-series / maze-game */
import { G, DEG, RAD, clamp } from '../_shared/physics.js';

const SRC = (platform, path) => ({ platform, path });
const J = 'simulations-java/simulations/';
const F = 'simulations-flash/simulations/';

/* 1. 月球着陆器 */
const lunarLander = {
  id: 'lunar-lander',
  title: '月球着陆器',
  en: 'Lunar Lander',
  category: '力学',
  topics: ['重力', '推力', '自由落体', '软着陆'],
  source: SRC('Flash', F + 'lunar-lander'),
  task: '用推力抵消月球重力，把下降速度控制在安全范围；记录燃料消耗，说明推力大于重力时会发生什么。',
  params: [
    { key: 'thrust', label: '发动机推力', min: 0, max: 12000, step: 100, value: 3200, unit: ' N', digits: 0 },
    { key: 'mass', label: '着陆器质量', min: 400, max: 1600, step: 50, value: 900, unit: ' kg', digits: 0 },
    { key: 'h0', label: '初始高度', min: 50, max: 400, step: 10, value: 200, unit: ' m', digits: 0 },
    { key: 'v0', label: '初始下降速度', min: 0, max: 40, step: 1, value: 10, unit: ' m/s', digits: 0 },
  ],
  plot: { series: [{ key: 'v', label: 'v/(m/s)', color: '#2563eb' }], yLabel: 'v/(m/s)' },
  create(state) {
    let h = state.h0, v = -state.v0, landed = false, fuel = 100, t = 0;
    const reset = () => { h = state.h0; v = -state.v0; landed = false; fuel = 100; t = 0; };
    reset();
    return {
      state,
      step(dt) {
        if (landed) return;
        const gMoon = 1.62;
        const thr = fuel > 0 ? state.thrust : 0;
        const a = thr / state.mass - gMoon;
        v += a * dt; h += v * dt; t += dt;
        if (thr > 0) fuel = Math.max(0, fuel - dt * 0.9);
        if (h <= 0) { h = 0; landed = true; this.impact = Math.abs(v); v = 0; }
        this.h = h; this.v = v; this.t = t;
      },
      setParam() { reset(); },
      readout() {
        return [
          { label: '高度 h', value: h, unit: 'm', digits: 1 },
          { label: '垂直速度 v', value: v, unit: 'm/s', digits: 2 },
          { label: '月球重力 g', value: 1.62, unit: 'm/s²', digits: 2 },
          { label: '净加速度 a', value: (fuel > 0 ? state.thrust : 0) / state.mass - 1.62, unit: 'm/s²', digits: 2 },
          { label: '剩余燃料', value: fuel, unit: '%', digits: 0 },
          { label: '状态', value: landed ? (this.impact < 3 ? `已着陆（${this.impact.toFixed(1)} m/s，安全）` : `撞击（${this.impact.toFixed(1)} m/s）`) : '下降中' },
        ];
      },
      sample() { return { v }; },
      getState() { return { h, v, landed, fuel, t }; },
      setState(s) { if (s) { h = s.h ?? h; v = s.v ?? v; landed = !!s.landed; fuel = s.fuel ?? 100; t = s.t ?? 0; } },
      reset,
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const groundY = H - 56;
    g.rect(0, groundY, W, H - groundY, '#cbd5e1');
    for (let i = 0; i < 18; i++) g.circle(30 + i * 52, groundY + 12 + (i % 3) * 8, 7, '#94a3b8');
    const y = groundY - clamp(m.h / Math.max(1, state.h0), 0, 1.4) * (groundY - 60);
    const x = W / 2;
    g.rect(x - 26, y - 18, 52, 30, '#e2e8f0', theme.ink, 5);
    g.line(x - 26, y + 12, x - 34, y + 24, theme.ink, 3);
    g.line(x + 26, y + 12, x + 34, y + 24, theme.ink, 3);
    g.circle(x, y - 26, 9, '#94a3b8', theme.ink);
    if (state.thrust > 0 && !m.landed) {
      g.ctx.save();
      const grad = g.ctx.createLinearGradient(x, y + 12, x, y + 50);
      grad.addColorStop(0, 'rgba(251,191,36,.95)'); grad.addColorStop(1, 'rgba(239,68,68,0)');
      g.ctx.fillStyle = grad;
      g.ctx.beginPath(); g.ctx.moveTo(x - 12, y + 12); g.ctx.lineTo(x + 12, y + 12); g.ctx.lineTo(x, y + 56); g.ctx.closePath(); g.ctx.fill();
      g.ctx.restore();
    }
    g.line(20, groundY, W - 20, groundY, theme.ink, 3);
    g.text('月面', 24, groundY + 22, { size: 12, color: '#475569' });
    g.text(`${m.h.toFixed(0)} m`, x + 44, y - 10, { size: 13, color: theme.muted });
    g.text(`${m.v.toFixed(1)} m/s`, x + 44, y + 8, { size: 13, color: m.v < -8 ? theme.red : theme.green, weight: '600' });
  },
};

/* 2. 流体压强与流动 */
const fluidPressure = {
  id: 'fluid-pressure-and-flow',
  title: '流体压强与流动',
  en: 'Fluid Pressure and Flow',
  category: '力学',
  topics: ['液体压强', '托里拆利定律', '连续性方程', '流量'],
  source: SRC('Java', J + 'fluid-pressure-and-flow'),
  task: '改变水深与孔径，观察出口流速和射程；验证 p = ρgh 与 v = √(2gh)。',
  params: [
    { key: 'depth', label: '水深 h', min: 0.5, max: 4, step: 0.1, value: 2.5, unit: ' m', digits: 1 },
    { key: 'hole', label: '孔直径 d', min: 0.02, max: 0.12, step: 0.01, value: 0.06, unit: ' m', digits: 2 },
    { key: 'rho', label: '液体密度', min: 700, max: 1400, step: 50, value: 1000, unit: ' kg/m³', digits: 0 },
  ],
  create(state) {
    let pulse = 0;
    return {
      state,
      step(dt) { pulse = (pulse + dt * 2) % 1; },
      readout() {
        const p = state.rho * G * state.depth;
        const v = Math.sqrt(2 * G * state.depth);
        const A = Math.PI * (state.hole / 2) ** 2;
        const Q = A * v;
        // 孔在底部上方 0.4 m 处：射程 x = v·t, t=√(2y/g)
        const y = 0.4;
        const t = Math.sqrt(2 * y / G);
        return [
          { label: '孔处压强 p', value: p / 1000, unit: 'kPa', digits: 2 },
          { label: '出口流速 v', value: v, unit: 'm/s', digits: 2 },
          { label: '孔面积 A', value: A * 1e4, unit: 'cm²', digits: 2 },
          { label: '流量 Q = Av', value: Q * 1000, unit: 'L/s', digits: 2 },
          { label: '水平射程', value: v * t, unit: 'm', digits: 2 },
          { label: '压强关系', value: 'p = ρgh' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { pulse = 0; },
    };
  },
  relation: {
    xLabel: '水深 h/m', yLabel: '流速 v/(m/s)',
    series: (state) => {
      const pts = [];
      for (let h = 0; h <= 4; h += 0.1) pts.push([h, Math.sqrt(2 * G * h)]);
      return [{ label: 'v = √(2gh)', color: '#2563eb', points: pts }];
    },
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const tankX = 80, tankW = W * 0.42, topY = 70, botY = H - 70;
    const waterH = (state.depth / 4) * (botY - topY);
    g.rect(tankX, topY, tankW, botY - topY, null, theme.muted, 6);
    g.rect(tankX + 2, botY - waterH, tankW - 4, waterH, 'rgba(59,130,246,.25)', null, 4);
    const holeY = botY - (0.4 / 4) * (botY - topY);
    const holeR = 4 + state.hole * 160;
    g.circle(tankX + tankW, holeY, holeR, 'rgba(37,99,235,.8)');
    // 射流
    const v = Math.sqrt(2 * G * state.depth);
    g.ctx.save(); g.ctx.strokeStyle = 'rgba(37,99,235,.75)'; g.ctx.lineWidth = 3; g.ctx.beginPath();
    for (let t = 0; t < 1.4; t += 0.02) {
      const X = tankX + tankW + v * t * 40, Y = holeY + 0.5 * G * t * t * 40;
      t ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y);
    }
    g.ctx.stroke(); g.ctx.restore();
    g.text(`水深 ${state.depth.toFixed(1)} m`, tankX + 12, botY - waterH - 10, { size: 12, color: theme.accent });
    g.text(`p = ${(state.rho * G * state.depth / 1000).toFixed(1)} kPa`, W - 24, 34, { align: 'right', size: 13, color: theme.muted });
    g.text(`v = ${v.toFixed(2)} m/s`, W - 24, 56, { align: 'right', size: 13, color: theme.muted });
    g.text('出流', tankX + tankW + 14, holeY - 10, { size: 12, color: theme.accent });
  },
};

/* 3. 瓢虫的二维运动 */
const ladybugMotion = {
  id: 'ladybug-motion-2d',
  title: '瓢虫的二维运动',
  en: 'Ladybug Motion 2D',
  category: '力学',
  topics: ['圆周运动', '向心加速度', '切向加速度', '速度方向'],
  source: SRC('Java', J + 'ladybug-motion-2d'),
  task: '调大角速度，比较速度矢量与加速度矢量的方向；改变半径，观察向心加速度怎样变化。',
  params: [
    { key: 'rr', label: '半径 r', min: 1, max: 4, step: 0.1, value: 2.2, unit: ' m', digits: 1 },
    { key: 'omega', label: '角速度 ω', min: 0.2, max: 3, step: 0.1, value: 1.2, unit: ' rad/s', digits: 1 },
    { key: 'alpha', label: '角加速度 α', min: -0.6, max: 0.6, step: 0.05, value: 0, unit: ' rad/s²', digits: 2 },
  ],
  plot: { series: [{ key: 'omega', label: 'ω/(rad/s)', color: '#2563eb' }], yLabel: 'ω' },
  create(state) {
    let th = 0, om = state.omega;
    return {
      state,
      step(dt) {
        om += state.alpha * dt;
        th += om * dt;
        this.th = th; this.om = om;
      },
      setParam(k, v) { if (k === 'omega') { om = v; } },
      readout() {
        const v = Math.abs(om * state.rr);
        const ac = om * om * state.rr;
        const at = state.alpha * state.rr;
        return [
          { label: '角速度 ω', value: om, unit: 'rad/s', digits: 2 },
          { label: '速率 v = ωr', value: v, unit: 'm/s', digits: 2 },
          { label: '向心加速度 a_c', value: ac, unit: 'm/s²', digits: 2 },
          { label: '切向加速度 a_t', value: at, unit: 'm/s²', digits: 2 },
          { label: '总加速度', value: Math.hypot(ac, at), unit: 'm/s²', digits: 2 },
          { label: '周期 T', value: Math.abs(om) > 1e-4 ? 2 * Math.PI / Math.abs(om) : Infinity, unit: 's', digits: 2 },
        ];
      },
      sample() { return { omega: om }; },
      getState() { return { th, om }; },
      setState(s) { if (s) { th = s.th ?? 0; om = s.om ?? 1; } },
      reset() { th = 0; om = state.omega; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H / 2;
    const s = Math.min(W, H) * 0.32 / 4;
    g.circle(cx, cy, state.rr * s, null, theme.grid);
    g.circle(cx, cy, 4, theme.muted);
    const th = m.th;
    const px = cx + state.rr * s * Math.cos(th), py = cy - state.rr * s * Math.sin(th);
    const vx = -Math.sin(th) * m.om * state.rr, vy = -Math.cos(th) * m.om * state.rr;
    g.arrow(px, py, px + vx * s * 0.55, py + vy * s * 0.55, theme.green, 3, 10);
    g.arrow(px, py, px - Math.cos(th) * state.rr * s * 0.0 - Math.cos(th) * m.om * m.om * state.rr * s * 0.32, py + Math.sin(th) * m.om * m.om * state.rr * s * 0.32, theme.red, 3, 10);
    g.line(cx, cy, px, py, theme.grid, 1.5, [5, 4]);
    g.circle(px, py, 9, theme.red);
    g.circle(px + 3, py - 2, 2, '#fff');
    g.text('v', px + vx * s * 0.55 + 4, py + vy * s * 0.55, { size: 12, color: theme.green });
    g.text('a_c', px - Math.cos(th) * m.om * m.om * state.rr * s * 0.32 + 4, py + 4, { size: 12, color: theme.red });
  },
};

/* 4. 矢量合成 */
const vectorAddition = {
  id: 'vector-addition',
  title: '矢量合成',
  en: 'Vector Addition',
  category: '力学',
  topics: ['矢量', '分量', '三角形法则', '合力'],
  source: SRC('Flash', F + 'vector-addition'),
  task: '调节两个矢量的大小与方向，用三角形法则作出合矢量；验证分量相加与矢量相加一致。',
  params: [
    { key: 'a', label: '矢量 A 大小', min: 1, max: 10, step: 0.5, value: 6, unit: '', digits: 1 },
    { key: 'aa', label: '矢量 A 方向', min: 0, max: 360, step: 5, value: 25, unit: '°', digits: 0 },
    { key: 'b', label: '矢量 B 大小', min: 1, max: 10, step: 0.5, value: 5, unit: '', digits: 1 },
    { key: 'ba', label: '矢量 B 方向', min: 0, max: 360, step: 5, value: 130, unit: '°', digits: 0 },
  ],
  create(state) {
    const comp = () => {
      const ax = state.a * Math.cos(state.aa * DEG), ay = state.a * Math.sin(state.aa * DEG);
      const bx = state.b * Math.cos(state.ba * DEG), by = state.b * Math.sin(state.ba * DEG);
      return { ax, ay, bx, by, sx: ax + bx, sy: ay + by };
    };
    return {
      state,
      readout() {
        const c = comp();
        return [
          { label: 'A 分量 (x, y)', value: `(${c.ax.toFixed(2)}, ${c.ay.toFixed(2)})` },
          { label: 'B 分量 (x, y)', value: `(${c.bx.toFixed(2)}, ${c.by.toFixed(2)})` },
          { label: '合矢量 (x, y)', value: `(${c.sx.toFixed(2)}, ${c.sy.toFixed(2)})` },
          { label: '合矢量大小', value: Math.hypot(c.sx, c.sy), unit: '', digits: 2 },
          { label: '合矢量方向', value: Math.atan2(c.sy, c.sx) * RAD, unit: '°', digits: 1 },
          { label: '三角形法则', value: 'A 尾接 B 头 → A+B' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.a = 6; state.aa = 25; state.b = 5; state.ba = 130; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.3, cy = H * 0.68, s = Math.min(W, H) * 0.032;
    g.grid(40);
    g.line(cx, 30, cx, H - 30, theme.muted, 1.2);
    g.line(30, cy, W - 30, cy, theme.muted, 1.2);
    const ax = state.a * Math.cos(state.aa * DEG) * s, ay = -state.a * Math.sin(state.aa * DEG) * s;
    const bx = state.b * Math.cos(state.ba * DEG) * s, by = -state.b * Math.sin(state.ba * DEG) * s;
    g.arrow(cx, cy, cx + ax, cy + ay, theme.accent, 4, 12);
    g.text('A', cx + ax + 6, cy + ay, { size: 13, color: theme.accent, weight: '600' });
    g.arrow(cx + ax, cy + ay, cx + ax + bx, cy + ay + by, theme.green, 4, 12);
    g.text('B', cx + ax + bx + 6, cy + ay + by, { size: 13, color: theme.green, weight: '600' });
    g.arrow(cx, cy, cx + ax + bx, cy + ay + by, theme.red, 4, 12);
    g.text('A+B', cx + (ax + bx) / 2 + 8, cy + (ay + by) / 2 - 6, { size: 13, color: theme.red, weight: '600' });
    g.line(cx + ax, cy + ay, cx + ax + bx, cy + ay, theme.grid, 1.2, [5, 4]);
    g.line(cx + ax + bx, cy + ay, cx + ax + bx, cy + ay + by, theme.grid, 1.2, [5, 4]);
  },
};

/* 5 & 6. 碰撞实验室（真空 / 有空气阻力） */
function makeCollision(id, title, en, path, withAir) {
  return {
    id, title, en, category: '力学',
    topics: withAir ? ['碰撞', '动量守恒', '空气阻力', '恢复系数'] : ['碰撞', '动量守恒', '动能', '恢复系数'],
    source: SRC(withAir ? 'Flash' : 'Flash', path),
    task: '改变两球质量、初速度与恢复系数，比较碰撞前后的动量与动能；说明什么时候动量守恒但动能不守恒。',
    params: [
      { key: 'm1', label: '球 1 质量', min: 0.5, max: 5, step: 0.5, value: 2, unit: ' kg', digits: 1 },
      { key: 'm2', label: '球 2 质量', min: 0.5, max: 5, step: 0.5, value: 1, unit: ' kg', digits: 1 },
      { key: 'v1', label: '球 1 初速度', min: -5, max: 5, step: 0.2, value: 2, unit: ' m/s', digits: 1 },
      { key: 'v2', label: '球 2 初速度', min: -5, max: 5, step: 0.2, value: 0, unit: ' m/s', digits: 1 },
      { key: 'e', label: '恢复系数 e', min: 0, max: 1, step: 0.05, value: 1, digits: 2 },
      ...(withAir ? [{ key: 'drag', label: '空气阻力系数', min: 0, max: 0.8, step: 0.05, value: 0.2, digits: 2 }] : []),
    ],
    plot: { series: [{ key: 'p', label: '总动量', color: '#2563eb' }, { key: 'ke', label: '总动能', color: '#d97706' }], yLabel: 'p / E' },
    create(state) {
      let x1 = -4, x2 = 4, u1 = state.v1, u2 = state.v2, collided = false, n = 0;
      const L = 9;
      const reset = () => { x1 = -4; x2 = 4; u1 = state.v1; u2 = state.v2; collided = false; n = 0; };
      reset();
      const m = {
        state,
        step(dt) {
          if (withAir) { u1 -= state.drag * u1 * dt; u2 -= state.drag * u2 * dt; }
          x1 += u1 * dt; x2 += u2 * dt;
          const r1 = 0.25 + state.m1 * 0.06, r2 = 0.25 + state.m2 * 0.06;
          if (!collided && x2 - x1 <= r1 + r2 && u1 - u2 > 0) {
            const M = state.m1 + state.m2;
            const P = state.m1 * u1 + state.m2 * u2;
            const n1 = (P + state.m2 * state.e * (u2 - u1)) / M;
            const n2 = (P + state.m1 * state.e * (u1 - u2)) / M;
            m.before = { p: P, ke: 0.5 * state.m1 * u1 ** 2 + 0.5 * state.m2 * u2 ** 2 };
            u1 = n1; u2 = n2; collided = true; n++;
          }
          if (x1 < -L / 2) { x1 = -L / 2; u1 = Math.abs(u1) * 0.9; }
          if (x2 > L / 2) { x2 = L / 2; u2 = -Math.abs(u2) * 0.9; }
          this.x1 = x1; this.x2 = x2; this.u1 = u1; this.u2 = u2;
        },
        setParam() { reset(); },
        readout() {
          const p = state.m1 * u1 + state.m2 * u2;
          const ke = 0.5 * state.m1 * u1 * u1 + 0.5 * state.m2 * u2 * u2;
          return [
            { label: '球 1 速度', value: u1, unit: 'm/s', digits: 2 },
            { label: '球 2 速度', value: u2, unit: 'm/s', digits: 2 },
            { label: '总动量 p', value: p, unit: 'kg·m/s', digits: 2 },
            { label: '总动能 KE', value: ke, unit: 'J', digits: 2 },
            { label: '碰撞前动量（初始）', value: m.before ? m.before.p : state.m1 * state.v1 + state.m2 * state.v2, unit: 'kg·m/s', digits: 2 },
            { label: '碰撞前动能（初始）', value: m.before ? m.before.ke : 0.5 * state.m1 * state.v1 ** 2 + 0.5 * state.m2 * state.v2 ** 2, unit: 'J', digits: 2 },
            { label: '动能损失（相对初始）', value: 0.5 * state.m1 * state.v1 ** 2 + 0.5 * state.m2 * state.v2 ** 2 - ke, unit: 'J', digits: 2 },
            { label: '碰撞类型', value: state.e >= 0.999 ? '弹性碰撞' : state.e <= 0.001 ? '完全非弹性' : '非弹性碰撞' },
          ];
        },
        sample() { return { p: state.m1 * u1 + state.m2 * u2, ke: 0.5 * state.m1 * u1 ** 2 + 0.5 * state.m2 * u2 ** 2 }; },
        getState() { return { x1, x2, u1, u2, collided }; },
        setState(s) { if (s) { x1 = s.x1 ?? x1; x2 = s.x2 ?? x2; u1 = s.u1 ?? u1; u2 = s.u2 ?? u2; collided = !!s.collided; } },
        reset,
      };
      return m;
    },
    draw(g, m, state) {
      const { W, H, theme } = g;
      const cy = H * 0.56, s = (W * 0.86) / 9;
      g.line(30, cy + 40, W - 30, cy + 40, theme.muted, 2);
      for (let i = -4; i <= 4; i++) g.line(W / 2 + i * s, cy + 40, W / 2 + i * s, cy + 48, theme.grid, 1);
      const r1 = (0.25 + state.m1 * 0.06) * s, r2 = (0.25 + state.m2 * 0.06) * s;
      g.circle(W / 2 + m.x1 * s, cy, r1, theme.cool, theme.ink);
      g.circle(W / 2 + m.x2 * s, cy, r2, '#fbbf24', theme.ink);
      g.text(`${state.m1} kg`, W / 2 + m.x1 * s, cy, { align: 'center', baseline: 'middle', size: 12, weight: '600' });
      g.text(`${state.m2} kg`, W / 2 + m.x2 * s, cy, { align: 'center', baseline: 'middle', size: 12, weight: '600' });
      g.text(`e = ${state.e.toFixed(2)}`, 24, 30, { size: 13, color: theme.muted });
      if (withAir) g.text('含空气阻力', 24, 52, { size: 12, color: theme.amber });
    },
  };
}

/* 7. 行走的人 */
const movingMan = {
  id: 'moving-man',
  title: '行走的人',
  en: 'The Moving Man',
  category: '力学',
  topics: ['位移—时间图像', '速度—时间图像', '匀速运动', '加速度'],
  source: SRC('Java', J + 'moving-man'),
  task: '设定初位置与速度，让人走起来，比较位移—时间与速度—时间图像；改变加速度，观察图像斜率的变化。',
  params: [
    { key: 'x0', label: '初始位置', min: -8, max: 8, step: 0.5, value: -6, unit: ' m', digits: 1 },
    { key: 'v0', label: '初速度', min: -4, max: 4, step: 0.2, value: 1.4, unit: ' m/s', digits: 1 },
    { key: 'acc', label: '加速度', min: -1.2, max: 1.2, step: 0.1, value: 0, unit: ' m/s²', digits: 1 },
  ],
  plot: { series: [{ key: 'x', label: 'x/m', color: '#2563eb' }, { key: 'v', label: 'v/(m/s)', color: '#d97706' }], yLabel: 'x / v' },
  create(state) {
    let x = state.x0, v = state.v0;
    return {
      state,
      step(dt) {
        v += state.acc * dt;
        x += v * dt;
        if (Math.abs(x) > 9) { x = Math.sign(x) * 9; v = 0; }
        this.x = x; this.v = v;
      },
      setParam(k, val) { if (k === 'x0') { x = val; } if (k === 'v0') { v = val; } },
      readout() {
        return [
          { label: '位置 x', value: x, unit: 'm', digits: 2 },
          { label: '速度 v', value: v, unit: 'm/s', digits: 2 },
          { label: '加速度 a', value: state.acc, unit: 'm/s²', digits: 2 },
          { label: '图像斜率 dx/dt', value: v, unit: 'm/s', digits: 2 },
          { label: '图像斜率 dv/dt', value: state.acc, unit: 'm/s²', digits: 2 },
        ];
      },
      sample() { return { x, v }; },
      getState() { return { x, v }; },
      setState(s) { if (s) { x = s.x ?? x; v = s.v ?? v; } },
      reset() { x = state.x0; v = state.v0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const gy = H * 0.72, cx = W / 2, s = (W * 0.42) / 9;
    g.line(20, gy, W - 20, gy, theme.muted, 3);
    for (let i = -8; i <= 8; i += 2) {
      g.line(cx + i * s, gy, cx + i * s, gy + 8, theme.grid, 1.5);
      g.text(`${i}`, cx + i * s, gy + 24, { align: 'center', size: 10, color: theme.muted });
    }
    const px = cx + m.x * s;
    // 人
    g.circle(px, gy - 96, 13, '#fbbf24');
    g.line(px, gy - 83, px, gy - 40, theme.ink, 7);
    const swing = Math.sin(performance.now() / 160) * 12 * Math.sign(m.v || 1);
    g.line(px, gy - 40, px - 10 + swing, gy, theme.ink, 5);
    g.line(px, gy - 40, px + 10 - swing, gy, theme.ink, 5);
    g.line(px, gy - 70, px + swing, gy - 52, theme.ink, 5);
    g.text(`${m.x.toFixed(1)} m`, px, gy - 118, { align: 'center', size: 12, color: theme.muted });
    g.text(`v = ${m.v.toFixed(1)} m/s`, 24, 30, { size: 13, color: theme.muted });
  },
};

/* 8. 质量与弹簧实验室 */
const massSpring = {
  id: 'mass-spring-lab',
  title: '质量与弹簧实验室',
  en: 'Masses and Springs',
  category: '力学',
  topics: ['胡克定律', '简谐振动', '周期', '弹性势能'],
  source: SRC('Flash', F + 'mass-spring-lab'),
  task: '改变质量与劲度系数，测量振动周期并与 2π√(m/k) 比较；观察动能与弹性势能如何互相转化。',
  tools: ['timer', 'ruler'],
  rulerScale: 20, rulerUnit: 'cm',
  params: [
    { key: 'mass', label: '质量 m', min: 0.1, max: 2, step: 0.05, value: 0.5, unit: ' kg', digits: 2 },
    { key: 'k', label: '劲度系数 k', min: 5, max: 80, step: 1, value: 25, unit: ' N/m', digits: 0 },
    { key: 'amp', label: '初始振幅', min: 0.02, max: 0.3, step: 0.01, value: 0.12, unit: ' m', digits: 2 },
    { key: 'damp', label: '阻尼', min: 0, max: 1.5, step: 0.05, value: 0.1, digits: 2 },
  ],
  plot: { series: [{ key: 'y', label: 'y/cm', color: '#2563eb' }], yLabel: 'y/cm' },
  create(state) {
    let y = state.amp, vy = 0, t = 0, last = 0, period = 0;
    return {
      state,
      step(dt) {
        const a = (-state.k * y - state.damp * vy) / state.mass;
        vy += a * dt; y += vy * dt;
        t += dt;
        // 过平衡位置时计时
        if (this._prev !== undefined && Math.sign(y) !== Math.sign(this._prev) && last > 0.05) {
          period = 2 * (t - last); last = t;
        }
        if (this._prev !== undefined && Math.sign(y) !== Math.sign(this._prev) && last === 0) last = t;
        this._prev = y; this.y = y; this.vy = vy; this.t = t;
      },
      readout() {
        const T = 2 * Math.PI * Math.sqrt(state.mass / state.k);
        const ke = 0.5 * state.mass * vy * vy;
        const pe = 0.5 * state.k * y * y;
        return [
          { label: '位移 y', value: y * 100, unit: 'cm', digits: 1 },
          { label: '速度 v', value: vy, unit: 'm/s', digits: 2 },
          { label: '弹簧力 F = -ky', value: -state.k * y, unit: 'N', digits: 2 },
          { label: '理论周期 T', value: T, unit: 's', digits: 3 },
          { label: '实测周期', value: period || '测量中', unit: period ? 's' : '', digits: 3 },
          { label: '动能', value: ke, unit: 'J', digits: 3 },
          { label: '弹性势能', value: pe, unit: 'J', digits: 3 },
          { label: '机械能', value: ke + pe, unit: 'J', digits: 3 },
        ];
      },
      sample() { return { y: y * 100 }; },
      getState() { return { y, vy }; },
      setState(s) { if (s) { y = s.y ?? y; vy = s.vy ?? 0; } },
      reset() { y = state.amp; vy = 0; period = 0; last = 0; this._prev = undefined; },
      setParam(k, v) { if (k === 'amp') { y = v; vy = 0; } },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, top = 60;
    const rest = H * 0.42;
    const ppm = (H * 0.34) / 0.3;
    const by = rest + m.y * ppm;
    g.line(cx - 60, top, cx + 60, top, theme.ink, 6);
    g.text('固定点', cx + 68, top + 4, { size: 12, color: theme.muted });
    // 弹簧
    const ctx = g.ctx;
    ctx.save(); ctx.strokeStyle = theme.metal; ctx.lineWidth = 2.5; ctx.beginPath();
    ctx.moveTo(cx, top);
    const coils = 12, span = by - top - 40;
    for (let i = 0; i <= coils * 2; i++) {
      const yy = top + (span * i) / (coils * 2);
      ctx.lineTo(cx + (i % 2 ? 1 : -1) * 14, yy);
    }
    ctx.lineTo(cx, by - 40); ctx.stroke(); ctx.restore();
    const bh = 34 + state.mass * 26;
    g.rect(cx - 32, by - bh / 2, 64, bh, theme.cool, theme.ink, 6);
    g.text(`${state.mass.toFixed(2)} kg`, cx, by, { align: 'center', baseline: 'middle', size: 12, weight: '600' });
    g.line(cx - 90, rest, cx - 78, rest, theme.grid, 1.5);
    g.text('平衡位置', cx - 96, rest + 4, { align: 'right', size: 11, color: theme.muted });
    g.text(`T = ${(2 * Math.PI * Math.sqrt(state.mass / state.k)).toFixed(2)} s`, 24, 30, { size: 13, color: theme.muted });
  },
};

/* 9. 转动 */
const rotation = {
  id: 'rotation',
  title: '转动',
  en: 'Torque / Rotation',
  category: '力学',
  topics: ['力矩', '转动惯量', '角加速度', '角动量'],
  source: SRC('Java', J + 'rotation'),
  task: '改变外力矩、转盘质量与半径，观察角加速度；说明为什么质量分布越靠外越难转动。',
  params: [
    { key: 'tau', label: '外力矩 τ', min: -20, max: 20, step: 0.5, value: 6, unit: ' N·m', digits: 1 },
    { key: 'mass', label: '转盘质量', min: 0.5, max: 10, step: 0.5, value: 3, unit: ' kg', digits: 1 },
    { key: 'rad', label: '转盘半径', min: 0.2, max: 1, step: 0.05, value: 0.5, unit: ' m', digits: 2 },
    { key: 'fric', label: '轴承摩擦矩', min: 0, max: 4, step: 0.1, value: 0.6, unit: ' N·m', digits: 1 },
  ],
  plot: { series: [{ key: 'w', label: 'ω/(rad/s)', color: '#2563eb' }], yLabel: 'ω' },
  create(state) {
    let th = 0, w = 0;
    const I = () => 0.5 * state.mass * state.rad * state.rad;
    return {
      state,
      step(dt) {
        const fr = Math.abs(w) > 1e-3 ? -Math.sign(w) * state.fric : (Math.abs(state.tau) < state.fric ? -state.tau : -Math.sign(state.tau) * state.fric);
        const a = (state.tau + fr) / I();
        w += a * dt; th += w * dt;
        this.th = th; this.w = w;
      },
      readout() {
        return [
          { label: '转动惯量 I = ½mr²', value: I(), unit: 'kg·m²', digits: 3 },
          { label: '角加速度 α', value: (state.tau - Math.sign(w || state.tau) * state.fric) / I(), unit: 'rad/s²', digits: 2 },
          { label: '角速度 ω', value: w, unit: 'rad/s', digits: 2 },
          { label: '角动量 L = Iω', value: I() * w, unit: 'kg·m²/s', digits: 3 },
          { label: '转动动能', value: 0.5 * I() * w * w, unit: 'J', digits: 3 },
          { label: '转过的角度', value: th * RAD % 360, unit: '°', digits: 0 },
        ];
      },
      sample() { return { w }; },
      getState() { return { th, w }; },
      setState(s) { if (s) { th = s.th ?? 0; w = s.w ?? 0; } },
      reset() { th = 0; w = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H / 2;
    const s = Math.min(W, H) * 0.4 / 1;
    const r = state.rad * s;
    g.ctx.save(); g.ctx.translate(cx, cy); g.ctx.rotate(-m.th);
    g.circle(0, 0, r, '#dbeafe', theme.ink);
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * Math.PI * 2;
      g.line(0, 0, Math.cos(a) * r, Math.sin(a) * r, 'rgba(37,99,235,.35)', 1.5);
    }
    g.circle(r * 0.72, 0, 10, theme.red);
    g.ctx.restore();
    g.circle(cx, cy, 8, theme.ink);
    g.text('转轴', cx + 10, cy + 24, { size: 12, color: theme.muted });
    // 力矩箭头
    const dir = Math.sign(state.tau) || 1;
    const ctx = g.ctx;
    ctx.save(); ctx.strokeStyle = theme.amber; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(cx, cy, r + 22, dir > 0 ? -0.6 : 0.6, dir > 0 ? 0.6 : -0.6, dir < 0); ctx.stroke();
    ctx.restore();
    g.text(`τ = ${state.tau} N·m`, W - 24, 30, { align: 'right', size: 13, color: theme.amber });
    g.text(`I = ${(0.5 * state.mass * state.rad * state.rad).toFixed(2)} kg·m²`, 24, 30, { size: 13, color: theme.muted });
  },
};

/* 10. 运动与受力 */
const motionSeries = {
  id: 'motion-series',
  title: '运动与受力',
  en: 'Motion Series',
  category: '力学',
  topics: ['力', '加速度', '速度', '位移', '图像'],
  source: SRC('Java', J + 'motion-series'),
  task: '改变推力与质量，按“力→加速度→速度→位移”的顺序观察四个量如何依次响应；说明它们之间的因果链。',
  params: [
    { key: 'force', label: '推力 F', min: -50, max: 50, step: 1, value: 12, unit: ' N', digits: 0 },
    { key: 'mass', label: '质量 m', min: 1, max: 20, step: 1, value: 4, unit: ' kg', digits: 0 },
    { key: 'mu', label: '摩擦因数 μ', min: 0, max: 0.5, step: 0.02, value: 0.05, digits: 2 },
  ],
  plot: { series: [{ key: 'x', label: 'x/m', color: '#2563eb' }, { key: 'v', label: 'v/(m/s)', color: '#059669' }], yLabel: 'x / v' },
  create(state) {
    let x = 0, v = 0;
    return {
      state,
      step(dt) {
        const fmax = state.mu * state.mass * G;
        const fr = Math.abs(v) < 0.02 && Math.abs(state.force) <= fmax ? -state.force : -Math.sign(v || state.force) * fmax;
        v += ((state.force + fr) / state.mass) * dt;
        x += v * dt;
        if (Math.abs(x) > 30) { x = 0; v = 0; }
        this.x = x; this.v = v;
      },
      readout() {
        return [
          { label: '① 合力 F', value: state.force, unit: 'N', digits: 1 },
          { label: '② 加速度 a = F/m', value: state.force / state.mass, unit: 'm/s²', digits: 2 },
          { label: '③ 速度 v = ∫a dt', value: v, unit: 'm/s', digits: 2 },
          { label: '④ 位移 x = ∫v dt', value: x, unit: 'm', digits: 2 },
          { label: '动量 p = mv', value: state.mass * v, unit: 'kg·m/s', digits: 2 },
          { label: '动能', value: 0.5 * state.mass * v * v, unit: 'J', digits: 2 },
        ];
      },
      sample() { return { x, v }; },
      getState() { return { x, v }; },
      setState(s) { if (s) { x = s.x ?? 0; v = s.v ?? 0; } },
      reset() { x = 0; v = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const boxes = [
      ['力 F', `${state.force.toFixed(0)} N`, theme.red],
      ['加速度 a', `${(state.force / state.mass).toFixed(2)} m/s²`, theme.amber],
      ['速度 v', `${m.v.toFixed(2)} m/s`, theme.green],
      ['位移 x', `${m.x.toFixed(2)} m`, theme.accent],
    ];
    const bw = (W - 100) / 4, by = H * 0.42;
    boxes.forEach(([label, val, color], i) => {
      const bx = 50 + i * (bw + 12);
      g.rect(bx, by, bw, 84, '#fff', color, 10);
      g.text(label, bx + 12, by + 26, { size: 12, color: theme.muted });
      g.text(val, bx + 12, by + 58, { size: 16, color, weight: '700' });
      if (i < 3) g.arrow(bx + bw + 2, by + 42, bx + bw + 10, by + 42, theme.muted, 2, 7);
    });
    // 轨道示意
    const gy = H * 0.82, cx = W / 2, s = (W * 0.4) / 30;
    g.line(30, gy, W - 30, gy, theme.muted, 2);
    const px = cx + m.x * s;
    g.rect(px - 22, gy - 26, 44, 26, theme.cool, theme.ink, 4);
    g.arrow(px, gy - 34, px + state.force * 1.4, gy - 34, theme.red, 3, 9);
  },
};

/* 11. 迷宫中的运动 */
const mazeGame = {
  id: 'maze-game',
  title: '迷宫中的运动',
  en: 'Maze Game',
  category: '力学',
  topics: ['加速度', '速度', '碰撞', '路径规划'],
  source: SRC('Java', J + 'maze-game'),
  task: '按住鼠标给小球一个方向的加速度，把它推过迷宫；记录碰撞次数并解释墙壁对速度的影响。',
  params: [
    { key: 'accel', label: '加速度大小', min: 200, max: 1200, step: 20, value: 620, unit: ' px/s²', digits: 0 },
    { key: 'fric', label: '摩擦减速', min: 0, max: 1.2, step: 0.05, value: 0.35, digits: 2 },
  ],
  create(state) {
    const WALLS = [
      [0.1, 0.12, 0.72, 0.03], [0.1, 0.12, 0.03, 0.46], [0.1, 0.55, 0.48, 0.03],
      [0.28, 0.30, 0.03, 0.25], [0.48, 0.30, 0.03, 0.28], [0.62, 0.15, 0.03, 0.45],
      [0.62, 0.12, 0.28, 0.03], [0.35, 0.70, 0.55, 0.03], [0.35, 0.70, 0.03, 0.2],
      [0.72, 0.55, 0.03, 0.18], [0.10, 0.82, 0.20, 0.03],
    ];
    let x = 0.16, y = 0.88, vx = 0, vy = 0, hits = 0, target = null;
    return {
      state,
      walls: WALLS,
      step(dt) {
        if (target) {
          const dx = target.x - x, dy = target.y - y;
          const d = Math.hypot(dx, dy) || 1;
          const a = state.accel / 900;            // px/s² → 归一化单位/s²（画布宽约 900px）
          vx += (dx / d) * a * dt;
          vy += (dy / d) * a * dt;
          if (d < 0.02) target = null;
        }
        vx -= vx * state.fric * dt; vy -= vy * state.fric * dt;
        const sp = Math.hypot(vx, vy);
        if (sp > 1.2) { vx = (vx / sp) * 1.2; vy = (vy / sp) * 1.2; }
        x += vx * dt; y += vy * dt;
        const r = 0.022;
        for (const [wx, wy, ww, wh] of WALLS) {
          if (x + r > wx && x - r < wx + ww && y + r > wy && y - r < wy + wh) {
            // 以最小穿透方向反弹
            const ox = Math.min(x + r - wx, wx + ww - (x - r));
            const oy = Math.min(y + r - wy, wy + wh - (y - r));
            if (ox < oy) { x += x < wx + ww / 2 ? -ox : ox; vx = -vx * 0.55; }
            else { y += y < wy + wh / 2 ? -oy : oy; vy = -vy * 0.55; }
            hits++;
          }
        }
        if (x < 0.03) { x = 0.03; vx = Math.abs(vx) * 0.5; }
        if (x > 0.97) { x = 0.97; vx = -Math.abs(vx) * 0.5; }
        if (y < 0.03) { y = 0.03; vy = Math.abs(vy) * 0.5; }
        if (y > 0.97) { y = 0.97; vy = -Math.abs(vy) * 0.5; }
        this.x = x; this.y = y;
      },
      hitTest() { return 'ball'; },
      onPointerDown(id, px, py, W, H) { target = { x: clamp(px / W, 0.03, 0.97), y: clamp(py / H, 0.03, 0.97) }; },
      onPointerMove(id, px, py, st, W, H) { target = { x: clamp(px / W, 0.03, 0.97), y: clamp(py / H, 0.03, 0.97) }; },
      onPointerUp() { target = null; },
      readout() {
        return [
          { label: '位置 x', value: x * 100, unit: '%', digits: 1 },
          { label: '位置 y', value: y * 100, unit: '%', digits: 1 },
          { label: '速度', value: Math.hypot(vx, vy) * 900, unit: 'px/s', digits: 0 },
          { label: '碰撞次数', value: hits, digits: 0 },
          { label: '操作', value: '按住鼠标牵引小球' },
        ];
      },
      getState() { return { x, y, vx, vy, hits }; },
      setState(s) { if (s) { x = s.x ?? x; y = s.y ?? y; vx = s.vx ?? 0; vy = s.vy ?? 0; hits = s.hits ?? 0; } },
      reset() { x = 0.16; y = 0.88; vx = 0; vy = 0; hits = 0; target = null; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    g.clear('#fff');
    for (const [wx, wy, ww, wh] of m.walls) g.rect(wx * W, wy * H, ww * W, wh * H, '#cbd5e1', theme.ink, 3);
    const bx = m.x * W, by = m.y * H;
    g.circle(bx, by, Math.min(W, H) * 0.022, theme.red);
    g.text('出口', W * 0.88, H * 0.08, { size: 12, color: theme.green });
    g.text(`碰撞 ${m.readout()[3].value} 次`, 16, 24, { size: 12, color: theme.muted });
  },
};

export default [
  lunarLander, fluidPressure, ladybugMotion, vectorAddition,
  makeCollision('collision-lab', '碰撞实验室', 'Collision Lab', F + 'collision-lab', false),
  makeCollision('collision-lab-air', '空气中的碰撞', 'Collision Lab: Air', F + 'collision-lab-air', true),
  movingMan, massSpring, rotation, motionSeries, mazeGame,
];
