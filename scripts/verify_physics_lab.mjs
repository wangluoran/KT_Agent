/* 数值验收：逐实验跑确定性积分 + 物理锚点断言。
   用法：node scripts/verify_physics_lab.mjs [--out reports/physics-lab-verification.json] */
import { writeFile, mkdir } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const LAB = path.join(ROOT, 'public', 'physics-lab');
const { experiments } = await import(pathToFileURL(path.join(LAB, 'exp', 'index.js')).href + `?t=${Date.now()}`);

const DEG = 180 / Math.PI;
const G = 9.8;
const num = (rd, label) => {
  const r = rd.find(x => typeof x.label === 'string' && x.label.includes(label));
  if (!r) return null;
  return typeof r.value === 'number' ? r.value : null;
};
const relClose = (a, b, tol = 0.02) => a !== null && b !== null && Number.isFinite(a) && Number.isFinite(b)
  && Math.abs(a - b) <= Math.abs(b) * tol + 1e-9;

const ANCHORS = {
  'bending-light': (m, s, rd) => {
    const n1 = +s.n1, n2 = +s.n2, i = s.angle;
    if (Math.sin(i / DEG) * n1 / n2 > 1) return ['全反射分支', true];
    const r = Math.asin(Math.sin(i / DEG) * n1 / n2) * DEG;
    return [`斯涅尔定律 r=${r.toFixed(2)}°`, relClose(num(rd, '折射角'), r, 0.005)];
  },
  'geometric-optics': (m, s, rd) => {
    const v = 1 / (1 / s.f - 1 / s.do);
    return ['薄透镜成像', relClose(num(rd, '像距'), v, 0.01)];
  },
  'pendulum-lab': (m, s, rd) => {
    const T = 2 * Math.PI * Math.sqrt(s.len / s.grav);
    return ['单摆周期 2π√(L/g)', relClose(num(rd, '小角近似'), T, 0.01)];
  },
  'density-and-buoyancy': (m, s, rd) => {
    const frac = Math.min(1, s.rhoB / s.rhoF) * 100;
    const g = num(rd, '重力 G'), fb = num(rd, '浮力');
    return ['漂浮浸没比 = ρ物/ρ液', Math.abs(num(rd, '浸没比例') - frac) < 1 && Math.abs(fb - g) < g * 0.01];
  },
  'balance-and-torque': (m, s, rd) => ['力矩平衡 Στ=0', Math.abs(num(rd, '合力矩')) < 0.5],
  'gravity-and-orbits': (m, s, rd) => {
    const v = num(rd, '速度 v'), vc = num(rd, '圆轨道速度');
    return ['圆轨道速度 √(GM/r)', s.vfac === 1 ? relClose(v, vc, 0.02) : true];
  },
  'force-law-lab': (m, s, rd) => {
    const lhs = num(rd, '平方反比检验');
    const rhs = 6.674e-11 * s.m1 * s.m2 * 1e9;
    return ['F·r² = Gm₁m₂', relClose(lhs, rhs, 0.001)];
  },
  'my-solar-system': (m, s, rd) => ['开普勒第三定律 T²/a³=1', relClose(num(rd, 'T²/a³'), 1, 0.03)],
  'projectile-motion': (m, s, rd) => {
    const R = s.v0 ** 2 * Math.sin(2 * s.ang / DEG) / s.grav;
    return ['无阻力射程 v²sin2θ/g', relClose(num(rd, '理论射程'), R, 0.01)];
  },
  'the-ramp': (m, s, rd) => {
    const a = G * Math.sin(s.angle / DEG) - s.mu * G * Math.cos(s.angle / DEG);
    return ['斜面加速度 g(sinθ-μcosθ)', relClose(num(rd, '加速度'), a, 0.02)];
  },
  'collision-lab': (m, s, rd) => {
    const p = s.m1 * s.v1 + s.m2 * s.v2;
    return ['碰撞前动量守恒', relClose(num(rd, '碰撞前动量'), p, 0.02)];
  },
  'mass-spring-lab': (m, s, rd) => {
    const T = 2 * Math.PI * Math.sqrt(s.mass / s.k);
    return ['弹簧周期 2π√(m/k)', relClose(num(rd, '理论周期'), T, 0.01)];
  },
  'moving-man': (m, s, rd) => ['匀加速运动 a=const', relClose(num(rd, '加速度'), s.acc, 0.001)],
  'vector-addition': (m, s, rd) => {
    const ax = s.a * Math.cos(s.aa / DEG), ay = s.a * Math.sin(s.aa / DEG);
    const bx = s.b * Math.cos(s.ba / DEG), by = s.b * Math.sin(s.ba / DEG);
    return ['矢量合成 |A+B|', relClose(num(rd, '合矢量大小'), Math.hypot(ax + bx, ay + by), 0.01)];
  },
  'wave-on-a-string': (m, s, rd) => {
    const v = Math.sqrt(s.tension / s.mu);
    return ['弦波速 √(T/μ)', relClose(num(rd, '波速'), v, 0.01) && relClose(num(rd, '波长'), v / s.freq, 0.01)];
  },
  'sound': (m, s, rd) => ['拍频 |f₁-f₂|', relClose(num(rd, '拍频'), Math.abs(s.f1 - s.f2), 0.01)],
  'ohms-law': (m, s, rd) => ['欧姆定律 I=V/R', relClose(num(rd, '总电流'), s.V / num(rd, '等效电阻'), 0.01)],
  'battery-resistor-circuit': (m, s, rd) => ['闭合电路 I=ε/(R+r)', relClose(num(rd, '电流'), s.emf / (s.R + s.r), 0.01)],
  'capacitor-lab': (m, s, rd) => {
    const Q = num(rd, '电容 C') * s.V / 1000; // pF·V → nC
    return ['Q=CV', relClose(num(rd, '电荷量'), Q, 0.01)];
  },
  'ideal-gas': (m, s, rd) => ['pV=NkT（比例=1）', relClose(num(rd, 'pV/(NkT)'), 1, 0.001)],
  'states-of-matter': (m, s, rd) => {
    const M = { water: 0.018, co2: 0.044, neon: 0.02 }[s.sub];
    const vrms = Math.sqrt(3 * 8.314 * s.temp / M);
    return ['均方根速率 √(3RT/M)', relClose(num(rd, '均方根速率'), vrms, 0.01)];
  },
  'photoelectric': (m, s, rd) => {
    const ke = Math.max(0, 1239.841984 / s.lambda - s.work);
    return ['爱因斯坦方程 E_k=hc/λ-W', relClose(num(rd, '最大初动能'), ke, 0.01)];
  },
  'hydrogen-atom': (m, s, rd) => {
    const inv = 1.0973731568e7 * Math.abs(1 / s.n2 ** 2 - 1 / s.n1 ** 2);
    return ['里德伯公式 1/λ=R(1/n₂²-1/n₁²)', relClose(num(rd, '光子波长'), 1e9 / inv, 0.003)];
  },
  'blackbody-spectrum': (m, s, rd) => ['维恩位移 λ_max·T=2.898e-3', relClose(num(rd, '峰值波长') * 1e-9 * s.T, 2.897771955e-3, 0.002)],
  'quantum-tunneling': (m, s, rd) => {
    const kappa = Math.sqrt(2 * 9.109e-31 * (s.Vb - s.E) * 1.602e-19) / 1.054571817e-34 / 1e9;
    const T = 16 * s.E * (s.Vb - s.E) / s.Vb ** 2 * Math.exp(-2 * kappa * s.a);
    return ['矩形势垒透射系数', relClose(num(rd, '透射系数'), T, 0.02)];
  },
  'rutherford-scattering': (m, s, rd) => {
    const th = num(rd, '偏转角 θ（理论）'), meas = num(rd, '实测偏转角');
    return ['库仑散射偏转角（实测 vs 理论）', Math.abs(th - meas) < 8];
  },
  'nuclear-physics': (m, s, rd) => ['N=N₀·2^(-t/T½)', relClose(num(rd, '剩余核数'), s.N0 * Math.pow(0.5, s.time), 0.01)],
  'mri': (m, s, rd) => ['拉莫尔频率 f=42.58·B₀', relClose(num(rd, '拉莫尔频率'), 42.58 * s.B0, 0.001)],
  'quantum-wave-interference': (m, s, rd) => {
    const lam = 1.226 / Math.sqrt(s.V); // nm
    const dy = lam * 1e-9 * s.Lscreen / (s.d * 1e-6) * 1000;
    return ['双缝条纹间距 λL/d', relClose(num(rd, '条纹间距'), dy, 0.01)];
  },
  'stern-gerlach': (m, s, rd) => ['自旋量子化：仅两束', num(rd, '斑点数量') === 2 && num(rd, '两束分离量') > 0],
  'optical-quantum-control': (m, s, rd) => ['拉比振荡 P_e∈[0,1]', num(rd, '激发态布居') >= 0 && num(rd, '激发态布居') <= 1],
  'travoltage': (m, s, rd) => ['静电势 V=Q/C 有限', Number.isFinite(num(rd, '人体电势'))],
  'radio-waves': (m, s, rd) => {
    const f = 1 / (2 * Math.PI * Math.sqrt(s.L * 1e-6 * s.C * 1e-12)) / 1e6;
    return ['LC 谐振 f=1/(2π√LC)', relClose(num(rd, '谐振频率'), f, 0.01)];
  },
  'fluid-pressure-and-flow': (m, s, rd) => {
    const v = Math.sqrt(2 * G * s.depth);
    return ['托里拆利 v=√(2gh)', relClose(num(rd, '出口流速'), v, 0.02)];
  },
  'work-energy': (m, s, rd) => {
    const W = num(rd, '推力做功'), Q = num(rd, '摩擦生热');
    return ['功能关系 W-Q=ΔE', relClose(num(rd, '动能') + num(rd, '重力势能'), W - Q, 0.02)];
  },
};

