/* 热学：microwaves / friction / greenhouse / states-of-matter / ideal-gas / energy-forms-and-changes */
import { G, K_B, R_GAS, clamp, rng } from '../_shared/physics.js';

const SRC = (platform, path) => ({ platform, path });
const J = 'simulations-java/simulations/';
const F = 'simulations-flash/simulations/';

/* 1. 微波与物质 */
const microwaves = {
  id: 'microwaves',
  title: '微波与物质',
  en: 'Microwaves',
  category: '热学',
  topics: ['微波加热', '极性分子', '比热容', '能量吸收'],
  source: SRC('Java', J + 'microwaves'),
  task: '改变微波功率与水量，测量水温上升；用 Q = mcΔT 反推吸收功率，说明为什么少量水升温更快。',
  params: [
    { key: 'power', label: '微波功率', min: 200, max: 1200, step: 50, value: 800, unit: ' W', digits: 0 },
    { key: 'mass', label: '水的质量', min: 0.1, max: 1.5, step: 0.05, value: 0.25, unit: ' kg', digits: 2 },
    { key: 'absorb', label: '吸收率', min: 0.2, max: 1, step: 0.05, value: 0.7, digits: 2 },
  ],
  plot: { series: [{ key: 'T', label: 'T/°C', color: '#dc2626' }], yLabel: 'T/°C' },
  create(state) {
    const C = 4186;
    let T = 20, t = 0;
    return {
      state,
      step(dt) {
        const P = state.power * state.absorb;
        T += (P / (state.mass * C)) * dt;
        t += dt;
        this.T = T; this.t = t;
      },
      readout() {
        const P = state.power * state.absorb;
        return [
          { label: '水温 T', value: T, unit: '°C', digits: 2 },
          { label: '加热时间', value: t, unit: 's', digits: 1 },
          { label: '吸收功率', value: P, unit: 'W', digits: 0 },
          { label: '每秒升温', value: P / (state.mass * C), unit: '°C/s', digits: 3 },
          { label: '累计吸收热量', value: P * t, unit: 'J', digits: 0 },
          { label: 'Q = mcΔT 校验', value: state.mass * C * (T - 20), unit: 'J', digits: 0 },
        ];
      },
      sample() { return { T }; },
      getState() { return { T, t }; },
      setState(s) { if (s) { T = s.T ?? 20; t = s.t ?? 0; } },
      reset() { T = 20; t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W * 0.46, cy = H * 0.58, w = 240, h = 150;
    g.rect(cx - w / 2, cy - h / 2, w, h, '#f1f5f9', theme.muted, 12);
    g.rect(cx - w / 2 + 10, cy - h / 2 + 40, w - 20, h - 50, `rgba(239,68,68,${clamp((m.T - 20) / 60, 0.05, 0.75)})`, null, 6);
    g.rect(cx - w / 2 - 16, cy - h / 2 - 26, w + 32, 30, '#334155', null, 8);
    g.text('微波炉', cx - w / 2 + 8, cy - h / 2 - 6, { size: 11, color: '#e2e8f0' });
    // 分子
    for (let i = 0; i < 14; i++) {
      const x = cx - w / 2 + 24 + (i % 7) * 30;
      const y = cy + 10 + Math.floor(i / 7) * 34;
      const a = (m.t ?? 0) * 6 + i;
      g.line(x, y, x + Math.cos(a) * 11, y + Math.sin(a) * 11, 'rgba(37,99,235,.75)', 2.5);
      g.circle(x, y, 3, theme.accent);
    }
    g.text('极性水分子随微波场转向', cx, cy + h / 2 + 26, { align: 'center', size: 12, color: theme.muted });
    g.text(`${m.T.toFixed(1)} °C`, W - 24, 34, { align: 'right', size: 18, color: theme.red, weight: '700' });
  },
};

/* 2. 摩擦生热 */
const friction = {
  id: 'friction',
  title: '摩擦生热',
  en: 'Friction',
  category: '热学',
  topics: ['摩擦', '生热', '能量转化', '温升'],
  source: SRC('Flash', F + 'friction'),
  task: '让物块以不同初速度滑行，比较摩擦生热与温升；说明机械能怎样转化为内能。',
  params: [
    { key: 'mu', label: '摩擦因数 μ', min: 0.05, max: 0.8, step: 0.05, value: 0.3, digits: 2 },
    { key: 'mass', label: '质量 m', min: 1, max: 20, step: 1, value: 5, unit: ' kg', digits: 0 },
    { key: 'v0', label: '初速度 v₀', min: 1, max: 12, step: 0.5, value: 6, unit: ' m/s', digits: 1 },
  ],
  plot: { series: [{ key: 'v', label: 'v/(m/s)', color: '#2563eb' }, { key: 'dT', label: 'ΔT/°C', color: '#dc2626' }], yLabel: 'v / ΔT' },
  create(state) {
    let v = state.v0, s = 0, q = 0, dT = 0;
    const C = 500, mBlock = 5;
    return {
      state,
      step(dt) {
        if (v <= 0) { v = 0; return; }
        const f = state.mu * state.mass * G;
        const a = f / state.mass;
        v = Math.max(0, v - a * dt);
        const ds = v * dt;
        s += ds;
        q += f * ds;
        dT = q / (state.mass * C);
        this.v = v; this.s = s; this.q = q; this.dT = dT;
      },
      setParam(k) { if (k === 'v0') { v = state.v0; s = 0; q = 0; dT = 0; } },
      readout() {
        const f = state.mu * state.mass * G;
        const stop = (state.v0 * state.v0) / (2 * state.mu * G);
        return [
          { label: '摩擦力 f = μmg', value: f, unit: 'N', digits: 1 },
          { label: '当前速度 v', value: v, unit: 'm/s', digits: 2 },
          { label: '滑行距离 s', value: s, unit: 'm', digits: 2 },
          { label: '摩擦生热 Q', value: q, unit: 'J', digits: 1 },
          { label: '初始动能', value: 0.5 * state.mass * state.v0 * state.v0, unit: 'J', digits: 1 },
          { label: '理论停止距离', value: stop, unit: 'm', digits: 2 },
          { label: '物块温升 ΔT', value: dT, unit: '°C', digits: 3 },
        ];
      },
      sample() { return { v, dT }; },
      getState() { return { v, s, q }; },
      setState(x) { if (x) { v = x.v ?? v; s = x.s ?? 0; q = x.q ?? 0; } },
      reset() { v = state.v0; s = 0; q = 0; dT = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const gy = H * 0.68, s0 = (W * 0.7) / 20;
    g.line(40, gy, W - 40, gy, theme.muted, 3);
    for (let i = 0; i < 40; i++) g.line(60 + i * 22, gy, 50 + i * 22, gy + 14, theme.grid, 1);
    const bx = 90 + m.s * s0;
    const heat = clamp(m.dT * 8, 0, 1);
    g.rect(bx - 28, gy - 44, 56, 44, `rgba(${Math.round(120 + 135 * heat)},${Math.round(160 - 60 * heat)},${Math.round(200 - 120 * heat)},1)`, theme.ink, 5);
    g.text(`${state.mass}kg`, bx, gy - 22, { align: 'center', baseline: 'middle', size: 12, color: '#fff' });
    g.text(`${m.s.toFixed(1)} m`, bx, gy - 56, { align: 'center', size: 12, color: theme.muted });
    g.text(`Q = ${m.q.toFixed(0)} J`, 24, 30, { size: 13, color: theme.amber });
  },
};

/* 3. 温室效应 */
const greenhouse = {
  id: 'greenhouse',
  title: '温室效应',
  en: 'The Greenhouse Effect',
  category: '热学',
  topics: ['辐射平衡', '温室气体', '反照率', '平衡温度'],
  source: SRC('Java', J + 'greenhouse'),
  task: '改变温室气体浓度与反照率，观察地表平衡温度；用辐射收支解释温度为什么升高。',
  params: [
    { key: 'solar', label: '太阳辐射强度', min: 800, max: 1600, step: 20, value: 1361, unit: ' W/m²', digits: 0 },
    { key: 'albedo', label: '反照率 α', min: 0.05, max: 0.6, step: 0.01, value: 0.3, digits: 2 },
    { key: 'ghg', label: '温室气体浓度', min: 0, max: 1, step: 0.02, value: 0.4, digits: 2 },
  ],
  create(state) {
    const SIG = 5.670374419e-8;
    const temp = () => {
      const S = state.solar * (1 - state.albedo) / 4;
      const eps = 0.55 + 0.45 * state.ghg;   // 有效发射率
      return Math.pow(S / (SIG * (2 - eps)), 0.25);
    };
    let T = temp();
    return {
      state,
      step(dt) {
        const target = temp();
        T += (target - T) * Math.min(1, dt * 1.2);
        this.T = T;
      },
      readout() {
        const S = state.solar * (1 - state.albedo) / 4;
        return [
          { label: '地表平衡温度', value: temp() - 273.15, unit: '°C', digits: 2 },
          { label: '当前温度', value: T - 273.15, unit: '°C', digits: 2 },
          { label: '单位面积吸收功率', value: S, unit: 'W/m²', digits: 1 },
          { label: '向外辐射', value: SIG * T ** 4, unit: 'W/m²', digits: 1 },
          { label: '有效发射率', value: 0.55 + 0.45 * state.ghg, unit: '', digits: 2 },
          { label: '无温室效应时', value: Math.pow(S / SIG, 0.25) - 273.15, unit: '°C', digits: 2 },
        ];
      },
      getState() { return { T }; },
      setState(s) { if (s) T = s.T ?? T; },
      reset() { T = temp(); },
    };
  },
  relation: {
    xLabel: '温室气体浓度', yLabel: 'T/°C',
    series: (state) => {
      const SIG = 5.670374419e-8;
      const pts = [];
      for (let k = 0; k <= 1; k += 0.02) {
        const S = state.solar * (1 - state.albedo) / 4;
        const eps = 0.55 + 0.45 * k;
        pts.push([k, Math.pow(S / (SIG * (2 - eps)), 0.25) - 273.15]);
      }
      return [{ label: '平衡温度', color: '#dc2626', points: pts }];
    },
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const groundY = H * 0.78;
    // 大气层
    g.rect(40, H * 0.25, W - 80, groundY - H * 0.25, `rgba(148,163,184,${0.08 + state.ghg * 0.3})`, theme.grid, 8);
    for (let i = 0; i < Math.round(6 + state.ghg * 26); i++) {
      const x = 60 + ((i * 97) % (W - 120));
      const y = H * 0.28 + ((i * 53) % (groundY - H * 0.32));
      g.circle(x, y, 3, 'rgba(100,116,139,.6)');
    }
    g.rect(0, groundY, W, H - groundY, '#a16207');
    g.text('地表', 24, groundY + 26, { size: 12, color: '#fef3c7' });
    // 入射/反射/出射
    for (let i = 0; i < 5; i++) {
      const x = 110 + i * 150;
      g.arrow(x, 40, x + 20, groundY - 20, theme.amber, 2.5, 8);
      g.arrow(x + 20, groundY - 20, x - 10, 60, `rgba(239,68,68,${0.25 + state.ghg * 0.5})`, 2.5, 8);
    }
    g.text('太阳短波辐射', 24, 26, { size: 12, color: theme.amber });
    g.text(`温室气体 ${(state.ghg * 100).toFixed(0)}%`, W - 24, 26, { align: 'right', size: 12, color: theme.muted });
    g.text(`${(m.T - 273.15).toFixed(1)} °C`, W - 24, groundY + 26, { align: 'right', size: 16, color: '#fef3c7', weight: '700' });
  },
};

/* 4. 物质状态 */
const statesOfMatter = {
  id: 'states-of-matter',
  title: '物质状态',
  en: 'States of Matter',
  category: '热学',
  topics: ['物态变化', '相图', '分子运动', '熔点与沸点'],
  source: SRC('Java', J + 'states-of-matter'),
  task: '改变温度与压强，找出物质的固、液、气三态；比较不同状态下分子排列与运动。',
  params: [
    { key: 'temp', label: '温度 T', min: 150, max: 500, step: 5, value: 280, unit: ' K', digits: 0 },
    { key: 'press', label: '压强 p', min: 0.2, max: 5, step: 0.1, value: 1, unit: ' atm', digits: 1 },
    { key: 'sub', label: '物质', kind: 'select', value: 'water', options: [['water', '水 H₂O'], ['co2', '二氧化碳 CO₂'], ['neon', '氖 Ne']] },
  ],
  create(state) {
    const P = { water: { melt: 273, boil: 373, m: 0.018 }, co2: { melt: 216, boil: 195, m: 0.044 }, neon: { melt: 24.5, boil: 27.1, m: 0.02 } };
    const phase = () => {
      const s = P[state.sub];
      if (state.temp < s.melt) return '固态';
      if (state.temp < s.boil) return '液态';
      return '气态';
    };
    return {
      state,
      step() {},
      readout() {
        const s = P[state.sub];
        const vrms = Math.sqrt(3 * R_GAS * state.temp / s.m);
        return [
          { label: '物态', value: phase() },
          { label: '熔点', value: s.melt, unit: 'K', digits: 1 },
          { label: '沸点', value: s.boil, unit: 'K', digits: 1 },
          { label: '分子均方根速率', value: vrms, unit: 'm/s', digits: 1 },
          { label: '相对分子质量', value: s.m * 1000, unit: 'g/mol', digits: 1 },
          { label: '分子平均动能', value: 1.5 * K_B * state.temp * 1e21, unit: '×10⁻²¹ J', digits: 2 },
        ];
      },
      getState() { return { ...state }; },
      setState(x) { if (x) Object.assign(state, x); },
      reset() { state.temp = 280; state.press = 1; state.sub = 'water'; },
      phase,
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const box = { x: 80, y: 90, w: W - 160, h: H - 190 };
    g.rect(box.x, box.y, box.w, box.h, '#f8fafc', theme.grid, 10);
    const ph = m.phase();
    const t = performance.now() / 1000;
    if (ph === '固态') {
      for (let i = 0; i < 6; i++) for (let j = 0; j < 4; j++) {
        const x = box.x + box.w * 0.3 + i * 34, y = box.y + box.h * 0.55 + j * 34;
        g.circle(x + Math.sin(t + i) * 1.5, y + Math.cos(t + j) * 1.5, 9, theme.cool, theme.ink);
      }
    } else if (ph === '液态') {
      for (let i = 0; i < 40; i++) {
        const x = box.x + 40 + ((i * 71) % (box.w - 80)) + Math.sin(t * 2 + i) * 12;
        const y = box.y + box.h * 0.62 + ((i * 43) % (box.h * 0.3)) + Math.cos(t * 2.4 + i) * 10;
        g.circle(x, y, 8, theme.cool, theme.ink);
      }
    } else {
      for (let i = 0; i < 26; i++) {
        const x = box.x + 30 + ((i * 137 + t * 60 * (1 + (i % 3))) % (box.w - 60));
        const y = box.y + 30 + ((i * 97 + t * 40 * (1 + (i % 4))) % (box.h - 60));
        g.circle(x, y, 7, 'rgba(147,197,253,.9)', theme.accent);
      }
    }
    g.text(ph, W / 2, box.y - 18, { align: 'center', size: 18, weight: '700', color: theme.accent });
    g.text(`T = ${state.temp} K　p = ${state.press} atm`, box.x, box.y + box.h + 30, { size: 13, color: theme.muted });
  },
};

/* 5. 理想气体 */
const idealGas = {
  id: 'ideal-gas',
  title: '理想气体',
  en: 'Gas Properties',
  category: '热学',
  topics: ['理想气体状态方程', '压强', '温度', '分子动理论'],
  source: SRC('Java', J + 'ideal-gas'),
  task: '改变粒子数、温度与体积，记录压强变化；验证 pV = NkT。',
  params: [
    { key: 'n', label: '粒子数 N', min: 50, max: 600, step: 10, value: 200, digits: 0 },
    { key: 'temp', label: '温度 T', min: 100, max: 800, step: 10, value: 300, unit: ' K', digits: 0 },
    { key: 'vol', label: '体积 V', min: 1, max: 4, step: 0.1, value: 2, unit: ' L', digits: 1 },
  ],
  plot: { series: [{ key: 'p', label: 'p/kPa', color: '#dc2626' }], yLabel: 'p/kPa' },
  create(state) {
    const rand = rng(11);
    let parts = [];
    const build = () => {
      parts = Array.from({ length: Math.round(state.n) }, () => ({
        x: rand(), y: rand(), vx: (rand() - 0.5) * 2, vy: (rand() - 0.5) * 2,
      }));
    };
    build();
    let p = 0;
    return {
      state,
      parts,
      step(dt) {
        const speed = Math.sqrt(state.temp / 300);
        const V = state.vol / 1000;
        // 每个显示粒子代表 10²¹ 个分子，使 p 落在 kPa 量级
        const Nphys = state.n * 1e21;
        const pIdeal = (Nphys * K_B * state.temp) / V;
        p += (pIdeal - p) * Math.min(1, dt * 3);
        if (this.parts.length !== Math.round(state.n)) build();
        for (const q of this.parts) {
          q.x += q.vx * dt * speed * 0.35;
          q.y += q.vy * dt * speed * 0.35;
          if (q.x < 0.02) { q.x = 0.02; q.vx = Math.abs(q.vx); }
          if (q.x > 0.98) { q.x = 0.98; q.vx = -Math.abs(q.vx); }
          if (q.y < 0.02) { q.y = 0.02; q.vy = Math.abs(q.vy); }
          if (q.y > 0.98) { q.y = 0.98; q.vy = -Math.abs(q.vy); }
        }
        this.parts = parts;
      },
      readout() {
        const V = state.vol / 1000;
        const Nphys = state.n * 1e21;
        const pIdeal = (Nphys * K_B * state.temp) / V;
        const m = 4.65e-26;
        return [
          { label: '压强 p', value: p / 1000, unit: 'kPa', digits: 2 },
          { label: '理论 p = NkT/V', value: pIdeal / 1000, unit: 'kPa', digits: 2 },
          { label: '体积 V', value: state.vol, unit: 'L', digits: 2 },
          { label: '温度 T', value: state.temp, unit: 'K', digits: 0 },
          { label: '分子平均速率', value: Math.sqrt(3 * K_B * state.temp / m), unit: 'm/s', digits: 0 },
          { label: 'pV', value: pIdeal / 1000 * state.vol, unit: 'kPa·L', digits: 2 },
          { label: 'pV/(NkT) 检验', value: (pIdeal * V) / (Nphys * K_B * state.temp), unit: '', digits: 3 },
          { label: '换算说明', value: '每个显示粒子 ≈ 10²¹ 个分子' },
        ];
      },
      sample() { return { p: p / 1000 }; },
      getState() { return { p, parts }; },
      setState(s) { if (s) { p = s.p ?? p; } },
      reset() { p = 0; build(); },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const w = 120 + state.vol * 90, h = H * 0.62;
    const x = (W - w) / 2, y = (H - h) / 2 + 10;
    g.rect(x, y, w, h, '#f8fafc', theme.ink, 10);
    g.rect(x + w - 14, y + 8, 8, h - 16, theme.metal, null, 4);
    for (const q of m.parts) g.circle(x + q.x * w, y + q.y * h, 3.4, theme.accent);
    g.text(`V = ${state.vol.toFixed(1)} L`, x + w / 2, y + h + 28, { align: 'center', size: 13, color: theme.muted });
    g.text(`p = ${(m.readout()[0].value).toFixed(1)} kPa`, W - 24, 30, { align: 'right', size: 15, color: theme.red, weight: '700' });
  },
};

/* 6. 能量的形式与转化 */
const energyForms = {
  id: 'energy-forms-and-changes',
  title: '能量的形式与转化',
  en: 'Energy Forms and Changes',
  category: '热学',
  topics: ['能量转化', '效率', '热传递', '能量守恒'],
  source: SRC('Java', J + 'energy-forms-and-changes'),
  task: '用不同装置把电能转化为光、热与动能，比较输出与损失；说明总能量为什么保持不变。',
  params: [
    { key: 'input', label: '输入电功率', min: 10, max: 200, step: 5, value: 100, unit: ' W', digits: 0 },
    { key: 'eff', label: '转化效率', min: 0.1, max: 0.95, step: 0.05, value: 0.6, digits: 2 },
    { key: 'dev', label: '装置', kind: 'select', value: 'lamp', options: [['lamp', '白炽灯（电→光+热）'], ['motor', '电动机（电→动+热）'], ['heater', '加热器（电→热）']] },
  ],
  plot: { series: [{ key: 'useful', label: '有用能', color: '#059669' }, { key: 'loss', label: '损失热', color: '#dc2626' }], yLabel: '能量/J' },
  create(state) {
    let useful = 0, loss = 0, t = 0;
    return {
      state,
      step(dt) {
        useful += state.input * state.eff * dt;
        loss += state.input * (1 - state.eff) * dt;
        t += dt;
        this.t = t;
      },
      readout() {
        const form = state.dev === 'lamp' ? '光能' : state.dev === 'motor' ? '机械能' : '内能';
        return [
          { label: '输入功率', value: state.input, unit: 'W', digits: 0 },
          { label: '有用输出功率', value: state.input * state.eff, unit: 'W', digits: 1 },
          { label: '热损失功率', value: state.input * (1 - state.eff), unit: 'W', digits: 1 },
          { label: '有用能形式', value: form },
          { label: '累计有用能', value: useful, unit: 'J', digits: 0 },
          { label: '累计损失', value: loss, unit: 'J', digits: 0 },
          { label: '总能量', value: useful + loss, unit: 'J', digits: 0 },
          { label: '能量守恒检验', value: Math.abs(useful + loss - state.input * t) < 1 ? '通过' : '—' },
        ];
      },
      sample() { return { useful, loss }; },
      getState() { return { useful, loss, t }; },
      setState(s) { if (s) { useful = s.useful ?? 0; loss = s.loss ?? 0; t = s.t ?? 0; } },
      reset() { useful = 0; loss = 0; t = 0; },
    };
  },
  draw(g, m, state) {
    const { W, H, theme } = g;
    const cx = W / 2, cy = H * 0.46;
    g.circle(cx, cy, 46, '#dbeafe', theme.accent);
    g.text('电能', cx, cy, { align: 'center', baseline: 'middle', size: 14, weight: '600' });
    const out = cx + 150, up = cy - 96, down = cy + 96;
    g.arrow(cx + 46, cy - 16, out - 46, up + 26, theme.green, 3, 10);
    g.arrow(cx + 46, cy + 16, out - 46, down - 26, theme.red, 3, 10);
    g.circle(out, up, 40, '#dcfce7', theme.green);
    g.circle(out, down, 40, '#fee2e2', theme.red);
    g.text(state.dev === 'lamp' ? '光' : state.dev === 'motor' ? '运动' : '热', out, up, { align: 'center', baseline: 'middle', size: 14, weight: '600' });
    g.text('热损失', out, down, { align: 'center', baseline: 'middle', size: 13 });
    g.text(`${(state.input * state.eff).toFixed(0)} W`, (cx + out) / 2 + 10, up + 8, { size: 12, color: theme.green });
    g.text(`${(state.input * (1 - state.eff)).toFixed(0)} W`, (cx + out) / 2 + 10, down - 8, { size: 12, color: theme.red });
    g.text('能量守恒：输入 = 有用 + 损失', 24, 30, { size: 13, color: theme.muted });
  },
};

export default [microwaves, friction, greenhouse, statesOfMatter, idealGas, energyForms];
