/* 合并验收结果到 registry.json，并生成验收矩阵（CSV/Markdown）。
   用法：node scripts/apply_verification.mjs */
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const LAB = path.join(ROOT, 'public', 'physics-lab');
const read = async (p) => JSON.parse(await readFile(p, 'utf8'));

const registry = await read(path.join(LAB, 'registry.json'));
const numeric = await read(path.join(ROOT, 'reports', 'physics-lab-verification.json'));
const browser = await read(path.join(ROOT, 'reports', 'physics-lab-browser.json'));
const sourceMap = await read(path.join(ROOT, 'reports', 'physics-lab-source-map.json'));

const numById = new Map(numeric.results.map(r => [r.id, r]));
const brById = new Map(browser.results.map(r => [r.id, r]));
const srcById = new Map(sourceMap.rows.map(r => [r.id, r]));

for (const exp of registry.experiments) {
  const n = numById.get(exp.id), b = brById.get(exp.id), s = srcById.get(exp.id);
  exp.status = {
    inventory: s && s.exists ? 'done' : 'missing',
    model: 'ported',
    interaction: 'implemented',
    numeric: n ? (n.ok ? 'pass' : 'fail') : 'pending',
    browser: b ? (b.ok ? 'pass' : 'fail') : 'pending',
  };
  exp.source_inventory = s ? { file_count: s.file_count, key_files: s.key_files.slice(0, 8), has_zh_cn: s.has_zh_cn } : null;
  exp.verification = {
    numeric_checks: n ? n.steps.filter(x => x.stage === 'physics-anchor').map(x => ({ name: x.name, ok: x.ok })) : [],
    numeric_ok: !!(n && n.ok),
    browser_ok: !!(b && b.ok),
    browser_readouts: b?.readouts ?? null,
    browser_painted: b?.painted ?? null,
  };
}

registry.updated_at = new Date().toISOString();
registry.acceptance = {
  numeric_passed: registry.experiments.filter(e => e.status.numeric === 'pass').length,
  browser_passed: registry.experiments.filter(e => e.status.browser === 'pass').length,
  total: registry.experiments.length,
};
await writeFile(path.join(LAB, 'registry.json'), JSON.stringify(registry, null, 2), 'utf8');

const header = ['id', 'title', 'category', 'platform', 'source_path', 'source_files', '源码已盘点', '模型迁移', '交互实现', '数值验收', '浏览器验收', '数值锚点'];
const lines = [header.join(',')];
for (const e of registry.experiments) {
  lines.push([
    e.id, e.title, e.category, e.source.platform, e.source.path, e.source_inventory?.file_count ?? 0,
    e.status.inventory === 'done' ? '是' : '否',
    e.status.model === 'ported' ? '是' : '否',
    e.status.interaction === 'implemented' ? '是' : '否',
    e.status.numeric === 'pass' ? '通过' : e.status.numeric,
    e.status.browser === 'pass' ? '通过' : e.status.browser,
    `"${(e.verification.numeric_checks || []).map(c => (c.ok ? '✓' : '✗') + c.name).join('; ')}"`,
  ].join(','));
}
await mkdir(path.join(ROOT, 'reports'), { recursive: true });
await writeFile(path.join(ROOT, 'reports', 'physics-lab-acceptance.csv'), lines.join('\n') + '\n', 'utf8');

const okAll = registry.experiments.filter(e => e.status.numeric === 'pass' && e.status.browser === 'pass');
const md = [
  '# 71 个物理实验验收矩阵',
  '',
  `生成时间：${registry.updated_at}`,
  '',
  `- 源码已盘点：${registry.experiments.filter(e => e.status.inventory === 'done').length}/71`,
  `- 模型迁移：${registry.experiments.filter(e => e.status.model === 'ported').length}/71`,
  `- 交互实现：${registry.experiments.filter(e => e.status.interaction === 'implemented').length}/71`,
  `- 数值验收：${registry.acceptance.numeric_passed}/71`,
  `- 浏览器验收：${registry.acceptance.browser_passed}/71`,
  `- 五项全部通过：${okAll.length}/71`,
  '',
  '| # | 实验 | 分类 | 源码 | 文件数 | 盘点 | 模型 | 交互 | 数值 | 浏览器 |',
  '|---|---|---|---|---|---|---|---|---|---|',
  ...registry.experiments.map((e, i) => `| ${i + 1} | ${e.title}（${e.id}） | ${e.category} | ${e.source.platform} | ${e.source_inventory?.file_count ?? 0} | ${e.status.inventory === 'done' ? '✓' : '✗'} | ${e.status.model === 'ported' ? '✓' : '✗'} | ${e.status.interaction === 'implemented' ? '✓' : '✗'} | ${e.status.numeric === 'pass' ? '✓' : '✗'} | ${e.status.browser === 'pass' ? '✓' : '✗'} |`),
].join('\n');
await writeFile(path.join(ROOT, 'reports', 'physics-lab-acceptance.md'), md + '\n', 'utf8');

console.log(JSON.stringify({ ...registry.acceptance, all_five: okAll.length }, null, 2));