const results = [];
for (const exp of experiments) {
  const state = {};
  for (const p of exp.params || []) state[p.key] = p.value !== undefined ? p.value : p.min;
  const steps = [];
  const fail = (stage, msg) => { steps.push({ stage, ok: false, msg }); };

  let m = null;
  try { m = exp.create(state); steps.push({ stage: 'create', ok: true }); }
  catch (e) { fail('create', e.message); }
  if (m) {
    try {
      for (let i = 0; i < 240; i++) m.step?.(1 / 120);
      steps.push({ stage: 'integrate', ok: true, frames: 240 });
    } catch (e) { fail('integrate', e.message); }
    let rd = [];
    try {
      rd = m.readout();
      const bad = rd.filter(r => typeof r.value === 'number' && !Number.isFinite(r.value));
      steps.push({ stage: 'readout', ok: rd.length >= 4 && bad.length === 0, count: rd.length, nonfinite: bad.map(b => b.label) });
    } catch (e) { fail('readout', e.message); }
    try {
      const saved = m.getState ? m.getState() : null;
      if (saved && m.setState) { m.setState(JSON.parse(JSON.stringify(saved))); }
      const rd2 = m.readout();
      steps.push({ stage: 'state-roundtrip', ok: rd2.length === rd.length });
    } catch (e) { fail('state-roundtrip', e.message); }
    try {
      if (m.sample) {
        const sp = m.sample();
        const ok = sp == null || Object.values(sp).every(v => typeof v !== 'number' || Number.isFinite(v));
        steps.push({ stage: 'sample', ok });
      }
    } catch (e) { fail('sample', e.message); }
    if (ANCHORS[exp.id]) {
      try {
        const [name, ok] = ANCHORS[exp.id](m, state, rd);
        steps.push({ stage: 'physics-anchor', ok, name });
      } catch (e) { fail('physics-anchor', e.message); }
    }
  }

  const ok = steps.length > 0 && steps.every(s => s.ok);
  results.push({ id: exp.id, title: exp.title, ok, steps });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${exp.id}${ok ? '' : ' → ' + JSON.stringify(steps.filter(s => !s.ok))}`);
}

const passed = results.filter(r => r.ok).length;
const report = {
  generated_at: new Date().toISOString(),
  total: results.length,
  passed,
  failed: results.length - passed,
  anchor_covered: Object.keys(ANCHORS).length,
  results,
};
await mkdir(path.join(ROOT, 'reports'), { recursive: true });
const out = path.join(ROOT, 'reports', 'physics-lab-verification.json');
await writeFile(out, JSON.stringify(report, null, 2), 'utf8');
console.log(`\n${passed}/${results.length} 通过；报告：${out}`);
