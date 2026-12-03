/* 共享物理与制图小工具（保持无 DOM 依赖，Node 可直接导入用于数值验收）。 */
export const DEG = Math.PI / 180;
export const RAD = 180 / Math.PI;
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export const G = 9.8;            // m/s²
export const GN = 6.674e-11;     // N·m²/kg²
export const K_E = 8.9875517923e9;
export const K_B = 1.380649e-23;
export const H_PLANCK = 6.62607015e-34;
export const C_LIGHT = 2.99792458e8;
export const E_CHARGE = 1.602176634e-19;
export const M_E = 9.1093837015e-31;
export const R_GAS = 8.314462618;
export const N_A = 6.02214076e23;
export const EPS0 = 8.8541878128e-12;
export const MU0 = 1.25663706212e-6;
export const SIGMA_SB = 5.670374419e-8;

export const cos = Math.cos, sin = Math.sin, tan = Math.tan, atan2 = Math.atan2;

/** 世界坐标 → 画布坐标映射（y 轴向上为正）。 */
export function mapper(W, H, w) {
  const pad = w.pad ?? 40;
  const x0 = w.x0, x1 = w.x1, y0 = w.y0, y1 = w.y1;
  const sx = v => pad + ((v - x0) / (x1 - x0)) * (W - 2 * pad);
  const sy = v => H - pad - ((v - y0) / (y1 - y0)) * (H - 2 * pad);
  const ix = p => x0 + ((p - pad) / (W - 2 * pad)) * (x1 - x0);
  const iy = p => y0 + ((H - pad - p) / (H - 2 * pad)) * (y1 - y0);
  return { sx, sy, ix, iy, x0, x1, y0, y1 };
}

export function drawSpring(g, x1, y1, x2, y2, coils = 10, amp = 8, color) {
  const dx = x2 - x1, dy = y2 - y1;
  const len = Math.hypot(dx, dy) || 1;
  const ux = dx / len, uy = dy / len;
  const nx = -uy, ny = ux;
  const ctx = g.ctx;
  ctx.save();
  ctx.strokeStyle = color || g.theme.metal;
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.moveTo(x1, y1);
  const seg = len / (coils * 2 + 2);
  for (let i = 0; i < coils * 2; i++) {
    const d = seg * (i + 1);
    const s = i % 2 === 0 ? 1 : -1;
    ctx.lineTo(x1 + ux * d + nx * amp * s, y1 + uy * d + ny * amp * s);
  }
  ctx.lineTo(x2, y2);
  ctx.stroke();
  ctx.restore();
}

export function drawAxes(g, m, labels = {}) {
  const { sx, sy } = m;
  const ctx = g.ctx;
  g.line(m.x0 ? sx(m.x0) : 40, sy(0), sx(m.x1), sy(0), g.theme.muted, 1.2);
  g.line(sx(0), 30, sx(0), g.H - 30, g.theme.muted, 1.2);
}

/** 有界能量式数值积分：RK4，用于刚体/粒子等二阶系统。 */
export function rk4(x, v, aFn, dt) {
  const a1 = aFn(x, v);
  const x2 = x + v * dt / 2, v2 = v + a1 * dt / 2;
  const a2 = aFn(x2, v2);
  const x3 = x + v2 * dt / 2, v3 = v + a2 * dt / 2;
  const a3 = aFn(x3, v3);
  const x4 = x + v3 * dt, v4 = v + a3 * dt;
  const a4 = aFn(x4, v4);
  return [x + (dt / 6) * (v + 2 * v2 + 2 * v3 + v4), v + (dt / 6) * (a1 + 2 * a2 + 2 * a3 + a4)];
}

/** 有效数字友好输出。 */
export function sig(v, n = 3) {
  if (!Number.isFinite(v)) return '—';
  if (v === 0) return '0';
  const a = Math.abs(v);
  const d = Math.max(0, n - 1 - Math.floor(Math.log10(a)));
  return v.toFixed(Math.min(6, d));
}

/** 压缩气体/多粒子：按固定步长累积。 */
export const sum = arr => arr.reduce((s, v) => s + v, 0);
export const mean = arr => (arr.length ? sum(arr) / arr.length : 0);

/** 简单伪随机（可复现）。 */
export function rng(seed = 1) {
  let s = seed >>> 0 || 1;
  return () => {
    s ^= s << 13; s >>>= 0;
    s ^= s >> 17;
    s ^= s << 5; s >>>= 0;
    return s / 4294967296;
  };
}

/** 玻尔氢原子能级（eV）。 */
export const hydrogenE = n => -13.6057 / (n * n);
export const planckLambda = (Eev) => 1239.841984 / Eev; // nm

/** 斯涅尔定律求折射角（度），返回 null 表示全反射。 */
export function snell(n1, n2, theta1Deg) {
  const s = (n1 / n2) * Math.sin(theta1Deg * DEG);
  if (Math.abs(s) > 1) return null;
  return Math.asin(s) * RAD;
}
