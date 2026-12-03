/* ELM 记忆页：把“系统记住了什么”直接展示出来。 */
(function () {
  'use strict';
  var S = null;
  var STATUS = {
    unseen: '未学', attempted: '尝试过', assisted: '提示下完成',
    independent: '独立完成', transferred: '迁移完成', retained: '保持',
    unstable: '不稳定'
  };

  function esc(s) {
    return String(s === undefined || s === null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function pct(v) { return v === null || v === undefined ? '—' : Math.round(Number(v) * 100) + '%'; }
  function num(v, d) { return v === null || v === undefined ? '—' : Number(v).toFixed(d === undefined ? 2 : d); }
  function when(ts) {
    if (!ts) return '—';
    var d = new Date(Number(ts) * 1000);
    var now = new Date();
    var diff = (now - d) / 1000;
    if (diff < 3600) return Math.max(1, Math.round(diff / 60)) + ' 分钟前';
    if (diff < 86400) return Math.round(diff / 3600) + ' 小时前';
    if (diff < 86400 * 7) return Math.round(diff / 86400) + ' 天前';
    return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
  }
  function fetchJSON(url, token, opt) {
    opt = opt || {};
    return fetch(url, {
      method: opt.method || 'GET',
      headers: Object.assign({}, token ? { 'X-Token': token } : {}, opt.body ? { 'Content-Type': 'application/json' } : {}),
      body: opt.body ? JSON.stringify(opt.body) : undefined
    }).then(function (r) {
      return r.text().then(function (t) {
        var d = {};
        try { d = t ? JSON.parse(t) : {}; } catch (e) { d = {}; }
        if (!r.ok) throw new Error(d.detail || ('HTTP ' + r.status));
        return d;
      });
    });
  }

  function render(opts) {
    S = { token: opts.token || '', mount: opts.mount };
    load();
  }

  function load() {
    S.mount.innerHTML = '<div class="mem-loading">正在读取记忆…</div>';
    Promise.all([
      fetchJSON('/api/elm/summary', S.token),
      fetchJSON('/api/elm/items', S.token),
      fetchJSON('/api/study/plan?size=3', S.token).catch(function () { return {}; }),
      fetchJSON('/api/kt/diagnostic?size=5', S.token).catch(function () { return {}; }),
      fetchJSON('/api/elm/audit?limit=20', S.token).catch(function () { return {}; })
    ]).then(function (res) {
      var sum = res[0] || {}, items = res[1] || {}, plan = res[2] || {}, diag = res[3] || {}, audit = res[4] || {};
      paint(sum, items, plan, diag, audit);
    }).catch(function (e) {
      S.mount.innerHTML = '<div class="mem-error">记忆加载失败：' + esc(e.message) + '</div>';
    });
  }

  function paint(sum, items, plan, diag, audit) {
    var beliefs = (items.beliefs || []).filter(function (b) { return b.kind === 'concept'; });
    var facts = items.facts || [];
    var episodes = (items.episodes || []).slice().reverse();
    var weak = beliefs.slice().sort(function (a, b) { return (a.mu || 0) - (b.mu || 0); });
    var targets = (plan.planner && plan.planner.targets) || [];
    var chain = sum.chain_ok ? '<span class="mem-ok">链校验通过</span>' : '<span class="mem-warn">链校验失败</span>';

    var html =
      '<div class="mem-shell">' +
        '<div class="mem-hero">' +
          '<div><div class="mem-kicker">ELM · EVIDENCE-GROUNDED MEMORY</div>' +
            '<h2>系统现在这样记住你</h2>' +
            '<p>这不是聊天记录。学习记录只追加；学生状态由记录推导；事实和会话摘要可以修正、导出或删除。</p></div>' +
          '<div class="mem-hero-actions">' +
            '<button class="mem-btn" id="memExport">导出记忆</button>' +
            '<button class="mem-btn" id="memRefresh">刷新</button>' +
          '</div>' +
        '</div>' +
        '<div class="mem-stats">' +
          '<div><b>' + (sum.events || 0) + '</b><span>学习记录</span></div>' +
          '<div><b>' + beliefs.length + '</b><span>概念状态</span></div>' +
          '<div><b>' + facts.length + '</b><span>确认事实</span></div>' +
          '<div><b>' + episodes.length + '</b><span>会话摘要</span></div>' +
          '<div><b>' + chain + '</b><span>记录完整性</span></div>' +
        '</div>' +
        '<div class="mem-grid">' +
          '<div class="mem-col">' +
            '<section class="mem-card mem-why">' +
              '<div class="mem-card-head"><h3>为什么今天练这些</h3><span class="mem-sub">来自 ELM 目标与先修图</span></div>' +
              whyHtml(targets, plan) +
            '</section>' +
            '<section class="mem-card mem-kt">' +
              '<div class="mem-card-head"><h3>KT 诊断</h3><span class="mem-sub">只读预测，不写状态</span></div>' +
              diagHtml(diag) +
            '</section>' +
            '<section class="mem-card">' +
              '<div class="mem-card-head"><h3>审计</h3><span class="mem-sub">谁对记忆做过什么</span></div>' +
              auditHtml(audit) +
            '</section>' +
          '</div>' +
          '<div class="mem-col">' +
            '<section class="mem-card">' +
              '<div class="mem-card-head"><h3>它记得的概念</h3><span class="mem-sub">m = 掌握估计，不是分数</span></div>' +
              conceptsHtml(weak) +
            '</section>' +
            '<section class="mem-card">' +
              '<div class="mem-card-head"><h3>它可能记住的错因</h3><span class="mem-sub">只在有证据时出现</span></div>' +
              factsHtml(facts) +
            '</section>' +
            '<section class="mem-card">' +
              '<div class="mem-card-head"><h3>最近发生过什么</h3><span class="mem-sub">会话摘要，可追溯</span></div>' +
              episodesHtml(episodes) +
            '</section>' +
          '</div>' +
        '</div>' +
        '<div class="mem-foot">记忆作用于：今日计划、出题理由、知识地图颜色、复习到期。答完题后刷新这里会看到变化。</div>' +
      '</div>';
    S.mount.innerHTML = html;
    var ex = document.getElementById('memExport');
    if (ex) ex.onclick = exportMemory;
    var rf = document.getElementById('memRefresh');
    if (rf) rf.onclick = load;
    var dg = document.getElementById('memDiagnose');
    if (dg) dg.onclick = function () {
      if(!window.KTStartDiagnostic){ alert('诊断组件未加载，请刷新'); return; }
      window.KTStartDiagnostic((diag.items || []).slice());
      location.hash = '#/levels';
    };
  }

  function diagHtml(diag) {
    var items = (diag && diag.items) || [];
    if (!items.length) return '<div class="mem-empty">暂时没有诊断题。</div>';
    return '<div class="mem-diag-list">' + items.map(function (q) {
      return '<div class="mem-diag"><b>' + esc((q.concepts || [])[0] || '综合') + '</b>' +
        '<span class="mem-meta">' + (q.p_correct === null || q.p_correct === undefined ? '—' : 'p ' + num(q.p_correct)) + '</span>' +
        '<p>' + esc((q.text || '').slice(0, 70)) + '</p></div>';
    }).join('') + '</div>' +
      '<button class="mem-btn" id="memDiagnose" style="margin-top:10px">开始 5 道诊断</button>';
  }

  function whyHtml(targets, plan) {
    if (!targets.length) {
      var items = plan.items || [];
      if (!items.length) return '<div class="mem-empty">今天还没有排计划。先做几道题，记忆会开始工作。</div>';
      return '<div class="mem-empty">今天主要安排复习：' +
        items.slice(0, 3).map(function (x) { return esc(x.target_concept || x.planner_reason || '到期复习'); }).join('、') +
        '。</div>';
    }
    return '<div class="mem-targets">' + targets.slice(0, 4).map(function (t) {
      return '<div class="mem-target"><div><b>' + esc(t.concept) + '</b>' +
        '<span class="mem-code">' + esc(t.reason_code || '') + '</span></div>' +
        '<p>' + esc(t.reason || '') + '</p></div>';
    }).join('') + '</div>';
  }

  function conceptsHtml(beliefs) {
    if (!beliefs.length) return '<div class="mem-empty">还没有形成概念状态。完成一次练习后，这里会出现 m、状态和可信度。</div>';
    return '<div class="mem-concepts">' + beliefs.slice(0, 10).map(function (b) {
      var st = b.status || 'unseen';
      return '<div class="mem-concept">' +
        '<div class="mem-concept-top"><b>' + esc(b.subject) + '</b>' +
          '<span class="mem-chip st-' + esc(st) + '">' + (STATUS[st] || st) + '</span></div>' +
        '<div class="mem-bar"><i style="width:' + Math.round((Number(b.mu) || 0) * 100) + '%"></i></div>' +
        '<div class="mem-meta">m ' + num(b.mu) + ' · ω ' + num(b.omega) + ' · 证据 ' + (b.attempts || 0) + ' 次</div>' +
      '</div>';
    }).join('') + '</div>';
  }

  function auditHtml(audit) {
    var rows = (audit && audit.items) || [];
    if (!rows.length) return '<div class="mem-empty">还没有治理操作。导出或删除记忆后，这里会出现记录。</div>';
    return '<div class="mem-audit">' + rows.slice().reverse().map(function (a) {
      return '<div class="mem-audit-row"><div><b>' + esc(a.action || '') + '</b>' +
        '<span class="mem-meta">' + esc(a.actor || '') + ' · ' + when(a.ts) + '</span></div>' +
        (a.detail ? '<p>' + esc(a.detail) + '</p>' : '') + '</div>';
    }).join('') + '</div>' +
      '<div class="mem-meta" style="margin-top:8px">审计只记录治理操作（导出/删除/整理），不是每次答题。</div>';
  }

  function factsHtml(facts) {
    if (!facts.length) return '<div class="mem-empty">还没有确认的错因。系统不会因为一次错误就给你贴标签。</div>';
    return '<div class="mem-facts">' + facts.slice(0, 8).map(function (f) {
      return '<div class="mem-fact"><div><b>' + esc(f.subject || '') + '</b>' +
        '<span class="mem-chip">' + esc(f.kind || '') + '</span></div>' +
        '<p>' + esc(f.text || '') + '</p>' +
        '<div class="mem-meta">' + esc(f.status || '') + ' · ' + when(f.last_confirmed || f.created) + '</div></div>';
    }).join('') + '</div>';
  }

  function episodesHtml(eps) {
    if (!eps.length) return '<div class="mem-empty">还没有会话摘要。完成一次学习后，系统会生成一条简短回顾。</div>';
    return '<div class="mem-timeline">' + eps.slice(0, 6).map(function (e) {
      return '<div class="mem-episode"><div class="mem-dot"></div><div>' +
        '<p>' + esc(e.summary || '学习记录') + '</p>' +
        '<div class="mem-meta">' + when(e.ended || e.created) + ' · ' +
          (e.concepts || []).slice(0, 4).map(esc).join('、') + '</div></div></div>';
    }).join('') + '</div>';
  }

  function exportMemory() {
    fetchJSON('/api/elm/export', S.token).then(function (d) {
      var blob = new Blob([JSON.stringify(d.data || d, null, 2)], { type: 'application/json' });
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'elm-memory.json';
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
    }).catch(function (e) { alert('导出失败：' + e.message); });
  }

  window.KTMemory = { render: render };
})();
