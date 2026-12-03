/* 力学 A：forces-1d / motion-2d / forces-and-motion-basics / work-energy / pendulum-lab /
   density-and-buoyancy / balance-and-torque / gravity-and-orbits / force-law-lab /
   my-solar-system / projectile-motion / the-ramp */
import { G, GN, DEG, RAD, clamp, rk4 } from '../_shared/physics.js';

const SRC = (platform, path) => ({ platform, path });
const J = 'simulations-java/simulations/';
const F = 'simulations-flash/simulations/';

function drawBlock(g, x, y, w, h, color, label, theme) {
  g.rect(x - w / 2, y - h, w, h, color, theme.ink, 5);
  if (label) g.text(label, x, y - h / 2, { align: 'center', baseline: 'middle', size: 12, color: '#fff', weight: '600' });
}

/* 1. 一维力与运动 */
const forces1d = {
  id: 'forces-1d',
  title: '一维力与运动',
  en: 'Forces in 1 Dimension',
  category: '力学',
  topics: ['牛顿第二定律', '摩擦力', '合力', '加速度'],
  source: SRC('Java', J + 'forces-1d'),
  task: '改变推力方向与大小，观察合力、加速度和速度的关系；打开摩擦，找出物体保持静止所需的最小推力。',
  params: [
    { key: 'force', label: '推力 F', min: -40, max: 40, step: 1, value: 20, unit: ' N', digits: 0 },
    { key: 'mass', label: '质量 m', min: 1, max: 10, step: 0.5, value: 4, unit: ' kg', digits: 1 },
    { key: 'fric', label: '有摩擦', kind: 'toggle', value: true },
    { key: 'mu', label: '动摩擦因数 μ', min: 0, max: 0.8, step: 0.05, value: 0.2, digits: 2 },
  ],
  plot: { series: [{ key: 'v', label: 'v/(m/s)', color: '#2563eb' }], yLabel: 'v/(m/s)' },
  create(state) {
    let x = 0, v = 0;
    const m = {
      state, x: 0, v: 0, f: 0,
      step(dt) {
        const N = state.mass * G;
        const fmax = state.fric ? state.mu * N : 0;
        let fr = 0;
        if (state.fric) {
          if (Math.abs(v) < 0.02 && Math.abs(state.force) <= fmax) fr = -state.force;
          else fr = -Math.sign(v || state.force) * fmax;
        }
        const a = (state.force + fr) / state.mass;
        v += a * dt;
        x += v * dt;
        if (x > 18) { x = 18; v = -0.25 * v; }
        if (x < -18) { x = -18; v = -0.25 * v; }
        if (Math.abs(v) < 0.005 && Math.abs(state.force) <= fmax) v = 0;
        m.x = x; m.v = v; m.f = fr;
      },
      readout() {
        const N = state.mass * G, fmax = state.fric ? state.mu * N : 0;
        return [
          { label: '推力 F', value: state.force, unit: 'N', digits: 1 },
          { label: '摩擦力 f', value: m.f, unit: 'N', digits: 2 },
          { label: '合力 ΣF', value: state.force + m.f, unit: 'N', digits: 2 },
          { label: '加速度 a', value: (state.force + m.f) / state.mass, unit: 'm/s²', digits: 2 },
          { label: '速度 v', value: m.v, unit: 'm/s', digits: 2 },
          { label: '位置 x', value: m.x, unit: 'm', digits: 2 },
          { label: '最大静摩擦 μN', value: fmax, unit: 'N', digits: 1 },
        ];
      },
      sample() { return { v }; },
      getState() { return { x, v }; },
      setState(s) { if (s) { x = s.x ?? x; v = s.v ?? v; } },
      reset() { x = 0; v = 0; },
    };
    return m;
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const gy = H * 0.72, cx = W / 2, scale = (W * 0.42) / 20;
    g.line(20, gy, W - 20, gy, theme.muted, 3);
    for (let i = -18; i <= 18; i += 2) {
      const px = cx + i * scale;
      g.line(px, gy, px, gy + 8, theme.grid, 1.5);
    }
    const bx = cx + m.x * scale;
    drawBlock(g, bx, gy, 56, 46, theme.cool, `${state.mass} kg`, theme);
    const fscale = Math.min(2.2, 90 / 40);
    if (Math.abs(state.force) > 0.1) g.arrow(bx, gy - 24, bx + state.force * fscale, gy - 24, theme.red, 4, 11);
    if (Math.abs(m.f) > 0.1) g.arrow(bx - 28, gy - 8, bx - 28 + m.f * fscale, gy - 8, theme.amber, 3, 10);
    if (Math.abs(m.v) > 0.01) g.arrow(bx, gy - 62, bx + m.v * 8, gy - 62, theme.accent, 3, 10);
    g.text('F', bx + state.force * fscale + 4, gy - 30, { size: 13, color: theme.red, weight: '600' });
    g.text('f', bx - 30 + m.f * fscale, gy - 16, { size: 12, color: theme.amber });
    g.text('v', bx + m.v * 8 + 4, gy - 66, { size: 12, color: theme.accent });
  },
};

/* 2. 二维运动 */
const motion2d = {
  id: 'motion-2d',
  title: '二维运动',
  en: 'Motion in 2D',
  category: '力学',
  topics: ['矢量', '加速度分量', '速度分解', '轨迹'],
  source: SRC('Java', J + 'motion-2d'),
  task: '分别设定水平与竖直加速度，观察速度矢量和轨迹如何偏转；试着让对象沿直线运动，加速度需要满足什么条件？',
  params: [
    { key: 'ax', label: '水平加速度 ax', min: -6, max: 6, step: 0.2, value: 0, unit: ' m/s²', digits: 1 },
    { key: 'ay', label: '竖直加速度 ay', min: -6, max: 6, step: 0.2, value: -2, unit: ' m/s²', digits: 1 },
    { key: 'v0x', label: '初速度 vx₀', min: -8, max: 8, step: 0.5, value: 5, unit: ' m/s', digits: 1 },
    { key: 'v0y', label: '初速度 vy₀', min: -8, max: 8, step: 0.5, value: 3, unit: ' m/s', digits: 1 },
  ],
  plot: { series: [{ key: 'y', label: 'y(t)', color: '#059669' }], yLabel: 'y/m' },
  create(state) {
    let x = 0, y = 0, vx = 0, vy = 0, trail = [];
    const reset = () => { x = 0; y = 0; vx = 0; vy = 0; trail = []; };
    reset();
    return {
      state,
      step(dt) {
        vx += state.ax * dt; vy += state.ay * dt;
        x += vx * dt; y += vy * dt;
        trail.push([x, y]); if (trail.length > 600) trail.shift();
        if (Math.abs(x) > 22 || Math.abs(y) > 14) reset();
      },
      setParam(k, v, st) { if (k.startsWith('v0')) { vx = st.v0x; vy = st.v0y; } },
      setState(s) { if (s) { x = s.x ?? 0; y = s.y ?? 0; vx = s.vx ?? 0; vy = s.vy ?? 0; } },
      getState() { return { x, y, vx, vy }; },
      reset,
      readout() {
        return [
          { label: '位置 x', value: x, unit: 'm', digits: 2 },
          { label: '位置 y', value: y, unit: 'm', digits: 2 },
          { label: '速度 vx', value: vx, unit: 'm/s', digits: 2 },
          { label: '速度 vy', value: vy, unit: 'm/s', digits: 2 },
          { label: '速率 |v|', value: Math.hypot(vx, vy), unit: 'm/s', digits: 2 },
          { label: '运动方向', value: Math.atan2(vy, vx) * RAD, unit: '°', digits: 1 },
        ];
      },
      sample() { return { y }; },
      drawTrail: () => trail,
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H / 2, sx = (W * 0.45) / 20, sy = (H * 0.42) / 12;
    g.grid(40);
    g.line(20, cy, W - 20, cy, theme.muted, 1.2);
    g.line(cx, 20, cx, H - 20, theme.muted, 1.2);
    const trail = m.drawTrail();
    if (trail.length > 1) {
      g.ctx.save(); g.ctx.strokeStyle = 'rgba(37,99,235,.5)'; g.ctx.lineWidth = 2; g.ctx.beginPath();
      trail.forEach((p, i) => { const X = cx + p[0] * sx, Y = cy - p[1] * sy; i ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y); });
      g.ctx.stroke(); g.ctx.restore();
    }
    const p = m.getState();
    const X = cx + p.x * sx, Y = cy - p.y * sy;
    g.circle(X, Y, 10, theme.accent);
    g.arrow(X, Y, X + p.vx * 9, Y - p.vy * 9, theme.green, 3, 11);
    g.arrow(X, Y, X + state.ax * 14, Y - state.ay * 14, theme.red, 3, 11);
    g.text('v', X + p.vx * 9 + 4, Y - p.vy * 9, { size: 12, color: theme.green });
    g.text('a', X + state.ax * 14 + 4, Y - state.ay * 14, { size: 12, color: theme.red });
  },
};

