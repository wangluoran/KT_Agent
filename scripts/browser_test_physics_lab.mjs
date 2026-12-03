/* 浏览器验收：用本机 Chrome/Edge headless 逐个打开实验页，读取 data-selftest 与画布非空。
   前置：先运行 node scripts/serve_physics_lab.mjs
   用法：node scripts/browser_test_physics_lab.mjs [--base http://127.0.0.1:8899] [--limit 71] */
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { writeFile, mkdir } from 'node:fs/promises';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const exec = promisify(execFile);
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const LAB = path.join(ROOT, 'public', 'physics-lab');
const { experiments } = await import(pathToFileURL(path.join(LAB, 'exp', 'index.js')).href + `?t=${Date.now()}`);
const argBase = process.argv.indexOf('--base');
const BASE = argBase > -1 ? process.argv[argBase + 1] : 'http://127.0.0.1:8899';

const CANDIDATES = [
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
];
const browser = CANDIDATES.find(p => existsSync(p));
if (!browser) throw new Error('未找到 Chrome/Edge');

async function runOne(exp) {
  const url = `${BASE}/physics-lab/${exp.id}/index.html?selftest=1`;
  const profile = path.join(process.env.TEMP || '.', `pl-profile-${process.pid}-${Math.random().toString(36).slice(2, 8)}`);
  const args = [
    '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--hide-scrollbars', '--window-size=1200,900', `--user-data-dir=${profile}`,
    '--virtual-time-budget=5000', '--dump-dom', url,
  ];
  try {
    const { stdout } = await exec(browser, args, { maxBuffer: 12 * 1024 * 1024, timeout: 60000 });
    const m = stdout.match(/data-selftest="([^"]+)"/);
    const idm = stdout.match(/data-selftest-id="([^"]+)"/);
    const rm = stdout.match(/data-selftest-readouts="([^"]+)"/);
    const err = stdout.match(/data-error="([^"]*)"/);
    const canvas = /<canvas[^>]*id="stage"[^>]*width="(\d+)"[^>]*height="(\d+)"/.exec(stdout);
    const taskOk = /id="sim-task"[^>]*>[^<]{6,}</.test(stdout);
    const readoutOk = /class="pl-read"/.test(stdout);
    const pm = stdout.match(/data-selftest-painted="(\d+)"/);
    const ok = m?.[1] === 'pass' && idm?.[1] === exp.id && Number(rm?.[1] || 0) >= 4
      && canvas && Number(canvas[1]) > 300 && taskOk && readoutOk;
    return { id: exp.id, ok, selftest: m?.[1] || null, idMatch: idm?.[1] === exp.id, readouts: Number(rm?.[1] || 0), painted: Number(pm?.[1] || 0), canvas: canvas ? `${canvas[1]}x${canvas[2]}` : null, taskOk, readoutOk, error: err?.[1] || null };
  } catch (e) {
    return { id: exp.id, ok: false, error: String(e.message || e).slice(0, 300) };
  }
}

const limitArg = process.argv.indexOf('--limit');
const list = experiments.slice(0, limitArg > -1 ? Number(process.argv[limitArg + 1]) : experiments.length);
const results = [];
const CONCURRENCY = 2;
let idx = 0;
async function worker() {
  while (idx < list.length) {
    const exp = list[idx++];
    const r = await runOne(exp);
    results.push(r);
    console.log(`${r.ok ? 'PASS' : 'FAIL'}  ${r.id}${r.ok ? '' : ' → ' + JSON.stringify(r)}`);
  }
}
await Promise.all(Array.from({ length: CONCURRENCY }, worker));

const ok = results.filter(r => r.ok).length;
await mkdir(path.join(ROOT, 'reports'), { recursive: true });
const out = path.join(ROOT, 'reports', 'physics-lab-browser.json');
await writeFile(out, JSON.stringify({ generated_at: new Date().toISOString(), browser, base: BASE, total: results.length, passed: ok, results }, null, 2), 'utf8');
console.log(`\n${ok}/${results.length} 浏览器通过；报告：${out}`);
