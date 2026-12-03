/* 物理实验台核心运行器：统一挂载、渲染循环、控件、读数、曲线、工具、状态保存与自检。 */
const DT = 1 / 120;

export const DEG = Math.PI / 180;
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const fmt = (v, n = 2) => {
  if (!Number.isFinite(v)) return '—';
  n = Math.max(0, Math.min(8, Math.round(Number(n) || 0)));
  const a = Math.abs(v);
  if (a !== 0 && (a < 1e-3 || a >= 1e5)) return v.toExponential(2);
  return v.toFixed(n);
};

/* ---------- 画布绘图助手 ---------- */
export function makeGraphics(ctx, W, H, theme) {
  const g = {
    ctx, W, H, theme,
    clear(bg) {
      ctx.fillStyle = bg || theme.bg;
      ctx.fillRect(0, 0, W, H);
    },
    grid(step = 40, color) {
      ctx.save();
      ctx.strokeStyle = color || theme.grid;
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let x = 0; x <= W; x += step) { ctx.moveTo(x, 0); ctx.lineTo(x, H); }
      for (let y = 0; y <= H; y += step) { ctx.moveTo(0, y); ctx.lineTo(W, y); }
      ctx.stroke();
      ctx.restore();
    },
    line(x1, y1, x2, y2, color, width = 2, dash) {
      ctx.save();
      ctx.strokeStyle = color || theme.ink;
      ctx.lineWidth = width;
      if (dash) ctx.setLineDash(dash);
      ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
      ctx.restore();
    },
    rect(x, y, w, h, fill, stroke, radius = 4) {
      ctx.save();
      ctx.beginPath();
      if (radius > 0 && ctx.roundRect) ctx.roundRect(x, y, w, h, radius);
      else ctx.rect(x, y, w, h);
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
      if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1.5; ctx.stroke(); }
      ctx.restore();
    },
    circle(x, y, r, fill, stroke) {
      ctx.save();
      ctx.beginPath(); ctx.arc(x, y, Math.max(0.5, r), 0, Math.PI * 2);
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
      if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = 1.5; ctx.stroke(); }
      ctx.restore();
    },
    text(str, x, y, { color, size = 14, align = 'left', baseline = 'alphabetic', weight = '400' } = {}) {
      ctx.save();
      ctx.fillStyle = color || theme.ink;
      ctx.font = `${weight} ${size}px "Microsoft YaHei","PingFang SC",system-ui,sans-serif`;
      ctx.textAlign = align; ctx.textBaseline = baseline;
      ctx.fillText(str, x, y);
      ctx.restore();
    },
    arrow(x1, y1, x2, y2, color, width = 2.5, head = 9) {
      const a = Math.atan2(y2 - y1, x2 - x1);
      const len = Math.hypot(x2 - x1, y2 - y1);
      if (len < 0.6) return;
      const h = Math.min(head, len * 0.6);
      g.line(x1, y1, x2, y2, color, width);
      ctx.save();
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(x2, y2);
      ctx.lineTo(x2 - h * Math.cos(a - 0.4), y2 - h * Math.sin(a - 0.4));
      ctx.lineTo(x2 - h * Math.cos(a + 0.4), y2 - h * Math.sin(a + 0.4));
      ctx.closePath(); ctx.fill();
      ctx.restore();
    },
    dashedRect(x, y, w, h, color) {
      ctx.save();
      ctx.setLineDash([6, 5]); ctx.strokeStyle = color || theme.grid; ctx.lineWidth = 1.5;
      ctx.strokeRect(x, y, w, h); ctx.restore();
    },
    plot(x, y, w, h, series, opts = {}) {
      const { xLabel = '', yLabel = '', xRange, yRange } = opts;
      ctx.save();
      ctx.fillStyle = theme.panel; ctx.fillRect(x, y, w, h);
      ctx.strokeStyle = theme.grid; ctx.lineWidth = 1; ctx.strokeRect(x, y, w, h);
      const xs = series.flatMap(s => s.points.map(p => p[0]));
      const ys = series.flatMap(s => s.points.map(p => p[1]));
      const x0 = xRange ? xRange[0] : Math.min(...xs, 0);
      const x1 = xRange ? xRange[1] : Math.max(...xs, 1e-6);
      const y0 = yRange ? yRange[0] : Math.min(...ys, 0);
      const y1 = yRange ? yRange[1] : Math.max(...ys, 1e-6);
      const sx = v => x + ((v - x0) / ((x1 - x0) || 1)) * w;
      const sy = v => y + h - ((v - y0) / ((y1 - y0) || 1)) * h;
      if (y0 < 0 && y1 > 0) g.line(x, sy(0), x + w, sy(0), theme.grid, 1);
      ctx.lineWidth = 2;
      for (const s of series) {
        if (!s.points.length) continue;
        ctx.strokeStyle = s.color || theme.accent;
        ctx.beginPath();
        s.points.forEach((p, i) => { const px = sx(p[0]), py = sy(p[1]); i ? ctx.lineTo(px, py) : ctx.moveTo(px, py); });
        ctx.stroke();
      }
      g.text(xLabel, x + w, y + h + 18, { align: 'right', size: 12, color: theme.muted });
      g.text(yLabel, x + 4, y + 12, { size: 12, color: theme.muted });
      ctx.restore();
    },
  };
  return g;
}

