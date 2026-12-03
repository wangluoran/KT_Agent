/* 电与磁：travoltage / semiconductor / conductivity / resistance-in-a-wire / radio-waves /
   ohms-law / balloons / faradays-law / faraday / efield / electric-hockey / capacitor-lab /
   battery-resistor-circuit / battery-voltage / charges-and-fields-scala / charges-and-fields /
   signal-circuit / circuit-construction-kit / inside-magnets / radiating-charge */
import { K_E, EPS0, E_CHARGE, K_B, C_LIGHT, MU0, DEG, RAD, clamp } from '../_shared/physics.js';

const SRC = (platform, path) => ({ platform, path });
const J = 'simulations-java/simulations/';
const F = 'simulations-flash/simulations/';

const fieldAt = (charges, x, y) => {
  let ex = 0, ey = 0;
  for (const c of charges) {
    const dx = x - c.x, dy = y - c.y;
    const r2 = dx * dx + dy * dy + 1e-6;
    const r = Math.sqrt(r2);
    const k = K_E * c.q / r2;
    ex += k * dx / r; ey += k * dy / r;
  }
  return { ex, ey, mag: Math.hypot(ex, ey) };
};

/* 1. 人体静电 */
const travoltage = {
  id: 'travoltage',
  title: '人体静电',
  en: 'John Travoltage',
  category: '电与磁',
  topics: ['静电', '电荷转移', '放电', '电势差'],
  source: SRC('Java', J + 'travoltage'),
  task: '拖动脚在地毯上摩擦，积累电荷后用手指靠近门把手，观察放电；解释电荷从哪里来、到哪里去。',
  params: [
    { key: 'rub', label: '摩擦次数', min: 0, max: 30, step: 1, value: 0, digits: 0 },
    { key: 'humidity', label: '空气湿度', min: 0.1, max: 0.9, step: 0.05, value: 0.5, digits: 2 },
  ],
  create(state) {
    let q = 0, spark = 0;
    return {
      state,
      step(dt) {
        q += state.rub * 0.02 * dt;
        q = Math.min(q, 40);
        if (spark > 0) spark -= dt * 4;
        this.q = q; this.spark = spark;
      },
      setParam(k, v) {
        if (k === 'rub') q = Math.min(40, q + v * 0.9);
      },
      touch() { if (q > 4) { spark = 1; q = 0; } },
      readout() {
        const V = q / 1e-9 * 1e-3; // 1 nF 人体电容
        return [
          { label: '积累电荷 Q', value: q * 100, unit: 'nC', digits: 1 },
          { label: '人体电势 V = Q/C', value: V, unit: 'kV', digits: 2 },
          { label: '放电能量 ½CV²', value: 0.5 * 1e-9 * (V * 1000) ** 2 * 1000, unit: 'mJ', digits: 3 },
          { label: '空气湿度', value: state.humidity * 100, unit: '%', digits: 0 },
          { label: '放电阈值', value: 3, unit: 'kV', digits: 0 },
          { label: '状态', value: spark > 0 ? '正在放电！' : q * 100 * 1e-9 / 1e-9 * 1e-3 > 3 ? '可以放电' : '电荷积累中' },
        ];
      },
      getState() { return { q }; },
      setState(s) { if (s) q = s.q ?? 0; },
      reset() { q = 0; spark = 0; },
      hitTest(px, py) { return px > 200 && px < 480 && py > 200 ? 'body' : null; },
      onPointerDown() { this.touch(); },
      onPointerUp() {},
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.42, groundY = H * 0.86;
    g.rect(0, groundY, W, H - groundY, '#cbd5e1');
    g.text('地毯', 24, groundY + 26, { size: 12, color: '#475569' });
    // 人
    g.circle(cx, H * 0.26, 26, '#fbbf24');
    g.rect(cx - 26, H * 0.32, 52, 120, '#60a5fa', theme.ink, 10);
    g.line(cx - 12, H * 0.66, cx - 18, groundY, theme.ink, 8);
    g.line(cx + 12, H * 0.66, cx + 18, groundY, theme.ink, 8);
    g.line(cx + 26, H * 0.38, cx + 96, H * 0.42, theme.ink, 7);
    g.circle(cx + 100, H * 0.42, 7, '#fbbf24');
    // 门把手
    g.rect(W * 0.72, H * 0.36, 44, 16, theme.metal, theme.ink, 6);
    g.rect(W * 0.70, H * 0.3, 12, 90, '#94a3b8', null, 3);
    if (m.spark > 0) {
      g.ctx.save(); g.ctx.strokeStyle = `rgba(250,204,21,${m.spark})`; g.ctx.lineWidth = 3;
      g.ctx.beginPath(); g.ctx.moveTo(cx + 106, H * 0.42);
      for (let i = 1; i < 8; i++) g.ctx.lineTo(cx + 106 + i * 12, H * 0.42 + (i % 2 ? -8 : 8));
      g.ctx.stroke(); g.ctx.restore();
      g.text('放电！', W * 0.6, H * 0.3, { size: 16, color: theme.amber, weight: '700' });
    }
    const charges = Math.round(m.q * 2);
    for (let i = 0; i < charges; i++) g.circle(cx - 20 + (i % 5) * 9, H * 0.34 + Math.floor(i / 5) * 9, 2.6, theme.red);
  },
};

/* 2. 半导体 */
const semiconductor = {
  id: 'semiconductor',
  title: '半导体',
  en: 'Semiconductors',
  category: '电与磁',
  topics: ['能带', '掺杂', 'PN 结', '二极管伏安特性'],
  source: SRC('Java', J + 'semiconductor'),
  task: '改变掺杂浓度与温度，观察载流子与电流变化；说明 PN 结为什么只让电流单向通过。',
  params: [
    { key: 'dope', label: '掺杂浓度', min: 1e15, max: 1e18, step: 1e15, value: 1e16, unit: ' cm⁻³', digits: 0 },
    { key: 'temp', label: '温度', min: 200, max: 500, step: 5, value: 300, unit: ' K', digits: 0 },
    { key: 'bias', label: '外加电压', min: -1, max: 0.8, step: 0.02, value: 0.4, unit: ' V', digits: 2 },
    { key: 'type', label: '掺杂类型', kind: 'select', value: 'n', options: [['n', 'N 型（施主）'], ['p', 'P 型（受主）']] },
  ],
  create(state) {
    const ni = (T) => 1.0e10 * Math.pow(T / 300, 1.5) * Math.exp((1.12 / (2 * 8.617e-5)) * (1 / 300 - 1 / T));
    return {
      state,
      step() {},
      current() {
        const n = state.dope * 1e6; // m^-3
        const I0 = 1e-12 * (n / 1e22);
        const Vt = 8.617e-5 * state.temp;
        return I0 * (Math.exp(state.bias / Vt) - 1);
      },
      readout() {
        const niT = ni(state.temp) * 1e6;
        return [
          { label: '多数载流子浓度', value: state.dope, unit: 'cm⁻³', digits: 0 },
          { label: '本征载流子 n_i', value: niT / 1e6, unit: 'cm⁻³', digits: 2 },
          { label: '热电压 V_T', value: 8.617e-5 * state.temp * 1000, unit: 'mV', digits: 1 },
          { label: 'PN 结电流', value: this.current() * 1000, unit: 'mA', digits: 3 },
          { label: '导通方向', value: state.bias > 0.5 ? '正向导通' : state.bias < 0 ? '反向截止' : '近阈值' },
          { label: '能带间隙 Eg', value: 1.12, unit: 'eV', digits: 2 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.dope = 1e16; state.temp = 300; state.bias = 0.4; state.type = 'n'; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H * 0.52;
    // 能带
    g.rect(80, cy - 110, W - 160, 44, 'rgba(37,99,235,.15)', theme.accent, 4);
    g.rect(80, cy + 70, W - 160, 44, 'rgba(37,99,235,.3)', theme.accent, 4);
    g.text('导带', 88, cy - 82, { size: 12, color: theme.accent });
    g.text('价带', 88, cy + 98, { size: 12, color: theme.accent });
    g.text('Eg = 1.12 eV', cx, cy - 20, { align: 'center', size: 12, color: theme.muted });
    // 电子/空穴
    for (let i = 0; i < 8; i++) {
      g.circle(140 + i * 62, cy - 88, 6, theme.accent);
      g.circle(160 + i * 55, cy + 92, 6, null, theme.red);
    }
    // PN 结
    g.rect(cx - 100, cy - 26, 100, 52, 'rgba(59,130,246,.25)', null, 4);
    g.rect(cx, cy - 26, 100, 52, 'rgba(239,68,68,.2)', null, 4);
    g.text('N', cx - 50, cy, { align: 'center', baseline: 'middle', size: 14, weight: '700' });
    g.text('P', cx + 50, cy, { align: 'center', baseline: 'middle', size: 14, weight: '700' });
    const on = state.bias > 0.5;
    g.arrow(cx - 140, cy + 150, cx + 140, cy + 150, on ? theme.green : theme.muted, 3, 10);
    g.text(on ? '正向：电流通过' : '反向：几乎无电流', cx, cy + 176, { align: 'center', size: 12, color: on ? theme.green : theme.muted });
  },
};

/* 3. 导电性 */
const conductivity = {
  id: 'conductivity',
  title: '导电性',
  en: 'Conductivity',
  category: '电与磁',
  topics: ['电导率', '电阻率', '温度系数', '导体与绝缘体'],
  source: SRC('Java', J + 'conductivity'),
  task: '比较不同材料的电阻率，改变温度观察电阻变化；说明金属与半导体温度系数的差别。',
  params: [
    { key: 'mat', label: '材料', kind: 'select', value: 'copper', options: [['copper', '铜 1.7×10⁻⁸'], ['aluminum', '铝 2.8×10⁻⁸'], ['iron', '铁 1.0×10⁻⁷'], ['silicon', '硅 6.4×10²'], ['glass', '玻璃 1×10¹²']] },
    { key: 'temp', label: '温度', min: 200, max: 600, step: 5, value: 300, unit: ' K', digits: 0 },
    { key: 'len', label: '长度', min: 0.1, max: 2, step: 0.05, value: 1, unit: ' m', digits: 2 },
    { key: 'area', label: '横截面积', min: 0.1, max: 5, step: 0.1, value: 1, unit: ' mm²', digits: 1 },
  ],
  create(state) {
    const RHO = { copper: 1.7e-8, aluminum: 2.8e-8, iron: 1.0e-7, silicon: 6.4e2, glass: 1e12 };
    const ALPHA = { copper: 0.0039, aluminum: 0.0039, iron: 0.005, silicon: -0.07, glass: 0.0005 };
    const rho = () => RHO[state.mat] * (1 + ALPHA[state.mat] * (state.temp - 300));
    return {
      state,
      step() {},
      resistance() { return rho() * state.len / (state.area * 1e-6); },
      readout() {
        const R = this.resistance();
        return [
          { label: '电阻率 ρ(T)', value: rho() * 1e8, unit: '×10⁻⁸ Ω·m', digits: 3 },
          { label: '电阻 R = ρL/A', value: R, unit: 'Ω', digits: 4 },
          { label: '电导率 σ = 1/ρ', value: 1 / rho(), unit: 'S/m', digits: 2 },
          { label: '温度系数 α', value: ALPHA[state.mat], unit: '1/K', digits: 4 },
          { label: '类别', value: ['silicon', 'glass'].includes(state.mat) ? '半导体/绝缘体' : '金属导体' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.mat = 'copper'; state.temp = 300; state.len = 1; state.area = 1; },
    };
  },
  relation: {
    xLabel: '温度 T/K', yLabel: 'R/Ω',
    series: (state) => {
      const RHO = { copper: 1.7e-8, aluminum: 2.8e-8, iron: 1.0e-7, silicon: 6.4e2, glass: 1e12 };
      const ALPHA = { copper: 0.0039, aluminum: 0.0039, iron: 0.005, silicon: -0.07, glass: 0.0005 };
      const pts = [];
      for (let T = 200; T <= 600; T += 10) {
        pts.push([T, RHO[state.mat] * (1 + ALPHA[state.mat] * (T - 300)) * state.len / (state.area * 1e-6)]);
      }
      return [{ label: 'R(T)', color: '#2563eb', points: pts }];
    },
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const y = H * 0.55;
    g.rect(80, y - 8, W - 160, 16, '#cbd5e1', theme.ink, 6);
    const t = performance.now() / 1000;
    const n = state.mat === 'glass' ? 3 : state.mat === 'silicon' ? 5 : 10;
    for (let i = 0; i < n; i++) {
      const x = 100 + ((i * 91 + t * (state.mat === 'glass' ? 6 : 80)) % (W - 200));
      g.circle(x, y - 18, 4.5, theme.accent);
    }
    for (let i = 0; i < 12; i++) g.circle(110 + i * ((W - 220) / 11), y, 8, null, theme.muted);
    g.text(`ρ = ${m.readout()[0].value.toExponential(2)} Ω·m`, 24, 30, { size: 13, color: theme.muted });
    g.text(`R = ${m.resistance().toPrecision(4)} Ω`, 24, 52, { size: 13, color: theme.muted });
  },
};

/* 4. 导线电阻 */
const resistanceInWire = {
  id: 'resistance-in-a-wire',
  title: '导线电阻',
  en: 'Resistance in a Wire',
  category: '电与磁',
  topics: ['电阻定律', '电阻率', '长度与截面积'],
  source: SRC('Flash', F + 'resistance-in-a-wire'),
  task: '改变导线长度、粗细与材料，记录电阻；验证 R = ρL/A。',
  params: [
    { key: 'rho', label: '电阻率 ρ', min: 1e-8, max: 1e-6, step: 1e-8, value: 1.7e-8, unit: ' Ω·m', digits: 2 },
    { key: 'len', label: '长度 L', min: 0.1, max: 2, step: 0.05, value: 1, unit: ' m', digits: 2 },
    { key: 'diam', label: '直径 d', min: 0.1, max: 2, step: 0.05, value: 1, unit: ' mm', digits: 2 },
  ],
  create(state) {
    const R = () => state.rho * state.len / (Math.PI * (state.diam * 1e-3 / 2) ** 2);
    return {
      state,
      step() {},
      resistance: R,
      readout() {
        const A = Math.PI * (state.diam * 1e-3 / 2) ** 2;
        return [
          { label: '电阻 R = ρL/A', value: R(), unit: 'Ω', digits: 4 },
          { label: '横截面积 A', value: A * 1e6, unit: 'mm²', digits: 4 },
          { label: '长度 L', value: state.len, unit: 'm', digits: 2 },
          { label: '电阻率 ρ', value: state.rho * 1e8, unit: '×10⁻⁸ Ω·m', digits: 2 },
          { label: '长度加倍后 R', value: R() * 2, unit: 'Ω', digits: 4 },
          { label: '直径加倍后 R', value: R() / 4, unit: 'Ω', digits: 4 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.rho = 1.7e-8; state.len = 1; state.diam = 1; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = 80 + (1 - state.len / 2) * (W - 160) * 0.3;
    const x1 = W - 80 - (1 - state.len / 2) * (W - 160) * 0.3;
    const r = 4 + state.diam * 7;
    const y = H * 0.55;
    g.rect(x0, y - r, x1 - x0, r * 2, '#f59e0b', theme.ink, r);
    g.rect(x0 - 40, y - 12, 40, 24, theme.muted, null, 4);
    g.rect(x1, y - 12, 40, 24, theme.muted, null, 4);
    g.text('电池', x0 - 60, y + 34, { size: 12, color: theme.muted });
    g.text(`${state.len.toFixed(2)} m`, (x0 + x1) / 2, y + r + 26, { align: 'center', size: 13, color: theme.muted });
    g.text(`R = ${m.resistance().toPrecision(3)} Ω`, 24, 30, { size: 14, color: theme.red, weight: '600' });
  },
};

/* 5. 无线电波 */
const radioWaves = {
  id: 'radio-waves',
  title: '无线电波',
  en: 'Radio Waves & Electromagnetic Fields',
  category: '电与磁',
  topics: ['电磁波', 'LC 谐振', '天线', '波长与频率'],
  source: SRC('Java', J + 'radio-waves'),
  task: '调节电容与电感，让接收器与发射频率谐振；比较谐振频率与 1/(2π√LC)。',
  params: [
    { key: 'L', label: '电感 L', min: 1, max: 20, step: 0.5, value: 8, unit: ' μH', digits: 1 },
    { key: 'C', label: '电容 C', min: 10, max: 200, step: 5, value: 60, unit: ' pF', digits: 0 },
    { key: 'ftx', label: '电台频率', min: 0.5, max: 5, step: 0.1, value: 2.3, unit: ' MHz', digits: 1 },
  ],
  create(state) {
    const fr = () => 1 / (2 * Math.PI * Math.sqrt(state.L * 1e-6 * state.C * 1e-12));
    let t = 0;
    return {
      state,
      step(dt) { t += dt; this.t = t; },
      freq: fr,
      readout() {
        const f = fr();
        const detune = Math.abs(f / 1e6 - state.ftx) / state.ftx;
        return [
          { label: '谐振频率 f₀', value: f / 1e6, unit: 'MHz', digits: 3 },
          { label: '电台频率', value: state.ftx, unit: 'MHz', digits: 2 },
          { label: '失谐度', value: detune * 100, unit: '%', digits: 1 },
          { label: '波长 λ = c/f₀', value: C_LIGHT / f, unit: 'm', digits: 1 },
          { label: '接收信号强度', value: Math.max(0, 1 - detune * 8) * 100, unit: '%', digits: 0 },
          { label: '状态', value: detune < 0.02 ? '已谐振' : '未谐振' },
        ];
      },
      getState() { return { t }; },
      setState(s) { if (s) t = s.t ?? 0; },
      reset() { t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const ty = H * 0.34, ry = H * 0.72;
    // 发射天线
    g.line(W * 0.2, ty - 60, W * 0.2, ty + 10, theme.ink, 4);
    const t = m.t ?? 0;
    const f = state.ftx * 1e6;
    for (let i = 0; i < 4; i++) {
      g.ctx.save(); g.ctx.strokeStyle = `rgba(37,99,235,${0.5 - i * 0.1})`; g.ctx.lineWidth = 2; g.ctx.beginPath();
      for (let x = 0; x < W * 0.5; x += 2) {
        const phase = (x / 60) - 2 * Math.PI * (t * 3 + i * 0.25);
        const y = ty - 30 + Math.sin(phase) * 22;
        x ? g.ctx.lineTo(W * 0.22 + x, y) : g.ctx.moveTo(W * 0.22 + x, y);
      }
      g.ctx.stroke(); g.ctx.restore();
    }
    g.text(`发射 ${state.ftx} MHz`, W * 0.2 - 40, ty - 80, { size: 12, color: theme.accent });
    // 接收天线
    g.line(W * 0.8, ry - 60, W * 0.8, ry + 10, theme.ink, 4);
    const strength = Math.max(0, 1 - Math.abs(m.freq() - state.ftx * 1e6) / (state.ftx * 1e6) * 8);
    g.ctx.save(); g.strokeStyle = `rgba(5,150,105,${0.2 + strength * 0.8})`; g.ctx.lineWidth = 2; g.ctx.beginPath();
    for (let x = 0; x < W * 0.18; x += 2) {
      const y = ry - 30 + Math.sin((x / 40) - 2 * Math.PI * t * 3) * 18 * strength;
      x ? g.ctx.lineTo(W * 0.72 + x, y) : g.ctx.moveTo(W * 0.72 + x, y);
    }
    g.ctx.stroke(); g.ctx.restore();
    g.text(`接收 f₀ = ${(m.freq() / 1e6).toFixed(2)} MHz`, W * 0.66, ry + 40, { size: 12, color: theme.green });
    g.rect(W * 0.44, H - 60, W * 0.12, 14, theme.grid, theme.muted, 4);
  },
};

/* 6. 欧姆定律 */
const ohmsLaw = {
  id: 'ohms-law',
  title: '欧姆定律',
  en: "Ohm's Law",
  category: '电与磁',
  topics: ['欧姆定律', '电压', '电流', '电阻', '串联与并联'],
  source: SRC('Flash', F + 'ohms-law'),
  task: '改变电压与电阻，记录电流；把两个电阻改成串联或并联，比较等效电阻与电流分配。',
  params: [
    { key: 'V', label: '电压 V', min: 0, max: 30, step: 0.5, value: 9, unit: ' V', digits: 1 },
    { key: 'R1', label: '电阻 R₁', min: 1, max: 100, step: 1, value: 10, unit: ' Ω', digits: 0 },
    { key: 'R2', label: '电阻 R₂', min: 1, max: 100, step: 1, value: 20, unit: ' Ω', digits: 0 },
    { key: 'mode', label: '连接方式', kind: 'select', value: 'parallel', options: [['series', '串联'], ['parallel', '并联']] },
  ],
  create(state) {
    const Req = () => state.mode === 'series' ? state.R1 + state.R2 : (state.R1 * state.R2) / (state.R1 + state.R2);
    return {
      state,
      step() {},
      Req,
      readout() {
        const R = Req(), I = state.V / R;
        return [
          { label: '等效电阻 R', value: R, unit: 'Ω', digits: 2 },
          { label: '总电流 I = V/R', value: I, unit: 'A', digits: 3 },
          { label: 'R₁ 电流', value: state.mode === 'series' ? I : state.V / state.R1, unit: 'A', digits: 3 },
          { label: 'R₂ 电流', value: state.mode === 'series' ? I : state.V / state.R2, unit: 'A', digits: 3 },
          { label: 'R₁ 电压', value: state.mode === 'series' ? I * state.R1 : state.V, unit: 'V', digits: 2 },
          { label: 'R₂ 电压', value: state.mode === 'series' ? I * state.R2 : state.V, unit: 'V', digits: 2 },
          { label: '总功率', value: state.V * I, unit: 'W', digits: 2 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.V = 9; state.R1 = 10; state.R2 = 20; state.mode = 'series'; },
    };
  },
  relation: {
    xLabel: '电阻 R/Ω', yLabel: '电流 I/A',
    series: (state) => {
      const pts = [];
      const R2 = state.mode === 'series' ? state.R2 : state.R2;
      for (let R = 2; R <= 100; R += 2) {
        const Re = state.mode === 'series' ? R + R2 : (R * R2) / (R + R2);
        pts.push([R, state.V / Re]);
      }
      return [{ label: 'I = V/R', color: '#2563eb', points: pts }];
    },
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = W * 0.15, x1 = W * 0.85, y1 = H * 0.28, y2 = H * 0.74, yc = (y1 + y2) / 2;
    const I = state.V / m.Req();
    const battery = (x) => {
      g.line(x, y1, x, yc - 10, theme.ink, 3);
      g.line(x, yc + 10, x, y2, theme.ink, 3);
      g.line(x - 15, yc - 9, x + 15, yc - 9, theme.red, 4);
      g.line(x - 8, yc + 9, x + 8, yc + 9, theme.ink, 4);
      g.text(`${state.V} V`, x - 22, yc - 22, { align: 'right', size: 12, color: theme.red, weight: '600' });
      g.text('+', x + 20, yc - 9, { size: 12, color: theme.red });
    };
    const resH = (cx, label, R, i) => {
      g.rect(cx - 34, y1 - 13, 68, 26, theme.cool, theme.ink, 3);
      g.text(`${R} Ω`, cx, y1, { align: 'center', baseline: 'middle', size: 11 });
      g.text(label, cx, y1 - 26, { align: 'center', size: 11, color: theme.muted });
      g.text(`${i.toFixed(2)} A`, cx, y1 + 26, { align: 'center', size: 10, color: theme.accent });
    };
    const resV = (cx, label, R, i) => {
      g.rect(cx - 13, yc - 34, 26, 68, theme.cool, theme.ink, 3);
      g.text(`${R} Ω`, cx, yc, { align: 'center', baseline: 'middle', size: 11 });
      g.text(label, cx + 22, yc - 10, { size: 11, color: theme.muted });
      g.text(`${i.toFixed(2)} A`, cx + 22, yc + 12, { size: 10, color: theme.accent });
    };
    const dot = (x, y) => { g.ctx.save(); g.ctx.fillStyle = theme.ink; g.ctx.beginPath(); g.ctx.arc(x, y, 4, 0, Math.PI * 2); g.ctx.fill(); g.ctx.restore(); };

    g.ctx.save(); g.ctx.strokeStyle = theme.ink; g.ctx.lineWidth = 3;
    if (state.mode === 'series') {
      g.line(x1, y1, x0, y1, theme.ink, 3);
      g.line(x1, y1, x1, y2, theme.ink, 3);
      g.line(x0, y2, x1, y2, theme.ink, 3);
      battery(x0);
      const a = (x0 + x1) / 2 - 80, b = (x0 + x1) / 2 + 80;
      resH(a, 'R₁', state.R1, I);
      resH(b, 'R₂', state.R2, I);
      g.text(`I = ${I.toFixed(3)} A　R_eq = ${m.Req().toFixed(2)} Ω`, x1, y1 - 56, { align: 'right', size: 12, color: theme.muted });
    } else {
      const xa = x0 + (x1 - x0) / 2, xb = x1;
      g.line(x0, y1, x1, y1, theme.ink, 3);
      g.line(x0, y2, x1, y2, theme.ink, 3);
      for (const x of [xa, xb]) {
        g.line(x, y1, x, yc - 34, theme.ink, 3);
        g.line(x, yc + 34, x, y2, theme.ink, 3);
        dot(x, y1); dot(x, y2);
      }
      resV(xa, 'R₁', state.R1, state.V / state.R1);
      resV(xb, 'R₂', state.R2, state.V / state.R2);
      battery(x0);
      g.text(`I₁ = ${(state.V / state.R1).toFixed(2)} A`, x0, y2 + 28, { size: 10, color: theme.accent });
      g.text(`I₂ = ${(state.V / state.R2).toFixed(2)} A`, xa + 40, y2 + 28, { size: 10, color: theme.accent });
      g.text(`并联：各支路电压 = ${state.V} V　I = ${I.toFixed(3)} A`, x1, y1 - 56, { align: 'right', size: 12, color: theme.muted });
    }
    g.ctx.restore();
  },
};

/* 7. 气球与静电 */
const balloons = {
  id: 'balloons',
  title: '气球与静电',
  en: 'Balloons and Static Electricity',
  category: '电与磁',
  topics: ['静电', '库仑力', '电荷转移', '感应起电'],
  source: SRC('Java', J + 'balloons'),
  task: '让气球摩擦毛衣带上电荷，观察它与墙壁、另一个气球的吸引或排斥；解释正负电荷的分布。',
  params: [
    { key: 'q', label: '气球电荷', min: -50, max: 50, step: 5, value: 30, unit: ' nC', digits: 0 },
    { key: 'd', label: '两球间距', min: 0.1, max: 0.6, step: 0.02, value: 0.3, unit: ' m', digits: 2 },
    { key: 'q2', label: '第二个气球电荷', min: -50, max: 50, step: 5, value: 30, unit: ' nC', digits: 0 },
  ],
  create(state) {
    return {
      state,
      step() {},
      force() { return K_E * (state.q * 1e-9) * (state.q2 * 1e-9) / (state.d ** 2); },
      readout() {
        const F = this.force();
        return [
          { label: '气球 1 电荷', value: state.q, unit: 'nC', digits: 0 },
          { label: '气球 2 电荷', value: state.q2, unit: 'nC', digits: 0 },
          { label: '间距 d', value: state.d * 100, unit: 'cm', digits: 0 },
          { label: '库仑力 F', value: F * 1e6, unit: 'μN', digits: 2 },
          { label: '相互作用', value: F > 0 ? '排斥' : F < 0 ? '吸引' : '无作用' },
          { label: '墙面对气球', value: '感应出正电荷 → 吸引' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.q = 30; state.d = 0.3; state.q2 = 30; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cy = H * 0.5, cx = W * 0.42;
    const dpx = state.d * 520;
    const b1 = { x: cx - dpx / 2, y: cy }, b2 = { x: cx + dpx / 2, y: cy };
    const balloon = (b, q) => {
      g.ctx.save();
      g.ctx.fillStyle = q >= 0 ? 'rgba(239,68,68,.8)' : 'rgba(59,130,246,.8)';
      g.ctx.beginPath(); g.ctx.ellipse(b.x, b.y, 34, 44, 0, 0, Math.PI * 2); g.ctx.fill();
      g.ctx.strokeStyle = theme.ink; g.ctx.lineWidth = 2; g.ctx.stroke();
      g.ctx.restore();
      g.line(b.x, b.y + 44, b.x + 10, b.y + 78, theme.muted, 1.5);
      for (let i = 0; i < Math.min(10, Math.abs(q) / 5); i++) {
        g.text(q >= 0 ? '+' : '−', b.x - 16 + (i % 5) * 8, b.y - 12 + Math.floor(i / 5) * 16, { size: 11, color: '#fff', weight: '700' });
      }
    };
    balloon(b1, state.q); balloon(b2, state.q2);
    // 墙
    g.rect(W * 0.7, H * 0.18, 16, H * 0.6, '#e2e8f0', theme.muted, 3);
    for (let i = 0; i < 8; i++) g.text('+', W * 0.7 - 16, H * 0.24 + i * 34, { size: 12, color: theme.red });
    g.text('墙', W * 0.7 + 20, H * 0.2, { size: 12, color: theme.muted });
    const F = m.force();
    g.text(`${F > 0 ? '排斥' : '吸引'} F = ${(Math.abs(F) * 1e6).toFixed(1)} μN`, cx, 40, { align: 'center', size: 13, color: theme.muted });
  },
};

/* 8. 法拉第定律（教学版） */
const faradaysLaw = {
  id: 'faradays-law',
  title: '法拉第定律',
  en: "Faraday's Law",
  category: '电与磁',
  topics: ['电磁感应', '磁通量', '感应电动势', '楞次定律'],
  source: SRC('Flash', F + 'faradays-law'),
  task: '移动磁铁穿过线圈，观察感应电流方向；比较磁铁运动快慢与感应电动势大小。',
  params: [
    { key: 'turns', label: '线圈匝数 N', min: 1, max: 50, step: 1, value: 10, digits: 0 },
    { key: 'speed', label: '磁铁速度', min: 0.1, max: 3, step: 0.1, value: 1, unit: ' m/s', digits: 1 },
    { key: 'B', label: '磁铁强度', min: 0.1, max: 1, step: 0.05, value: 0.6, unit: ' T', digits: 2 },
  ],
  plot: { series: [{ key: 'emf', label: 'EMF/V', color: '#dc2626' }], yLabel: 'EMF/V' },
  create(state) {
    let x = -0.5, t = 0, emf = 0;
    return {
      state,
      step(dt) {
        x += state.speed * dt * 0.4;
        if (x > 0.5) x = -0.5;
        t += dt;
        // 磁通近似：Φ = B·A·exp(-(x/w)²)
        const w = 0.12, A = 0.008;
        const dPhi = state.B * A * (-2 * x / (w * w)) * Math.exp(-((x / w) ** 2)) * state.speed * 0.4;
        emf = -state.turns * dPhi;
        this.x = x; this.emf = emf;
      },
      readout() {
        return [
          { label: '磁铁位置 x', value: x, unit: 'm', digits: 2 },
          { label: '磁通量 Φ', value: state.B * 0.008 * Math.exp(-((x / 0.12) ** 2)) * 1000, unit: 'mWb', digits: 2 },
          { label: '感应电动势 ε', value: emf, unit: 'V', digits: 3 },
          { label: '线圈匝数 N', value: state.turns, digits: 0 },
          { label: '磁铁速度', value: state.speed, unit: 'm/s', digits: 1 },
          { label: '楞次定律', value: emf > 0 ? '阻碍磁通增加' : emf < 0 ? '阻碍磁通减少' : '无感应' },
        ];
      },
      sample() { return { emf }; },
      getState() { return { x, t }; },
      setState(s) { if (s) { x = s.x ?? -0.5; t = s.t ?? 0; } },
      reset() { x = -0.5; t = 0; emf = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cy = H * 0.5, cx = W / 2;
    // 线圈
    for (let i = 0; i < 6; i++) {
      g.ctx.save(); g.ctx.strokeStyle = theme.amber; g.ctx.lineWidth = 3;
      g.ctx.beginPath(); g.ctx.ellipse(cx, cy, 26 + i * 2, 70, 0, 0, Math.PI * 2); g.ctx.stroke(); g.ctx.restore();
    }
    const mx = cx + m.x * (W * 0.5);
    g.rect(mx - 34, cy - 18, 68, 36, theme.red, theme.ink, 4);
    g.text('N', mx - 20, cy + 5, { size: 14, color: '#fff', weight: '700' });
    g.text('S', mx + 14, cy + 5, { size: 14, color: '#fff', weight: '700' });
    g.text(`ε = ${m.emf.toFixed(2)} V`, 24, 30, { size: 14, color: theme.red, weight: '600' });
    g.text(`Φ = ${(state.B * 0.008 * Math.exp(-((m.x / 0.12) ** 2)) * 1000).toFixed(1)} mWb`, 24, 52, { size: 12, color: theme.muted });
  },
};

/* 9. 法拉第电磁实验室 */
const faraday = {
  id: 'faraday',
  title: '法拉第电磁实验室',
  en: "Faraday's Electromagnetic Lab",
  category: '电与磁',
  topics: ['电磁感应', '发电机', '交流电', '磁通变化'],
  source: SRC('Java', J + 'faraday'),
  task: '转动线圈或移动磁铁，观察检流计指针摆动；说明为什么线圈每转半圈电流方向改变一次。',
  params: [
    { key: 'rpm', label: '线圈转速', min: 0, max: 300, step: 10, value: 120, unit: ' rpm', digits: 0 },
    { key: 'turns', label: '匝数 N', min: 5, max: 100, step: 5, value: 40, digits: 0 },
    { key: 'B', label: '磁场 B', min: 0.1, max: 1.5, step: 0.1, value: 0.8, unit: ' T', digits: 1 },
  ],
  plot: { series: [{ key: 'emf', label: 'EMF/V', color: '#dc2626' }], yLabel: 'EMF/V' },
  create(state) {
    let th = 0, t = 0;
    return {
      state,
      step(dt) {
        th += (state.rpm / 60) * 2 * Math.PI * dt;
        t += dt;
        this.th = th; this.t = t;
      },
      emf() {
        const w = (state.rpm / 60) * 2 * Math.PI;
        const A = 0.004;
        return state.turns * state.B * A * w * Math.sin(th);
      },
      readout() {
        const e = this.emf();
        const f = state.rpm / 60;
        return [
          { label: '感应电动势 ε', value: e, unit: 'V', digits: 3 },
          { label: '峰值 ε₀ = NBAω', value: state.turns * state.B * 0.004 * (state.rpm / 60) * 2 * Math.PI, unit: 'V', digits: 3 },
          { label: '转动频率', value: f, unit: 'Hz', digits: 2 },
          { label: '电流方向', value: e > 0 ? '正向' : e < 0 ? '反向' : '零' },
          { label: '有效值 ε_rms', value: Math.abs(state.turns * state.B * 0.004 * (state.rpm / 60) * 2 * Math.PI) / Math.SQRT2, unit: 'V', digits: 3 },
        ];
      },
      sample() { return { emf: this.emf() }; },
      getState() { return { th, t }; },
      setState(s) { if (s) { th = s.th ?? 0; t = s.t ?? 0; } },
      reset() { th = 0; t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.4, cy = H * 0.5;
    g.rect(cx - 120, cy - 80, 240, 160, null, theme.grid, 6);
    g.ctx.save(); g.ctx.translate(cx, cy);
    const scale = Math.abs(Math.cos(m.th)) * 0.8 + 0.2;
    g.ctx.scale(scale, 1);
    g.ctx.strokeStyle = theme.amber; g.ctx.lineWidth = 3;
    g.ctx.beginPath(); g.ctx.rect(-70, -54, 140, 108); g.ctx.stroke();
    g.ctx.restore();
    g.text('线圈在磁场中转动', cx, cy + 110, { align: 'center', size: 12, color: theme.muted });
    // 检流计
    const gx = W * 0.78, gy = H * 0.42;
    g.circle(gx, gy, 54, '#fff', theme.ink);
    const ang = clamp(m.emf() * 1.2, -1.2, 1.2);
    g.line(gx, gy + 34, gx + Math.sin(ang) * 44, gy + 34 - Math.cos(ang) * 44, theme.red, 3);
    g.text('检流计', gx, gy + 78, { align: 'center', size: 12, color: theme.muted });
    g.text(`${(m.emf() * 1000).toFixed(0)} mA`, gx, gy + 98, { align: 'center', size: 12, color: theme.red });
  },
};

/* 10. 电场中的电荷 */
const efield = {
  id: 'efield',
  title: '电场中的电荷',
  en: 'Electric Field of Dreams',
  category: '电与磁',
  topics: ['电场', '电场强度', '电势', '叠加原理'],
  source: SRC('Java', J + 'efield'),
  task: '移动电荷并改变电性，观察电场矢量与等势线；说明电场方向与正电荷受力方向的关系。',
  params: [
    { key: 'q1', label: '电荷 1', min: -10, max: 10, step: 1, value: 5, unit: ' nC', digits: 0 },
    { key: 'q2', label: '电荷 2', min: -10, max: 10, step: 1, value: -5, unit: ' nC', digits: 0 },
    { key: 'sep', label: '间距', min: 0.05, max: 0.3, step: 0.01, value: 0.15, unit: ' m', digits: 2 },
  ],
  create(state) {
    let probe = { x: 0.5, y: 0.25 };
    const charges = () => [
      { x: 0.5 - state.sep * 1.1, y: 0.5, q: state.q1 * 1e-9 },
      { x: 0.5 + state.sep * 1.1, y: 0.5, q: state.q2 * 1e-9 },
    ];
    return {
      state, probe,
      charges,
      step() {},
      hitTest(px, py, W, H) { return Math.hypot(px - probe.x * W, py - probe.y * H) < 24 ? 'probe' : null; },
      onPointerDown() {},
      onPointerMove(id, px, py, st, W, H) { probe = { x: clamp(px / W, 0.05, 0.95), y: clamp(py / H, 0.05, 0.95) }; this.probe = probe; },
      onPointerUp() {},
      readout() {
        const E = fieldAt(charges(), probe.x, probe.y);
        const V = charges().reduce((s, c) => s + K_E * c.q / Math.hypot(probe.x - c.x, probe.y - c.y), 0);
        return [
          { label: '电场强度 |E|', value: E.mag, unit: 'V/m', digits: 1 },
          { label: 'E 方向', value: Math.atan2(E.ey, E.ex) * RAD, unit: '°', digits: 1 },
          { label: '电势 V', value: V, unit: 'V', digits: 1 },
          { label: '电荷 1', value: state.q1, unit: 'nC', digits: 0 },
          { label: '电荷 2', value: state.q2, unit: 'nC', digits: 0 },
          { label: '电势能 qV（1nC）', value: V * 1e-9 * 1e9, unit: 'nJ', digits: 2 },
        ];
      },
      getState() { return { probe }; },
      setState(s) { if (s?.probe) probe = s.probe; },
      reset() { probe = { x: 0.5, y: 0.25 }; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const ch = m.charges().map(c => ({ ...c, x: c.x * W, y: c.y * H }));
    // 电场矢量网格
    for (let x = 40; x < W - 40; x += 46) {
      for (let y = 40; y < H - 40; y += 46) {
        const E = fieldAt(ch, x, y);
        const len = clamp(Math.log10(1 + E.mag) * 8, 4, 18);
        g.arrow(x, y, x + (E.ex / E.mag) * len, y + (E.ey / E.mag) * len, 'rgba(148,163,184,.8)', 1, 4);
      }
    }
    for (const c of ch) {
      g.circle(c.x, c.y, 16, c.q > 0 ? theme.red : theme.accent, theme.ink);
      g.text(c.q > 0 ? '+' : '−', c.x, c.y, { align: 'center', baseline: 'middle', size: 18, color: '#fff', weight: '700' });
    }
    const px = m.probe.x * W, py = m.probe.y * H;
    const E = fieldAt(ch, px, py);
    g.circle(px, py, 6, theme.ink);
    g.arrow(px, py, px + (E.ex / E.mag) * 60, py + (E.ey / E.mag) * 60, theme.green, 3, 10);
    g.text('E', px + (E.ex / E.mag) * 60 + 4, py + (E.ey / E.mag) * 60, { size: 12, color: theme.green, weight: '600' });
    g.text('拖动测点', px + 12, py + 22, { size: 11, color: theme.muted });
  },
};

/* 11. 电场曲棍球 */
const electricHockey = {
  id: 'electric-hockey',
  title: '电场曲棍球',
  en: 'Electric Field Hockey',
  category: '电与磁',
  topics: ['库仑力', '电场力', '运动轨迹', '势能'],
  source: SRC('Java', J + 'electric-hockey'),
  task: '放置正负电荷，把冰球推入球门；解释为什么同号电荷排斥、异号电荷吸引会改变轨迹。',
  params: [
    { key: 'q', label: '冰球电荷', min: -5, max: 5, step: 1, value: 1, unit: ' nC', digits: 0 },
    { key: 'q1', label: '固定电荷 1', min: -10, max: 10, step: 1, value: 5, unit: ' nC', digits: 0 },
    { key: 'v0', label: '初速度', min: 0, max: 3, step: 0.1, value: 1.6, unit: ' m/s', digits: 1 },
  ],
  create(state) {
    let x = 0.12, y = 0.5, vx = 0, vy = 0, trail = [], score = 0;
    const goal = { x: 0.9, y0: 0.42, y1: 0.58 };
    const reset = () => { x = 0.12; y = 0.5; vx = state.v0; vy = 0; trail = []; score = 0; };
    reset();
    return {
      state,
      step(dt) {
        const ch = [
          { x: 0.5, y: 0.3, q: state.q1 * 1e-9 },
          { x: 0.62, y: 0.72, q: -state.q1 * 0.8 * 1e-9 },
        ];
        const F = fieldAt(ch, x, y);
        const qp = state.q * 1e-9;
        vx += (qp * F.ex / 1e-6) * dt * 0.02;
        vy += (qp * F.ey / 1e-6) * dt * 0.02;
        x += vx * dt * 0.35; y += vy * dt * 0.35;
        if (y < 0.06 || y > 0.94) vy = -vy * 0.8;
        if (x < 0.06) { x = 0.06; vx = Math.abs(vx); }
        if (x > 0.94) { x = 0.94; vx = -Math.abs(vx); }
        if (x > goal.x && y > goal.y0 && y < goal.y1) { score++; reset(); }
        trail.push([x, y]); if (trail.length > 400) trail.shift();
        this.x = x; this.y = y; this.vx = vx; this.vy = vy;
      },
      readout() {
        return [
          { label: '冰球位置 x', value: x * 100, unit: '%', digits: 1 },
          { label: '冰球位置 y', value: y * 100, unit: '%', digits: 1 },
          { label: '速度', value: Math.hypot(vx, vy) * 100, unit: 'cm/s', digits: 1 },
          { label: '进球数', value: score, digits: 0 },
          { label: '冰球电荷', value: state.q, unit: 'nC', digits: 0 },
        ];
      },
      getState() { return { x, y, vx, vy, score }; },
      setState(s) { if (s) { x = s.x ?? x; y = s.y ?? y; vx = s.vx ?? vx; vy = s.vy ?? vy; score = s.score ?? 0; } },
      reset,
      trailRef: () => trail,
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    g.rect(20, 20, W - 40, H - 40, '#f8fafc', theme.grid, 8);
    const goal = { x: 0.9 * W, y0: 0.42 * H, y1: 0.58 * H };
    g.rect(goal.x, goal.y0, 16, goal.y1 - goal.y0, 'rgba(5,150,105,.35)', theme.green, 3);
    g.text('球门', goal.x - 60, (goal.y0 + goal.y1) / 2, { size: 12, color: theme.green });
    for (const [cx, cy, q] of [[0.5, 0.3, state.q1], [0.62, 0.72, -state.q1 * 0.8]]) {
      g.circle(cx * W, cy * H, 14, q > 0 ? theme.red : theme.accent, theme.ink);
      g.text(q > 0 ? '+' : '−', cx * W, cy * H, { align: 'center', baseline: 'middle', size: 16, color: '#fff', weight: '700' });
    }
    const trail = m.trailRef();
    if (trail.length > 1) {
      g.ctx.save(); g.ctx.strokeStyle = 'rgba(37,99,235,.4)'; g.ctx.lineWidth = 1.6; g.ctx.beginPath();
      trail.forEach((p, i) => { i ? g.ctx.lineTo(p[0] * W, p[1] * H) : g.ctx.moveTo(p[0] * W, p[1] * H); });
      g.ctx.stroke(); g.ctx.restore();
    }
    g.circle(m.x * W, m.y * H, 9, theme.violet, theme.ink);
  },
};

/* 12. 电容器实验室 */
const capacitorLab = {
  id: 'capacitor-lab',
  title: '电容器实验室',
  en: 'Capacitor Lab',
  category: '电与磁',
  topics: ['电容', '介电常数', '储能', '电场强度'],
  source: SRC('Java', J + 'capacitor-lab'),
  task: '改变极板面积、间距与介电材料，观察电容与储能变化；验证 C = ε₀ε_rA/d。',
  params: [
    { key: 'area', label: '极板面积 A', min: 0.01, max: 0.5, step: 0.01, value: 0.2, unit: ' m²', digits: 2 },
    { key: 'd', label: '极板间距 d', min: 0.001, max: 0.02, step: 0.001, value: 0.005, unit: ' m', digits: 3 },
    { key: 'er', label: '相对介电常数 ε_r', min: 1, max: 6, step: 0.1, value: 1, digits: 1 },
    { key: 'V', label: '电压 V', min: 0, max: 500, step: 10, value: 200, unit: ' V', digits: 0 },
  ],
  create(state) {
    const C = () => EPS0 * state.er * state.area / state.d;
    return {
      state,
      step() {},
      capacitance: C,
      readout() {
        const c = C();
        return [
          { label: '电容 C', value: c * 1e12, unit: 'pF', digits: 2 },
          { label: '电荷量 Q = CV', value: c * state.V * 1e9, unit: 'nC', digits: 2 },
          { label: '储能 U = ½CV²', value: 0.5 * c * state.V ** 2 * 1e6, unit: 'μJ', digits: 3 },
          { label: '电场强度 E = V/d', value: state.V / state.d / 1000, unit: 'kV/m', digits: 1 },
          { label: '介电常数 ε_r', value: state.er, unit: '', digits: 1 },
          { label: '面积加倍后 C', value: c * 2 * 1e12, unit: 'pF', digits: 2 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.area = 0.2; state.d = 0.005; state.er = 1; state.V = 200; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H * 0.5;
    const gap = 20 + (state.d / 0.02) * 110;
    const w = 120 + (state.area / 0.5) * 300;
    g.rect(cx - w / 2, cy - gap / 2 - 10, w, 10, '#94a3b8', theme.ink, 3);
    g.rect(cx - w / 2, cy + gap / 2, w, 10, '#94a3b8', theme.ink, 3);
    g.rect(cx - w / 2, cy - gap / 2, w, gap, `rgba(59,130,246,${0.05 + (state.er - 1) * 0.06})`, null, 2);
    for (let i = 0; i < 12; i++) {
      g.text('+', cx - w / 2 + 14 + i * (w - 20) / 11, cy - gap / 2 - 16, { size: 12, color: theme.red });
      g.text('−', cx - w / 2 + 14 + i * (w - 20) / 11, cy + gap / 2 + 30, { size: 12, color: theme.accent });
    }
    for (let i = 0; i < 5; i++) g.arrow(cx - w / 2 + 30 + i * (w - 60) / 4, cy - gap / 2 + 4, cx - w / 2 + 30 + i * (w - 60) / 4, cy + gap / 2 - 4, 'rgba(37,99,235,.45)', 1.5, 6);
    g.text(`C = ${(m.capacitance() * 1e12).toFixed(1)} pF`, 24, 30, { size: 14, color: theme.accent, weight: '600' });
  },
};

/* 13. 电池与电阻电路 */
const batteryResistor = {
  id: 'battery-resistor-circuit',
  title: '电池与电阻电路',
  en: 'Battery-Resistor Circuit',
  category: '电与磁',
  topics: ['欧姆定律', '内阻', '功率', '焦耳热'],
  source: SRC('Java', J + 'battery-resistor-circuit'),
  task: '改变电池电压与电阻，观察电流与电阻发热；说明为什么电阻会变热。',
  params: [
    { key: 'emf', label: '电池电动势', min: 1.5, max: 12, step: 0.5, value: 9, unit: ' V', digits: 1 },
    { key: 'r', label: '内阻 r', min: 0.1, max: 5, step: 0.1, value: 0.5, unit: ' Ω', digits: 1 },
    { key: 'R', label: '外电阻 R', min: 1, max: 50, step: 1, value: 10, unit: ' Ω', digits: 0 },
  ],
  plot: { series: [{ key: 'P', label: 'P/W', color: '#dc2626' }], yLabel: 'P/W' },
  create(state) {
    let t = 0;
    return {
      state,
      step(dt) { t += dt; this.t = t; },
      I() { return state.emf / (state.R + state.r); },
      readout() {
        const I = this.I();
        return [
          { label: '电流 I = ε/(R+r)', value: I, unit: 'A', digits: 3 },
          { label: '端电压 U = ε - Ir', value: state.emf - I * state.r, unit: 'V', digits: 3 },
          { label: '外电阻功率', value: I * I * state.R, unit: 'W', digits: 2 },
          { label: '内阻损耗', value: I * I * state.r, unit: 'W', digits: 2 },
          { label: '总功率', value: state.emf * I, unit: 'W', digits: 2 },
          { label: '效率', value: (state.R / (state.R + state.r)) * 100, unit: '%', digits: 1 },
        ];
      },
      sample() { return { P: this.I() ** 2 * state.R }; },
      getState() { return { t }; },
      setState(s) { if (s) t = s.t ?? 0; },
      reset() { t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = W * 0.2, x1 = W * 0.8, y = H * 0.5;
    g.ctx.save(); g.ctx.strokeStyle = theme.ink; g.ctx.lineWidth = 3; g.ctx.strokeRect(x0, y - 70, x1 - x0, 140); g.ctx.restore();
    g.line(x0 - 12, y - 30, x0 + 12, y - 30, theme.red, 3);
    g.line(x0 - 6, y - 18, x0 + 6, y - 18, theme.muted, 3);
    g.text(`ε = ${state.emf} V`, x0 - 24, y - 44, { size: 12, color: theme.red });
    const heat = clamp(m.I() * m.I() * state.R / 20, 0, 1);
    g.rect((x0 + x1) / 2 - 40, y - 84, 80, 28, `rgba(${180 + 60 * heat},${120 - 60 * heat},60,1)`, theme.ink, 5);
    g.text(`${state.R} Ω`, (x0 + x1) / 2, y - 70, { align: 'center', baseline: 'middle', size: 12, color: '#fff' });
    g.arrow(x0 + 40, y + 50, x0 + 140, y + 50, theme.accent, 2.5, 9);
    g.text(`I = ${m.I().toFixed(2)} A`, x0 + 40, y + 36, { size: 12, color: theme.accent });
    if (heat > 0.3) g.text('电阻发热', (x0 + x1) / 2 + 50, y - 76, { size: 12, color: theme.red });
  },
};

/* 14. 电池电压 */
const batteryVoltage = {
  id: 'battery-voltage',
  title: '电池电压',
  en: 'Battery Voltage',
  category: '电与磁',
  topics: ['电动势', '端电压', '内阻', '伏安特性'],
  source: SRC('Java', J + 'battery-voltage'),
  task: '改变负载电阻，测量端电压与电流，画出电池的伏安特性；说明端电压为什么随电流增大而下降。',
  params: [
    { key: 'emf', label: '电动势 ε', min: 1.5, max: 12, step: 0.5, value: 6, unit: ' V', digits: 1 },
    { key: 'r', label: '内阻 r', min: 0.1, max: 5, step: 0.1, value: 1, unit: ' Ω', digits: 1 },
    { key: 'Rl', label: '负载电阻', min: 0.5, max: 30, step: 0.5, value: 5, unit: ' Ω', digits: 1 },
  ],
  create(state) {
    return {
      state,
      step() {},
      readout() {
        const I = state.emf / (state.Rl + state.r);
        return [
          { label: '电流 I', value: I, unit: 'A', digits: 3 },
          { label: '端电压 U', value: I * state.Rl, unit: 'V', digits: 3 },
          { label: '内阻压降 Ir', value: I * state.r, unit: 'V', digits: 3 },
          { label: '短路电流 ε/r', value: state.emf / state.r, unit: 'A', digits: 2 },
          { label: '负载功率', value: I * I * state.Rl, unit: 'W', digits: 2 },
          { label: '最大输出功率条件', value: 'R = r' },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.emf = 6; state.r = 1; state.Rl = 5; },
    };
  },
  relation: {
    xLabel: '电流 I/A', yLabel: '端电压 U/V',
    series: (state) => {
      const pts = [];
      for (let R = 0.5; R <= 30; R += 0.5) {
        const I = state.emf / (R + state.r);
        pts.push([I, I * R]);
      }
      return [{ label: 'U = ε - Ir', color: '#2563eb', points: pts }];
    },
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = W * 0.3, y0 = H * 0.3, w = W * 0.4, h = H * 0.36;
    g.ctx.save(); g.ctx.strokeStyle = theme.ink; g.ctx.lineWidth = 3; g.ctx.strokeRect(x0, y0, w, h); g.ctx.restore();
    g.rect(x0 - 20, y0 + h * 0.3, 40, h * 0.4, theme.grid, theme.ink, 4);
    g.text('电池', x0 - 20, y0 + h + 26, { size: 12, color: theme.muted });
    g.rect(x0 + w - 34, y0 + h * 0.2, 68, 26, theme.cool, theme.ink, 4);
    g.text(`${state.Rl} Ω`, x0 + w, y0 + h * 0.2 + 13, { align: 'center', baseline: 'middle', size: 12 });
    const I = state.emf / (state.Rl + state.r);
    g.text(`U = ${(I * state.Rl).toFixed(2)} V`, W / 2, y0 - 26, { align: 'center', size: 14, color: theme.red, weight: '600' });
    g.text(`I = ${I.toFixed(2)} A`, W / 2, y0 + h + 34, { align: 'center', size: 13, color: theme.accent });
  },
};

/* 15 & 16. 电荷与电场（Scala / Flash 两个来源版本） */
function makeChargesAndFields(id, title, en, platform, path, variant) {
  return {
    id, title, en, category: '电与磁',
    topics: ['电场', '等势线', '电场线', '电势'],
    source: SRC(platform, path),
    task: '放置若干正负电荷，观察电场线与等势线；用叠加原理解释测点的电场与电势。',
    params: [
      { key: 'q1', label: '电荷 A', min: -10, max: 10, step: 1, value: 6, unit: ' nC', digits: 0 },
      { key: 'q2', label: '电荷 B', min: -10, max: 10, step: 1, value: -6, unit: ' nC', digits: 0 },
      { key: 'q3', label: '电荷 C', min: -10, max: 10, step: 1, value: variant === 2 ? 4 : 0, unit: ' nC', digits: 0 },
      { key: 'a', label: '电荷间距', min: 0.06, max: 0.3, step: 0.01, value: 0.14, unit: ' m', digits: 2 },
      { key: 'showPotential', label: '显示等势线', kind: 'toggle', value: true },
    ],
    create(state) {
      let probe = { x: 0.5, y: 0.24 };
      const charges = () => {
        const out = [
          { x: 0.5 - state.a * 1.2, y: 0.52, q: state.q1 * 1e-9 },
          { x: 0.5 + state.a * 1.2, y: 0.52, q: state.q2 * 1e-9 },
        ];
        if (state.q3) out.push({ x: 0.5, y: 0.52 - state.a * 1.6, q: state.q3 * 1e-9 });
        return out;
      };
      return {
        state, probe, charges,
        step() {},
        hitTest(px, py, W, H) { return Math.hypot(px - probe.x * W, py - probe.y * H) < 26 ? 'probe' : null; },
        onPointerDown() {},
        onPointerMove(i, px, py, st, W, H) { probe = { x: clamp(px / W, 0.05, 0.95), y: clamp(py / H, 0.05, 0.95) }; this.probe = probe; },
        onPointerUp() {},
        readout() {
          const ch = charges();
          const E = fieldAt(ch, probe.x, probe.y);
          const V = ch.reduce((s, c) => s + K_E * c.q / Math.hypot(probe.x - c.x, probe.y - c.y), 0);
          return [
            { label: '测点电场 |E|', value: E.mag, unit: 'V/m', digits: 1 },
            { label: '电场方向', value: Math.atan2(E.ey, E.ex) * RAD, unit: '°', digits: 1 },
            { label: '测点电势 V', value: V, unit: 'V', digits: 1 },
            { label: '电荷个数', value: ch.length, digits: 0 },
            { label: '净电荷', value: ch.reduce((s, c) => s + c.q, 0) * 1e9, unit: 'nC', digits: 0 },
          ];
        },
        getState() { return { probe }; },
        setState(s) { if (s?.probe) probe = s.probe; },
        reset() { probe = { x: 0.5, y: 0.24 }; },
      };
    },
    draw(g, m, state) {
      const { W, H, theme } = g;
      const ch = m.charges().map(c => ({ ...c, x: c.x * W, y: c.y * H }));
      if (state.showPotential) {
        for (let i = 0; i < 7; i++) {
          const r = 30 + i * 34;
          for (const c of ch) g.circle(c.x, c.y, r, null, 'rgba(148,163,184,.25)');
        }
      }
      for (let x = 45; x < W - 45; x += 44) {
        for (let y = 45; y < H - 45; y += 44) {
          const E = fieldAt(ch, x, y);
          if (E.mag < 1e-9) continue;
          const len = clamp(Math.log10(1 + E.mag) * 7, 4, 16);
          g.arrow(x, y, x + E.ex / E.mag * len, y + E.ey / E.mag * len, 'rgba(100,116,139,.75)', 1, 4);
        }
      }
      for (const c of ch) {
        g.circle(c.x, c.y, 15, c.q > 0 ? theme.red : theme.accent, theme.ink);
        g.text(c.q > 0 ? '+' : '−', c.x, c.y, { align: 'center', baseline: 'middle', size: 16, color: '#fff', weight: '700' });
      }
      const px = m.probe.x * W, py = m.probe.y * H;
      const E = fieldAt(ch, px, py);
      g.circle(px, py, 6, theme.ink);
      if (E.mag > 1e-9) g.arrow(px, py, px + E.ex / E.mag * 54, py + E.ey / E.mag * 54, theme.green, 2.5, 9);
      g.text('可拖动测点', px + 10, py + 20, { size: 11, color: theme.muted });
    },
  };
}

/* 17. 电路中的信号 */
const signalCircuit = {
  id: 'signal-circuit',
  title: '电路中的信号',
  en: 'Signal Circuit',
  category: '电与磁',
  topics: ['RC 电路', '时间常数', '充电过程', '电流与电压'],
  source: SRC('Java', J + 'signal-circuit'),
  task: '闭合开关，观察灯泡亮度与电容电压如何随时间变化；比较时间常数 τ = RC 与实际曲线。',
  params: [
    { key: 'V', label: '电源电压', min: 1.5, max: 12, step: 0.5, value: 6, unit: ' V', digits: 1 },
    { key: 'R', label: '电阻 R', min: 50, max: 500, step: 10, value: 200, unit: ' Ω', digits: 0 },
    { key: 'C', label: '电容 C', min: 500, max: 5000, step: 100, value: 2000, unit: ' μF', digits: 0 },
    { key: 'switch', label: '开关', kind: 'toggle', value: false },
  ],
  plot: { series: [{ key: 'vc', label: 'U_C/V', color: '#2563eb' }, { key: 'ima', label: 'I/mA', color: '#dc2626' }], yLabel: 'U / I' },
  create(state) {
    let uc = 0, t = 0, wasOn = false;
    const calc = () => {
      const tau = state.R * state.C * 1e-6;
      const i = state.switch ? Math.max(0, (state.V - uc) / state.R) : 0;
      return { tau, i };
    };
    return {
      state,
      step(dt) {
        const on = !!state.switch;
        if (on && !wasOn) { t = 0; this.plotReset = true; }
        wasOn = on;
        if (!on) { this.i = 0; this.uc = uc; return; }
        const { i } = calc();
        uc = Math.min(state.V, uc + (i / (state.C * 1e-6)) * dt);
        t += dt;
        this.uc = uc; this.i = i; this.t = t;
      },
      readout() {
        const { tau, i } = calc();
        const ratio = uc / state.V;
        const status = !state.switch ? '开关断开 · 电容保持' : ratio > 0.99 ? '已充满' : '充电中';
        return [
          { label: '电容电压 U_C', value: uc, unit: 'V', digits: 3 },
          { label: '充电电流 I', value: i * 1000, unit: 'mA', digits: 2 },
          { label: '时间常数 τ = RC', value: tau, unit: 's', digits: 3 },
          { label: '已充电比例', value: ratio * 100, unit: '%', digits: 1 },
          { label: '电阻功率', value: i * i * state.R * 1000, unit: 'mW', digits: 3 },
          { label: '状态', value: status },
        ];
      },
      sample() { if (!state.switch) return null; const { i } = calc(); return { vc: uc, ima: i * 1000 }; },
      getState() { return { uc, t, switch: !!state.switch }; },
      setState(s) { if (s) { uc = s.uc ?? 0; t = s.t ?? 0; if (typeof s.switch === 'boolean') state.switch = s.switch; } },
      reset() { uc = 0; t = 0; wasOn = false; state.switch = false; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = W * 0.15, x1 = W * 0.85, y1 = H * 0.22, y2 = H * 0.84;
    const cx = (x0 + x1) / 2;
    g.ctx.save(); g.ctx.strokeStyle = theme.ink; g.ctx.lineWidth = 3;
    g.ctx.beginPath();
    g.ctx.moveTo(x0, y2); g.ctx.lineTo(x0, y1); g.ctx.lineTo(x1, y1); g.ctx.lineTo(x1, y2); g.ctx.lineTo(x0, y2);
    g.ctx.stroke(); g.ctx.restore();

    // 电池（左支路）
    const by = (y1 + y2) / 2;
    g.line(x0 - 16, by - 10, x0 + 16, by - 10, theme.red, 4);
    g.line(x0 - 9, by + 6, x0 + 9, by + 6, theme.ink, 4);
    g.text(`${state.V} V`, x0 - 26, by - 20, { size: 12, color: theme.red, align: 'right' });
    g.text('电源', x0 - 26, by + 4, { size: 11, color: theme.muted, align: 'right' });

    // 灯泡（上支路中央）
    const { i } = (() => { const tau = state.R * state.C * 1e-6; return { tau, i: state.switch ? Math.max(0, (state.V - (m.uc ?? 0)) / state.R) : 0 }; })();
    const bright = clamp(i / (state.V / state.R), 0, 1);
    if (bright > 0.03) { g.circle(cx, y1, 40, `rgba(251,191,36,${0.10 + bright * 0.22})`); }
    g.circle(cx, y1, 24, bright > 0.03 ? `rgba(251,191,36,${0.25 + bright * 0.75})` : '#f1f5f9', theme.ink);
    for (let k = 0; k < 8; k++) {
      const a = (k / 8) * Math.PI * 2;
      const r1 = 30, r2 = 30 + 10 * bright;
      g.line(cx + Math.cos(a) * r1, y1 + Math.sin(a) * r1, cx + Math.cos(a) * r2, y1 + Math.sin(a) * r2, `rgba(245,158,11,${0.25 + bright * 0.6})`, 2);
    }
    g.text('灯泡', cx, y1 - 34, { size: 12, color: theme.muted, align: 'center' });

    // 开关（上支路左侧）
    const sx = cx - 150, sy = y1;
    g.circle(sx - 22, sy, 3.5, theme.ink);
    g.circle(sx + 22, sy, 3.5, theme.ink);
    if (state.switch) g.line(sx - 22, sy, sx + 22, sy, theme.green, 4);
    else g.line(sx - 22, sy, sx + 16, sy - 22, theme.ink, 3);
    g.text(state.switch ? '开关闭合' : '开关断开', sx, sy - 28, { size: 11, color: state.switch ? theme.green : theme.muted, align: 'center' });

    // 电阻（上支路右侧）
    const rx = cx + 150;
    g.rect(rx - 26, y1 - 11, 52, 22, '#fff', theme.ink, 3);
    g.text(`${state.R} Ω`, rx, y1 - 24, { size: 11, color: theme.muted, align: 'center' });

    // 电容（右支路）
    const cy = (y1 + y2) / 2;
    g.line(x1 - 26, cy - 9, x1 + 26, cy - 9, theme.ink, 5);
    g.line(x1 - 26, cy + 9, x1 + 26, cy + 9, theme.ink, 5);
    g.text(`${state.C} μF`, x1 + 34, cy + 4, { size: 11, color: theme.muted });

    // 电流方向：沿回路运动的圆点，速度与电流成正比
    if (bright > 0.02) {
      const w = x1 - x0, h = y2 - y1, P = 2 * (w + h);
      const s0 = ((m.t ?? 0) * (0.25 + bright * 0.75) * P * 0.35) % P;
      for (let d = 0; d < 10; d++) {
        let s = (s0 + (d * P) / 10) % P;
        let px, py;
        if (s < w) { px = x0 + s; py = y2; }
        else if (s < w + h) { px = x1; py = y2 - (s - w); }
        else if (s < 2 * w + h) { px = x1 - (s - w - h); py = y1; }
        else { px = x0; py = y1 + (s - 2 * w - h); }
        g.circle(px, py, 3.5, `rgba(37,99,235,${0.35 + bright * 0.55})`);
      }
    }

    g.text(`U_C = ${(m.uc ?? 0).toFixed(2)} V   I = ${(i * 1000).toFixed(2)} mA   τ = ${(state.R * state.C * 1e-6).toFixed(3)} s`, W - 18, 30, { align: 'right', size: 14, color: theme.accent, weight: '600' });
  },
};

/* 18. 电路搭建实验室 */
const circuitKit = {
  id: 'circuit-construction-kit',
  title: '电路搭建实验室',
  en: 'Circuit Construction Kit',
  category: '电与磁',
  topics: ['串联', '并联', '基尔霍夫定律', '等效电阻'],
  source: SRC('Java', J + 'circuit-construction-kit'),
  task: '把三个电阻接成不同组合，测量总电流与各支路电流；用基尔霍夫定律核对结果。',
  params: [
    { key: 'V', label: '电源电压', min: 1, max: 24, step: 1, value: 12, unit: ' V', digits: 0 },
    { key: 'R1', label: 'R₁', min: 1, max: 100, step: 1, value: 10, unit: ' Ω', digits: 0 },
    { key: 'R2', label: 'R₂', min: 1, max: 100, step: 1, value: 20, unit: ' Ω', digits: 0 },
    { key: 'R3', label: 'R₃', min: 1, max: 100, step: 1, value: 30, unit: ' Ω', digits: 0 },
    { key: 'topo', label: '拓扑', kind: 'select', value: 'series', options: [['series', '三电阻串联'], ['parallel', '三电阻并联'], ['mixed', 'R₁ 串 (R₂∥R₃)']] },
  ],
  create(state) {
    const Req = () => {
      const { R1, R2, R3, topo } = state;
      if (topo === 'series') return R1 + R2 + R3;
      if (topo === 'parallel') return 1 / (1 / R1 + 1 / R2 + 1 / R3);
      return R1 + 1 / (1 / R2 + 1 / R3);
    };
    /** 各支路电流：串联共用 I；并联按 V/R 分配；混联 R₁ 走干路，R₂/R₃ 按阻值反比分流 */
    const branchCurrents = () => {
      const I = state.V / Req();
      if (state.topo === 'series') return { I, i1: I, i2: I, i3: I };
      if (state.topo === 'parallel') return { I, i1: state.V / state.R1, i2: state.V / state.R2, i3: state.V / state.R3 };
      const i2 = I * state.R3 / (state.R2 + state.R3);
      return { I, i1: I, i2, i3: I - i2 };
    };
    return {
      state,
      step() {},
      Req,
      branchCurrents,
      readout() {
        const R = Req(), { I, i1, i2, i3 } = branchCurrents();
        const r3 = (v) => ({ value: v, unit: 'A', digits: 3 });
        const kcl = state.topo === 'series' ? I : state.topo === 'parallel' ? i1 + i2 + i3 : i1;
        return [
          { label: '等效电阻', value: R, unit: 'Ω', digits: 2 },
          { label: '总电流 I = V/R_eq', ...r3(I) },
          { label: 'R₁ 电流', ...r3(i1) },
          { label: 'R₂ 电流', ...r3(i2) },
          { label: 'R₃ 电流', ...r3(i3) },
          { label: state.topo === 'mixed' ? 'KCL 校验 I₁ = I₂+I₃' : 'KCL 校验 ΣI', ...r3(kcl) },
          { label: '总功率', value: state.V * I, unit: 'W', digits: 2 },
        ];
      },
      getState() { return { ...state }; },
      setState(s) { if (s) Object.assign(state, s); },
      reset() { state.V = 12; state.R1 = 10; state.R2 = 20; state.R3 = 30; state.topo = 'series'; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const x0 = W * 0.13, x1 = W * 0.87;
    const y1 = H * 0.26, y2 = H * 0.76, yc = (y1 + y2) / 2;
    const { I } = m.branchCurrents();

    const battery = (x) => {
      // 竖向电源：长板为正极（上），短板为负极（下）
      g.line(x, y1, x, yc - 10, theme.ink, 3);
      g.line(x, yc + 10, x, y2, theme.ink, 3);
      g.line(x - 15, yc - 9, x + 15, yc - 9, theme.red, 4);
      g.line(x - 8, yc + 9, x + 8, yc + 9, theme.ink, 4);
      g.text(`${state.V} V`, x - 22, yc - 22, { align: 'right', size: 12, color: theme.red, weight: '600' });
      g.text('+', x + 20, yc - 9, { size: 12, color: theme.red });
    };
    const resH = (cx, cy, label, R) => {
      g.rect(cx - 34, cy - 13, 68, 26, theme.cool, theme.ink, 3);
      g.text(`${R} Ω`, cx, cy, { align: 'center', baseline: 'middle', size: 11 });
      if (label) g.text(label, cx, cy - 24, { align: 'center', size: 11, color: theme.muted });
    };
    const resV = (cx, cy, label, R) => {
      g.rect(cx - 13, cy - 34, 26, 68, theme.cool, theme.ink, 3);
      g.text(`${R} Ω`, cx, cy, { align: 'center', baseline: 'middle', size: 11 });
      g.text(label, cx + 22, cy - 6, { size: 11, color: theme.muted });
    };
    const dot = (x, y) => { g.ctx.save(); g.ctx.fillStyle = theme.ink; g.ctx.beginPath(); g.ctx.arc(x, y, 4, 0, Math.PI * 2); g.ctx.fill(); g.ctx.restore(); };
    const arrow = (x, ya, yb, label, color) => {
      const dir = Math.sign(yb - ya);
      g.line(x, ya, x, yb, color, 2);
      g.ctx.save(); g.ctx.fillStyle = color; g.ctx.beginPath();
      g.ctx.moveTo(x, yb); g.ctx.lineTo(x - 5, yb - 8 * dir); g.ctx.lineTo(x + 5, yb - 8 * dir); g.ctx.closePath(); g.ctx.fill(); g.ctx.restore();
      if (label) g.text(label, x + 7, (ya + yb) / 2, { size: 10, color });
    };

    g.ctx.save(); g.ctx.strokeStyle = theme.ink; g.ctx.lineWidth = 3;

    if (state.topo === 'parallel') {
      const xs = [1, 2, 3].map((i) => x0 + i * (x1 - x0) / 3);
      g.line(x0, y1, xs[2], y1, theme.ink, 3);
      g.line(x0, y2, xs[2], y2, theme.ink, 3);
      battery(x0);
      const cur = m.branchCurrents();
      for (let i = 0; i < 3; i++) {
        const x = xs[i];
        g.line(x, y1, x, yc - 34, theme.ink, 3);
        g.line(x, yc + 34, x, y2, theme.ink, 3);
        dot(x, y1); dot(x, y2);
        resV(x, yc, `R${'₁₂₃'[i]}`, state['R' + (i + 1)]);
        const ii = [cur.i1, cur.i2, cur.i3][i];
        g.text(`I${'₁₂₃'[i]} = ${ii.toFixed(2)} A`, x + 22, yc + 22, { size: 10, color: theme.accent });
        arrow(x, y2 - 86, y2 - 48, '', theme.accent);
      }
      g.text(`总电流 I = ${I.toFixed(3)} A　R_eq = ${m.Req().toFixed(2)} Ω`, x0, y1 - 50, { size: 12, color: theme.muted });
      g.text('干路电流分流后汇合，各支路电压相同', x1, y2 + 30, { align: 'right', size: 11, color: theme.muted });
    } else if (state.topo === 'series') {
      g.line(x1, y1, x0, y1, theme.ink, 3);
      g.line(x1, y1, x1, y2, theme.ink, 3);
      g.line(x0, y2, x1, y2, theme.ink, 3);
      battery(x0);
      const cur = m.branchCurrents();
      for (let i = 0; i < 3; i++) {
        const x = x0 + (i + 1) * (x1 - x0) / 4;
        resH(x, y1, `R${'₁₂₃'[i]}`, state['R' + (i + 1)]);
        g.text(`${[cur.i1, cur.i2, cur.i3][i].toFixed(2)} A`, x, y1 + 26, { align: 'center', size: 10, color: theme.accent });
      }
      g.text(`总电流 I = ${I.toFixed(3)} A　R_eq = ${m.Req().toFixed(2)} Ω`, x0, y1 - 50, { size: 12, color: theme.muted });
      g.text('串联：电流处处相等', x1, y2 + 26, { align: 'right', size: 11, color: theme.muted });
    } else {
      const xb1 = x0 + (x1 - x0) * 0.56, xb2 = x1;
      const cur = m.branchCurrents();
      g.line(x0, y1, xb2, y1, theme.ink, 3);
      g.line(x0, y2, xb2, y2, theme.ink, 3);
      g.line(xb1, y1, xb1, yc - 34, theme.ink, 3);
      g.line(xb1, yc + 34, xb1, y2, theme.ink, 3);
      g.line(xb2, y1, xb2, yc - 34, theme.ink, 3);
      g.line(xb2, yc + 34, xb2, y2, theme.ink, 3);
      dot(xb1, y1); dot(xb2, y1); dot(xb1, y2); dot(xb2, y2);
      resH((x0 + xb1) / 2, y1, 'R₁（干路）', state.R1);
      resV(xb1, yc, 'R₂', state.R2);
      resV(xb2, yc, 'R₃', state.R3);
      g.text(`I₁ = ${cur.i1.toFixed(2)} A`, (x0 + xb1) / 2, y1 + 26, { align: 'center', size: 10, color: theme.accent });
      g.text(`I₂ = ${cur.i2.toFixed(2)} A`, xb1 + 22, yc + 22, { size: 10, color: theme.accent });
      g.text(`I₃ = ${cur.i3.toFixed(2)} A`, xb2 + 22, yc + 22, { size: 10, color: theme.accent });
      battery(x0);
      g.arrow(x0 + 120, y2, x0 + 56, y2, theme.accent, 2.5, 9);
      g.text(`I = ${I.toFixed(2)} A`, x0 + 60, y2 - 14, { size: 10, color: theme.accent });
      g.text(`R_eq = ${m.Req().toFixed(2)} Ω`, x1, y1 - 50, { align: 'right', size: 12, color: theme.muted });
      g.text('R₁ 串 (R₂∥R₃)', x1, y2 + 26, { align: 'right', size: 11, color: theme.muted });
    }
    g.ctx.restore();
  },
};

/* 19. 磁体内部 */
const insideMagnets = {
  id: 'inside-magnets',
  title: '磁体内部',
  en: 'Magnets and Electromagnets',
  category: '电与磁',
  topics: ['磁场', '磁极', '磁感线', '指南针'],
  source: SRC('Java', J + 'inside-magnets'),
  task: '拖动探针，比较磁体内部与外部的磁场方向；说明为什么磁感线从 N 极出发回到 S 极。',
  params: [
    { key: 'B', label: '磁矩强度', min: 0.2, max: 2, step: 0.1, value: 1, unit: ' T', digits: 1 },
    { key: 'angle', label: '磁体朝向', min: 0, max: 90, step: 5, value: 0, unit: '°', digits: 0 },
    { key: 'showCompass', label: '显示指南针', kind: 'toggle', value: true },
  ],
  create(state) {
    let probe = { x: 0.5, y: 0.2 };
    // 磁偶极场（2D 近似）
    const field = (x, y) => {
      const a = state.angle * DEG;
      const dx = x - 0.5, dy = y - 0.5;
      const ca = Math.cos(a), sa = Math.sin(a);
      const px = dx * ca + dy * sa, py = -dx * sa + dy * ca;
      const r = Math.hypot(px, py) || 1e-4;
      // 偶极子位于原点，沿 px 轴
      const L = 0.12;
      const q = state.B;
      const pole = (sx) => {
        const ddx = px - sx, ddy = py;
        const d2 = ddx * ddx + ddy * ddy + 1e-6;
        return { x: q * 0.02 * ddx / (d2 * Math.sqrt(d2)), y: q * 0.02 * ddy / (d2 * Math.sqrt(d2)) };
      };
      const n = pole(L), s = pole(-L);
      const ex = n.x - s.x, ey = n.y - s.y;
      return { ex: ex * ca - ey * sa, ey: ex * sa + ey * ca };
    };
    return {
      state, probe, field,
      step() {},
      hitTest(px, py, W, H) { return Math.hypot(px - probe.x * W, py - probe.y * H) < 26 ? 'probe' : null; },
      onPointerDown() {},
      onPointerMove(i, px, py, st, W, H) { probe = { x: clamp(px / W, 0.05, 0.95), y: clamp(py / H, 0.05, 0.95) }; this.probe = probe; },
      onPointerUp() {},
      readout() {
        const F = field(probe.x, probe.y);
        const mag = Math.hypot(F.ex, F.ey);
        return [
          { label: '探针处 |B|', value: mag * 1000, unit: 'mT', digits: 2 },
          { label: '磁场方向', value: Math.atan2(F.ey, F.ex) * RAD, unit: '°', digits: 1 },
          { label: '探针位置（相对）', value: `(${(probe.x - 0.5).toFixed(2)}, ${(probe.y - 0.5).toFixed(2)})` },
          { label: '磁矩强度', value: state.B, unit: 'T', digits: 1 },
          { label: '内部磁场', value: '与外部方向相反（磁感线闭合）' },
        ];
      },
      getState() { return { probe }; },
      setState(s) { if (s?.probe) probe = s.probe; },
      reset() { probe = { x: 0.5, y: 0.2 }; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H / 2;
    const a = state.angle * DEG;
    g.ctx.save(); g.ctx.translate(cx, cy); g.ctx.rotate(-a);
    g.rect(-110, -34, 220, 68, '#e2e8f0', theme.ink, 6);
    g.rect(-110, -34, 44, 68, theme.red, null, 6);
    g.rect(66, -34, 44, 68, theme.accent, null, 6);
    g.text('N', -88, 2, { align: 'center', baseline: 'middle', size: 16, color: '#fff', weight: '700' });
    g.text('S', 88, 2, { align: 'center', baseline: 'middle', size: 16, color: '#fff', weight: '700' });
    g.ctx.restore();
    for (let x = 40; x < W - 40; x += 40) {
      for (let y = 40; y < H - 40; y += 40) {
        const F = m.field(x / W, y / H);
        const mag = Math.hypot(F.ex, F.ey) || 1;
        const len = clamp(Math.log10(1 + mag * 2000) * 8, 4, 16);
        g.arrow(x, y, x + F.ex / mag * len, y + F.ey / mag * len, 'rgba(100,116,139,.6)', 1, 4);
      }
    }
    const px = m.probe.x * W, py = m.probe.y * H;
    g.circle(px, py, 6, theme.violet);
    g.text('探针', px + 10, py + 18, { size: 11, color: theme.violet });
  },
};

/* 20. 辐射电荷 */
const radiatingCharge = {
  id: 'radiating-charge',
  title: '辐射电荷',
  en: 'Radiating Charge',
  category: '电与磁',
  topics: ['拉莫尔公式', '电磁辐射', '偶极辐射', '功率'],
  source: SRC('Flex', 'simulations-flex/simulations/radiating-charge'),
  task: '让电荷上下振荡，观察辐射的电磁波与辐射功率；说明为什么加速度越大辐射越强。',
  params: [
    { key: 'q', label: '电荷量', min: 0.1, max: 2, step: 0.1, value: 1, unit: ' nC', digits: 1 },
    { key: 'amp', label: '振幅', min: 0.01, max: 0.1, step: 0.005, value: 0.04, unit: ' m', digits: 3 },
    { key: 'freq', label: '振荡频率', min: 0.1, max: 3, step: 0.1, value: 1, unit: ' MHz', digits: 1 },
  ],
  plot: { series: [{ key: 'P', label: 'P/W', color: '#dc2626' }], yLabel: 'P/W' },
  create(state) {
    let t = 0;
    return {
      state,
      step(dt) { t += dt; this.t = t; },
      power() {
        const w = 2 * Math.PI * state.freq * 1e6;
        const a = state.amp * w * w;
        const qc = state.q * 1e-9;
        return qc * qc * a * a / (6 * Math.PI * EPS0 * C_LIGHT ** 3);
      },
      readout() {
        const w = 2 * Math.PI * state.freq * 1e6;
        const a = state.amp * w * w;
        return [
          { label: '峰值加速度 a', value: a / 1e12, unit: '×10¹² m/s²', digits: 2 },
          { label: '辐射功率 P', value: this.power() * 1e12, unit: 'pW', digits: 3 },
          { label: '振荡频率', value: state.freq, unit: 'MHz', digits: 1 },
          { label: '辐射波长 λ = c/f', value: C_LIGHT / (state.freq * 1e6), unit: 'm', digits: 1 },
          { label: 'P ∝ a²', value: '是（拉莫尔公式）' },
          { label: '偶极辐射方向', value: '垂直于振荡方向最强' },
        ];
      },
      sample() { return { P: this.power() * 1e12 }; },
      getState() { return { t }; },
      setState(s) { if (s) t = s.t ?? 0; },
      reset() { t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H / 2;
    const t = m.t ?? 0;
    const w = 2 * Math.PI * state.freq * 1e6;
    const y = cy - Math.sin(w * t * 1e-6) * state.amp * 400;
    g.circle(cx, y, 12, theme.red, theme.ink);
    g.text('振荡电荷', cx + 20, y, { size: 12, color: theme.red });
    // 辐射波
    for (let k = 0; k < 6; k++) {
      const r = ((t * 120 + k * 60) % 360);
      g.circle(cx, cy, r, null, `rgba(37,99,235,${0.35 * (1 - r / 380)})`);
    }
    g.arrow(cx, cy + 90, cx, cy + 150, theme.muted, 1.5, 7);
    g.text('振荡方向', cx + 8, cy + 160, { size: 12, color: theme.muted });
    g.text(`P = ${(m.power() * 1e12).toFixed(2)} pW`, 24, 30, { size: 13, color: theme.red, weight: '600' });
  },
};

export default [
  travoltage, semiconductor, conductivity, resistanceInWire, radioWaves, ohmsLaw, balloons,
  faradaysLaw, faraday, efield, electricHockey, capacitorLab, batteryResistor, batteryVoltage,
  makeChargesAndFields('charges-and-fields-scala', '电荷与电场', 'Charges and Fields', 'Java', J + 'charges-and-fields-scala', 1),
  makeChargesAndFields('charges-and-fields', '电荷与电场（Flash 版）', 'Charges and Fields (Flash)', 'Flash', F + 'charges-and-fields', 2),
  signalCircuit, circuitKit, insideMagnets, radiatingCharge,
];

