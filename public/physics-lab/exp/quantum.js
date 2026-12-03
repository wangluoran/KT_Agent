/* 近代物理：optical-quantum-control / photoelectric / molecules-and-light / rutherford-scattering /
   stern-gerlach / nuclear-physics / mri / discharge-lamps / hydrogen-atom / bound-states /
   quantum-wave-interference / quantum-tunneling / blackbody-spectrum */
import { H_PLANCK, C_LIGHT, E_CHARGE, M_E, K_B, DEG, RAD, clamp, hydrogenE, planckLambda } from '../_shared/physics.js';

const SRC = (platform, path) => ({ platform, path });
const J = 'simulations-java/simulations/';
const F = 'simulations-flash/simulations/';

/* 1. 光学量子控制 */
const opticalQuantum = {
  id: 'optical-quantum-control',
  title: '光学量子控制',
  en: 'Optical Quantum Control',
  category: '近代物理',
  topics: ['二能级系统', '拉比振荡', '失谐', '脉冲面积'],
  source: SRC('Java', J + 'optical-quantum-control'),
  task: '调节激光脉冲强度与失谐，观察原子在基态与激发态之间的拉比振荡；找出把布居完全翻转的条件。',
  params: [
    { key: 'rabi', label: '拉比频率 Ω', min: 0.2, max: 6, step: 0.1, value: 2, unit: ' MHz', digits: 1 },
    { key: 'detune', label: '失谐 Δ', min: -4, max: 4, step: 0.1, value: 0, unit: ' MHz', digits: 1 },
    { key: 'tmax', label: '脉冲时长', min: 0.2, max: 3, step: 0.1, value: 1, unit: ' μs', digits: 1 },
  ],
  plot: { series: [{ key: 'pe', label: 'P(激发)', color: '#dc2626' }], yLabel: 'P' },
  create(state) {
    let t = 0;
    const omega = () => Math.sqrt(state.rabi ** 2 + state.detune ** 2);
    return {
      state,
      step(dt) { t += dt; this.t = t; },
      pop() { const O = omega(); return (state.rabi ** 2 / (O * O)) * Math.sin((O * Math.PI / 2) * (t * 1e6) / 1e6 * 1) ** 2; },
      readout() {
        const O = omega();
        const pe = (state.rabi ** 2 / (O * O)) * Math.sin((O * t) / 2) ** 2;
        return [
          { label: '激发态布居 P_e', value: pe, unit: '', digits: 3 },
          { label: '基态布居 P_g', value: 1 - pe, unit: '', digits: 3 },
          { label: '广义拉比频率 Ω′', value: O, unit: 'MHz', digits: 2 },
          { label: '脉冲面积 Ωτ', value: state.rabi * state.tmax * Math.PI, unit: 'rad', digits: 2 },
          { label: 'π 脉冲条件', value: state.rabi * state.tmax === 1 ? '满足' : '不满足' },
          { label: '失谐影响', value: Math.abs(state.detune) < 0.05 ? '共振' : '振荡幅度下降' },
        ];
      },
      sample() { const O = omega(); return { pe: (state.rabi ** 2 / (O * O)) * Math.sin((O * t) / 2) ** 2 }; },
      getState() { return { t }; },
      setState(s) { if (s) t = s.t ?? 0; },
      reset() { t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, top = H * 0.28, bot = H * 0.72;
    g.line(cx - 160, top, cx + 160, top, theme.red, 4);
    g.line(cx - 160, bot, cx + 160, bot, theme.muted, 4);
    g.text('激发态 |e⟩', cx + 170, top + 5, { size: 13, color: theme.red });
    g.text('基态 |g⟩', cx + 170, bot + 5, { size: 13, color: theme.muted });
    const pe = m.readout()[0].value;
    g.circle(cx - 90, top - 22 - pe * 0, 14, `rgba(220,38,38,${0.2 + pe * 0.8})`);
    g.circle(cx + 90, bot - 0, 14, `rgba(100,116,139,${0.2 + (1 - pe) * 0.8})`);
    // 布居柱
    const barX = W * 0.8;
    g.rect(barX, H * 0.2, 26, H * 0.6, '#e2e8f0', null, 4);
    g.rect(barX, H * 0.2 + H * 0.6 * (1 - pe), 26, H * 0.6 * pe, theme.red, null, 4);
    g.text('P(e)', barX + 13, H * 0.18, { align: 'center', size: 12, color: theme.muted });
    g.text(`${(pe * 100).toFixed(0)}%`, barX + 13, H * 0.2 + H * 0.6 + 22, { align: 'center', size: 12, color: theme.red });
    // 激光
    g.line(60, (top + bot) / 2, cx - 180, (top + bot) / 2, 'rgba(239,68,68,.7)', 6);
    g.text('激光脉冲', 60, (top + bot) / 2 - 14, { size: 12, color: theme.red });
  },
};

/* 2. 光电效应 */
const photoelectric = {
  id: 'photoelectric',
  title: '光电效应',
  en: 'Photoelectric Effect',
  category: '近代物理',
  topics: ['光子能量', '逸出功', '遏止电压', '红限频率'],
  source: SRC('Java', J + 'photoelectric'),
  task: '改变入射光波长与材料，测量光电子最大动能；找出红限波长，说明为什么提高光强不能增加单个电子能量。',
  params: [
    { key: 'lambda', label: '入射光波长', min: 200, max: 700, step: 5, value: 400, unit: ' nm', digits: 0 },
    { key: 'work', label: '材料逸出功', min: 1.8, max: 5, step: 0.1, value: 2.3, unit: ' eV', digits: 1 },
    { key: 'intensity', label: '光强', min: 0.1, max: 1, step: 0.05, value: 0.6, digits: 2 },
  ],
  relation: {
    xLabel: '频率 f /10¹⁴Hz', yLabel: 'E_k,max /eV',
    series: (state) => {
      const pts = [];
      for (let lam = 200; lam <= 700; lam += 10) {
        const E = 1239.84 / lam;
        if (E > state.work) pts.push([(C_LIGHT / (lam * 1e-9)) / 1e14, E - state.work]);
      }
      return [{ label: 'E_k = hf - W', color: '#2563eb', points: pts }];
    },
  },
  create(state) {
    return {
      state,
      step() {},
      energy() { return 1239.841984 / state.lambda; },
      readout() {
        const E = this.energy();
        const ke = Math.max(0, E - state.work);
        return [
          { label: '光子能量 hc/λ', value: E, unit: 'eV', digits: 3 },
          { label: '材料逸出功 W', value: state.work, unit: 'eV', digits: 2 },
          { label: '最大初动能 E_k', value: ke, unit: 'eV', digits: 3 },
          { label: '遏止电压 U_s', value: ke, unit: 'V', digits: 3 },
          { label: '红限波长 λ₀ = hc/W', value: 1239.841984 / state.work, unit: 'nm', digits: 0 },
          { label: '是否发生光电效应', value: E > state.work ? '是' : '否' },
          { label: '光电子数（相对）', value: E > state.work ? state.intensity * 100 : 0, unit: '%', digits: 0 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.lambda = 400; state.work = 2.3; state.intensity = 0.6; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.45, cy = H * 0.55;
    const E = m.energy();
    const emit = E > state.work;
    // 光
    for (let i = 0; i < 5; i++) {
      g.line(cx - 260, cy - 60 + i * 22, cx - 40, cy - 10 + i * 4, `rgba(250,204,21,${0.3 + state.intensity * 0.5})`, 2);
    }
    g.text('入射光', 24, 30, { size: 12, color: theme.amber });
    g.rect(cx - 40, cy - 70, 24, 150, '#94a3b8', theme.ink, 4);
    g.text('金属板', cx - 70, cy + 96, { size: 12, color: theme.muted });
    if (emit) {
      for (let i = 0; i < Math.round(4 + state.intensity * 8); i++) {
        const px = cx - 20 + ((i * 53 + (performance.now() / 12) % 200) % 200);
        const py = cy - 50 + (i * 31) % 120;
        g.circle(px, py, 4, theme.accent);
      }
      g.text(`E_k = ${(E - state.work).toFixed(2)} eV`, cx + 40, cy - 40, { size: 13, color: theme.accent });
    } else {
      g.text('低于红限：无光电子', cx + 30, cy - 40, { size: 13, color: theme.muted });
    }
    g.text(`${state.lambda} nm → ${E.toFixed(2)} eV`, W - 24, 30, { align: 'right', size: 13, color: theme.muted });
  },
};

/* 3. 分子与光 */
const moleculesLight = {
  id: 'molecules-and-light',
  title: '分子与光',
  en: 'Molecules and Light',
  category: '近代物理',
  topics: ['红外吸收', '振动模式', '温室气体', '光谱'],
  source: SRC('Java', J + 'molecules-and-light'),
  task: '用不同波长的红外光照射分子，观察哪些分子会吸收；解释为什么 CO₂ 是温室气体而 N₂ 不是。',
  params: [
    { key: 'mol', label: '分子', kind: 'select', value: 'co2', options: [['co2', 'CO₂'], ['h2o', 'H₂O'], ['ch4', 'CH₄'], ['n2', 'N₂'], ['o2', 'O₂']] },
    { key: 'lambda', label: '红外波长', min: 2, max: 20, step: 0.5, value: 15, unit: ' μm', digits: 1 },
    { key: 'intensity', label: '光强', min: 0.1, max: 1, step: 0.05, value: 0.7, digits: 2 },
  ],
  create(state) {
    const BANDS = { co2: [4.3, 15], h2o: [2.7, 6.3], ch4: [3.3, 7.7], n2: [], o2: [] };
    const absorb = () => {
      const bands = BANDS[state.mol] || [];
      return bands.some(b => Math.abs(state.lambda - b) < 1.2) ? state.intensity : 0;
    };
    return {
      state,
      step() {},
      absorb,
      readout() {
        const a = absorb();
        const bands = BANDS[state.mol] || [];
        return [
          { label: '吸收率', value: a * 100, unit: '%', digits: 0 },
          { label: '吸收带（μm）', value: bands.length ? bands.join(' / ') : '无红外活性' },
          { label: '入射波长', value: state.lambda, unit: 'μm', digits: 1 },
          { label: '波数', value: 10000 / state.lambda, unit: 'cm⁻¹', digits: 1 },
          { label: '是否温室气体', value: bands.length ? '是（吸收红外）' : '否（对称双原子）' },
          { label: '振动模式', value: state.mol === 'co2' ? '弯曲 / 反对称伸缩' : state.mol === 'h2o' ? '弯曲 / 伸缩' : '伸缩' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.mol = 'co2'; state.lambda = 15; state.intensity = 0.7; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.42, cy = H * 0.42;
    // 分子
    if (state.mol === 'co2') {
      g.circle(cx, cy, 18, '#64748b'); g.circle(cx - 34, cy, 12, theme.red); g.circle(cx + 34, cy, 12, theme.red);
      g.text('O', cx - 34, cy, { align: 'center', baseline: 'middle', size: 11, color: '#fff' });
      g.text('C', cx, cy, { align: 'center', baseline: 'middle', size: 12, color: '#fff' });
      g.text('O', cx + 34, cy, { align: 'center', baseline: 'middle', size: 11, color: '#fff' });
    } else if (state.mol === 'h2o') {
      g.circle(cx, cy, 16, theme.red);
      g.circle(cx - 26, cy + 22, 10, '#e2e8f0'); g.circle(cx + 26, cy + 22, 10, '#e2e8f0');
      g.text('O', cx, cy, { align: 'center', baseline: 'middle', size: 12, color: '#fff' });
    } else if (state.mol === 'ch4') {
      g.circle(cx, cy, 15, '#334155');
      for (let i = 0; i < 4; i++) {
        const a = (i / 4) * Math.PI * 2;
        g.circle(cx + Math.cos(a) * 30, cy + Math.sin(a) * 30, 9, '#e2e8f0');
      }
    } else {
      g.circle(cx - 14, cy, 14, '#3b82f6'); g.circle(cx + 14, cy, 14, '#3b82f6');
      g.text(state.mol === 'n2' ? 'N' : 'O', cx - 14, cy, { align: 'center', baseline: 'middle', size: 11, color: '#fff' });
      g.text(state.mol === 'n2' ? 'N' : 'O', cx + 14, cy, { align: 'center', baseline: 'middle', size: 11, color: '#fff' });
    }
    // 红外光束
    const a = m.absorb();
    for (let i = 0; i < 4; i++) {
      g.line(40, cy - 90 + i * 12, cx - 70, cy - 40 + i * 6, `rgba(239,68,68,${0.15 + a * 0.7})`, 2);
    }
    g.text(`λ = ${state.lambda} μm`, 24, 30, { size: 13, color: theme.red });
    g.text(a > 0.05 ? `吸收 ${(a * 100).toFixed(0)}%` : '透过', cx, cy + 80, { align: 'center', size: 14, color: a > 0.05 ? theme.red : theme.green, weight: '600' });
    // 光谱条
    g.rect(40, H - 70, W - 80, 18, '#f1f5f9', theme.grid, 4);
    const bands = { co2: [4.3, 15], h2o: [2.7, 6.3], ch4: [3.3, 7.7], n2: [], o2: [] }[state.mol] || [];
    for (const b of bands) {
      const x = 40 + ((b - 2) / 18) * (W - 80);
      g.rect(x - 6, H - 70, 12, 18, 'rgba(220,38,38,.65)', null, 2);
      g.text(`${b}`, x, H - 46, { align: 'center', size: 10, color: theme.muted });
    }
  },
};

/* 4. 卢瑟福散射 */
const rutherford = {
  id: 'rutherford-scattering',
  title: '卢瑟福散射',
  en: 'Rutherford Scattering',
  category: '近代物理',
  topics: ['库仑散射', '原子核', '瞄准距', '偏转角'],
  source: SRC('Java', J + 'rutherford-scattering'),
  task: '改变瞄准距与入射能量，观察 α 粒子轨迹；解释为什么少数粒子出现大角度偏转。',
  params: [
    { key: 'b', label: '瞄准距 b', min: 0.1, max: 8, step: 0.1, value: 2, unit: ' fm', digits: 1 },
    { key: 'E', label: '入射动能', min: 1, max: 10, step: 0.5, value: 5, unit: ' MeV', digits: 1 },
  ],
  create(state) {
    // 采用洛伦兹单位：长度 fm，速度以入射速度为 1；库仑参数 C = q1q2/(2E)（fm）
    // 此时 tan(θ/2) = C/(v∞² b)，与真实量纲结果一致。
    let x = -8, y = 0, vx = 1, vy = 0, th = 0, trail = [], closest = Infinity, done = false;
    const C = () => (2 * 79 * 1.44) / (2 * state.E);
    const reset = () => {
      x = -8; y = state.b; vx = 1; vy = 0; th = 0; trail = []; closest = Infinity; done = false;
    };
    reset();
    const step = (dt) => {
      const c = C();
      const sub = 12, h = (dt * 3) / sub;
      for (let i = 0; i < sub; i++) {
        const r = Math.hypot(x, y) || 1e-4;
        const a = c / (r * r);               // 朝向原点（引力）
        const ax = -a * x / r, ay = -a * y / r;
        vx += ax * h; vy += ay * h;
        x += vx * h; y += vy * h;
        closest = Math.min(closest, r);
      }
      th = Math.atan2(vy, vx);
      trail.push([x, y]); if (trail.length > 900) trail.shift();
      if (Math.hypot(x, y) > 40 || x > 20) done = true;
      this.x = x; this.y = y; this.th = th; this.closest = closest; this.done = done;
      if (done) reset();
    };
    return {
      state,
      step,
      setParam() { reset(); },
      readout() {
        const c = C();
        const theta = 2 * Math.atan(c / (state.b)) * RAD;
        const dmin = c * (1 + 1 / Math.max(1e-6, Math.sin(theta * DEG / 2)));
        return [
          { label: '偏转角 θ（理论）', value: theta, unit: '°', digits: 2 },
          { label: '实测偏转角', value: Math.abs(th) * RAD, unit: '°', digits: 1 },
          { label: '最近距离 r_min（理论）', value: dmin, unit: 'fm', digits: 2 },
          { label: '实测最近距离', value: closest < 1e6 ? closest : '—', unit: 'fm', digits: 2 },
          { label: '瞄准距 b', value: state.b, unit: 'fm', digits: 1 },
          { label: '入射动能', value: state.E, unit: 'MeV', digits: 1 },
        ];
      },
      getState() { return { x, y, vx, vy }; },
      setState(s) { if (s) { x = s.x ?? x; y = s.y ?? y; vx = s.vx ?? vx; vy = s.vy ?? vy; } },
      reset,
      trailRef: () => trail,
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.45, cy = H / 2, s = Math.min(W, H) * 0.016;
    g.circle(cx, cy, 9, theme.red, theme.ink);
    g.text('金原子核', cx + 14, cy + 4, { size: 12, color: theme.red });
    const trail = m.trailRef();
    if (trail.length > 1) {
      g.ctx.save(); g.ctx.strokeStyle = 'rgba(37,99,235,.55)'; g.ctx.lineWidth = 1.8; g.ctx.beginPath();
      trail.forEach((p, i) => { const X = cx + p[0] * s, Y = cy - p[1] * s; i ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y); });
      g.ctx.stroke(); g.ctx.restore();
    }
    g.circle(cx + m.x * s, cy - m.y * s, 5, theme.accent);
    g.line(cx - 8 * s, cy - state.b * s, cx + 8 * s, cy - state.b * s, 'rgba(148,163,184,.5)', 1, [4, 4]);
    g.text(`b = ${state.b} fm`, cx - 8 * s, cy - state.b * s - 8, { size: 11, color: theme.muted });
    g.text(`θ = ${m.readout()[0].value.toFixed(1)}°`, 24, 30, { size: 13, color: theme.muted });
    g.text('1 格 ≈ 5 fm', 24, H - 24, { size: 11, color: theme.muted });
  },
};

/* 5. 斯特恩—盖拉赫实验 */
const sternGerlach = {
  id: 'stern-gerlach',
  title: '斯特恩—盖拉赫实验',
  en: 'Stern-Gerlach Experiment',
  category: '近代物理',
  topics: ['自旋', '磁场梯度', '量子化', '测量'],
  source: SRC('Flash', F + 'stern-gerlach'),
  task: '观察银原子束在非均匀磁场中分成两束；说明为什么只出现两个斑点而不是连续分布。',
  params: [
    { key: 'grad', label: '磁场梯度', min: 0.2, max: 2, step: 0.1, value: 1, unit: ' T/m', digits: 1 },
    { key: 'speed', label: '原子速度', min: 200, max: 800, step: 20, value: 500, unit: ' m/s', digits: 0 },
    { key: 'mag', label: '磁铁长度', min: 0.05, max: 0.4, step: 0.01, value: 0.2, unit: ' m', digits: 2 },
  ],
  create(state) {
    let t = 0;
    return {
      state,
      step(dt) { t += dt; this.t = t; },
      splitting() {
        // Δz ≈ ½ a t², a = μ_B ∂B/∂z / m
        const muB = 9.274e-24, mAg = 1.79e-25;
        const a = muB * state.grad / mAg;
        const tt = state.mag / state.speed;
        return 0.5 * a * tt * tt;
      },
      readout() {
        const dz = this.splitting();
        return [
          { label: '两束分离量', value: dz * 1000, unit: 'mm', digits: 3 },
          { label: '磁场梯度 ∂B/∂z', value: state.grad, unit: 'T/m', digits: 1 },
          { label: '原子速度', value: state.speed, unit: 'm/s', digits: 0 },
          { label: '磁铁长度', value: state.mag, unit: 'm', digits: 2 },
          { label: '斑点数量', value: 2, digits: 0 },
          { label: '自旋投影', value: 'm_s = +½ / −½' },
        ];
      },
      getState() { return { t }; },
      setState(s) { if (s) t = s.t ?? 0; },
      reset() { t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const y = H * 0.45;
    g.rect(90, y - 10, 60, 20, theme.muted, theme.ink, 4);
    g.text('银炉', 60, y + 40, { size: 12, color: theme.muted });
    g.line(150, y, 620, y, 'rgba(148,163,184,.5)', 1, [5, 4]);
    // 磁极
    g.rect(330, y - 90, 100, 24, theme.metal, theme.ink, 3);
    g.rect(330, y + 60, 100, 24, theme.metal, theme.ink, 3);
    g.text('N', 380, y - 100, { align: 'center', size: 12 });
    g.text('S', 380, y + 104, { align: 'center', size: 12 });
    const dz = clamp(m.splitting() * 2200, 6, 90);
    g.line(430, y, 700, y - dz, theme.red, 2.5);
    g.line(430, y, 700, y + dz, theme.accent, 2.5);
    g.circle(710, y - dz, 6, theme.red);
    g.circle(710, y + dz, 6, theme.accent);
    g.text('+½', 724, y - dz, { size: 12, color: theme.red });
    g.text('−½', 724, y + dz, { size: 12, color: theme.accent });
    g.text('屏幕', 700, y + 130, { align: 'center', size: 12, color: theme.muted });
    g.text(`分离 ${(dz * 0.15).toFixed(2)} mm`, 380, H - 30, { align: 'center', size: 12, color: theme.muted });
  },
};

/* 6. 核物理 */
const nuclearPhysics = {
  id: 'nuclear-physics',
  title: '核物理',
  en: 'Nuclear Physics',
  category: '近代物理',
  topics: ['放射性衰变', '半衰期', '活度', '衰变类型'],
  source: SRC('Java', J + 'nuclear-physics'),
  task: '选择核素并推进时间，记录剩余核数与活度；用半衰期解释为什么衰变曲线呈指数下降。',
  params: [
    { key: 'iso', label: '核素', kind: 'select', value: 'c14', options: [['c14', '碳-14（5730 年，β⁻）'], ['i131', '碘-131（8.02 天，β⁻）'], ['u238', '铀-238（4.47×10⁹ 年，α）'], ['rn222', '氡-222（3.82 天，α）']] },
    { key: 'time', label: '经过时间', min: 0, max: 5, step: 0.1, value: 1, unit: ' 个半衰期', digits: 1 },
    { key: 'N0', label: '初始核数', min: 100, max: 5000, step: 100, value: 1000, digits: 0 },
  ],
  plot: { series: [{ key: 'N', label: 'N/N₀', color: '#2563eb' }], yLabel: 'N/N₀' },
  create(state) {
    const HALF = { c14: 5730 * 3.156e7, i131: 8.02 * 86400, u238: 4.468e9 * 3.156e7, rn222: 3.82 * 86400 };
    const TYPE = { c14: 'β⁻ 衰变 → ¹⁴N', i131: 'β⁻ 衰变 → ¹³¹Xe', u238: 'α 衰变 → ²³⁴Th', rn222: 'α 衰变 → ²¹⁸Po' };
    return {
      state,
      step() {},
      remaining() { return state.N0 * Math.pow(0.5, state.time); },
      readout() {
        const N = this.remaining();
        const T = HALF[state.iso];
        const lambda = Math.LN2 / T;
        return [
          { label: '剩余核数 N', value: N, digits: 0 },
          { label: '剩余比例', value: (N / state.N0) * 100, unit: '%', digits: 2 },
          { label: '已衰变核数', value: state.N0 - N, digits: 0 },
          { label: '半衰期 T½', value: (T / 3.156e7).toFixed(2), unit: 'yr', digits: 2 },
          { label: '衰变常数 λ', value: lambda, unit: '1/s', digits: 2 },
          { label: '活度 A = λN', value: lambda * N, unit: 'Bq', digits: 3 },
          { label: '衰变类型', value: TYPE[state.iso] },
        ];
      },
      sample() { return { N: Math.pow(0.5, state.time) }; },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.iso = 'c14'; state.time = 1; state.N0 = 1000; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = 80, y0 = H - 90, w = W - 200, h = H * 0.5;
    g.line(x0, y0, x0 + w, y0, theme.muted, 1.5);
    g.line(x0, y0, x0, y0 - h, theme.muted, 1.5);
    g.text('t / T½', x0 + w, y0 + 24, { align: 'right', size: 12, color: theme.muted });
    g.text('N/N₀', x0 - 8, y0 - h - 10, { align: 'right', size: 12, color: theme.muted });
    g.ctx.save(); g.ctx.strokeStyle = theme.accent; g.ctx.lineWidth = 2.5; g.ctx.beginPath();
    for (let i = 0; i <= 100; i++) {
      const tt = (i / 100) * 5;
      const X = x0 + (tt / 5) * w, Y = y0 - Math.pow(0.5, tt) * h;
      i ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y);
    }
    g.ctx.stroke(); g.ctx.restore();
    const X = x0 + (state.time / 5) * w, Y = y0 - Math.pow(0.5, state.time) * h;
    g.circle(X, Y, 6, theme.red);
    g.line(X, Y, X, y0, theme.grid, 1, [4, 4]);
    for (let i = 1; i <= 4; i++) {
      g.line(x0 + (i / 5) * w, y0, x0 + (i / 5) * w, y0 + 6, theme.grid, 1);
      g.text(`${i}`, x0 + (i / 5) * w, y0 + 22, { align: 'center', size: 10, color: theme.muted });
    }
    g.text(`${(m.remaining()).toFixed(0)} 个核`, W - 90, 60, { size: 14, color: theme.red, weight: '600' });
  },
};

/* 7. 核磁共振成像 */
const mri = {
  id: 'mri',
  title: '核磁共振成像',
  en: 'MRI',
  category: '近代物理',
  topics: ['核磁共振', '拉莫尔频率', '弛豫时间', '自旋回波'],
  source: SRC('Java', J + 'mri'),
  task: '改变主磁场强度，观察共振频率；比较不同组织的 T₁、T₂，解释图像对比度从哪里来。',
  params: [
    { key: 'B0', label: '主磁场 B₀', min: 0.2, max: 3, step: 0.1, value: 1.5, unit: ' T', digits: 1 },
    { key: 'tissue', label: '组织', kind: 'select', value: 'fat', options: [['fat', '脂肪 T₁=260ms T₂=80ms'], ['wm', '白质 T₁=780ms T₂=90ms'], ['gm', '灰质 T₁=1200ms T₂=100ms'], ['csf', '脑脊液 T₁=4000ms T₂=2000ms']] },
    { key: 'TE', label: '回波时间 TE', min: 10, max: 300, step: 5, value: 80, unit: ' ms', digits: 0 },
  ],
  plot: { series: [{ key: 'sig', label: '信号', color: '#2563eb' }], yLabel: '信号强度' },
  create(state) {
    const T = { fat: [260, 80], wm: [780, 90], gm: [1200, 100], csf: [4000, 2000] };
    let t = 0;
    return {
      state,
      step(dt) { t += dt; this.t = t; },
      larmor() { return 42.58 * state.B0; },  // MHz（¹H，γ/2π = 42.58 MHz/T）
      signal() {
        const [T1, T2] = T[state.tissue];
        return (1 - Math.exp(-state.TE / T1)) * Math.exp(-state.TE / T2);
      },
      readout() {
        const [T1, T2] = T[state.tissue];
        return [
          { label: '拉莫尔频率 f₀', value: this.larmor(), unit: 'MHz', digits: 2 },
          { label: 'T₁ 纵向弛豫', value: T1, unit: 'ms', digits: 0 },
          { label: 'T₂ 横向弛豫', value: T2, unit: 'ms', digits: 0 },
          { label: '回波信号强度', value: this.signal(), unit: '', digits: 3 },
          { label: '图像亮度', value: this.signal() > 0.35 ? '亮' : this.signal() > 0.12 ? '中' : '暗' },
          { label: '共振条件', value: `f = γB₀/(2π)` },
        ];
      },
      sample() { return { sig: this.signal() }; },
      getState() { return { t }; },
      setState(s) { if (s) t = s.t ?? 0; },
      reset() { t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.32, cy = H * 0.5;
    g.rect(cx - 150, cy - 90, 300, 180, '#f1f5f9', theme.muted, 10);
    g.circle(cx - 40, cy, 46, 'rgba(148,163,184,.5)');
    g.circle(cx + 46, cy, 40, 'rgba(100,116,139,.35)');
    g.text('头部断面', cx, cy + 110, { align: 'center', size: 12, color: theme.muted });
    // 旋进自旋
    const t = performance.now() / 260;
    for (let i = 0; i < 10; i++) {
      const x = cx - 100 + (i % 5) * 46, y = cy - 40 + Math.floor(i / 5) * 60;
      const a = t + i;
      g.arrow(x, y, x + Math.cos(a) * 12, y + Math.sin(a) * 12, theme.red, 2, 5);
    }
    // 信号曲线
    const x0 = W * 0.6, y0 = H * 0.72, w = W * 0.32, h = H * 0.32;
    g.line(x0, y0, x0 + w, y0, theme.muted, 1.2);
    g.ctx.save(); g.ctx.strokeStyle = theme.accent; g.ctx.lineWidth = 2.4; g.ctx.beginPath();
    const T = { fat: [260, 80], wm: [780, 90], gm: [1200, 100], csf: [4000, 2000] }[state.tissue];
    for (let i = 0; i <= 60; i++) {
      const te = (i / 60) * 300;
      const sig = (1 - Math.exp(-te / T[0])) * Math.exp(-te / T[1]);
      const X = x0 + (i / 60) * w, Y = y0 - sig * h;
      i ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y);
    }
    g.ctx.stroke(); g.ctx.restore();
    g.text('信号 vs TE', x0, y0 - h - 12, { size: 12, color: theme.muted });
    g.text(`f₀ = ${m.larmor().toFixed(1)} MHz`, W - 24, 30, { align: 'right', size: 14, color: theme.red, weight: '600' });
  },
};

/* 8. 气体放电灯 */
const dischargeLamps = {
  id: 'discharge-lamps',
  title: '气体放电灯',
  en: 'Neon Lights & Discharge Lamps',
  category: '近代物理',
  topics: ['气体放电', '能级跃迁', '发射光谱', '激发'],
  source: SRC('Java', J + 'discharge-lamps'),
  task: '给不同气体通电，比较它们发出的谱线与颜色；说明为什么每种气体有独特的光谱。',
  params: [
    { key: 'gas', label: '气体', kind: 'select', value: 'ne', options: [['ne', '氖 Ne'], ['hg', '汞 Hg'], ['na', '钠 Na'], ['h', '氢 H']] },
    { key: 'voltage', label: '电压', min: 0, max: 1000, step: 20, value: 600, unit: ' V', digits: 0 },
  ],
  create(state) {
    const LINES = { ne: [585, 640, 703], hg: [404, 435, 546, 577], na: [589, 590], h: [410, 434, 486, 656] };
    return {
      state,
      step() {},
      lines: () => LINES[state.gas] || [],
      readout() {
        const on = state.voltage > 300;
        return [
          { label: '主要谱线（nm）', value: this.lines().join(' / ') },
          { label: '发光颜色', value: { ne: '橙红', hg: '蓝紫白', na: '黄', h: '粉红' }[state.gas] },
          { label: '电压', value: state.voltage, unit: 'V', digits: 0 },
          { label: '起辉状态', value: on ? '放电发光' : '未起辉' },
          { label: '激发机制', value: '电子碰撞激发 → 自发辐射' },
          { label: '谱线特征', value: '分立线状谱' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(s, s), Object.assign(state, s); },
      reset() { state.gas = 'ne'; state.voltage = 600; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const on = state.voltage > 300;
    const x0 = W * 0.2, x1 = W * 0.8, y = H * 0.42;
    const color = { ne: 'rgba(251,113,133,.75)', hg: 'rgba(147,197,253,.8)', na: 'rgba(250,204,21,.8)', h: 'rgba(244,114,182,.75)' }[state.gas];
    g.rect(x0, y - 18, x1 - x0, 36, '#e2e8f0', theme.muted, 18);
    if (on) g.rect(x0 + 6, y - 12, x1 - x0 - 12, 24, color, null, 12);
    g.rect(x0 - 16, y - 34, 16, 68, theme.ink, null, 4);
    g.rect(x1, y - 34, 16, 68, theme.ink, null, 4);
    g.text(`气体：${{ ne: '氖', hg: '汞', na: '钠', h: '氢' }[state.gas]}`, W / 2, y - 50, { align: 'center', size: 13, color: theme.muted });
    g.text(`${state.voltage} V`, W / 2, y + 50, { align: 'center', size: 13, color: theme.red });
    // 光谱
    const sx = W * 0.2, sw = W * 0.6, sy = H * 0.72;
    g.rect(sx, sy, sw, 22, '#0b1220', null, 3);
    for (const lam of m.lines()) {
      const pos = sx + ((lam - 380) / (750 - 380)) * sw;
      g.line(pos, sy, pos, sy + 22, lam < 450 ? '#7c3aed' : lam < 500 ? '#3b82f6' : lam < 570 ? '#22c55e' : lam < 620 ? '#facc15' : '#ef4444', 3);
    }
    g.text('380 nm', sx, sy + 40, { size: 10, color: theme.muted });
    g.text('750 nm', sx + sw, sy + 40, { align: 'right', size: 10, color: theme.muted });
    g.text('发射光谱', sx - 10, sy + 40, { align: 'right', size: 11, color: theme.muted });
  },
};

/* 9. 氢原子模型 */
const hydrogenAtom = {
  id: 'hydrogen-atom',
  title: '氢原子模型',
  en: 'Models of the Hydrogen Atom',
  category: '近代物理',
  topics: ['玻尔模型', '能级', '光谱线', '跃迁'],
  source: SRC('Java', J + 'hydrogen-atom'),
  task: '让电子在不同能级间跃迁，观察发射/吸收光子的波长；验证 1/λ = R(1/n₁²-1/n₂²)。',
  params: [
    { key: 'n1', label: '初始能级 n₁', min: 1, max: 6, step: 1, value: 3, digits: 0 },
    { key: 'n2', label: '末态能级 n₂', min: 1, max: 6, step: 1, value: 2, digits: 0 },
    { key: 'showSeries', label: '显示谱线系', kind: 'toggle', value: true },
  ],
  create(state) {
    return {
      state,
      step() {},
      delta() { return hydrogenE(state.n2) - hydrogenE(state.n1); },
      lambda() { const d = Math.abs(this.delta()); return d > 1e-6 ? planckLambda(d) : Infinity; },
      readout() {
        const d = this.delta();
        const lam = this.lambda();
        const series = state.n2 === 1 ? '莱曼系（紫外）' : state.n2 === 2 ? '巴耳末系（可见）' : state.n2 === 3 ? '帕申系（红外）' : '更高系（红外）';
        return [
          { label: '能级差 ΔE', value: Math.abs(d), unit: 'eV', digits: 3 },
          { label: '光子波长 λ', value: lam, unit: 'nm', digits: 1 },
          { label: '光子频率 f', value: Number.isFinite(lam) ? C_LIGHT / (lam * 1e-9) / 1e14 : 0, unit: '×10¹⁴ Hz', digits: 2 },
          { label: '过程', value: d < 0 ? '发射光子' : d > 0 ? '吸收光子' : '无跃迁' },
          { label: '谱线系', value: series },
          { label: '可见光？', value: lam >= 380 && lam <= 750 ? '是' : '否' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.n1 = 3; state.n2 = 2; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.36, cy = H * 0.5;
    g.circle(cx, cy, 12, theme.red);
    g.text('质子', cx, cy + 26, { align: 'center', size: 11, color: theme.red });
    // 轨道
    for (let n = 1; n <= 4; n++) g.circle(cx, cy, 40 + n * 34, null, 'rgba(148,163,184,.4)');
    const r1 = 40 + state.n1 * 34, r2 = 40 + state.n2 * 34;
    const ang = -0.6 + (m.t ?? 0) * 0.4;
    const e1 = { x: cx + Math.cos(ang) * r1, y: cy + Math.sin(ang) * r1 };
    const e2 = { x: cx + Math.cos(ang + 1.2) * r2, y: cy + Math.sin(ang + 1.2) * r2 };
    g.circle(e2.x, e2.y, 5, theme.accent);
    // 能级图
    const bx = W * 0.62, by0 = H * 0.2, by1 = H * 0.8;
    for (let n = 1; n <= 6; n++) {
      const y = by1 - (by1 - by0) * (1 - 1 / (n * n)) / 1;
      g.line(bx, y, bx + 150, y, n === state.n1 ? theme.blue || theme.accent : n === state.n2 ? theme.red : theme.grid, n === state.n1 || n === state.n2 ? 3 : 1.5);
      g.text(`n=${n}`, bx + 158, y + 4, { size: 10, color: theme.muted });
    }
    const d = m.delta();
    const lam = m.lambda();
    const color = !Number.isFinite(lam) ? theme.muted : lam < 450 ? '#7c3aed' : lam < 500 ? '#3b82f6' : lam < 570 ? '#22c55e' : lam < 620 ? '#facc15' : '#ef4444';
    g.arrow(cx + 20, cy - 20, cx + 60, cy - 60, color, 2.5, 8);
    g.text(Number.isFinite(lam) ? `λ = ${lam.toFixed(0)} nm` : '—', W - 24, 30, { align: 'right', size: 14, color, weight: '600' });
    g.text(d < 0 ? '发射' : d > 0 ? '吸收' : '—', W - 24, 52, { align: 'right', size: 12, color: theme.muted });
  },
};

/* 10. 量子束缚态 */
const boundStates = {
  id: 'bound-states',
  title: '量子束缚态',
  en: 'Quantum Bound States',
  category: '近代物理',
  topics: ['有限深势阱', '能级量子化', '波函数', '束缚态'],
  source: SRC('Java', J + 'bound-states'),
  task: '改变阱宽与阱深，数一数有几个束缚态；观察阱越窄，能级间隔越大。',
  params: [
    { key: 'L', label: '阱宽 L', min: 1, max: 10, step: 0.1, value: 5, unit: ' nm', digits: 1 },
    { key: 'V0', label: '阱深 V₀', min: 0.2, max: 3, step: 0.1, value: 1, unit: ' eV', digits: 1 },
    { key: 'n', label: '显示能级 n', min: 1, max: 4, step: 1, value: 1, digits: 0 },
  ],
  create(state) {
    const HBAR2_2M = 0.0381; // eV·nm²
    const energies = () => {
      const out = [];
      for (let n = 1; n <= 6; n++) {
        const E = (n * n * Math.PI * Math.PI * HBAR2_2M) / (state.L * state.L);
        if (E < state.V0) out.push(E);
      }
      return out;
    };
    return {
      state,
      step() {},
      energies,
      readout() {
        const E = energies();
        return [
          { label: '束缚态数量', value: E.length, digits: 0 },
          { label: '基态 E₁', value: E[0] ?? 0, unit: 'eV', digits: 4 },
          { label: '第二能级 E₂', value: E[1] ?? '不存在', unit: E[1] ? 'eV' : '', digits: 4 },
          { label: '能级间隔 E₂-E₁', value: E[1] ? E[1] - E[0] : 0, unit: 'eV', digits: 4 },
          { label: '阱深 V₀', value: state.V0, unit: 'eV', digits: 2 },
          { label: '波长 λₙ = 2L/n', value: (2 * state.L) / state.n, unit: 'nm', digits: 2 },
          { label: '说明', value: '无限深阱近似，仅统计 E < V₀ 的态' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.L = 5; state.V0 = 1; state.n = 1; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = W * 0.14, x1 = W * 0.86;
    const yBottom = H * 0.78, yTop = H * 0.16;
    const wellW = (state.L / 10) * (x1 - x0);
    const wx0 = W / 2 - wellW / 2, wx1 = W / 2 + wellW / 2;
    const depthPx = (state.V0 / 3) * (yBottom - yTop);
    // 势阱
    g.ctx.save(); g.ctx.strokeStyle = theme.ink; g.ctx.lineWidth = 4; g.ctx.beginPath();
    g.ctx.moveTo(x0, yTop); g.ctx.lineTo(wx0, yTop); g.ctx.lineTo(wx0, yTop + depthPx);
    g.ctx.lineTo(wx1, yTop + depthPx); g.ctx.lineTo(wx1, yTop); g.ctx.lineTo(x1, yTop); g.ctx.stroke(); g.ctx.restore();
    const E = m.energies();
    E.forEach((e, i) => {
      const y = yTop + depthPx - (e / state.V0) * depthPx;
      g.line(wx0, y, wx1, y, i === state.n - 1 ? theme.red : theme.accent, 2);
      g.text(`E${i + 1} = ${e.toFixed(3)} eV`, wx1 + 12, y + 4, { size: 11, color: i === state.n - 1 ? theme.red : theme.accent });
    });
    // 波函数
    const nn = Math.min(state.n, Math.max(1, E.length));
    g.ctx.save(); g.ctx.strokeStyle = theme.violet; g.ctx.lineWidth = 2.4; g.ctx.beginPath();
    for (let px = wx0; px <= wx1; px += 2) {
      const xx = (px - wx0) / (wx1 - wx0);
      const psi = Math.sin(nn * Math.PI * xx);
      const yc = yTop + depthPx - (E[nn - 1] ?? 0) / state.V0 * depthPx;
      const Y = yc - psi * 26;
      px === wx0 ? g.ctx.moveTo(px, Y) : g.ctx.lineTo(px, Y);
    }
    g.ctx.stroke(); g.ctx.restore();
    g.text(`V₀ = ${state.V0} eV`, x0 + 10, yTop + depthPx + 20, { size: 12, color: theme.muted });
    g.text(`L = ${state.L.toFixed(1)} nm`, W / 2, H - 20, { align: 'center', size: 12, color: theme.muted });
  },
};

/* 11. 量子波干涉 */
const quantumInterference = {
  id: 'quantum-wave-interference',
  title: '量子波干涉',
  en: 'Quantum Wave Interference',
  category: '近代物理',
  topics: ['物质波', '双缝干涉', '德布罗意波长', '条纹间距'],
  source: SRC('Java', J + 'quantum-wave-interference'),
  task: '改变加速电压与缝距，观察电子干涉条纹；用 λ = h/p 解释电压越高条纹越密。',
  params: [
    { key: 'V', label: '加速电压', min: 100, max: 3000, step: 50, value: 800, unit: ' V', digits: 0 },
    { key: 'd', label: '缝距 d', min: 0.2, max: 2, step: 0.05, value: 0.8, unit: ' μm', digits: 2 },
    { key: 'Lscreen', label: '屏距 L', min: 0.2, max: 2, step: 0.05, value: 1, unit: ' m', digits: 2 },
  ],
  create(state) {
    return {
      state,
      step() {},
      wavelength() {
        // λ(nm) ≈ 1.226/√V
        return 1.226 / Math.sqrt(state.V);
      },
      fringe() { return (this.wavelength() * 1e-9 * state.Lscreen) / (state.d * 1e-6); },
      readout() {
        const lam = this.wavelength();
        const dy = this.fringe();
        return [
          { label: '德布罗意波长 λ', value: lam, unit: 'nm', digits: 4 },
          { label: '动量 p', value: Math.sqrt(2 * M_E * state.V * E_CHARGE) * 1e24, unit: '×10⁻²⁴ kg·m/s', digits: 3 },
          { label: '条纹间距 Δy', value: dy * 1000, unit: 'mm', digits: 3 },
          { label: '缝距 d', value: state.d, unit: 'μm', digits: 2 },
          { label: '屏距 L', value: state.Lscreen, unit: 'm', digits: 2 },
          { label: '屏上可见条纹数', value: Math.max(1, Math.round(0.1 / dy)), digits: 0 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.V = 800; state.d = 0.8; state.Lscreen = 1; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.25, cy = H * 0.5;
    g.rect(cx - 6, cy - 150, 12, 120, theme.muted, null, 2);
    g.rect(cx - 6, cy + 30, 12, 120, theme.muted, null, 2);
    g.circle(cx, cy - 90, 5, theme.ink); g.circle(cx, cy + 90, 5, theme.ink);
    g.text('双缝', cx - 16, cy + 170, { align: 'center', size: 12, color: theme.muted });
    const sx = W * 0.78;
    g.rect(sx, cy - 180, 16, 360, '#f1f5f9', theme.grid, 4);
    const dy = m.fringe() * 1000; // mm
    const sp = clamp(1.2 / Math.max(0.05, dy), 3, 40);
    for (let k = -40; k <= 40; k++) {
      const y = cy + k * sp;
      if (y < cy - 180 || y > cy + 180) continue;
      const inten = Math.exp(-(((k * sp) / 170) ** 2)) * Math.cos((Math.PI * k * sp) / sp) ** 2;
      g.rect(sx, y - 1.4, 16, 2.8, `rgba(15,23,42,${0.15 + inten * 0.8})`, null, 1);
    }
    g.text('干涉条纹', sx - 6, cy - 196, { size: 12, color: theme.muted });
    g.text(`λ = ${m.wavelength().toFixed(4)} nm`, 24, 30, { size: 13, color: theme.accent });
  },
};

/* 12. 量子隧穿 */
const quantumTunneling = {
  id: 'quantum-tunneling',
  title: '量子隧穿',
  en: 'Quantum Tunneling and Wave Packets',
  category: '近代物理',
  topics: ['隧穿', '势垒', '透射系数', '波函数衰减'],
  source: SRC('Java', J + 'quantum-tunneling'),
  task: '改变势垒高度与宽度，观察透射概率的指数变化；解释为什么薄势垒也能让粒子“穿过去”。',
  params: [
    { key: 'E', label: '粒子能量 E', min: 0.1, max: 2, step: 0.05, value: 0.5, unit: ' eV', digits: 2 },
    { key: 'Vb', label: '势垒高度 V₀', min: 0.2, max: 3, step: 0.05, value: 1, unit: ' eV', digits: 2 },
    { key: 'a', label: '势垒宽度 a', min: 0.1, max: 3, step: 0.05, value: 1, unit: ' nm', digits: 2 },
  ],
  create(state) {
    return {
      state,
      step() {},
      kappa() {
        const d = state.Vb - state.E;
        return d <= 0 ? 0 : Math.sqrt(2 * M_E * d * E_CHARGE) / 1.054571817e-34 / 1e9;
      },
      transmission() {
        if (state.E >= state.Vb) return 1;
        const k = this.kappa();
        const pref = 16 * state.E * (state.Vb - state.E) / (state.Vb * state.Vb);
        return clamp(pref * Math.exp(-2 * k * state.a), 0, 1);
      },
      readout() {
        const k = this.kappa();
        const T = this.transmission();
        return [
          { label: '衰减常数 κ', value: k, unit: 'nm⁻¹', digits: 3 },
          { label: '透射系数 T', value: T, unit: '', digits: 3 },
          { label: '反射系数 R = 1-T', value: 1 - T, unit: '', digits: 3 },
          { label: '势垒宽度', value: state.a, unit: 'nm', digits: 2 },
          { label: '势垒高度 V₀', value: state.Vb, unit: 'eV', digits: 2 },
          { label: '粒子能量 E', value: state.E, unit: 'eV', digits: 2 },
          { label: '指数衰减 e^(-2κa)', value: Math.exp(-2 * k * state.a), unit: '', digits: 4 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.E = 0.5; state.Vb = 1; state.a = 1; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const y0 = H * 0.62, x0 = 60, x1 = W - 60;
    const b0 = W * 0.44, b1 = W * 0.56;
    const hBar = (state.Vb / 3) * (H * 0.42);
    const hE = (state.E / 3) * (H * 0.42);
    g.ctx.save(); g.ctx.strokeStyle = theme.ink; g.ctx.lineWidth = 3; g.ctx.beginPath();
    g.ctx.moveTo(x0, y0 - hE); g.ctx.lineTo(b0, y0 - hE);
    g.ctx.lineTo(b0, y0 - hBar); g.ctx.lineTo(b1, y0 - hBar); g.ctx.lineTo(b1, y0 - hE); g.ctx.lineTo(x1, y0 - hE);
    g.ctx.stroke(); g.ctx.restore();
    g.line(x0, y0, x1, y0, theme.grid, 1.2);
    const k = m.kappa();
    const T = m.transmission();
    g.ctx.save(); g.ctx.strokeStyle = theme.accent; g.ctx.lineWidth = 2.4; g.ctx.beginPath();
    for (let px = x0; px <= x1; px += 2) {
      let amp = 1;
      if (px > b0 && px < b1) amp = Math.exp(-k * ((px - b0) / (b1 - b0)) * state.a);
      else if (px >= b1) amp = Math.sqrt(Math.max(T, 1e-4));
      const y = y0 - hE - Math.sin((px - x0) * 0.12) * 26 * amp;
      px === x0 ? g.ctx.moveTo(px, y) : g.ctx.lineTo(px, y);
    }
    g.ctx.stroke(); g.ctx.restore();
    g.text(`T ≈ ${(T * 100).toFixed(2)}%`, W - 24, 30, { align: 'right', size: 15, color: theme.red, weight: '700' });
    g.text('入射波', x0 + 4, y0 - hE - 40, { size: 11, color: theme.muted });
    g.text('透射波', b1 + 8, y0 - hE - 40, { size: 11, color: theme.muted });
  },
};

/* 13. 黑体辐射光谱 */
const blackbody = {
  id: 'blackbody-spectrum',
  title: '黑体辐射光谱',
  en: 'Blackbody Spectrum',
  category: '近代物理',
  topics: ['普朗克定律', '维恩位移', '斯特凡—玻尔兹曼', '色温'],
  source: SRC('Flash', F + 'blackbody-spectrum'),
  task: '改变温度，观察峰值波长移动与总辐射变化；用 λ_max·T = 2.898×10⁻³ m·K 验证维恩位移定律。',
  params: [
    { key: 'T', label: '温度 T', min: 1000, max: 10000, step: 50, value: 5800, unit: ' K', digits: 0 },
    { key: 'area', label: '表面积', min: 0.1, max: 5, step: 0.1, value: 1, unit: ' m²', digits: 1 },
  ],
  create(state) {
    const SIG = 5.670374419e-8;
    const planck = (lamNm, T) => {
      const l = lamNm * 1e-9;
      return (2 * H_PLANCK * C_LIGHT ** 2 / l ** 5) / (Math.exp((H_PLANCK * C_LIGHT) / (l * K_B * T)) - 1);
    };
    return {
      state,
      step() {},
      planck,
      readout() {
        const peak = 2.897771955e-3 / state.T * 1e9;
        const P = SIG * state.T ** 4 * state.area;
        return [
          { label: '峰值波长 λ_max', value: peak, unit: 'nm', digits: 1 },
          { label: '峰值频率', value: C_LIGHT / (peak * 1e-9) / 1e14, unit: '×10¹⁴ Hz', digits: 2 },
          { label: '总辐射功率 P = σAT⁴', value: P / 1000, unit: 'kW', digits: 3 },
          { label: '辐射出射度 M', value: SIG * state.T ** 4 / 1e6, unit: 'MW/m²', digits: 3 },
          { label: '峰值光谱辐射', value: planck(peak, state.T) / 1e12, unit: '×10¹² W/m³', digits: 2 },
          { label: '颜色', value: state.T < 2500 ? '红' : state.T < 4000 ? '橙' : state.T < 6500 ? '黄白' : state.T < 9000 ? '白' : '蓝白' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.T = 5800; state.area = 1; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = 80, y0 = H - 80, w = W - 200, h = H * 0.5;
    g.line(x0, y0, x0 + w, y0, theme.muted, 1.5);
    g.line(x0, y0, x0, y0 - h, theme.muted, 1.5);
    g.text('波长 λ/nm', x0 + w, y0 + 24, { align: 'right', size: 12, color: theme.muted });
    g.text('光谱辐射', x0 - 4, y0 - h - 10, { align: 'right', size: 12, color: theme.muted });
    const maxY = m.planck(2.897771955e-3 / state.T * 1e9, state.T);
    g.ctx.save(); g.ctx.strokeStyle = theme.red; g.ctx.lineWidth = 2.6; g.ctx.beginPath();
    for (let i = 0; i <= 200; i++) {
      const lam = 100 + (i / 200) * 2900;
      const y = m.planck(lam, state.T) / maxY;
      const X = x0 + ((lam - 100) / 2900) * w, Y = y0 - y * h;
      i ? g.ctx.lineTo(X, Y) : g.ctx.moveTo(X, Y);
    }
    g.ctx.stroke(); g.ctx.restore();
    // 可见光带
    const v0 = x0 + ((380 - 100) / 2900) * w, v1 = x0 + ((750 - 100) / 2900) * w;
    for (let i = 0; i < 30; i++) {
      const lam = 380 + (i / 30) * 370;
      const col = lam < 450 ? '#7c3aed' : lam < 500 ? '#3b82f6' : lam < 570 ? '#22c55e' : lam < 620 ? '#facc15' : '#ef4444';
      g.rect(v0 + (i / 30) * (v1 - v0), y0, (v1 - v0) / 30, 8, col, null, 0);
    }
    const peak = 2.897771955e-3 / state.T * 1e9;
    if (peak > 100 && peak < 3000) {
      const px = x0 + ((peak - 100) / 2900) * w;
      g.line(px, y0 - h, px, y0, theme.grid, 1.2, [5, 4]);
      g.text(`λ_max=${peak.toFixed(0)} nm`, px + 6, y0 - h + 16, { size: 11, color: theme.muted });
    }
    g.text(`${state.T} K`, W - 24, 30, { align: 'right', size: 15, color: theme.red, weight: '700' });
  },
};

export default [
  opticalQuantum, photoelectric, moleculesLight, rutherford, sternGerlach, nuclearPhysics,
  mri, dischargeLamps, hydrogenAtom, boundStates, quantumInterference, quantumTunneling, blackbody,
];