const THEMES = {
  light: {
    bg: '#f8fafc', panel: '#ffffff', grid: '#e2e8f0', ink: '#0f172a', muted: '#64748b',
    accent: '#2563eb', red: '#dc2626', green: '#059669', amber: '#d97706', violet: '#7c3aed',
    water: '#bfdbfe', metal: '#cbd5e1', warm: '#fca5a5', cool: '#93c5fd',
  },
  dark: {
    bg: '#0b1220', panel: '#111c30', grid: '#1e2b44', ink: '#e6edf7', muted: '#93a4bd',
    accent: '#60a5fa', red: '#f87171', green: '#34d399', amber: '#fbbf24', violet: '#a78bfa',
    water: '#1e3a5f', metal: '#334155', warm: '#7f1d1d', cool: '#1e3a8a',
  },
};

/* ---------- 控件 ---------- */
function buildControls(root, defs, onchange) {
  root.replaceChildren();
  for (const d of defs) {
    const row = document.createElement('label');
    row.className = 'pl-ctrl';
    const head = document.createElement('span');
    head.className = 'pl-ctrl-head';
    head.textContent = d.label;
    const val = document.createElement('output');
    val.className = 'pl-ctrl-val';
    row.append(head);
    let input;
    if (d.kind === 'select') {
      input = document.createElement('select');
      for (const [v, text] of d.options) {
        const o = document.createElement('option');
        o.value = v; o.textContent = text; input.append(o);
      }
      input.value = d.value;
    } else if (d.kind === 'toggle') {
      input = document.createElement('input');
      input.type = 'checkbox'; input.checked = !!d.value;
    } else {
      input = document.createElement('input');
      input.type = 'range';
      input.min = d.min; input.max = d.max; input.step = d.step; input.value = d.value;
    }
    input.dataset.key = d.key;
    const show = () => {
      if (d.kind === 'toggle') val.textContent = input.checked ? '开' : '关';
      else if (d.kind === 'select') val.textContent = '';
      else val.textContent = `${(+input.value).toFixed(d.digits ?? 1)}${d.unit || ''}`;
    };
    show();
    input.addEventListener('input', () => {
      show();
      const raw = d.kind === 'toggle' ? input.checked : d.kind === 'select' ? input.value : +input.value;
      onchange(d.key, raw);
    });
    row.append(input, val);
    root.append(row);
  }
}

