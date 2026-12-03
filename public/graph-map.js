/* 知识地图：力导向知识图谱 + 先修链 + 学生状态；无第三方依赖。 */
(function () {
  'use strict';

  var NS = 'http://www.w3.org/2000/svg';
  var STATUS = {
    unseen: '未学', attempted: '尝试过', assisted: '提示下完成',
    independent: '独立完成', transferred: '迁移完成', retained: '保持',
    unstable: '不稳定'
  };
  var MASTERED = { independent: 1, transferred: 1, retained: 1 };
  var S = null;

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function svg(tag, attrs) {
    var n = document.createElementNS(NS, tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    return n;
  }
  function esc(s) {
    return String(s === undefined || s === null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function pct(v) { return v === null || v === undefined ? '—' : Math.round(Number(v) * 100) + '%'; }
  function num(v, d) { return v === null || v === undefined ? '—' : Number(v).toFixed(d === undefined ? 2 : d); }

  function fetchJSON(url, token) {
    return fetch(url, { headers: token ? { 'X-Token': token } : {} }).then(function (r) {
      return r.text().then(function (text) {
        var data = {};
        try { data = text ? JSON.parse(text) : {}; } catch (e) { data = {}; }
        if (!r.ok) {
          var err = new Error(r.status === 401 ? '登录已失效，请重新登录' :
            (typeof data.detail === 'string' ? data.detail : ('请求失败 HTTP ' + r.status)));
          err.status = r.status; throw err;
        }
        return data;
      });
    });
  }

  function render(opts) {
    S = {
      token: opts.token || '', mount: opts.mount,
      onStart: opts.onStart || function () {},
      data: null, selected: null, module: '', q: '', weak: false,
      dueOnly: false, crossOnly: false, related: false, list: false, zoom: 1,
      viewport: null, inspector: null, mini: null, svg: null,
      nodes: [], bands: [], W: 0, H: 0
    };
    S.mount.innerHTML = '<div class="gm-loading"><span></span>正在点亮知识地图…</div>';
    load();
  }

  function load() {
    fetchJSON('/api/graph/map', S.token).then(function (d) {
      S.data = d;
      build();
    }).catch(function (e) {
      S.mount.innerHTML = '<div class="gm-error">地图加载失败：' + esc(e.message) +
        '<button class="gm-btn" id="gmRetry">重试</button></div>';
      var b = document.getElementById('gmRetry');
      if (b) b.onclick = load;
    });
  }

  function build() {
    var d = S.data;
    var dueCount = Object.keys(d.overlay || {}).filter(function (k) { return (d.overlay[k] || {}).due; }).length;
    var crossCount = (d.edges || []).filter(function (e) { return e.cross_chapter; }).length;
    S.mount.innerHTML =
      '<div class="gm-shell">' +
        '<div class="gm-hero">' +
          '<div><div class="gm-kicker">LEARNING MAP · ' + esc(d.graph_version || '') + '</div>' +
            '<h2>知识地图</h2><p>先修关系、掌握状态、到期复习，一张图看清。</p></div>' +
          '<div class="gm-stats">' +
            '<div><b>' + (d.stats.concepts || 0) + '</b><span>概念</span></div>' +
            '<div><b>' + (d.stats.edges || 0) + '</b><span>概念边</span></div>' +
            '<div><b>' + dueCount + '</b><span>到期</span></div>' +
            '<div><b>' + crossCount + '</b><span>跨章节</span></div>' +
          '</div>' +
        '</div>' +
        '<div class="gm-toolbar">' +
          '<label class="gm-search"><span>⌕</span><input id="gmSearch" type="search" placeholder="搜索概念…"></label>' +
          '<select class="gm-select" id="gmModule"><option value="">全部模块</option></select>' +
          '<button class="gm-chip" data-filter="weak">只看薄弱</button>' +
          '<button class="gm-chip" data-filter="due">只看到期</button>' +
          '<button class="gm-chip" data-filter="cross">跨章节</button>' +
          '<label class="gm-switch"><input id="gmRelated" type="checkbox"><span></span>相关边</label>' +
          '<div class="gm-sp"></div>' +
          '<div class="gm-tools">' +
            '<button class="gm-icon" id="gmOut" title="缩小">−</button>' +
            '<button class="gm-icon" id="gmIn" title="放大">＋</button>' +
            '<button class="gm-btn" id="gmFit">适应</button>' +
            '<button class="gm-btn" id="gmList">列表</button>' +
          '</div>' +
        '</div>' +
        '<div class="gm-stage">' +
          '<div class="gm-canvas">' +
            '<div class="gm-viewport" id="gmViewport"></div>' +
            '<div class="gm-legend">' +
              '<span><i class="unseen"></i>未学</span><span><i class="attempted"></i>尝试</span>' +
              '<span><i class="assisted"></i>提示</span><span><i class="independent"></i>独立</span>' +
              '<span><i class="transferred"></i>迁移</span><span><i class="retained"></i>保持</span>' +
              '<span><i class="unstable"></i>不稳</span><span><i class="due"></i>到期</span>' +
              '<span><i class="cross"></i>跨章节</span>' +
            '</div>' +
            '<div class="gm-mini" id="gmMini"></div>' +
          '</div>' +
          '<aside class="gm-inspector" id="gmInspector"></aside>' +
        '</div>' +
      '</div>';

    S.viewport = document.getElementById('gmViewport');
    S.inspector = document.getElementById('gmInspector');
    S.mini = document.getElementById('gmMini');

    var sel = document.getElementById('gmModule');
    (d.modules || []).forEach(function (m) {
      var o = el('option', '', m); o.value = m; sel.appendChild(o);
    });
    sel.onchange = function () { S.module = sel.value; paint(); };
    document.getElementById('gmSearch').oninput = function (e) { S.q = e.target.value.trim(); paint(); };
    document.getElementById('gmRelated').onchange = function (e) { S.related = e.target.checked; paint(); };
    document.querySelectorAll('[data-filter]').forEach(function (b) {
      b.onclick = function () {
        var f = b.dataset.filter;
        if (f === 'weak') { S.weak = !S.weak; b.classList.toggle('on', S.weak); }
        if (f === 'due') { S.dueOnly = !S.dueOnly; b.classList.toggle('on', S.dueOnly); }
        if (f === 'cross') { S.crossOnly = !S.crossOnly; b.classList.toggle('on', S.crossOnly); }
        paint();
      };
    });
    document.getElementById('gmOut').onclick = function () { zoomBy(-0.1); };
    document.getElementById('gmIn').onclick = function () { zoomBy(0.1); };
    document.getElementById('gmFit').onclick = fit;
    document.getElementById('gmList').onclick = function () {
      S.list = !S.list;
      document.getElementById('gmList').textContent = S.list ? '地图' : '列表';
      paint();
    };
    S.viewport.addEventListener('scroll', function () { updateMini(); });
    S.viewport.addEventListener('wheel', function (e) {
      if (!e.ctrlKey) return;
      e.preventDefault();
      zoomBy(e.deltaY < 0 ? 0.08 : -0.08);
    }, { passive: false });
    S.viewport.addEventListener('pointerdown', panStart);
    S.viewport.addEventListener('click', function (e) {
      if (S.selected && !(e.target.closest && e.target.closest('.gm-node'))) clearSelection();
    });
    window.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && S.selected) clearSelection();
    });
    renderInspector(null);
    paint();
    requestAnimationFrame(fit);
  }

  function visibleEdge(e) {
    return e.rel !== 'related_to' || S.related || e.cross_chapter;
  }

  function neighborhood() {
    if (!S.selected) return null;
    var set = {}; set[S.selected] = 1;
    (S.data.edges || []).forEach(function (e) {
      if (!visibleEdge(e)) return;
      if (e.source === S.selected) set[e.target] = 1;
      if (e.target === S.selected) set[e.source] = 1;
    });
    return set;
  }

  function filtered() {
    var d = S.data, q = S.q.toLowerCase();
    return (d.nodes || []).filter(function (n) {
      if (n.type !== 'concept') return false;
      if (S.module && n.module !== S.module) return false;
      if (q && String(n.label).toLowerCase().indexOf(q) < 0) return false;
      var ov = (d.overlay || {})[n.id] || {};
      var st = ov.status || 'unseen';
      if (S.weak) {
        if (MASTERED[st] || st === 'unseen') return false;
        if (st !== 'unstable' && st !== 'attempted' && st !== 'assisted' &&
            (ov.m === null || ov.m === undefined || Number(ov.m) >= 0.45)) return false;
      }
      if (S.dueOnly && !ov.due) return false;
      if (S.crossOnly) {
        var cross = {};
        (S.data.edges || []).forEach(function (e) {
          if (e.cross_chapter) { cross[e.source] = 1; cross[e.target] = 1; }
        });
        if (!cross[n.id]) return false;
      }
      var near = neighborhood();
      if (near && !near[n.id]) return false;
      return true;
    });
  }

  function hash(s) {
    var h = 2166136261;
    for (var i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
    return h >>> 0;
  }

  function moduleColor(name) {
    var h = hash(String(name || ''));
    return 'hsl(' + (h % 360) + ', 42%, 52%)';
  }

  function chapterOf(module) {
    var p = String(module || '其他').split('·')[0];
    return ({ '八上': '八年级上', '八下': '八年级下', '九年级': '九年级' })[p] || p || '其他';
  }

  function layout(nodes) {
    var groups = {};
    nodes.forEach(function (n) {
      var ch = chapterOf(n.module);
      if (!groups[ch]) groups[ch] = {};
      var m = n.module || '其他';
      if (!groups[ch][m]) groups[ch][m] = [];
      groups[ch][m].push(n);
    });
    var order = Object.keys(groups).sort(function (a, b) {
      var rank = { '八年级上': 1, '八年级下': 2, '九年级': 3 };
      return (rank[a] || 9) - (rank[b] || 9) || a.localeCompare(b);
    });
    var cx = 800, cy = 560;
    var root = { id: 'virtual:physics', type: 'root', label: '物理', _x: cx, _y: cy, _r: 50 };
    var chapters = [], modules = [];
    order.forEach(function (ch, ci) {
      var ca = -Math.PI / 2 + ci * (Math.PI * 2 / order.length);
      var cn = { id: 'virtual:chapter:' + ch, type: 'chapter', label: ch,
                 _x: cx + Math.cos(ca) * 195, _y: cy + Math.sin(ca) * 195, _r: 31 };
      chapters.push(cn);
      var modNames = Object.keys(groups[ch]).sort(function (a, b) { return a.localeCompare(b); });
      var span = Math.min(1.45, (Math.PI * 2 / order.length) * 0.74);
      modNames.forEach(function (m, mi) {
        var ma = ca + (mi - (modNames.length - 1) / 2) * (span / Math.max(1, modNames.length));
        var mn = { id: 'virtual:module:' + m, type: 'module', label: m, module: m,
                   _x: cx + Math.cos(ma) * 340, _y: cy + Math.sin(ma) * 340, _r: 21 };
        modules.push(mn);
        var items = groups[ch][m].slice().sort(function (a, b) {
          return (a.level - b.level) || a.label.localeCompare(b.label);
        });
        items.forEach(function (n, ni) {
          var ring = 455 + (ni % 2) * 68;
          var ang = ma + (ni - (items.length - 1) / 2) * 0.145;
          n._x = cx + Math.cos(ang) * ring;
          n._y = cy + Math.sin(ang) * ring;
          n._r = 16 + Math.min(8, ((n.item_count || 0) * 0.7));
        });
      });
    });
    return { root: root, chapters: chapters, modules: modules, W: 1600, H: 1120 };
  }

  function paint() {
    if (!S.data) return;
    if (S.list) { renderList(); return; }
    var nodes = filtered();
    S.nodes = nodes;
    if (!nodes.length) {
      S.viewport.innerHTML = '<div class="gm-empty">没有符合条件的概念。试试清除筛选。</div>';
      S.mini.innerHTML = '';
      return;
    }
    var edgesAll = S.data.edges || [];
    var box = layout(nodes);
    S.W = box.W; S.H = box.H;
    var svgRoot = svg('svg', {
      viewBox: '0 0 ' + box.W + ' ' + box.H,
      width: Math.round(box.W * S.zoom), height: Math.round(box.H * S.zoom),
      role: 'img', 'aria-label': '知识图谱'
    });
    svgRoot.appendChild(defs());
    var visible = {};
    nodes.forEach(function (n) { visible[n.id] = n; });

    function line(a, b, cls) {
      svgRoot.appendChild(svg('path', {
        d: 'M ' + a._x + ' ' + a._y + ' L ' + b._x + ' ' + b._y,
        class: 'gm-edge ' + cls
      }));
    }

    // 物理 → 章节 → 模块 → 概念
    box.chapters.forEach(function (ch) { line(box.root, ch, 'hub'); });
    box.modules.forEach(function (m) {
      var ch = chaptersFor(m).find(Boolean);
      if (ch) line(ch, m, 'branch');
      nodes.filter(function (n) { return n.module === m.module; }).forEach(function (n) {
        line(m, n, 'branch');
      });
    });

    function chaptersFor(m) {
      return box.chapters.filter(function (c) {
        return chapterOf(m.module) === c.label;
      });
    }

    // 概念之间的先修/相关/跨章节边
    edgesAll.forEach(function (e) {
      if (!visible[e.source] || !visible[e.target]) return;
      if (e.rel === 'related_to' && !S.related && !e.cross_chapter) return;
      var a = visible[e.source], b = visible[e.target];
      var dx = b._x - a._x, dy = b._y - a._y;
      var mx = (a._x + b._x) / 2 - dy * 0.08;
      var my = (a._y + b._y) / 2 + dx * 0.08;
      var p = svg('path', {
        d: 'M ' + a._x + ' ' + a._y + ' Q ' + mx + ' ' + my + ' ' + b._x + ' ' + b._y,
        class: 'gm-edge' + (e.rel === 'related_to' ? ' related' : '') +
          (e.cross_chapter ? ' cross' : '')
      });
      if (e.rel === 'prereq_of') p.setAttribute('marker-end', 'url(#gmArrow)');
      svgRoot.appendChild(p);
    });

    function pseudo(n, cls) {
      var g = svg('g', {
        class: 'gm-node ' + cls,
        transform: 'translate(' + n._x + ',' + n._y + ')',
        'aria-label': n.label
      });
      g.appendChild(svg('circle', { class: 'gm-halo', r: n._r + 8, fill: n.type === 'root' ? '#175d55' : moduleColor(n.module || n.label) }));
      g.appendChild(svg('circle', { class: 'gm-dot', r: n._r }));
      var label = svg('text', { x: 0, y: n._r + 16, class: 'gm-label' + (n.type === 'root' ? ' root-label' : '') });
      label.textContent = n.type === 'module' ? (n.label.split('·').pop() || n.label) : n.label;
      g.appendChild(label);
      var tip = svg('title');
      tip.textContent = n.type === 'root' ? '初中物理' : n.label;
      g.appendChild(tip);
      svgRoot.appendChild(g);
    }
    pseudo(box.root, 'type-root');
    box.chapters.forEach(function (c) { pseudo(c, 'type-chapter'); });
    box.modules.forEach(function (m) { pseudo(m, 'type-module'); });

    nodes.forEach(function (n, idx) {
      var ov = (S.data.overlay || {})[n.id] || {};
      var st = ov.status || 'unseen';
      var r = n._r || 18;
      var color = moduleColor(n.module);
      var g = svg('g', {
        class: 'gm-node st-' + st + (S.selected === n.id ? ' sel' : ''),
        transform: 'translate(' + n._x + ',' + n._y + ')',
        tabindex: '0', role: 'button',
        'aria-label': n.label + '，' + (STATUS[st] || st)
      });
      g.style.animationDelay = Math.min(idx * 8, 400) + 'ms';
      g.appendChild(svg('circle', { class: 'gm-halo', r: r + 7, fill: color }));
      g.appendChild(svg('circle', { class: 'gm-dot', r: r }));
      if (ov.due) g.appendChild(svg('circle', { class: 'gm-ring', r: r + 3.5 }));
      if (ov.active_misconceptions) {
        g.appendChild(svg('circle', { class: 'gm-misc-dot', cx: r * 0.72, cy: -r * 0.72, r: 3.6 }));
      }
      var label = svg('text', { x: 0, y: r + 15, class: 'gm-label' });
      label.textContent = n.label.length > 8 ? n.label.slice(0, 8) + '…' : n.label;
      g.appendChild(label);
      var tip = svg('title');
      tip.textContent = n.label + ' · ' + (STATUS[st] || st) +
        (ov.m !== null && ov.m !== undefined ? ' · 掌握 ' + pct(ov.m) : '') +
        (ov.due ? ' · 到期' : '') + ' · ' + (n.module || '');
      g.appendChild(tip);
      g.addEventListener('click', function (ev) { ev.stopPropagation(); select(n); });
      g.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); select(n); }
      });
      svgRoot.appendChild(g);
    });

    var keepX = S.viewport.scrollLeft, keepY = S.viewport.scrollTop;
    S.viewport.innerHTML = '';
    S.viewport.appendChild(svgRoot);
    S.viewport.scrollLeft = keepX;
    S.viewport.scrollTop = keepY;
    S.svg = svgRoot;
    updateMini();
  }

  function defs() {
    var d = svg('defs');
    var grad = svg('linearGradient', { id: 'gmEdgeGrad', x1: '0', y1: '0', x2: '1', y2: '0' });
    grad.appendChild(svg('stop', { offset: '0%', 'stop-color': '#8fb3ce' }));
    grad.appendChild(svg('stop', { offset: '100%', 'stop-color': '#175d55' }));
    d.appendChild(grad);
    var marker = svg('marker', {
      id: 'gmArrow', viewBox: '0 0 10 10', refX: '9', refY: '5',
      markerWidth: '6', markerHeight: '6', orient: 'auto-start-reverse'
    });
    marker.appendChild(svg('path', { d: 'M 0 0 L 10 5 L 0 10 z', fill: '#b8c4c0' }));
    d.appendChild(marker);
    var f = svg('filter', { id: 'gmGlow', x: '-30%', y: '-30%', width: '160%', height: '160%' });
    f.appendChild(svg('feDropShadow', {
      dx: '0', dy: '6', stdDeviation: '8', 'flood-color': '#175d55', 'flood-opacity': '0.18'
    }));
    d.appendChild(f);
    return d;
  }

  function focusSet() {
    return neighborhood();
  }

  function clearSelection() {
    S.selected = null;
    paint();
    renderInspector(null);
  }

  function select(n) {
    S.selected = n.id;
    paint();
    renderInspector(n, null, null, true, null);
    Promise.all([
      fetchJSON('/api/graph/node?node=' + encodeURIComponent(n.id), S.token),
      fetchJSON('/api/kt/readiness?concept=' + encodeURIComponent(n.label), S.token).catch(function () { return {}; })
    ]).then(function (res) { renderInspector(n, res[0], null, false, res[1]); })
      .catch(function (e) { renderInspector(n, null, e.message, false, null); });
  }

  function crossSection(n) {
    var labels = {};
    (S.data.nodes || []).forEach(function (x) { labels[x.id] = x.label; });
    var links = (S.data.edges || []).filter(function (e) {
      return e.cross_chapter && (e.source === n.id || e.target === n.id);
    }).map(function (e) {
      return labels[e.source === n.id ? e.target : e.source];
    }).filter(Boolean).slice(0, 8);
    if (!links.length) return '';
    return '<div class="gm-section"><h4>跨章节连接</h4><div class="gm-links">' +
      links.map(function (x) { return '<span class="gm-link cross">' + esc(x) + '</span>'; }).join('') +
      '</div></div>';
  }

  function renderInspector(n, detail, err, loading, kt) {
    var p = S.inspector;
    if (!p) return;
    if (!n) {
      p.innerHTML = '<div class="gm-insp-empty"><div class="gm-orb">◎</div>' +
        '<h3>点一个概念</h3><p>看掌握估计、错因、先修与下一步。</p></div>';
      return;
    }
    var ov = (S.data.overlay || {})[n.id] || {};
    var st = ov.status || 'unseen';
    var chips = '';
    if (detail) {
      (detail.prereqs || []).forEach(function (x) {
        chips += '<button class="gm-link" data-goto="' + esc(x.id) + '">' + esc(x.label) + '</button>';
      });
    }
    p.innerHTML =
      '<button class="gm-close" id="gmClose">×</button>' +
      '<div class="gm-insp-kicker">' + esc(n.module || '') + ' · 已聚焦</div>' +
      '<h3>' + esc(n.label) + '</h3>' +
      '<div class="gm-badge st-' + st + '">' + (STATUS[st] || st) + '</div>' +
      '<div class="gm-mastery"><div><span>掌握估计</span><b>' + pct(ov.m) + '</b></div>' +
        '<div class="gm-mastery-bar"><i style="width:' + Math.round((Number(ov.m) || 0) * 100) + '%"></i></div></div>' +
      '<div class="gm-grid">' +
        '<div><span>记录可信度</span><b>' + num(ov.omega) + '</b></div>' +
        '<div><span>到期复习</span><b>' + (ov.due ? '是' : '否') + '</b></div>' +
        '<div><span>活跃错因</span><b>' + (ov.active_misconceptions || 0) + '</b></div>' +
        '<div><span>题目</span><b>' + ((detail && (detail.questions || []).length) || n.item_count || 0) + '</b></div>' +
        '<div><span>KT 预测</span><b>' + (kt && kt.p_correct !== null && kt.p_correct !== undefined ? pct(kt.p_correct) : '—') + '</b></div>' +
        '<div><span>readiness</span><b>' + (kt && kt.band ? esc(kt.band) : '—') + '</b></div>' +
      '</div>' +
      (ov.reason ? '<div class="gm-callout">' + esc(ov.reason) + '</div>' : '') +
      (loading ? '<div class="gm-loading-mini">读取详情…</div>' : '') +
      (err ? '<div class="gm-callout bad">详情加载失败：' + esc(err) + '</div>' : '') +
      (detail && (detail.unmet_prereqs || []).length ?
        '<div class="gm-callout warn">先补：' + detail.unmet_prereqs.map(function (x) { return esc(x.label); }).join('、') + '</div>' : '') +
      (chips ? '<div class="gm-section"><h4>先修</h4><div class="gm-links">' + chips + '</div></div>' : '') +
      crossSection(n) +
      '<button class="gm-start" id="gmStart">开始练习</button>';

    var close = document.getElementById('gmClose');
    if (close) close.onclick = clearSelection;
    var start = document.getElementById('gmStart');
    if (start) start.onclick = function () {
      S.onStart(n.label, n.module || '');
      location.hash = '#/levels';
    };
    p.querySelectorAll('[data-goto]').forEach(function (b) {
      b.onclick = function () {
        var target = (S.data.nodes || []).filter(function (x) { return x.id === b.dataset.goto; })[0];
        if (target) select(target);
      };
    });
  }

  function renderList() {
    var nodes = filtered();
    var groups = {};
    nodes.forEach(function (n) { (groups[n.module || '其他'] = groups[n.module || '其他'] || []).push(n); });
    var host = '<div class="gm-list">';
    Object.keys(groups).sort().forEach(function (m) {
      host += '<div class="gm-list-group"><h4>' + esc(m) + '</h4>';
      groups[m].forEach(function (n) {
        var ov = (S.data.overlay || {})[n.id] || {};
        var st = ov.status || 'unseen';
        host += '<button class="gm-row" data-id="' + esc(n.id) + '">' +
          '<span class="gm-row-name">' + esc(n.label) + '</span>' +
          '<span class="gm-badge st-' + st + '">' + (STATUS[st] || st) + '</span>' +
          '<span class="gm-row-m">' + pct(ov.m) + '</span>' +
          (ov.due ? '<span class="gm-row-due">到期</span>' : '') +
          '</button>';
      });
      host += '</div>';
    });
    host += '</div>';
    S.viewport.innerHTML = host;
    S.viewport.querySelectorAll('[data-id]').forEach(function (b) {
      b.onclick = function () {
        var n = (S.data.nodes || []).filter(function (x) { return x.id === b.dataset.id; })[0];
        if (n) select(n);
      };
    });
    S.mini.innerHTML = '';
  }

  function updateMini() {
    if (!S.svg || !S.mini || !S.viewport) return;
    if (S.viewport.clientWidth < 700) { S.mini.innerHTML = ''; return; }
    var mw = 190, mh = 130, pad = 8;
    var sx = (mw - pad * 2) / S.W, sy = (mh - pad * 2) / S.H;
    var sc = Math.min(sx, sy);
    var mini = svg('svg', { viewBox: '0 0 ' + mw + ' ' + mh, class: 'gm-mini-svg' });
    mini.appendChild(svg('rect', { x: 0, y: 0, width: mw, height: mh, rx: 10, class: 'gm-mini-bg' }));
    S.nodes.forEach(function (n) {
      mini.appendChild(svg('circle', {
        cx: pad + n._x * sc, cy: pad + n._y * sc,
        r: Math.max(1.8, (n._r || 16) * sc), class: 'gm-mini-node'
      }));
    });
    var vw = (S.viewport.clientWidth / S.zoom) * sc;
    var vh = (S.viewport.clientHeight / S.zoom) * sc;
    var vx = (S.viewport.scrollLeft / S.zoom) * sc;
    var vy = (S.viewport.scrollTop / S.zoom) * sc;
    mini.appendChild(svg('rect', {
      x: pad + vx, y: pad + vy, width: vw, height: vh,
      class: 'gm-mini-view', rx: 3
    }));
    S.mini.innerHTML = '';
    S.mini.appendChild(mini);
    mini.addEventListener('click', function (e) {
      var r = mini.getBoundingClientRect();
      var wx = (e.clientX - r.left - pad) / sc;
      var wy = (e.clientY - r.top - pad) / sc;
      S.viewport.scrollLeft = wx * S.zoom - S.viewport.clientWidth / 2;
      S.viewport.scrollTop = wy * S.zoom - S.viewport.clientHeight / 2;
    });
  }

  function zoomBy(delta) {
    S.zoom = Math.max(0.65, Math.min(1.35, S.zoom + delta));
    if (S.svg) {
      S.svg.setAttribute('width', Math.round(S.W * S.zoom));
      S.svg.setAttribute('height', Math.round(S.H * S.zoom));
    }
    updateMini();
  }

  function fit() {
    if (!S.viewport || !S.W) return;
    S.zoom = Math.max(0.82, Math.min(1.08, (S.viewport.clientWidth - 32) / S.W));
    if (S.svg) {
      S.svg.setAttribute('width', Math.round(S.W * S.zoom));
      S.svg.setAttribute('height', Math.round(S.H * S.zoom));
    }
    S.viewport.scrollLeft = Math.max(0, (S.W * S.zoom - S.viewport.clientWidth) / 2);
    S.viewport.scrollTop = Math.max(0, (S.H * S.zoom - S.viewport.clientHeight) / 2);
    updateMini();
  }

  function panStart(e) {
    if (e.target.closest && e.target.closest('.gm-node')) return;
    var vp = S.viewport, sx = e.clientX, sy = e.clientY;
    var sl = vp.scrollLeft, st = vp.scrollTop;
    vp.classList.add('dragging');
    function move(ev) {
      vp.scrollLeft = sl - (ev.clientX - sx);
      vp.scrollTop = st - (ev.clientY - sy);
    }
    function up() {
      vp.classList.remove('dragging');
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
    }
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  }

  window.KTGraphMap = { render: render };
})();
