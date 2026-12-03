/* 构建：为每个实验生成 /physics-lab/<id>/index.html 与 registry.json。
   用法：node scripts/build_physics_lab.mjs            （生成页面与注册表）
        node scripts/build_physics_lab.mjs --check     （只检查，不写文件） */
import { readFile, writeFile, mkdir, readdir } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const LAB = path.join(ROOT, 'public', 'physics-lab');
const registry = await import(pathToFileURL(path.join(LAB, 'exp', 'index.js')).href + `?t=${Date.now()}`);
const { experiments, registry: map, stats } = registry;

const check = process.argv.includes('--check');

const PAGE = (exp) => `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>${exp.title} · 物理实验台</title>
<link rel="stylesheet" href="../_shared/core.css">
</head>
<body>
<div class="pl-shell">
  <header class="pl-top">
    <a href="/lab.html">← 物理实验台</a>
    <h1 id="sim-title">${exp.title}</h1>
    <span class="pl-sub">${exp.category} · 本地运行 · 无需联网</span>
  </header>
  <div class="pl-body">
    <div class="pl-stage-wrap">
      <div class="pl-stage-box">
        <canvas id="stage" width="900" height="560" aria-label="${exp.title}实验画布"></canvas>
        <div id="toolbar"></div>
        <div id="toast" hidden></div>
      </div>
    </div>
    <aside class="pl-side">
      <section><h2>实验任务</h2><p id="sim-task"></p></section>
      <section><h2>参数</h2><div id="controls"></div></section>
      <section><h2>实时读数</h2><div id="readouts"></div></section>
      <section><h2>来源与许可</h2>
        <p id="sim-source"></p>
        <p class="pl-credit">物理模型依据 PhET Interactive Simulations（University of Colorado Boulder，CC BY 4.0）公开源码重实现为中文浏览器模块；未复制原美术资源，原源码与许可随包保留。</p>
      </section>
    </aside>
  </div>
</div>
<script>
window.addEventListener('error', e => { document.documentElement.dataset.selftest = 'error'; document.documentElement.dataset.error = String(e.message || e); });
window.addEventListener('unhandledrejection', e => { document.documentElement.dataset.selftest = 'error'; document.documentElement.dataset.error = String((e.reason && e.reason.message) || e.reason); });
</script>
<script type="module">
import { mountExperiment } from '../_shared/core.js';
import { registry } from '../exp/index.js';
const id = decodeURIComponent(location.pathname.split('/').filter(Boolean).pop() === 'index.html'
  ? location.pathname.split('/').filter(Boolean).slice(-2)[0] : '${exp.id}');
const exp = registry[id] || registry['${exp.id}'];
if (!exp) {
  document.body.innerHTML = '<p style="padding:24px">实验未注册：' + id + '</p>';
  document.documentElement.dataset.selftest = 'missing';
} else {
  try { mountExperiment(exp); }
  catch (err) {
    document.documentElement.dataset.selftest = 'error';
    document.documentElement.dataset.error = String((err && err.message) || err);
  }
}
</script>
</body>
</html>
`;

const rows = [];
const seen = new Set();
for (const exp of experiments) {
  if (seen.has(exp.id)) throw new Error('重复的实验 ID: ' + exp.id);
  seen.add(exp.id);
  const required = ['id', 'title', 'category', 'source', 'create', 'draw'];
  for (const key of required) if (!exp[key]) throw new Error(`${exp.id} 缺少字段 ${key}`);
  const dir = path.join(LAB, exp.id);
  const file = path.join(dir, 'index.html');
  if (!check) {
    await mkdir(dir, { recursive: true });
    await writeFile(file, PAGE(exp), 'utf8');
  } else if (!existsSync(file)) {
    throw new Error('缺少页面：' + file);
  }
  rows.push({
    id: exp.id,
    title: exp.title,
    english_title: exp.en || '',
    category: exp.category,
    topics: exp.topics || [],
    task: exp.task || '',
    source: exp.source,
    url: `/physics-lab/${exp.id}/index.html`,
    entry: `public/physics-lab/${exp.id}/index.html`,
    params: (exp.params || []).map(p => ({ key: p.key, label: p.label, kind: p.kind || 'range', min: p.min, max: p.max, step: p.step, unit: p.unit || '' })),
    tools: exp.tools || [],
    plot: !!exp.plot,
    relation: !!exp.relation,
    credit: 'PhET Interactive Simulations · University of Colorado Boulder · CC BY 4.0（中文浏览器重实现）',
    status: {
      inventory: 'done',
      model: 'ported',
      interaction: 'implemented',
      numeric: 'pending',
      browser: 'pending',
    },
  });
}

const expected = JSON.parse(await readFile(path.join(ROOT, 'handoff', 'inventory.json'), 'utf8'));
const expectedIds = expected.pending.map(p => p.id).sort();
const gotIds = rows.map(r => r.id).sort();
const missing = expectedIds.filter(id => !gotIds.includes(id));
const extra = gotIds.filter(id => !expectedIds.includes(id));

const out = {
  schema: 'kt-physics-lab/1',
  generated_at: new Date().toISOString(),
  count: rows.length,
  expected_count: expectedIds.length,
  missing,
  extra,
  by_category: stats.byCategory,
  experiments: rows,
};

if (!check) {
  await writeFile(path.join(LAB, 'registry.json'), JSON.stringify(out, null, 2), 'utf8');
}
console.log(JSON.stringify({ count: rows.length, expected: expectedIds.length, missing, extra, by_category: stats.byCategory }, null, 2));
if (missing.length) process.exitCode = 2;