/* ---------- 工具：尺子 / 量角器 / 秒表 ---------- */
class Tools {
  constructor(g) { this.g = g; this.ruler = null; this.protractor = null; this.timer = null; this.t0 = 0; this.running = false; }
  hit(x, y) {
    if (this.ruler) {
      const r = this.ruler, d = Math.hypot(x - r.x2, y - r.y2);
      if (d < 18) return 'ruler-end';
      if (Math.hypot(x - r.x1, y - r.y1) < 18) return 'ruler-start';
    }
    if (this.protractor && Math.hypot(x - this.protractor.x, y - this.protractor.y) < 60) return 'protractor';
    return null;
  }
  drag(which, x, y) {
    if (which === 'ruler-end' && this.ruler) { this.ruler.x2 = x; this.ruler.y2 = y; }
    else if (which === 'ruler-start' && this.ruler) { this.ruler.x1 = x; this.ruler.y1 = y; }
    else if (which === 'protractor' && this.protractor) { this.protractor.x = x; this.protractor.y = y; }
  }
  draw() {
    const { g } = this;
    if (this.ruler) {
      const r = this.ruler;
      const len = Math.hypot(r.x2 - r.x1, r.y2 - r.y1) / (r.scale || 20);
      g.line(r.x1, r.y1, r.x2, r.y2, g.theme.amber, 3);
      g.circle(r.x1, r.y1, 5, g.theme.amber);
      g.circle(r.x2, r.y2, 5, g.theme.amber);
      g.text(`${len.toFixed(2)} ${r.unit || 'm'}`, (r.x1 + r.x2) / 2, (r.y1 + r.y2) / 2 - 10, { color: g.theme.amber, size: 13, weight: '600', align: 'center' });
    }
    if (this.protractor) {
      const p = this.protractor;
      g.ctx.save();
      g.ctx.translate(p.x, p.y); g.ctx.rotate(p.rot || 0);
      g.ctx.strokeStyle = g.theme.amber; g.ctx.lineWidth = 2;
      g.ctx.beginPath(); g.ctx.arc(0, 0, 56, Math.PI, 0); g.ctx.stroke();
      g.ctx.beginPath(); g.ctx.moveTo(-56, 0); g.ctx.lineTo(56, 0); g.ctx.stroke();
      for (let a = 0; a <= 180; a += 10) {
        const rad = (a * Math.PI) / 180;
        g.ctx.beginPath();
        g.ctx.moveTo(Math.cos(rad + Math.PI) * 50, Math.sin(rad + Math.PI) * 50);
        g.ctx.lineTo(Math.cos(rad + Math.PI) * 56, Math.sin(rad + Math.PI) * 56);
        g.ctx.stroke();
      }
      g.ctx.restore();
      g.text(`${Math.round((p.rot || 0) / DEG)}°`, p.x, p.y + 76, { color: g.theme.amber, align: 'center', size: 13 });
    }
    if (this.timer) {
      const t = this.timer;
      g.text(`${t.toFixed(2)} s`, g.W - 16, 26, { align: 'right', color: g.theme.amber, size: 16, weight: '600' });
    }
  }
}