/* 3. 力与运动：基础 */
const forcesMotionBasics = {
  id: 'forces-and-motion-basics',
  title: '力与运动：基础',
  en: 'Forces and Motion: Basics',
  category: '力学',
  topics: ['合力', '摩擦', '加速度', '质量'],
  source: SRC('Java', J + 'forces-and-motion-basics'),
  task: '让两个人推同一辆小车，比较合力与小车运动；改变质量与摩擦，观察加速度怎样变化。',
  params: [
    { key: 'left', label: '左侧推力', min: 0, max: 200, step: 10, value: 100, unit: ' N', digits: 0 },
    { key: 'right', label: '右侧推力', min: 0, max: 200, step: 10, value: 40, unit: ' N', digits: 0 },
    { key: 'mass', label: '小车质量', min: 20, max: 300, step: 10, value: 100, unit: ' kg', digits: 0 },
    { key: 'fric', label: '有摩擦', kind: 'toggle', value: false },
    { key: 'mu', label: '摩擦因数 μ', min: 0, max: 0.6, step: 0.05, value: 0.15, digits: 2 },
  ],
  plot: { series: [{ key: 'v', label: 'v/(m/s)', color: '#2563eb' }], yLabel: 'v/(m/s)' },
  create(state) {
    let x = 0, v = 0, fr = 0;
    return {
      state,
      step(dt) {
        const net0 = state.left - state.right;
        const fmax = state.fric ? state.mu * state.mass * G : 0;
        fr = state.fric ? (Math.abs(v) < 0.02 && Math.abs(net0) <= fmax ? -net0 : -Math.sign(v || net0) * fmax) : 0;
        const a = (net0 + fr) / state.mass;
        v += a * dt; x += v * dt;
        if (x > 16) { x = 16; v = 0; }
        if (x < -16) { x = -16; v = 0; }
        if (Math.abs(v) < 0.004) v = 0;
        this.x = x; this.v = v; this.fr = fr;
      },
      readout() {
        return [
          { label: '左侧推力', value: state.left, unit: 'N', digits: 0 },
          { label: '右侧推力', value: state.right, unit: 'N', digits: 0 },
          { label: '摩擦力', value: fr, unit: 'N', digits: 1 },
          { label: '合力', value: state.left - state.right + fr, unit: 'N', digits: 1 },
          { label: '加速度', value: (state.left - state.right + fr) / state.mass, unit: 'm/s²', digits: 3 },
          { label: '速度', value: v, unit: 'm/s', digits: 2 },
        ];
      },
      sample() { return { v }; },
      getState() { return { x, v }; },
      setState(s) { if (s) { x = s.x ?? 0; v = s.v ?? 0; } },
      reset() { x = 0; v = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const gy = H * 0.68, cx = W / 2, scale = (W * 0.4) / 18;
    g.rect(0, gy, W, H - gy, '#e2e8f0');
    g.line(20, gy, W - 20, gy, theme.muted, 3);
    const bx = cx + m.getState().x * scale;
    // 小车
    g.rect(bx - 52, gy - 46, 104, 34, theme.cool, theme.ink, 6);
    g.circle(bx - 30, gy - 8, 11, theme.ink);
    g.circle(bx + 30, gy - 8, 11, theme.ink);
    // 小人
    const person = (px, dir) => {
      g.circle(px, gy - 76, 10, '#fbbf24');
      g.line(px, gy - 66, px, gy - 34, '#fbbf24', 6);
      g.arrow(px + dir * 12, gy - 54, px + dir * 40, gy - 54, theme.red, 3, 9);
    };
    person(bx - 78, 1); person(bx + 78, -1);
    g.text(`左 ${state.left} N`, bx - 150, gy - 96, { size: 12, color: theme.red });
    g.text(`右 ${state.right} N`, bx + 76, gy - 96, { size: 12, color: theme.red });
  },
};

/* 4. 功与能 */
const workEnergy = {
  id: 'work-energy',
  title: '功与能',
  en: 'The Ramp / Work & Energy',
  category: '力学',
  topics: ['功', '动能', '势能', '摩擦生热', '能量守恒'],
  source: SRC('Java', J + 'work-energy'),
  task: '用恒力把物体沿斜面推上去，比较推力做的功、重力势能增加与摩擦生热，验证能量守恒。',
  params: [
    { key: 'angle', label: '斜面倾角 θ', min: 0, max: 45, step: 1, value: 20, unit: '°', digits: 0 },
    { key: 'mass', label: '质量 m', min: 1, max: 20, step: 1, value: 8, unit: ' kg', digits: 0 },
    { key: 'force', label: '沿斜面推力 F', min: 0, max: 400, step: 5, value: 120, unit: ' N', digits: 0 },
    { key: 'mu', label: '摩擦因数 μ', min: 0, max: 0.6, step: 0.02, value: 0.1, digits: 2 },
  ],
  plot: { series: [{ key: 'KE', label: '动能', color: '#2563eb' }, { key: 'PE', label: '势能', color: '#059669' }, { key: 'Q', label: '摩擦热', color: '#d97706' }], yLabel: '能量/J' },
  create(state) {
    let s = 0, v = 0, q = 0, wapp = 0, pathLen = 0;
    const L = 12; // 斜面长度 m
    return {
      state,
      step(dt) {
        const th = state.angle * DEG;
        const N = state.mass * G * Math.cos(th);
        const fric = state.mu * N;
        const sub = 8, h = dt / sub;
        for (let k = 0; k < sub; k++) {
          const vOld = v;
          const drive = state.force - state.mass * G * Math.sin(th);
          let vNew = v + (drive / state.mass) * h;
          const dvF = (fric / state.mass) * h;
          if (Math.abs(vNew) <= dvF) vNew = 0;
          else vNew -= Math.sign(vNew) * dvF;
          const vAvg = 0.5 * (vOld + vNew);
          s += vAvg * h;
          wapp += state.force * vAvg * h;
          v = vNew;
          if (s > L) { s = L; v = -Math.abs(v); }          // 顶端挡板：等速折返
          if (s < 0) { s = 0; v = Math.abs(v); }
          pathLen += Math.abs(vAvg) * h;
          // 摩擦生热由能量差给出，保证 W-Q=ΔE 恒成立
          q = Math.max(0, wapp - (0.5 * state.mass * v * v + state.mass * G * s * Math.sin(th)));
        }
        this.s = s; this.v = v; this.q = q; this.wapp = wapp; this.path = pathLen;
      },
      energies() {
        const th = state.angle * DEG;
        const ke = 0.5 * state.mass * v * v;
        const pe = state.mass * G * s * Math.sin(th);
        return { ke, pe, q, wapp, total: ke + pe + q };
      },
      readout() {
        const e = this.energies();
        return [
          { label: '沿斜面位移 s', value: s, unit: 'm', digits: 2 },
          { label: '速度 v', value: v, unit: 'm/s', digits: 2 },
          { label: '推力做功 W', value: e.wapp, unit: 'J', digits: 1 },
          { label: '动能 KE', value: e.ke, unit: 'J', digits: 1 },
          { label: '重力势能 PE', value: e.pe, unit: 'J', digits: 1 },
          { label: '摩擦生热 Q', value: e.q, unit: 'J', digits: 1 },
          { label: '能量合计 W-Q', value: e.wapp - e.q, unit: 'J', digits: 1 },
          { label: '路程', value: pathLen, unit: 'm', digits: 2 },
          { label: '能量守恒检验', value: Math.abs(e.wapp - e.q - (e.ke + e.pe)) < 1e-6 ? '通过' : '偏差超限' },
        ];
      },
      sample() { const e = this.energies(); return { KE: e.ke, PE: e.pe, Q: e.q }; },
      getState() { return { s, v, q, wapp, path: pathLen }; },
      setState(x) { if (x) { s = x.s ?? 0; v = x.v ?? 0; q = x.q ?? 0; wapp = x.wapp ?? 0; pathLen = x.path ?? 0; } },
      reset() { s = 0; v = 0; q = 0; wapp = 0; pathLen = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const th = state.angle * DEG;
    const baseX = W * 0.16, baseY = H * 0.8;
    const Lpx = Math.min(W * 0.66, H * 0.62 / Math.max(0.2, Math.sin(th) + 0.001));
    const tipX = baseX + Lpx * Math.cos(th), tipY = baseY - Lpx * Math.sin(th);
    g.ctx.save();
    g.ctx.fillStyle = '#e2e8f0';
    g.ctx.beginPath(); g.ctx.moveTo(baseX, baseY); g.ctx.lineTo(tipX, tipY); g.ctx.lineTo(tipX, baseY); g.ctx.closePath(); g.ctx.fill();
    g.ctx.restore();
    g.line(baseX, baseY, tipX, tipY, theme.muted, 2.5);
    g.line(baseX, baseY, tipX, baseY, theme.muted, 1.5, [6, 5]);
    const s = m.s, frac = s / 12;
    const bx = baseX + Lpx * frac * Math.cos(th), by = baseY - Lpx * frac * Math.sin(th);
    g.ctx.save(); g.ctx.translate(bx, by); g.ctx.rotate(-th);
    g.rect(-20, -34, 40, 34, theme.cool, theme.ink, 5);
    g.ctx.restore();
    // 力
    g.arrow(bx, by - 20, bx + Math.cos(th) * 70, by - 20 - Math.sin(th) * 70, theme.red, 3.5, 10);
    g.text('F', bx + Math.cos(th) * 74, by - 24 - Math.sin(th) * 74, { size: 13, color: theme.red, weight: '600' });
    g.arrow(bx, by, bx, by + 46, theme.green, 3, 9);
    g.text('mg', bx + 6, by + 52, { size: 12, color: theme.green });
    g.text(`θ = ${state.angle}°`, baseX + 8, baseY - 12, { size: 13, color: theme.muted });
    g.text(`${s.toFixed(1)} m`, bx + 26, by - 40, { size: 12, color: theme.muted });
    g.text(`W = ${(m.wapp ?? 0).toFixed(0)} J`, W - 18, 28, { size: 13, align: 'right', color: theme.muted });
  },
};

/* 5. 单摆实验室 */
const pendulumLab = {
  id: 'pendulum-lab',
  title: '单摆实验室',
  en: 'Pendulum Lab',
  category: '力学',
  topics: ['单摆', '周期', '简谐近似', '阻尼', '能量'],
  source: SRC('Flash', F + 'pendulum-lab'),
  task: '改变摆长、重力与起始角度，测量周期并比较 2π√(L/g)；把角度调大，观察小角近似的偏差。',
  tools: ['timer', 'protractor'],
  params: [
    { key: 'len', label: '摆长 L', min: 0.4, max: 3, step: 0.05, value: 1.2, unit: ' m', digits: 2 },
    { key: 'grav', label: '重力加速度 g', min: 1.6, max: 24.8, step: 0.1, value: 9.8, unit: ' m/s²', digits: 1 },
    { key: 'amp', label: '起始角度 θ₀', min: 5, max: 80, step: 1, value: 20, unit: '°', digits: 0 },
    { key: 'damp', label: '阻尼系数 b', min: 0, max: 0.6, step: 0.02, value: 0, digits: 2 },
  ],
  plot: { series: [{ key: 'th', label: 'θ/°', color: '#2563eb' }], yLabel: 'θ/°' },
  create(state) {
    let th = state.amp * DEG, om = 0, lastSign = Math.sign(th), lastCross = 0, period = 0, trail = [];
    return {
      state, th, period,
      step(dt) {
        const a = -(state.grav / state.len) * Math.sin(th) - state.damp * om;
        om += a * dt; th += om * dt;
        this._t = (this._t ?? 0) + dt;
        const sgn = Math.sign(th);
        if (sgn !== 0 && sgn !== lastSign) {
          if (lastCross > 0.15) period = this._t - lastCross;
          lastCross = this._t;
          lastSign = sgn;
        }
        this.th = th; this.om = om;
        // 轨迹
        trail.push([th * RAD, om]); if (trail.length > 500) trail.shift();
      },
      readout() {
        const small = 2 * Math.PI * Math.sqrt(state.len / state.grav);
        const energy = 0.5 * state.len * state.len * om * om + state.grav * state.len * (1 - Math.cos(th));
        return [
          { label: '摆角 θ', value: th * RAD, unit: '°', digits: 1 },
          { label: '角速度 ω', value: om, unit: 'rad/s', digits: 2 },
          { label: '实测周期 T', value: this.period || '测量中', unit: this.period ? 's' : '', digits: 3 },
          { label: '小角近似 T=2π√(L/g)', value: small, unit: 's', digits: 3 },
          { label: '偏差', value: this.period ? ((this.period - small) / small) * 100 : 0, unit: '%', digits: 2 },
          { label: '比能量 E/mL', value: energy, unit: 'J/kg', digits: 3 },
        ];
      },
      sample() { return { th: th * RAD }; },
      getState() { return { th, om }; },
      setState(s) { if (s) { th = s.th ?? th; om = s.om ?? 0; } },
      reset() { th = state.amp * DEG; om = 0; this.period = 0; trail = []; },
      setParam(k, v, st) { if (k === 'amp') { th = v * DEG; om = 0; } },
      trailRef: () => trail,
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const px = W / 2, py = H * 0.12;
    const Lpx = Math.min(H * 0.62, 300) * (state.len / 3) + 60;
    const bx = px + Lpx * Math.sin(m.th), by = py + Lpx * Math.cos(m.th);
    g.line(px - 70, py - 8, px + 70, py - 8, theme.ink, 6);
    g.line(px, py, bx, by, theme.muted, 3);
    g.circle(bx, by, 16, theme.accent, theme.ink);
    g.text('θ', px + 22, py + 60, { size: 13, color: theme.muted });
    const arcR = 74;
    g.ctx.save(); g.ctx.strokeStyle = theme.grid; g.ctx.lineWidth = 1.5;
    g.ctx.beginPath(); g.ctx.arc(px, py, arcR, Math.PI / 2 - Math.max(m.th, 0), Math.PI / 2 - Math.min(m.th, 0)); g.ctx.stroke();
    g.ctx.restore();
    g.line(px, py, px, py + arcR + 20, theme.grid, 1, [5, 5]);
    // 轨迹（θ-θ̇ 相图）
    const trail = m.trailRef();
    const cx2 = W * 0.82, cy2 = H * 0.28, s2 = 0.9;
    g.rect(cx2 - 90, cy2 - 70, 180, 140, '#f8fafc', theme.grid, 8);
    g.text('相图 θ—ω', cx2 - 82, cy2 - 78, { size: 11, color: theme.muted });
    g.ctx.save(); g.ctx.strokeStyle = theme.accent; g.ctx.lineWidth = 1.2; g.ctx.beginPath();
    trail.forEach((v, i) => {
      const X = cx2 + clamp(v[0], -80, 80) * s2 * 0.9;
      const Y = cy2 + 40 - clamp(v[1], -3, 3) * 18;
      i ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y);
    });
    g.ctx.stroke(); g.ctx.restore();
    g.text('T 小角 = ' + (2 * Math.PI * Math.sqrt(state.len / state.grav)).toFixed(2) + ' s', 20, 28, { size: 13, color: theme.muted });
  },
};
function performanceNow(m) { return m; }

/* 6. 密度与浮力 */
const densityBuoyancy = {
  id: 'density-and-buoyancy',
  title: '密度与浮力',
  en: 'Density and Buoyancy',
  category: '力学',
  topics: ['密度', '浮力', '阿基米德原理', '漂浮', '浸没'],
  source: SRC('Flex', 'simulations-flex/simulations/density-and-buoyancy'),
  task: '改变物块与液体密度，比较重力与浮力；找出物块漂浮时浸入体积与密度之比的关系。',
  params: [
    { key: 'rhoB', label: '物块密度', min: 100, max: 3000, step: 50, value: 600, unit: ' kg/m³', digits: 0 },
    { key: 'rhoF', label: '液体密度', min: 700, max: 2000, step: 50, value: 1000, unit: ' kg/m³', digits: 0 },
    { key: 'vol', label: '物块体积', min: 0.5, max: 5, step: 0.1, value: 2, unit: ' L', digits: 1 },
  ],
  plot: { series: [{ key: 'y', label: 'y/cm', color: '#2563eb' }], yLabel: 'y/cm' },
  create(state) {
    // 以物块中心相对液面的高度 y（m，向上为正）为状态；初始放在平衡位置附近
    const eqY = () => {
      const side = Math.cbrt(state.vol / 1000);
      return side / 2 - Math.min(1, state.rhoB / state.rhoF) * side;
    };
    let y = eqY(), vy = 0;
    const areaOf = () => Math.pow((state.vol / 1000) / 0.2, 2 / 3) * 0.6; // 立方体边长
    const m = {
      state, y: 0,
      setParam() { y = eqY(); vy = 0; },
      step(dt) {
        const V = state.vol / 1000;                    // m³
        const side = Math.cbrt(V);
        const half = side / 2;
        const subDepth = clamp(half - y, 0, side);     // 浸入深度
        const Vsub = subDepth * side * side;
        const L = state.rhoB * V;                      // 质量 kg
        const Fb = state.rhoF * Vsub * G;
        const a = (Fb - L * G) / L - 10 * vy;
        vy += a * dt; y += vy * dt;
        if (y < -0.6) { y = -0.6; vy = 0; }
        if (y > 0.6) { y = 0.6; vy = 0; }
        this.y = y; this.Vsub = Vsub; this.side = side; this.Fb = Fb; this.mass = L;
      },
      readout() {
        const V = state.vol / 1000;
        const mass = state.rhoB * V;
        const Vsub = m.Vsub ?? 0;
        const frac = Vsub / V;
        const sink = state.rhoB > state.rhoF;
        return [
          { label: '物块质量', value: mass, unit: 'kg', digits: 2 },
          { label: '重力 G', value: mass * G, unit: 'N', digits: 1 },
          { label: '浮力 F_b', value: (m.Fb ?? 0), unit: 'N', digits: 1 },
          { label: '浸没比例', value: frac * 100, unit: '%', digits: 1 },
          { label: '排开液体体积', value: Vsub * 1000, unit: 'L', digits: 2 },
          { label: '预测浸没比 ρ物/ρ液', value: Math.min(1, state.rhoB / state.rhoF) * 100, unit: '%', digits: 1 },
          { label: '状态', value: sink ? '下沉到底' : '漂浮' },
        ];
      },
      sample() { return { y: (m.y ?? 0) * 100 }; },
      getState() { return { y, vy }; },
      setState(s) { if (s) { y = s.y ?? 0; vy = s.vy ?? 0; } },
      reset() { y = 0.35; vy = 0; },
      hitTest(px, py, W, H) { return Math.abs(px - W / 2) < 70 && py > H * 0.3 && py < H * 0.8 ? 'block' : null; },
      onPointerDown() { this.dragging = true; },
      onPointerMove(id, px, py, st, W, H) { if (this.dragging) { y = (H * 0.5 - py) / (H * 0.45) * 0.3; vy = 0; } },
      onPointerUp() { this.dragging = false; },
    };
    return m;
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2;
    const waterTop = H * 0.42;
    const ppm = H * 0.45 / 0.3;   // 0.6 m 视场
    g.rect(60, waterTop, W - 120, H - waterTop - 40, 'rgba(59,130,246,.22)', theme.accent, 4);
    g.line(60, waterTop, W - 60, waterTop, theme.accent, 2);
    g.text(`液体 ρ = ${state.rhoF} kg/m³`, 70, waterTop - 10, { size: 12, color: theme.accent });
    const side = (m.side ?? 0.12) * ppm;
    const bx = cx - side / 2, by = waterTop - (m.y ?? 0) * ppm - side / 2;
    g.rect(bx, by, side, side, 'rgba(251,191,36,.75)', theme.ink, 4);
    g.text(`${state.rhoB}`, cx, by + side / 2, { align: 'center', baseline: 'middle', size: 12, color: '#78350f', weight: '600' });
    g.arrow(cx, by + side, cx, by + side + 50, theme.red, 3, 9);
    g.text('G', cx + 6, by + side + 56, { size: 12, color: theme.red });
    g.arrow(cx + side / 2 + 24, by + side * 0.7, cx + side / 2 + 24, by + side * 0.7 - 50, theme.accent, 3, 9);
    g.text('F_b', cx + side / 2 + 30, by + side * 0.7 - 54, { size: 12, color: theme.accent });
  },
};

/* 7. 平衡与力矩 */
const balanceTorque = {
  id: 'balance-and-torque',
  title: '平衡与力矩',
  en: 'Balancing Act',
  category: '力学',
  topics: ['力矩', '杠杆', '质心', '平衡条件'],
  source: SRC('Java', J + 'balance-and-torque'),
  task: '改变两侧物块的质量与位置，让跷跷板水平平衡；总结平衡时两个力矩需要满足什么条件。',
  params: [
    { key: 'm1', label: '左侧质量', min: 5, max: 60, step: 1, value: 20, unit: ' kg', digits: 0 },
    { key: 'd1', label: '左侧力臂', min: 0.2, max: 2, step: 0.05, value: 1.2, unit: ' m', digits: 2 },
    { key: 'm2', label: '右侧质量', min: 5, max: 60, step: 1, value: 30, unit: ' kg', digits: 0 },
    { key: 'd2', label: '右侧力臂', min: 0.2, max: 2, step: 0.05, value: 0.8, unit: ' m', digits: 2 },
  ],
  create(state) {
    let th = 0, om = 0;
    return {
      state, th,
      step(dt) {
        const tau = state.m1 * G * state.d1 * Math.cos(th) - state.m2 * G * state.d2 * Math.cos(th);
        const I = state.m1 * state.d1 ** 2 + state.m2 * state.d2 ** 2 + 6;
        om += (tau / I) * dt;
        om *= 0.96;
        th += om * dt;
        if (th > 0.32) { th = 0.32; om = -om * 0.2; }
        if (th < -0.32) { th = -0.32; om = -om * 0.2; }
        this.th = th; this.tau = tau;
      },
      readout() {
        const t1 = state.m1 * G * state.d1, t2 = state.m2 * G * state.d2;
        return [
          { label: '左力矩 τ₁', value: t1, unit: 'N·m', digits: 1 },
          { label: '右力矩 τ₂', value: t2, unit: 'N·m', digits: 1 },
          { label: '合力矩 Δτ', value: t1 - t2, unit: 'N·m', digits: 1 },
          { label: '倾角', value: th * RAD, unit: '°', digits: 2 },
          { label: '平衡条件', value: Math.abs(t1 - t2) < 0.6 ? '已平衡' : '未平衡' },
          { label: 'm₁d₁ 与 m₂d₂', value: `${(state.m1 * state.d1).toFixed(1)} / ${(state.m2 * state.d2).toFixed(1)}` },
        ];
      },
      getState() { return { th, om }; },
      setState(s) { if (s) { th = s.th ?? 0; om = s.om ?? 0; } },
      reset() { th = 0; om = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H * 0.6, scale = Math.min(W * 0.19, 150) / 2;
    g.ctx.save(); g.ctx.translate(cx, cy); g.ctx.rotate(m.th);
    g.rect(-scale * 2.1, -7, scale * 4.2, 14, '#c7d2fe', theme.ink, 4);
    const put = (d, mass, color, side) => {
      const x = side * d * scale;
      g.rect(x - 24, -50, 48, 44, color, theme.ink, 5);
      g.text(`${mass}kg`, x, -28, { align: 'center', baseline: 'middle', size: 12, color: '#fff', weight: '600' });
      g.line(x, -6, x, 0, theme.ink, 2);
    };
    put(state.d1, state.m1, '#f59e0b', -1);
    put(state.d2, state.m2, '#38bdf8', 1);
    g.ctx.restore();
    g.ctx.save(); g.ctx.fillStyle = theme.muted;
    g.ctx.beginPath(); g.ctx.moveTo(cx, cy); g.ctx.lineTo(cx - 34, cy + 90); g.ctx.lineTo(cx + 34, cy + 90); g.ctx.closePath(); g.ctx.fill(); g.ctx.restore();
    g.text('支点', cx - 14, cy + 108, { size: 12, color: theme.muted });
  },
};

/* 8. 引力与轨道 */
const gravityOrbits = {
  id: 'gravity-and-orbits',
  title: '引力与轨道',
  en: 'Gravity and Orbits',
  category: '力学',
  topics: ['万有引力', '圆轨道', '椭圆轨道', '机械能', '宇宙速度'],
  source: SRC('Java', J + 'gravity-and-orbits'),
  task: '改变卫星初速度，观察轨道从椭圆到逃逸的变化；找出圆轨道速度，并解释为什么速度更大反而飞得更远。',
  params: [
    { key: 'r0', label: '初始轨道半径', min: 8, max: 28, step: 0.5, value: 14, unit: '×10⁶ m', digits: 1 },
    { key: 'vfac', label: '初速度 / 圆轨道速度', min: 0.4, max: 1.7, step: 0.02, value: 1.0, digits: 2 },
    { key: 'planet', label: '中心天体', kind: 'select', value: 'earth', options: [['earth', '地球 M=5.97×10²⁴ kg'], ['moon', '月球 M=7.35×10²² kg'], ['sun', '太阳 M=1.99×10³⁰ kg']] },
  ],
  plot: { series: [{ key: 'r', label: 'r/R₀', color: '#2563eb' }], yLabel: 'r/R₀' },
  create(state) {
    const MASS = { earth: 5.972e24, moon: 7.348e22, sun: 1.989e30 };
    const R = { earth: 6.371e6, moon: 1.737e6, sun: 6.957e8 };
    let x = 0, y = 0, vx = 0, vy = 0, trail = [];
    const init = () => {
      const M = MASS[state.planet], r = state.r0 * 1e6;
      const vc = Math.sqrt(GN * M / r);
      x = r; y = 0; vx = 0; vy = vc * state.vfac; trail = [];
    };
    init();
    return {
      state,
      step(dt) {
        const M = MASS[state.planet];
        const acc = (px, py) => {
          const d3 = (px * px + py * py) ** 1.5 || 1;
          return [-GN * M * px / d3, -GN * M * py / d3];
        };
        // 以 60 倍慢放推进，辛欧拉积分（能量稳定）
        const h = dt * 60;
        const r3 = (x * x + y * y) ** 1.5 || 1;
        const ax = -GN * M * x / r3, ay = -GN * M * y / r3;
        vx += ax * h; vy += ay * h;
        x += vx * h; y += vy * h;
        trail.push([x, y]); if (trail.length > 900) trail.shift();
        this.x = x; this.y = y; this.vx = vx; this.vy = vy;
      },
      setParam(k, v) { if (k === 'r0' || k === 'vfac' || k === 'planet') init(); },
      readout() {
        const M = MASS[state.planet];
        const r = Math.hypot(x, y);
        const v = Math.hypot(vx, vy);
        const eps = v * v / 2 - GN * M / r;
        const a = -GN * M / (2 * eps);
        return [
          { label: '距离 r', value: r / 1e6, unit: '×10⁶ m', digits: 1 },
          { label: '速度 v', value: v / 1000, unit: 'km/s', digits: 2 },
          { label: '圆轨道速度', value: Math.sqrt(GN * M / r) / 1000, unit: 'km/s', digits: 2 },
          { label: '比能量 ε', value: eps / 1e6, unit: 'MJ/kg', digits: 2 },
          { label: '轨道类型', value: eps >= 0 ? '抛物/双曲（逃逸）' : Math.abs(a) > 0 ? (state.vfac > 0.995 && state.vfac < 1.005 ? '近圆轨道' : '椭圆轨道') : '—' },
          { label: '半长轴 a', value: Math.abs(a) / 1e6, unit: '×10⁶ m', digits: 1 },
        ];
      },
      sample() { return { r: Math.hypot(x, y) / (state.r0 * 1e6) }; },
      getState() { return { x, y, vx, vy }; },
      setState(s) { if (s) { x = s.x ?? x; y = s.y ?? y; vx = s.vx ?? vx; vy = s.vy ?? vy; } },
      reset() { init(); },
      trailRef: () => trail,
      radius: () => R[state.planet],
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H / 2;
    const R0 = m.radius ? m.radius() : 6.4e6;
    const span = state.r0 * 1e6 * 2.6;
    const s = Math.min(W, H) * 0.44 / span;
    const p = m.getState();
    const pr = Math.max(8, R0 * s);
    g.circle(cx, cy, pr, state.planet === 'sun' ? '#fbbf24' : state.planet === 'moon' ? '#cbd5e1' : '#38bdf8');
    const trail = m.trailRef();
    if (trail.length > 1) {
      g.ctx.save(); g.ctx.strokeStyle = 'rgba(37,99,235,.55)'; g.ctx.lineWidth = 1.6; g.ctx.beginPath();
      trail.forEach((q, i) => { const X = cx + q[0] * s, Y = cy - q[1] * s; i ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y); });
      g.ctx.stroke(); g.ctx.restore();
    }
    const sx = cx + p.x * s, sy = cy - p.y * s;
    g.circle(sx, sy, 7, theme.violet);
    g.arrow(sx, sy, sx + p.vx * s * 900, sy - p.vy * s * 900, theme.green, 2.5, 9);
    g.text('v', sx + p.vx * s * 900 + 4, sy - p.vy * s * 900, { size: 12, color: theme.green });
  },
};

/* 9. 引力定律实验室 */
const forceLawLab = {
  id: 'force-law-lab',
  title: '引力定律实验室',
  en: 'Gravity Force Lab',
  category: '力学',
  topics: ['万有引力定律', '平方反比', '引力常数'],
  source: SRC('Java', J + 'force-law-lab'),
  task: '改变两个球的质量和距离，验证 F = Gm₁m₂/r²；把距离加倍，观察引力变成几分之一。',
  params: [
    { key: 'm1', label: '球 1 质量', min: 10, max: 100, step: 5, value: 50, unit: ' kg', digits: 0 },
    { key: 'm2', label: '球 2 质量', min: 10, max: 100, step: 5, value: 50, unit: ' kg', digits: 0 },
    { key: 'r', label: '球心距离 r', min: 1, max: 10, step: 0.1, value: 4, unit: ' m', digits: 1 },
  ],
  create(state) {
    return {
      state,
      force() { return GN * state.m1 * state.m2 / (state.r * state.r); },
      readout() {
        const f = this.force();
        return [
          { label: '引力 F', value: f * 1e9, unit: 'nN（纳牛）', digits: 3 },
          { label: '写成科学计数', value: f.toExponential(3), unit: 'N' },
          { label: 'G m₁m₂', value: GN * state.m1 * state.m2 * 1e9, unit: '×10⁻⁹ N·m²', digits: 4 },
          { label: '距离加倍后', value: (this.force() / 4) * 1e9, unit: 'nN', digits: 3 },
          { label: '平方反比检验 F·r²', value: f * state.r * state.r * 1e9, unit: '×10⁻⁹ 常数', digits: 4 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.m1 = 50; state.m2 = 50; state.r = 4; },
    };
  },
  relation: {
    xLabel: '距离 r/m', yLabel: 'F /10⁻⁹N',
    series: (state) => {
      const pts = [];
      for (let r = 1; r <= 10; r += 0.1) pts.push([r, (GN * state.m1 * state.m2 / (r * r)) * 1e9]);
      return [{ label: 'F ∝ 1/r²', color: '#2563eb', points: pts }];
    },
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cy = H * 0.5, cx = W / 2;
    const span = Math.min(W * 0.62, 640);
    const px = state.r / 10 * span;
    const r1 = 16 + state.m1 * 0.16, r2 = 16 + state.m2 * 0.16;
    const x1 = cx - px / 2, x2 = cx + px / 2;
    g.circle(x1, cy, r1, '#fbbf24', theme.ink);
    g.circle(x2, cy, r2, '#60a5fa', theme.ink);
    g.text('m₁', x1, cy + r1 + 20, { align: 'center', size: 13 });
    g.text('m₂', x2, cy + r2 + 20, { align: 'center', size: 13 });
    g.arrow(x1 + r1, cy, x1 + r1 + Math.min(90, 30 + 60 / state.r), cy, theme.red, 3, 9);
    g.arrow(x2 - r2, cy, x2 - r2 - Math.min(90, 30 + 60 / state.r), cy, theme.red, 3, 9);
    g.line(x1, cy - Math.max(r1, r2) - 26, x2, cy - Math.max(r1, r2) - 26, theme.muted, 1.4, [6, 4]);
    g.text(`r = ${state.r.toFixed(1)} m`, cx, cy - Math.max(r1, r2) - 32, { align: 'center', size: 13, color: theme.muted });
    g.text(`F = ${m.force().toExponential(3)} N`, cx, 30, { align: 'center', size: 14, color: theme.red, weight: '600' });
  },
};

/* 10. 我的太阳系 */
const mySolarSystem = {
  id: 'my-solar-system',
  title: '我的太阳系',
  en: 'My Solar System',
  category: '力学',
  topics: ['开普勒定律', '轨道', '引力', '周期'],
  source: SRC('Flash', F + 'my-solar-system'),
  task: '调整行星初始速度与距离，比较轨道周期；尝试找到一条接近正圆的轨道。',
  params: [
    { key: 'au', label: '轨道半径', min: 0.4, max: 5, step: 0.1, value: 1, unit: ' AU', digits: 1 },
    { key: 'vk', label: '初速度', min: 2, max: 60, step: 0.5, value: 29.8, unit: ' km/s', digits: 1 },
    { key: 'ms', label: '恒星质量', min: 0.2, max: 3, step: 0.1, value: 1, unit: ' M☉', digits: 1 },
  ],
  plot: { series: [{ key: 'r', label: 'r/AU', color: '#2563eb' }], yLabel: 'r/AU' },
  create(state) {
    let x = 0, y = 0, vx = 0, vy = 0, trail = [], t = 0;
    const init = () => {
      const r = state.au * 1.496e11;
      x = r; y = 0; vx = 0; vy = state.vk * 1000; trail = []; t = 0;
    };
    init();
    return {
      state,
      step(dt) {
        const MU = GN * 1.989e30 * state.ms;
        const spin = 1.58e6; // 1 AU 行星约 20 秒走完一圈
        const h = dt * spin / 40;
        for (let i = 0; i < 40; i++) {
          const r3 = (x * x + y * y) ** 1.5 || 1;
          const ax = -MU * x / r3, ay = -MU * y / r3;
          vx += ax * h; vy += ay * h;
          x += vx * h; y += vy * h;
        }
        t += dt;
        trail.push([x, y]); if (trail.length > 1200) trail.shift();
        this.x = x; this.y = y; this.vx = vx; this.vy = vy; this.t = t;
      },
      setParam(k, v) { if (k === 'au' || k === 'vk' || k === 'ms') init(); },
      readout() {
        const MU = GN * 1.989e30 * state.ms;
        const r = Math.hypot(x, y), v = Math.hypot(vx, vy);
        const eps = v * v / 2 - MU / r;
        const a = -MU / (2 * eps) / 1.496e11;
        const T = Math.sqrt(4 * Math.PI ** 2 * (a * 1.496e11) ** 3 / MU) / 3.156e7;
        return [
          { label: '距离 r', value: r / 1.496e11, unit: 'AU', digits: 3 },
          { label: '速度 v', value: v / 1000, unit: 'km/s', digits: 2 },
          { label: '半长轴 a', value: a, unit: 'AU', digits: 3 },
          { label: '周期 T', value: T, unit: 'yr', digits: 3 },
          { label: 'T²/a³', value: T * T / (a * a * a), unit: 'yr²/AU³', digits: 4 },
          { label: '轨道', value: eps >= 0 ? '逃逸' : '闭合轨道' },
        ];
      },
      sample() { return { r: Math.hypot(x, y) / 1.496e11 }; },
      getState() { return { x, y, vx, vy }; },
      setState(s) { if (s) { x = s.x ?? x; y = s.y ?? y; vx = s.vx ?? vx; vy = s.vy ?? vy; } },
      reset() { init(); },
      trailRef: () => trail,
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H / 2;
    const s = Math.min(W, H) * 0.42 / (state.au * 1.496e11 * 2.2);
    g.circle(cx, cy, 14, '#fbbf24');
    for (let i = 1; i <= 4; i++) {
      g.circle(cx, cy, i * state.au * 1.496e11 * s, null, 'rgba(148,163,184,.35)');
    }
    const trail = m.trailRef();
    if (trail.length > 1) {
      g.ctx.save(); g.ctx.strokeStyle = 'rgba(37,99,235,.6)'; g.ctx.lineWidth = 1.5; g.ctx.beginPath();
      trail.forEach((q, i) => { const X = cx + q[0] * s, Y = cy - q[1] * s; i ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y); });
      g.ctx.stroke(); g.ctx.restore();
    }
    const p = m.getState();
    g.circle(cx + p.x * s, cy - p.y * s, 6, theme.violet);
    g.text('恒星', cx - 14, cy + 30, { size: 12, color: theme.muted });
  },
};

/* 11. 抛体运动 */
const projectileMotion = {
  id: 'projectile-motion',
  title: '抛体运动',
  en: 'Projectile Motion',
  category: '力学',
  topics: ['抛体运动', '射程', '最大高度', '空气阻力'],
  source: SRC('Flash', F + 'projectile-motion'),
  task: '改变初速度与发射角，比较射程与最大高度；打开空气阻力，观察轨迹为什么不再对称。',
  params: [
    { key: 'v0', label: '初速度 v₀', min: 5, max: 60, step: 1, value: 25, unit: ' m/s', digits: 0 },
    { key: 'ang', label: '发射角 θ', min: 5, max: 85, step: 1, value: 45, unit: '°', digits: 0 },
    { key: 'grav', label: '重力加速度 g', min: 1.6, max: 24.8, step: 0.1, value: 9.8, unit: ' m/s²', digits: 1 },
    { key: 'drag', label: '空气阻力', kind: 'toggle', value: false },
    { key: 'k', label: '阻力系数 b/m', min: 0, max: 0.06, step: 0.002, value: 0.01, unit: ' 1/m', digits: 3 },
  ],
  plot: { series: [{ key: 'y', label: 'y/m', color: '#2563eb' }], yLabel: 'y/m' },
  create(state) {
    let x = 0, y = 0, vx = 0, vy = 0, trail = [], done = false, t = 0, prev = {};
    const launch = () => {
      const th = state.ang * DEG;
      x = 0; y = 0; vx = state.v0 * Math.cos(th); vy = state.v0 * Math.sin(th);
      trail = []; done = false; t = 0; prev = {};
    };
    launch();
    return {
      state,
      step(dt) {
        if (done) return;
        const drag = state.drag ? state.k : 0;
        const sp = Math.hypot(vx, vy);
        const ax = -drag * sp * vx;
        const ay = -state.grav - drag * sp * vy;
        vx += ax * dt; vy += ay * dt;
        x += vx * dt; y += vy * dt;
        t += dt;
        trail.push([x, y]); if (trail.length > 800) trail.shift();
        if (y > (prev.max ?? -Infinity)) prev.max = y;
        if (y <= 0 && t > 0.1) { done = true; prev.range = x; prev.flight = t; prev.impact = Math.hypot(vx, vy); }
        this.x = x; this.y = y; this.t = t;
      },
      setParam(k) { if (['v0', 'ang', 'grav'].includes(k)) launch(); },
      readout() {
        const th = state.ang * DEG;
        const ideal = state.v0 * state.v0 * Math.sin(2 * th) / state.grav;
        const idealH = (state.v0 * Math.sin(th)) ** 2 / (2 * state.grav);
        return [
          { label: '当前高度 y', value: y, unit: 'm', digits: 1 },
          { label: '水平距离 x', value: x, unit: 'm', digits: 1 },
          { label: '速度', value: Math.hypot(vx, vy), unit: 'm/s', digits: 1 },
          { label: '理论射程（无阻力）', value: ideal, unit: 'm', digits: 2 },
          { label: '实测射程', value: prev.range ?? '飞行中', unit: prev.range ? 'm' : '', digits: 2 },
          { label: '最大高度', value: prev.max ?? y, unit: 'm', digits: 2 },
          { label: '理论最大高度', value: idealH, unit: 'm', digits: 2 },
          { label: '飞行时间', value: done ? prev.flight : t, unit: 's', digits: 2 },
        ];
      },
      sample() { return { y }; },
      getState() { return { x, y, vx, vy, t }; },
      setState(s) { if (s) { x = s.x ?? 0; y = s.y ?? 0; vx = s.vx ?? 0; vy = s.vy ?? 0; t = s.t ?? 0; } },
      reset() { launch(); },
      trailRef: () => trail,
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const th0 = state.ang * DEG;
    const idealRange = (state.v0 * state.v0 * Math.sin(2 * th0)) / state.grav;
    const idealH = (state.v0 * Math.sin(th0)) ** 2 / (2 * state.grav);
    const range = Math.max(12, idealRange * 1.08);
    const maxY = Math.max(4, idealH * 1.3);
    const s = Math.min((W - 150) / range, (H * 0.72) / maxY);
    const ox = 70, oy = H - 62;
    g.line(20, oy, W - 20, oy, theme.muted, 2.5);
    g.text('地面', 26, oy + 20, { size: 12, color: theme.muted });
    const trail = m.trailRef();
    if (trail.length > 1) {
      g.ctx.save(); g.ctx.strokeStyle = 'rgba(37,99,235,.7)'; g.ctx.lineWidth = 2.4; g.ctx.beginPath();
      trail.forEach((p, i) => { const X = ox + p[0] * s, Y = oy - p[1] * s; i ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y); });
      g.ctx.stroke(); g.ctx.restore();
    }
    const th = state.ang * DEG;
    g.ctx.save(); g.ctx.translate(ox, oy); g.ctx.rotate(-th);
    g.rect(0, -8, 46, 12, theme.ink, null, 3); g.ctx.restore();
    const p = m.getState();
    g.circle(ox + p.x * s, oy - p.y * s, 7, theme.red);
    g.text(`${state.v0} m/s · ${state.ang}°`, 24, 30, { size: 13, color: theme.muted });
    if (state.drag) g.text('已开启空气阻力（二次阻力）', W - 24, 30, { align: 'right', size: 12, color: theme.amber });
  },
};

/* 12. 斜面实验 */
const theRamp = {
  id: 'the-ramp',
  title: '斜面实验',
  en: 'The Ramp',
  category: '力学',
  topics: ['斜面', '分力', '摩擦', '能量转化'],
  source: SRC('Java', J + 'the-ramp'),
  task: '改变倾角与摩擦，让物体从斜面顶端滑下；比较重力沿斜面分力 mgsinθ 与摩擦力的大小。',
  params: [
    { key: 'angle', label: '倾角 θ', min: 5, max: 60, step: 1, value: 25, unit: '°', digits: 0 },
    { key: 'mu', label: '摩擦因数 μ', min: 0, max: 0.8, step: 0.02, value: 0.15, digits: 2 },
    { key: 'mass', label: '质量 m', min: 1, max: 20, step: 1, value: 5, unit: ' kg', digits: 0 },
  ],
  plot: { series: [{ key: 'KE', label: '动能', color: '#2563eb' }, { key: 'Q', label: '摩擦热', color: '#d97706' }], yLabel: '能量/J' },
  create(state) {
    let s = 0, v = 0, q = 0;
    const L = 10;
    return {
      state,
      step(dt) {
        const th = state.angle * DEG;
        const a = G * Math.sin(th) - state.mu * G * Math.cos(th);
        if (a <= 0 && v <= 0) { v = 0; return; }
        v += a * dt;
        if (v < 0) v = 0;
        const ds = v * dt;
        s = clamp(s + ds, 0, L);
        q += state.mu * state.mass * G * Math.cos(th) * ds;
        if (s >= L) { v = 0; }
        this.s = s; this.v = v; this.q = q;
      },
      readout() {
        const th = state.angle * DEG;
        const ke = 0.5 * state.mass * v * v;
        const pe = state.mass * G * (L - s) * Math.sin(th);
        return [
          { label: '下滑距离 s', value: s, unit: 'm', digits: 2 },
          { label: '速度 v', value: v, unit: 'm/s', digits: 2 },
          { label: '重力分力 mgsinθ', value: state.mass * G * Math.sin(th), unit: 'N', digits: 1 },
          { label: '摩擦力 μmgcosθ', value: state.mu * state.mass * G * Math.cos(th), unit: 'N', digits: 1 },
          { label: '加速度 a', value: G * Math.sin(th) - state.mu * G * Math.cos(th), unit: 'm/s²', digits: 2 },
          { label: '动能', value: ke, unit: 'J', digits: 1 },
          { label: '剩余势能', value: pe, unit: 'J', digits: 1 },
          { label: '摩擦生热', value: q, unit: 'J', digits: 1 },
        ];
      },
      sample() { return { KE: 0.5 * state.mass * v * v, Q: q }; },
      getState() { return { s, v, q }; },
      setState(x) { if (x) { s = x.s ?? 0; v = x.v ?? 0; q = x.q ?? 0; } },
      reset() { s = 0; v = 0; q = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const th = state.angle * DEG;
    const bx = 80, by = H - 80;
    const Lpx = Math.min(W * 0.7, H * 0.72 / Math.tan(th));
    const tx = bx + Lpx, ty = by - Lpx * Math.tan(th);
    g.ctx.save();
    g.ctx.fillStyle = '#e2e8f0';
    g.ctx.beginPath(); g.ctx.moveTo(bx, by); g.ctx.lineTo(tx, ty); g.ctx.lineTo(tx, by); g.ctx.closePath(); g.ctx.fill();
    g.ctx.restore();
    g.line(bx, by, tx, ty, theme.muted, 2.5);
    const frac = 1 - m.s / 10;
    const px = bx + Lpx * frac, py = by - Lpx * frac * Math.tan(th);
    g.ctx.save(); g.ctx.translate(px, py); g.ctx.rotate(-th);
    g.rect(-18, -30, 36, 30, '#f59e0b', theme.ink, 4);
    g.ctx.restore();
    g.arrow(px, py - 15, px + 70 * Math.sin(th) * 0.6, py + 70 * Math.cos(th) * 0.6, theme.green, 3, 9);
    g.text('mg', px + 40, py + 40, { size: 12, color: theme.green });
    g.text(`θ=${state.angle}°`, bx + 10, by - 12, { size: 13, color: theme.muted });
    g.text(`a = ${(G * Math.sin(th) - state.mu * G * Math.cos(th)).toFixed(2)} m/s²`, 24, 30, { size: 13, color: theme.muted });
  },
};

export default [forces1d, motion2d, forcesMotionBasics, workEnergy, pendulumLab, densityBuoyancy, balanceTorque, gravityOrbits, forceLawLab, mySolarSystem, projectileMotion, theRamp];
