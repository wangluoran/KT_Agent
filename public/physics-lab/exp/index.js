/* 实验注册表：汇总全部实验模块，供运行器与构建脚本使用（无 DOM 依赖）。 */
import optics from './optics.js';
import mechanics1 from './mechanics1.js';
import mechanics2 from './mechanics2.js';
import waves from './waves.js';
import thermo from './thermo.js';
import em from './em.js';
import quantum from './quantum.js';

export const bundles = { optics, mechanics1, mechanics2, waves, thermo, em, quantum };
export const experiments = [...optics, ...mechanics1, ...mechanics2, ...waves, ...thermo, ...em, ...quantum];
export const registry = Object.fromEntries(experiments.map(e => [e.id, e]));

export const stats = {
  count: experiments.length,
  byCategory: experiments.reduce((m, e) => { m[e.category] = (m[e.category] || 0) + 1; return m; }, {}),
};