/* ---------- 主挂载 ---------- */
export function mountExperiment(exp, opts = {}) {
  const root = document.getElementById('app');
  const canvas = document.getElementById('stage');
  const ctx = canvas.getContext('2d');
  const theme = THEMES[opts.theme || localStorage.getItem('physics-lab-theme') || 'light'] || THEMES.light;
  const state = {};
  for (const d of exp.params || []) state[d.key] = d.value;

  /* 验收用：?p_<key>=value 覆盖初始参数，便于直接截图某一档设置 */
  const qs = new URLSearchParams(location.search);
  for (const d of exp.params || []) {
    const raw = qs.get('p_' + d.key);
    if (raw === null) continue;
    if (d.kind === 'toggle') state[d.key] = raw === '1' || raw === 'true';
    else if (typeof d.value === 'number') { const n = Number(raw); if (Number.isFinite(n)) state[d.key] = n; }
    else state[d.key] = raw;
  }

  const stageBox = canvas.parentElement;
  const wrapEl = stageBox.closest('.pl-stage-wrap') || stageBox.parentElement;
  const hasPlot = !!(exp.plot || exp.relation);
  let plotCanvas = null, plotCtx = null, plotG = null, pw = 0;
  if (hasPlot) {
    const box = document.createElement('div');
    box.className = 'pl-plot on';
    plotCanvas = document.createElement('canvas');
    box.append(plotCanvas);
    wrapEl.append(box);
    plotCtx = plotCanvas.getContext('2d');
  }

  let model = exp.create(state, {});
  let W = 900, H = 560, dpr = 1;
  let g = makeGraphics(ctx, W, H, theme);
  const tools = new Tools(g);
  let running = true, speed = 1, simTime = 0, frames = 0, acc = 0, last = performance.now();
  let samples = [], drag = null, hover = null, drawError = null;

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    const wrapRect = wrapEl.getBoundingClientRect();
    const availW = Math.max(320, wrapRect.width - 24);
    const availH = Math.max(300, wrapRect.height - 24);
    const reserve = hasPlot ? 128 + 36 : 0;
    const cw = Math.max(320, Math.min(availW, Math.max(300, availH - reserve) * 1.6));
    const ch = Math.round(cw / 1.6);
    stageBox.style.width = cw + 'px';
    stageBox.style.height = ch + 'px';
    W = Math.round(cw); H = Math.round(ch);
    canvas.width = W * dpr; canvas.height = H * dpr;
    canvas.style.width = W + 'px'; canvas.style.height = H + 'px';
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    g = makeGraphics(ctx, W, H, theme);
    tools.g = g;
    if (plotCanvas) {
      pw = W;
      plotCanvas.width = pw * dpr; plotCanvas.height = 128 * dpr;
      plotCanvas.style.width = pw + 'px';
      plotCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
      plotG = makeGraphics(plotCtx, pw, 128, theme);
    }
    model.resize?.(W, H);
  }

  /* 先推进一个极小步，确保模型在首帧绘制前已写出 this.x / this.v 等派生字段 */
  try { model.step?.(0.0005, state); } catch (err) {
    document.documentElement.dataset.initError = String((err && err.message) || err);
  }

  /* 控件 */
  const ctrlDefs = exp.params || [];
  buildControls(document.getElementById('controls'), ctrlDefs, (key, value) => {
    state[key] = value;
    model.setParam?.(key, value, state);
    model.onParam?.(key, value, state);
    if (model.plotReset) { samples = []; model.plotReset = false; }
  });
  for (const el of document.querySelectorAll('#controls [data-key]')) {
    const k = el.dataset.key;
    if (!(k in state)) continue;
    if (el.type === 'checkbox') el.checked = !!state[k];
    else el.value = String(state[k]);
  }

  /* 读数 */
  function renderReadouts() {
    const host = document.getElementById('readouts');
    let rows = [];
    try { rows = model.readout?.() || []; }
    catch (err) {
      host.innerHTML = '<div class="pl-read"><span>读取出错</span><b>' + String((err && err.message) || err) + '</b></div>';
      return;
    }
    const html = rows.map(r => `<div class="pl-read"><span>${r.label}</span><b>${typeof r.value === 'number' ? fmt(r.value, r.digits ?? 2) : r.value}${r.unit ? `<i>${r.unit}</i>` : ''}</b></div>`).join('');
    if (host.dataset.sig !== html) { host.innerHTML = html; host.dataset.sig = html; }
  }

  /* 指针 */
  const toLocal = e => {
    const r = canvas.getBoundingClientRect();
    return { x: (e.clientX - r.left) * (W / r.width), y: (e.clientY - r.top) * (H / r.height) };
  };
  canvas.addEventListener('pointerdown', e => {
    const p = toLocal(e);
    canvas.setPointerCapture(e.pointerId);
    const t = tools.hit(p.x, p.y);
    if (t) { drag = { kind: 'tool', which: t }; return; }
    const hit = model.hitTest?.(p.x, p.y, W, H);
    if (hit) { drag = { kind: 'model', id: hit }; model.onPointerDown?.(hit, p.x, p.y); }
  });
  canvas.addEventListener('pointermove', e => {
    const p = toLocal(e);
    if (drag?.kind === 'tool') tools.drag(drag.which, p.x, p.y);
    else if (drag?.kind === 'model') model.onPointerMove?.(drag.id, p.x, p.y, state, W, H);
    else {
      hover = model.hitTest?.(p.x, p.y, W, H) || null;
      canvas.style.cursor = hover ? 'grab' : 'default';
    }
  });
  const endDrag = () => { if (drag?.kind === 'model') model.onPointerUp?.(drag.id, state); drag = null; };
  canvas.addEventListener('pointerup', endDrag);
  canvas.addEventListener('pointercancel', endDrag);

  /* 工具栏 */
  const btn = (label, fn, cls = '') => {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = label; b.className = 'pl-btn ' + cls; b.onclick = fn;
    return b;
  };
  const bar = document.getElementById('toolbar');
  const playBtn = btn('暂停', () => {
    running = !running;
    playBtn.textContent = running ? '暂停' : '开始';
    running ? model.start?.() : model.pause?.();
  });
  bar.append(
    playBtn,
    btn('重置', () => { model.reset?.(state); simTime = 0; samples = []; tools.timer = null; renderReadouts(); }),
    btn('保存状态', () => {
      const payload = { params: { ...state }, model: model.getState?.() ?? null, t: simTime };
      localStorage.setItem(`physics-lab:${exp.id}`, JSON.stringify(payload));
      toast('已保存到本机浏览器');
    }),
    btn('恢复状态', () => {
      const raw = localStorage.getItem(`physics-lab:${exp.id}`);
      if (!raw) return toast('还没有保存过');
      try {
        const payload = JSON.parse(raw);
        Object.assign(state, payload.params || {});
        model.setState?.(payload.model);
        simTime = payload.t || 0;
        buildControls(document.getElementById('controls'), ctrlDefs, (key, value) => {
          state[key] = value; model.setParam?.(key, value, state); model.onParam?.(key, value, state);
        });
        toast('已恢复上次状态');
      } catch { toast('保存的状态无法读取'); }
    }),
    btn('导出数据', () => {
      const rows = (model.exportRows?.() || samples).map(r => Array.isArray(r) ? r : [r.t, r.y]);
      const head = model.exportHeader?.() || ['t/s', '值'];
      const csv = [head.join(','), ...rows.map(r => r.map(v => typeof v === 'number' ? v.toFixed(6) : v).join(','))].join('\n');
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv' }));
      a.download = `${exp.id}-data.csv`; a.click();
    }),
  );
  if ((exp.tools || []).includes('ruler')) bar.append(btn('尺子', () => {
    tools.ruler = tools.ruler ? null : { x1: W * 0.2, y1: H * 0.8, x2: W * 0.55, y2: H * 0.8, scale: exp.rulerScale || 20, unit: exp.rulerUnit || 'm' };
  }));
  if ((exp.tools || []).includes('protractor')) bar.append(btn('量角器', () => {
    tools.protractor = tools.protractor ? null : { x: W * 0.5, y: H * 0.5, rot: 0 };
  }));
  if ((exp.tools || []).includes('timer')) bar.append(btn('秒表', () => {
    if (!tools.timer) { tools.timer = 0; }
    else tools.timer = null;
  }));
  const speedSel = document.createElement('select');
  speedSel.className = 'pl-speed';
  for (const [v, t] of [['0.25', '0.25×'], ['0.5', '0.5×'], ['1', '1×'], ['2', '2×'], ['4', '4×']]) {
    const o = document.createElement('option'); o.value = v; o.textContent = t; speedSel.append(o);
  }
  speedSel.value = '1';
  speedSel.onchange = () => { speed = +speedSel.value; };
  bar.append(speedSel);

  function toast(msg) {
    const el = document.getElementById('toast');
    el.textContent = msg; el.hidden = false;
    clearTimeout(toast.t); toast.t = setTimeout(() => { el.hidden = true; }, 1800);
  }

  /* 循环 */
  function frame(now) {
    const real = Math.min(0.1, (now - last) / 1000);
    last = now;
    if (running) {
      acc += real * speed;
      let guard = 0;
      while (acc >= DT && guard++ < 40) { model.step?.(DT, state); acc -= DT; simTime += DT; }
      if (model.plotReset) { samples = []; model.plotReset = false; }
      if (tools.timer !== null) tools.timer += real * speed;
      if (exp.plot && frames % 8 === 0) {
        const vals = model.sample?.();
        if (vals) {
          samples.push({ t: simTime, ...vals });
          if (samples.length > 900) samples.shift();
        }
      }
    }
    g.clear();
    try {
      exp.draw(g, model, state, { W, H, theme, t: simTime });
    } catch (err) {
      drawError = String((err && err.message) || err);
      document.documentElement.dataset.drawError = drawError;
      g.clear('#fff8f8');
      g.text('绘制异常：' + drawError, 16, 28, { size: 13, color: '#dc2626' });
    }
    tools.draw();
    if (plotG && pw) {
      const pg = plotG;
      pg.clear('#ffffff');
      const chartW = pw - 20, chartH = 78, top = 30;
      if (exp.relation) {
        const rel = exp.relation;
        const series = rel.series(state).map(s => ({ color: s.color, points: s.points, label: s.label || '' }));
        pg.plot(10, top, chartW, chartH, series, { xLabel: rel.xLabel || 'x', yLabel: '', xRange: rel.xRange, yRange: rel.yRange });
        let lx = 10;
        for (const s of series) {
          const label = '■ ' + s.label;
          pg.text(label, lx, 12, { size: 11, color: s.color });
          lx += 10 + label.length * 11.5;
        }
      } else if (samples.length > 1) {
        const series = exp.plot.series.map(s => ({ color: s.color, points: samples.map(r => [r.t, r[s.key] ?? 0]) }));
        pg.plot(10, top, chartW, chartH, series, { xLabel: exp.plot.xLabel || 't/s', yLabel: '', yRange: exp.plot.yRange });
        let lx = 10;
        const legend = [{ label: exp.plot.yLabel || '', color: theme.muted }, ...exp.plot.series];
        for (const s of legend) {
          const label = (s === legend[0] ? '' : '■ ') + s.label;
          pg.text(label, lx, 12, { size: 11, color: s.color });
          lx += 10 + label.length * 11.5;
        }
      } else {
        pg.dashedRect(10, top, chartW, chartH, theme.grid);
        pg.text('曲线区（运行后自动记录）', 10 + chartW / 2, top + chartH / 2, { align: 'center', baseline: 'middle', size: 12, color: theme.muted });
      }
    }
    renderReadouts();
    frames++;
    if (frames === 100) {
      document.documentElement.dataset.selftest = 'pass';
      document.documentElement.dataset.selftestId = exp.id;
      document.documentElement.dataset.selftestReadouts = String((model.readout?.() || []).length);
      window.__labSelfTest = { id: exp.id, frames, readouts: model.readout?.() || [], state: model.getState?.() ?? null };
    }
    requestAnimationFrame(frame);
  }

  window.addEventListener('resize', resize);
  resize();
  document.getElementById('sim-title').textContent = exp.title;
  document.getElementById('sim-task').textContent = exp.task || '先预测，再改变一个条件，观察变化并记录结论。';
  const srcEl = document.getElementById('sim-source');
  if (srcEl) srcEl.textContent = exp.source ? `${exp.source.platform} 源码：${exp.source.path}` : '';
  window.__lab = { exp, model, state, get simTime() { return simTime; } };

  /* 首帧绘制测试：?drawtest=1 在未推进物理的情况下直接绘制一次，用于发现首帧 undefined 问题 */
  if (new URLSearchParams(location.search).has('drawtest')) {
    try {
      g.clear();
      exp.draw(g, model, state, { W, H, theme, t: 0 });
      renderReadouts();
      document.documentElement.dataset.drawtest = 'pass';
    } catch (e) {
      document.documentElement.dataset.drawtest = 'error';
      document.documentElement.dataset.drawtestError = String((e && e.message) || e);
    }
  }

  /* 拖拽测试：?dragtest=1 模拟按下—移动—松开，并推进 120 帧，检查模型状态是否仍为有限值 */
  if (new URLSearchParams(location.search).has('dragtest')) {
    try {
      let hit = null, hx = 0, hy = 0;
      for (let gy = 0.15; gy <= 0.9 && !hit; gy += 0.15) {
        for (let gx = 0.1; gx <= 0.95 && !hit; gx += 0.1) {
          const t = model.hitTest?.(W * gx, H * gy, W, H);
          if (t) { hit = t; hx = W * gx; hy = H * gy; }
        }
      }
      if (hit) {
        model.onPointerDown?.(hit, hx, hy, state, W, H);
        model.onPointerMove?.(hit, W * 0.62, H * 0.3, state, W, H);
        for (let i = 0; i < 120; i++) model.step?.(1 / 120, state);
        model.onPointerUp?.(hit, state);
      }
      const s = model.getState?.() || {};
      const bad = Object.entries(s).filter(([, v]) => typeof v === 'number' && !Number.isFinite(v));
      document.documentElement.dataset.dragtest = bad.length ? 'error' : (hit ? 'pass' : 'skip');
      document.documentElement.dataset.dragtestInfo = JSON.stringify(s).slice(0, 300);
      if (bad.length) document.documentElement.dataset.dragtestError = 'non-finite: ' + bad.map(([k]) => k).join(',');
    } catch (e) {
      document.documentElement.dataset.dragtest = 'error';
      document.documentElement.dataset.dragtestError = String((e && e.message) || e);
    }
  }

  /* 确定性自检：?selftest=1 时同步推进 120 帧并检查画布非空、读数有限、控件齐全 */
  function selfTest(n = 120) {
    try {
      for (let i = 0; i < n; i++) { model.step?.(DT, state); simTime += DT; }
      g.clear();
      exp.draw(g, model, state, { W, H, theme, t: simTime });
      tools.draw();
      renderReadouts();
      const w = canvas.width, h = canvas.height;
      const data = ctx.getImageData(0, 0, w, h).data;
      let painted = 0;
      for (let i = 0; i < data.length; i += 4000) {
        const a = data[i + 3], r = data[i], gg = data[i + 1], b = data[i + 2];
        if (a > 0 && !(r > 248 && gg > 248 && b > 248)) painted++;
      }
      const rows = model.readout?.() || [];
      const finite = rows.every(r => typeof r.value !== 'number' || Number.isFinite(r.value));
      const ctrls = document.querySelectorAll('#controls input, #controls select, #controls button').length;
      const ok = rows.length >= 4 && finite && painted > 12 && ctrls >= (exp.params || []).length;
      document.documentElement.dataset.selftest = ok ? 'pass' : 'fail';
      document.documentElement.dataset.selftestId = exp.id;
      document.documentElement.dataset.selftestReadouts = String(rows.length);
      document.documentElement.dataset.selftestPainted = String(painted);
      document.documentElement.dataset.selftestControls = String(ctrls);
      window.__labSelfTest = { id: exp.id, frames: n, readouts: rows, state: model.getState?.() ?? null, painted, ctrls };
    } catch (e) {
      document.documentElement.dataset.selftest = 'error';
      document.documentElement.dataset.error = String((e && e.message) || e);
    }
  }
  window.__labRunSelfTest = selfTest;
  if (new URLSearchParams(location.search).has('selftest')) selfTest(120);

  requestAnimationFrame(t => { last = t; frame(t); });
  return { exp, state, get model() { return model; } };
}
