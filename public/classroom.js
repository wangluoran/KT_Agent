'use strict';
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let me, cid = '', data, layout, selected = '', dirty = false, loading = false;
const token = () => localStorage.getItem('kt-token') || '';
const teacher = () => me?.role === 'teacher' || me?.role === 'admin';
const base = () => '/api/classroom/classes/' + encodeURIComponent(cid);
const fmt = t => t ? new Date(t * 1000).toLocaleString() : '未设置';
const status = s => ({draft:'草稿',submitted:'已提交',reviewed:'已批阅',published:'已发布',deleted:'待清理'}[s] || s);
function notice(s) { $('#notice').textContent = s; }
async function api(path, method = 'GET', body) {
  const headers = {'X-Token': token()};
  if (body !== undefined && !(body instanceof FormData)) headers['Content-Type'] = 'application/json';
  const r = await fetch(path, {method, headers, body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body)});
  const raw = await r.text();
  let result;
  try { result = JSON.parse(raw); } catch { throw new Error(`服务器返回了非 JSON 响应（HTTP ${r.status}）。若刚更新过程序，请重启后端服务。`); }
  if (!r.ok) {
    if (r.status === 405) throw new Error('当前后端没有加载课堂 API（HTTP 405），请在终端重启服务：先按 Ctrl+C，再运行 python run.py 8000');
    throw new Error(typeof result.detail === 'string' ? result.detail : `请求失败（HTTP ${r.status}），请检查输入`);
  }
  if (result.ok === false) throw new Error(result.msg || '操作失败');
  return result;
}
async function run(fn) { try { await fn(); } catch (e) { notice(e.message); } }
function setDirty() { dirty = true; $('#dirty').textContent = '座位尚未保存'; }
async function loadClasses() {
  const r = await api('/api/classroom/classes');
  if (!Array.isArray(r.classes)) throw new Error('班级接口未正确加载。请重启后端，然后刷新页面。');
  $('#classes').innerHTML = r.classes.map(c => `<option value="${esc(c.id)}">${esc(c.name)} · ${esc(c.id)}</option>`).join('');
  if (!r.classes.some(c => c.id === cid)) cid = r.classes[0]?.id || '';
  $('#classes').value = cid;
  $('#empty').hidden = !!cid; $('#workspace').hidden = !cid;
  const isTeacher = teacher();
  document.body.classList.toggle('student-view', !isTeacher);
  document.body.classList.toggle('teacher-view', isTeacher);
  $('#classes').disabled = !cid;
  if (!cid) {
    $('#heroTitle').innerHTML = isTeacher ? '从一间教室开始<br>搭建你的教学空间' : '加入班级<br>开始今天的学习';
    $('#heroSubtitle').textContent = isTeacher ? '创建班级，安排座位，发布任务并整理共享资料。' : '输入老师分享的班级编号，即可查看任务与学习资料。';
    $('#emptyTitle').textContent = isTeacher ? '先创建你的第一个班级' : '你还没有加入班级';
    $('#emptyText').textContent = isTeacher ? '建好班级后，可以安排座位、发布学习任务，还能把教材和试卷整理成班级共享资料。' : '向老师获取班级编号。加入后，任务、教材和试卷会集中显示在这里。';
    $('#classActions').innerHTML = '';
    $('#emptyAction').innerHTML = isTeacher
      ? '<div class="create-class"><input id="className" placeholder="例如：八年级物理一班" maxlength="80"><button id="createClass" class="button primary">＋ 创建班级</button></div>'
      : '<div class="create-class"><input id="joinId" placeholder="输入老师提供的班级编号"><button id="joinClass" class="button primary">加入班级 →</button></div>';
  } else {
    const current = r.classes.find(c => c.id === cid);
    $('#heroTitle').textContent = isTeacher ? (current?.name || '我的班级') : '今天也向前一步';
    $('#heroSubtitle').textContent = isTeacher ? '教室、任务与学习动态都在这里。' : `${current?.name || '我的班级'} · 完成任务，积累自己的学习记录。`;
    $('#emptyAction').innerHTML = '';
    $('#classActions').innerHTML = isTeacher ? '<button id="createClass" class="button hero-new">＋ 新建班级</button>'
      : '<button id="joinAnother" class="button hero-new">＋ 加入班级</button><button id="leaveClass" class="button">退出当前班级</button>';
    $('#classCode').hidden = !isTeacher;
    $('#classCode').innerHTML = isTeacher ? `班级邀请码 <strong>${esc(cid)}</strong> <button id="copyClassCode" type="button">复制</button>` : '';
    if (isTeacher) $('#copyClassCode').onclick = async () => {
      try { await navigator.clipboard.writeText(cid); notice('班级编号已复制，可以发给学生加入'); }
      catch { notice(`班级编号：${cid}（请手动复制）`); }
    };
  }
  if (!cid) $('#classCode').hidden = true;
  if (isTeacher) $('#createClass').onclick = () => run(async () => {
    const name = ($('#className')?.value || window.prompt('给班级起个名字') || '').trim();
    if (!name) throw new Error('请先输入班级名称');
    const created = await api('/api/classes/create','POST',{name});
    cid = created.class.id; await loadClasses();
  });
  else {
    const join = async () => {
      const id = ($('#joinId')?.value || window.prompt('输入老师提供的班级编号') || '').trim();
      if (!id) throw new Error('请输入老师提供的班级编号');
      await api('/api/classes/join','POST',{cid:id}); cid = id; await loadClasses();
    };
    if ($('#joinClass')) $('#joinClass').onclick = () => run(join);
    if ($('#joinAnother')) $('#joinAnother').onclick = () => run(join);
    if ($('#leaveClass')) $('#leaveClass').onclick = () => run(async () => {
      if (!confirm('确定退出当前班级？退出后任务和学习资料将不可见，可凭班级编号重新加入。')) return;
      await api('/api/classes/leave','POST',{cid});
      cid = ''; await loadClasses();
    });
  }
  if (cid) await reload();
}
async function reload(background = false) {
  if (!cid || loading) return;
  // Never replace a student's unsaved answers or teacher's forms during polling.
  loading = true;
  const requested = cid;
  try {
    const next = await api(base());
    if (requested !== cid) return;
    data = next;
    if (!dirty && teacher()) layout = structuredClone(data.layout);
    renderMetrics();
    if (!background) { renderTasks(); renderDocuments(); }
    if (teacher()) { renderSeats(); renderStudents(); }
    $('#updated').textContent = '更新于 ' + new Date().toLocaleTimeString();
  } finally { loading = false; }
}
function studentCard(s) {
  const rate = s.accuracy == null ? '暂无答题记录' : `正确率 ${Math.round(s.accuracy * 100)}% · ${s.answered} 次作答`;
  return `<button draggable="true" data-student="${esc(s.username)}" class="student ${selected === s.username ? 'selected' : ''} ${s.submitted < s.assigned ? 'attention' : ''}"><strong>${esc(s.name)}</strong><small>${esc(rate)}</small><small>任务 ${s.submitted}/${s.assigned} 已提交</small></button>`;
}
function renderSeats() {
  if (!layout) return;
  // Remove seats of members who left; the server also validates on save.
  for (const [k, name] of Object.entries(layout.seats)) if (!data.students.some(s => s.username === name)) delete layout.seats[k];
  $('#rows').value = layout.rows; $('#columns').value = layout.columns;
  $('#seats').style.gridTemplateColumns = `repeat(${layout.columns}, minmax(120px, 1fr))`;
  $('#seats').innerHTML = Array.from({length:layout.rows * layout.columns}, (_, i) => {
    const s = data.students.find(s => s.username === layout.seats[i]);
    return `<div class="seat" data-seat="${i}" tabindex="0" role="button" aria-label="第 ${Math.floor(i/layout.columns)+1} 排第 ${i%layout.columns+1} 列"><small>${Math.floor(i/layout.columns)+1} 排 ${i%layout.columns+1} 列</small>${s ? studentCard(s) : '<span class="muted">空座位</span>'}</div>`;
  }).join('');
  const seated = Object.values(layout.seats);
  const pending = data.students.filter(s => !seated.includes(s.username));
  $('#unseatedCount').textContent = `（${pending.length}）`;
  $('#unseated').innerHTML = pending.map(studentCard).join('') || '<span class="muted">全部已排座</span>';
}
function move(name, target) {
  if (!data.students.some(s => s.username === name)) return;
  const origin = Object.keys(layout.seats).find(k => layout.seats[k] === name);
  const other = target === null ? null : layout.seats[target];
  if (origin !== undefined) delete layout.seats[origin];
  if (other && origin !== undefined) layout.seats[origin] = other;
  if (target !== null) layout.seats[target] = name;
  selected = ''; setDirty(); renderSeats();
}
function renderStudents() {
  const addBox = teacher() ? '<div class="member-add"><input id="memberQuery" placeholder="学生用户名 / 姓名 / 邮箱" maxlength="120"><button id="addMember" class="button primary">加入本班</button><small>姓名重名时请填用户名；学生也可凭班级编号自行加入。</small></div>' : '';
  const records = data.students.map(s => `<div class="record"><strong>${esc(s.name)}</strong> <small class="muted">${esc(s.username)}</small>${teacher() ? `<button class="button" data-remove-student="${esc(s.username)}">移出班级</button>` : ''}<p>${s.activity ? esc(s.activity.action) + ' · ' + fmt(s.activity.at) : '暂无课堂任务操作记录'}</p><small>作答记录 ${s.answered} 次 · 正确率 ${s.accuracy == null ? '暂无' : Math.round(s.accuracy*100)+'%' }；正确率是历史描述，不能替代教师评估。</small><ul>${s.recent_answers.map(a => `<li>${a.correct ? '答对' : '答错'} · ${esc(a.concepts.join('、') || a.problem_id || '练习题')} · ${fmt(a.timestamp)}</li>`).join('')}</ul></div>`).join('');
  $('#studentDetails').innerHTML = addBox + (records || '<p>班级暂无学生，可手动添加，或把班级编号发给学生自行加入。</p>');
  if (!teacher()) return;
  $('#addMember').onclick = () => run(async () => {
    const key = $('#memberQuery').value.trim();
    if (!key) throw new Error('请输入学生用户名、姓名或邮箱');
    const r = await api(`/api/classes/${encodeURIComponent(cid)}/students/add`, 'POST', { username: key });
    $('#memberQuery').value = '';
    notice(`${r.student?.name || key} 已加入本班`);
    await reload(true);
  });
  for (const btn of document.querySelectorAll('[data-remove-student]')) {
    btn.onclick = () => run(async () => {
      const username = btn.dataset.removeStudent;
      if (!confirm(`确定把 ${username} 移出本班？其历史学习记录不会删除。`)) return;
      await api(`/api/classes/${encodeURIComponent(cid)}/students/remove`, 'POST', { username });
      notice('已移出本班');
      await reload(true);
    });
  }
}
function renderMetrics() {
  if (!data) return;
  const pending = data.tasks.filter(t => {
    if (teacher()) return t.submissions.filter(s => s.status === 'reviewed').length < t.assignees.length;
    const own = t.submissions[0]; return !own || own.status === 'draft';
  }).length;
  const metrics = teacher() ? [
    ['班级学生', data.students.length, '位学生在这个班级'],
    ['进行中的任务', pending, '仍有学生待提交或待批阅'],
    ['已发布任务', data.tasks.length, '练习 · 课程 · 试卷'],
    ['共享资料', data.documents.filter(d => d.status === 'published').length, '已审核并对学生开放'],
  ] : [
    ['待完成', pending, '项任务等你继续'],
    ['我的作答', data.learning?.answered || 0, '来自个人学习记录'],
    ['历史正确率', data.learning?.accuracy == null ? '—' : `${Math.round(data.learning.accuracy*100)}%`, '仅作历史参考'],
    ['班级资料', data.documents.filter(d => d.status === 'published').length, '教材 · 试卷 · 参考资料'],
  ];
  $('#metrics').innerHTML = metrics.map(([label,value,note]) => `<article class="metric"><div class="metric-label">${label}</div><div class="metric-value">${value}</div><div class="metric-note">${note}</div></article>`).join('');
}
function renderTasks() {
  $('#tasks').innerHTML = data.tasks.map(t => {
    const own = t.submissions[0];
    const overdue = t.due_at && t.due_at < Date.now()/1000;
    const attached = t.document_ids.map(id => data.documents.find(d => d.id === id)).filter(Boolean);
    return `<article class="task" data-task="${esc(t.id)}"><div class="toolbar"><strong>${esc(t.title)}</strong><span class="pill">${esc({practice:'练习',lesson:'课程',exam:'试卷'}[t.kind])}</span><small>${overdue ? '已过截止时间，可补交 · ' : ''}截止：${fmt(t.due_at)}</small></div><p>${esc(t.instructions)}</p>${t.lesson_id ? `<a href="/lesson/${encodeURIComponent(t.lesson_id)}">打开课程</a>` : ''}<p>${attached.map(d => `<button data-preview="${esc(d.id)}">资料：${esc(d.name)}</button>`).join(' ')}</p>
    ${teacher() ? `<p>已提交 ${t.submissions.filter(s => s.status !== 'draft').length}/${t.assignees.length}</p>${t.submissions.map(s => `<details><summary>${esc(s.student_name || s.student)} · ${status(s.status)}</summary><pre>${esc(s.answer)}</pre>${s.status === 'draft' ? '<small>学生仍在编辑草稿</small>' : `<form class="review" data-student="${esc(s.student)}"><textarea name="feedback" placeholder="教师反馈">${esc(s.feedback || '')}</textarea><input name="score" type="number" min="0" max="100" step="0.5" placeholder="分数（可选）" value="${s.score ?? ''}"><button>保存批阅</button></form>`}</details>`).join('')}` : `<p>状态：${own ? status(own.status) : '未开始'}</p><textarea class="answer" rows="4" maxlength="30000" ${own?.status === 'reviewed' ? 'disabled' : ''} placeholder="填写答案或学习小结">${esc(own?.answer || '')}</textarea>${own?.status !== 'reviewed' ? `<button data-submit="draft">保存草稿</button> <button data-submit="submitted">提交任务</button>` : `<p class="feedback">教师反馈：${esc(own.feedback || '已阅')} ${own.score == null ? '' : ` · ${own.score} 分`}</p>`}${t.kind !== 'exam' ? '<details><summary>向助教提问</summary><textarea class="question" rows="2" placeholder="告诉助教你卡在哪一步"></textarea><button data-help>获取提示</button><pre class="helpResult"></pre></details>' : '<p class="muted">试卷任务不开放 AI 答疑。</p>'}`}</article>`;
  }).join('') || '<p class="muted">暂无任务。</p>';
}
function renderDocuments() {
  $('#documents').innerHTML = data.documents.map(d => `<div class="document toolbar"><strong>${esc(d.name)}</strong><span class="pill">${status(d.status)}</span><small>${d.chunks} 分块 · ${esc(d.vector_status)}</small>${d.status !== 'deleted' ? `<button data-preview="${d.id}">预览</button>` : ''}${teacher() ? `${d.status === 'draft' ? `<button data-doc="publish" data-id="${d.id}">发布给本班</button>` : ''}<button data-doc="index" data-id="${d.id}" ${d.status === 'deleted' ? 'hidden' : ''}>索引向量</button><button data-doc="${d.status === 'deleted' ? 'retry-delete' : 'delete'}" data-id="${d.id}">${d.status === 'deleted' ? '重试清理' : '删除'}</button>` : ''}</div>`).join('') || '<p class="muted">暂无可用资料。</p>';
  $('#taskDocuments').innerHTML = data.documents.filter(d => d.status === 'published').map(d => `<label><input type="checkbox" name="document" value="${d.id}">${esc(d.name)}</label> `).join('') || '<small>尚无已发布资料</small>';
  if (teacher()) $('#taskStudents').innerHTML = data.students.map(s => `<label><input type="checkbox" name="assignee" value="${esc(s.username)}" checked>${esc(s.name)}</label> `).join('') || '<small>班级暂无学生</small>';
}
async function loadModels() {
  const r = await api('/api/classroom/models');
  $('#models').innerHTML = r.models.map(m => `<option value="${esc(m.id)}">${esc(m.label)} · ${esc(m.model)}</option>`).join('');
  $('#models').value = r.models.some(m => m.id === r.selected) ? r.selected : 'default';
  $('#modelOptions').value = r.models.filter(m => m.id !== 'default').map(m => `${m.id} | ${m.label} | ${m.model}`).join('\n');
}
$('#classes').onchange = () => run(async () => {
  cid = $('#classes').value; dirty = false; selected = ''; $('#dirty').textContent = ''; await reload();
});
$('#refresh').onclick = () => run(() => reload(true));
$('#savePreference').onclick = () => run(async () => { await api('/api/classroom/model-preference', 'PUT', {model_id:$('#models').value}); notice('任务答疑模型已保存'); });
$('#saveModels').onclick = () => run(async () => {
  const models = $('#modelOptions').value.split('\n').filter(s => s.trim()).map(line => {
    const parts = line.split('|').map(s => s.trim());
    if (parts.length !== 3) throw new Error('每行须为 ID | 显示名 | 模型名');
    return {id:parts[0],label:parts[1],model:parts[2]};
  });
  await api('/api/classroom/models', 'PUT', {models}); await loadModels(); notice('开放模型已更新');
});
$('#resize').onclick = () => run(async () => {
  const rows = Number($('#rows').value), columns = Number($('#columns').value);
  if (!Number.isInteger(rows) || !Number.isInteger(columns) || rows < 1 || rows > 12 || columns < 1 || columns > 12) throw new Error('行列数须为 1–12 的整数');
  // Preserve physical row/column coordinates when resizing.
  const seats = {};
  for (const [key, name] of Object.entries(layout.seats)) {
    const row = Math.floor(Number(key)/layout.columns), col = Number(key)%layout.columns;
    if (row < rows && col < columns) seats[row * columns + col] = name;
  }
  layout = {rows, columns, seats}; setDirty(); renderSeats();
});
$('#saveLayout').onclick = () => run(async () => { await api(base() + '/layout', 'PUT', layout); dirty = false; $('#dirty').textContent = '座位已保存'; await reload(true); });
$('#undoLayout').onclick = () => { dirty = false; layout = structuredClone(data.layout); selected = ''; $('#dirty').textContent = ''; renderSeats(); };
document.addEventListener('dragstart', e => { const card = e.target.closest('[data-student]'); if (card) { selected = card.dataset.student; e.dataTransfer.setData('text/plain', selected); } });
document.addEventListener('dragover', e => { if (e.target.closest('[data-seat],#unseated')) e.preventDefault(); });
document.addEventListener('drop', e => { const seat = e.target.closest('[data-seat]'), pool = e.target.closest('#unseated'); if (seat || pool) { e.preventDefault(); move(e.dataTransfer.getData('text/plain'), seat ? seat.dataset.seat : null); } });
document.addEventListener('keydown', e => {
  if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-seat],#unseated')) { e.preventDefault(); e.target.click(); }
});
document.addEventListener('click', e => run(async () => {
  const card = e.target.closest('[data-student]');
  if (card) { selected = selected === card.dataset.student ? '' : card.dataset.student; renderSeats(); return; }
  const seat = e.target.closest('[data-seat]');
  if (selected && (seat || e.target.closest('#unseated'))) { move(selected, seat ? seat.dataset.seat : null); return; }
  const pv = e.target.closest('[data-preview]');
  if (pv) { const r = await api(base() + '/documents/' + pv.dataset.preview); $('#previewTitle').textContent = r.document.name; $('#previewText').textContent = r.chunks.map(c => c.heading + '\n' + c.text).join('\n\n'); $('#preview').showModal(); return; }
  const action = e.target.closest('[data-doc]');
  if (action) { action.disabled = true; const deleting = ['delete','retry-delete'].includes(action.dataset.doc); try { const path = base() + '/documents/' + action.dataset.id; const endpoint = action.dataset.doc === 'retry-delete' ? path + '/retry-delete' : path + (action.dataset.doc === 'delete' ? '' : '/' + action.dataset.doc); await api(endpoint, action.dataset.doc === 'delete' ? 'DELETE' : 'POST'); await reload(); notice('资料已更新'); } catch (err) { if (deleting) await reload(); throw err; } finally { action.disabled = false; } return; }
  const submit = e.target.closest('[data-submit]');
  if (submit) {
    const task = submit.closest('[data-task]'); submit.disabled = true;
    try { const r = await api('/api/classroom/tasks/' + task.dataset.task + '/submission', 'PUT', {answer:task.querySelector('.answer').value,status:submit.dataset.submit}); notice(status(r.status) + '，已保存'); } finally { submit.disabled = false; }
    return;
  }
  const help = e.target.closest('[data-help]');
  if (help) { const task = help.closest('[data-task]'); help.disabled = true; try { const r = await api('/api/classroom/tasks/' + task.dataset.task + '/help', 'POST', {question:task.querySelector('.question').value}); const result=task.querySelector('.helpResult'); result.textContent = r.answer + '\n\n资料：' + (r.sources.map(s => s.title).join('、') || '无检索依据'); if(window.KTMath)window.KTMath.render(result); } finally { help.disabled = false; } }
}));
$('#closePreview').onclick = () => $('#preview').close();
$('#taskForm').onsubmit = e => { e.preventDefault(); void run(async () => {
  const f = new FormData(e.target), button = e.target.querySelector('button[type=submit]'); button.disabled = true;
  try { await api(base() + '/tasks', 'POST', {title:f.get('title'), instructions:f.get('instructions'),kind:f.get('kind'),due_at:f.get('due') ? new Date(f.get('due')).getTime()/1000 : null,lesson_id:f.get('lesson_id'),document_ids:f.getAll('document'),assignees:f.getAll('assignee')}); e.target.reset(); await reload(); notice('任务已发布'); } finally { button.disabled = false; }
}); };
$('#tasks').addEventListener('submit', e => { if (!e.target.matches('.review')) return; e.preventDefault(); void run(async () => {
  const f = new FormData(e.target), task = e.target.closest('[data-task]');
  await api('/api/classroom/tasks/' + task.dataset.task + '/reviews/' + encodeURIComponent(e.target.dataset.student), 'PUT', {feedback:f.get('feedback'),score:f.get('score') === '' ? null : Number(f.get('score'))}); notice('批阅已保存');
}); });
$('#uploadForm').onsubmit = e => { e.preventDefault(); void run(async () => {
  const button = e.target.querySelector('button'); button.disabled = true; notice('正在解析教材…');
  try { await api(base() + '/documents', 'POST', new FormData(e.target)); e.target.reset(); await reload(); notice('解析完成，请预览核对后发布'); } finally { button.disabled = false; }
}); };
$('#search').onclick = () => run(async () => { const r = await api(base() + '/search?q=' + encodeURIComponent($('#query').value)); $('#searchResults').innerHTML = r.hits.map(h => `<div class="record"><strong>${esc(h.title)}</strong><pre>${esc(h.text)}</pre></div>`).join('') || '<p>没有检索到相关资料。</p>'; });
async function init() {
  const authResult = await api('/api/auth/me');
  if (!authResult.user) throw new Error('登录状态已失效，请重新登录');
  me = authResult.user;
  $('#identity').textContent = (me.name || me.username) + (teacher() ? ' · 教师' : ' · 学生');
  if (!teacher()) {
    $('#hero .eyebrow').textContent = 'MY CLASS · 我的班级';
    $('#heroTitle').textContent = '班级任务与学习资料';
    $('#heroSubtitle').textContent = '查看老师布置的任务，继续自己的学习。';
  }
  if (location.pathname !== '/classroom.html' && !document.querySelector('.classroom-shortcut')) {
    const link = document.createElement('a'); link.href = '/classroom.html'; link.textContent = '班级课堂';
    const nav = document.querySelector('.topbar');
    if (nav) { const wrap = document.createElement('span'); wrap.append(link); nav.append(wrap); }
    link.className = 'classroom-shortcut';
    Object.assign(link.style, {position:'fixed',right:'18px',bottom:'18px',zIndex:'25',background:'#176556',color:'white',padding:'9px 14px',borderRadius:'24px',boxShadow:'0 2px 8px #132c2533'});
    document.body.append(link);
  }
  const isTeacher = teacher();
  $('#hero').classList.toggle('student-hero', !isTeacher);
  for (const id of ['teacherView','taskForm','uploadForm','modelAdmin','activityPanel']) $('#' + id).hidden = !isTeacher;
  $('#taskPanel .eyebrow').textContent = isTeacher ? 'ASSIGNMENTS' : 'MY ASSIGNMENTS';
  $('#libraryPanel .eyebrow').textContent = isTeacher ? 'CLASS LIBRARY' : 'CLASS MATERIALS';
  $('#sectionNav').hidden = !isTeacher;
  $('#logout').onclick = () => {
    const oldToken = token();
    void fetch('/api/auth/logout', {method:'POST',headers:{'X-Token':oldToken}}).finally(() => {
      localStorage.removeItem('kt-token'); localStorage.removeItem('kt-me');
      me = undefined; $('#classroomApp').hidden = true; $('#loginGate').hidden = false;
    });
  };
  await loadModels().catch(err => notice(err.message));
  await loadClasses();
  setInterval(() => { if (!document.hidden) void run(() => reload(true)); }, 30000);
}
window.addEventListener('beforeunload', e => { if (dirty) { e.preventDefault(); e.returnValue = ''; } });
$('#loginForm').onsubmit = e => { e.preventDefault(); void (async () => {
  const button = e.target.querySelector('button[type=submit]'); button.disabled = true; $('#loginError').textContent = '';
  try {
    const f = new FormData(e.target);
    const result = await api('/api/auth/login-phone','POST',{phone:f.get('phone'),password:f.get('password')});
    if (!result.ok || !result.token) throw new Error(result.msg || '登录失败');
    localStorage.setItem('kt-token', result.token);
    $('#loginGate').hidden = true; $('#classroomApp').hidden = false;
    await start();
  } catch (err) { $('#loginError').textContent = err.message; }
  finally { button.disabled = false; }
})(); };
async function start() {
  if (!token()) { $('#loginGate').hidden = false; return; }
  $('#loginGate').hidden = true; $('#classroomApp').hidden = false;
  try { await init(); }
  catch (err) {
    if (/登录状态|401|未登录/.test(err.message)) { localStorage.removeItem('kt-token'); $('#classroomApp').hidden = true; $('#loginGate').hidden = false; }
    else {
      $('#empty').hidden = false; $('#workspace').hidden = true;
      $('#emptyTitle').textContent = '课堂服务还没准备好';
      $('#emptyText').textContent = err.message;
      $('#emptyAction').innerHTML = '<button class="button secondary" onclick="location.reload()">重新加载</button>';
      $('#classActions').innerHTML = '';
    }
  }
}
void start();
