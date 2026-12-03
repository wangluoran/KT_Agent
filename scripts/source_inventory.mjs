/* 源码盘点：为 71 个实验逐一定位 PhET 原源码目录，统计文件与关键源文件，输出 JSON + CSV。
   用法：node scripts/source_inventory.mjs [--src <PhET-source 路径>] */
import { readdir, stat, writeFile, mkdir, readFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const LAB = path.join(ROOT, 'public', 'physics-lab');
const srcArg = process.argv.indexOf('--src');
const SRC = srcArg > -1 ? path.resolve(process.argv[srcArg + 1]) : path.join(ROOT, '_phet_pkg', 'PhET-source');

const { experiments } = await import(pathToFileURL(path.join(LAB, 'exp', 'index.js')).href + `?t=${Date.now()}`);
const PLATFORM_DIR = { Java: 'simulations-java', Flash: 'simulations-flash', Flex: 'simulations-flex' };

async function walk(dir, acc = []) {
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const p = path.join(dir, entry.name);
    if (entry.isDirectory()) await walk(p, acc);
    else acc.push(p);
  }
  return acc;
}

const rows = [];
for (const exp of experiments) {
  const platform = exp.source?.platform || 'Java';
  const base = path.join(SRC, PLATFORM_DIR[platform] || 'simulations-java', 'simulations', exp.id);
  let files = [];
  try { files = await walk(base); } catch { files = []; }
  const byExt = {};
  for (const f of files) {
    const ext = path.extname(f).toLowerCase() || '(none)';
    byExt[ext] = (byExt[ext] || 0) + 1;
  }
  const codeExt = ['.java', '.scala', '.as', '.mxml', '.ts', '.js', '.xml'];
  const code = files.filter(f => codeExt.includes(path.extname(f).toLowerCase()))
    .map(f => path.relative(base, f).split(path.sep).join('/'))
    .sort((a, b) => a.split('/').length - b.split('/').length || a.localeCompare(b));
  rows.push({
    id: exp.id,
    title: exp.title,
    platform,
    source_path: `${PLATFORM_DIR[platform] || 'simulations-java'}/simulations/${exp.id}`,
    exists: files.length > 0,
    file_count: files.length,
    by_extension: byExt,
    key_files: code.slice(0, 12),
    has_zh_cn: files.some(f => f.includes('zh_CN')),
  });
  console.log(`${files.length ? 'OK ' : 'MISS'} ${exp.id} (${platform}) files=${files.length} code=${code.length}`);
}

const missing = rows.filter(r => !r.exists).map(r => r.id);
const report = {
  generated_at: new Date().toISOString(),
  source_root: SRC,
  total: rows.length,
  found: rows.length - missing.length,
  missing,
  rows,
};
await mkdir(path.join(ROOT, 'reports'), { recursive: true });
await writeFile(path.join(ROOT, 'reports', 'physics-lab-source-map.json'), JSON.stringify(report, null, 2), 'utf8');

const csv = ['id,title,platform,source_path,file_count,code_files,has_zh_cn,key_files']
  .concat(rows.map(r => [r.id, r.title, r.platform, r.source_path, r.file_count,
    r.key_files.length, r.has_zh_cn ? 'yes' : 'no', `"${r.key_files.slice(0, 5).join(' ')}"`].join(',')))
  .join('\n');
await writeFile(path.join(ROOT, 'reports', 'physics-lab-source-map.csv'), csv + '\n', 'utf8');
console.log(`\n${report.found}/${report.total} 找到源码；缺失：${missing.join(', ') || '无'}`);
