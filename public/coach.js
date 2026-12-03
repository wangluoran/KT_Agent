(function () {
  'use strict';

  const $ = (s, r) => (r || document).querySelector(s);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const token = () => localStorage.getItem('kt-token') || '';
  const AVATAR_SRC = {
    female: '/avatars/lili.png?v=1',
    male: '/avatars/lili-male.png?v=1'
  };
  const VOICE_FALLBACK = [
    { id: 'fnlp/MOSS-TTSD-v0.5:anna', label: '女声 · 稳重', gender: 'female' },
    { id: 'fnlp/MOSS-TTSD-v0.5:claire', label: '女声 · 温柔', gender: 'female' },
    { id: 'fnlp/MOSS-TTSD-v0.5:alex', label: '男声 · 稳重', gender: 'male' },
    { id: 'fnlp/MOSS-TTSD-v0.5:benjamin', label: '男声 · 低沉', gender: 'male' }
  ];

  const ST = {
    user: null, ready: false, opened: false, muted: false, voiceOk: false, llmOk: false,
    avatar: 'female', voice: '', voices: [],
    auto: true, monitor: true, continuous: false, screen: false,
    listening: false, speaking: false, busyAsk: false, busyObserve: false,
    mood: 'idle', lessonId: '', lessonTitle: '', page: 0, pageTitle: '',
    questionSince: 0, qText: '', qOptions: [], selected: '', lastWasVoice: false,
    qTimer: 0, lastIdlePrompt: 0, lastObs: {}, viewSeen: {},
    audio: null, audioUrl: '', audioCtx: null, source: null, analyser: null,
    raf: 0, fakeTimer: 0, ttsSeq: 0, speechSeq: 0,
    stream: null, rec: null, chunks: [], recMime: '', vadCtx: null, vadTimer: 0,
    hasSpeech: false, noSpeech: false, lastVoiceAt: 0, micStart: 0,
    screenStream: null, screenVideo: null, screenCanvas: null, screenTimer: 0, frame: '',
    bubbleTimer: 0, statusTimer: 0, greeting: false
  };

  const root = document.createElement('div');
  root.className = 'ktc hidden';
  root.innerHTML = `
    <div class="ktc-panel" id="ktcPanel">
      <div class="ktc-head">
        <div>
          <div class="ktc-name"><span class="ktc-dot" id="ktcDot"></span>理理</div>
          <div class="ktc-sub" id="ktcStatus">学习伙伴 · 待命</div>
        </div>
        <button class="ktc-close" id="ktcClose" type="button">收起</button>
      </div>
      <div class="ktc-toggles">
        <label><input type="checkbox" id="ktcAuto" checked>自动讲这页</label>
        <label><input type="checkbox" id="ktcMonitor" checked>课堂观察</label>
        <label><input type="checkbox" id="ktcContinuous">连续对话</label>
        <label><input type="checkbox" id="ktcScreen">共享屏幕</label>
      </div>
      <div class="ktc-chips">
        <button class="ktc-chip" type="button" data-act="teach">教我这页</button>
        <button class="ktc-chip" type="button" data-act="hint">给点提示</button>
        <button class="ktc-chip" type="button" data-act="comfort">我有点慌</button>
        <button class="ktc-chip" type="button" data-act="how">怎么学</button>
      </div>
      <div class="ktc-log" id="ktcLog">按住麦克风说话，或直接打字。我会看当前页面，尽量只在你需要时开口。</div>
      <div class="ktc-inputrow">
        <input id="ktcInput" placeholder="问理理…" autocomplete="off">
        <button class="ktc-send" id="ktcSend" type="button">发送</button>
      </div>
      <div class="ktc-privacy">屏幕共享关闭时只读取当前学习页文字。开启后每 15 秒截一帧识别学习内容，不保存；可随时关闭。</div>
    </div>
    <div class="ktc-bubble" id="ktcBubble"></div>
    <button class="ktc-avatar" id="ktcAvatar" type="button" data-mood="idle" aria-label="理理">
      <img class="ktc-photo" src="/avatars/lili.png?v=1" alt="理理">
    </button>
    <div class="ktc-mini-note" id="ktcNote">屏幕观察中</div>
    <div class="ktc-dock">
      <button class="ktc-btn" id="ktcMic" type="button" title="按住说话 / 点击开始">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>
      </button>
      <button class="ktc-btn" id="ktcMute" type="button" title="静音">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16 9a4 4 0 0 1 0 6M19 6a8 8 0 0 1 0 12"/></svg>
      </button>
      <button class="ktc-btn" id="ktcOpen" type="button" title="打开理理">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"><path d="M21 12a8 8 0 0 1-8 8H7l-4 3v-7a8 8 0 1 1 18-4z"/></svg>
      </button>
    </div>
  `;
  document.body.appendChild(root);

  const panel = $('#ktcPanel');
  const bubble = $('#ktcBubble');
  const avatar = $('#ktcAvatar');
  const avatarImg = $('.ktc-photo');
  const logBox = $('#ktcLog');
  const statusEl = $('#ktcStatus');
  const dot = $('#ktcDot');
  const micBtn = $('#ktcMic');
  const muteBtn = $('#ktcMute');
  const screenBox = $('#ktcScreen');
  const autoBox = $('#ktcAuto');
  const monitorBox = $('#ktcMonitor');
  const continuousBox = $('#ktcContinuous');
  const input = $('#ktcInput');
  const sendBtn = $('#ktcSend');

  function setMood(mood) {
    ST.mood = mood || 'idle';
    avatar.setAttribute('data-mood', ST.mood);
  }

  function gesture(name) {
    if (!name || name === 'none') return;
    avatar.classList.remove('gesture-wave', 'gesture-nod', 'gesture-cheer', 'gesture-think');
    if (name === 'wave' || name === 'nod' || name === 'cheer' || name === 'think') {
      avatar.classList.add('gesture-' + name);
      clearTimeout(gesture._t);
      gesture._t = setTimeout(() => avatar.classList.remove('gesture-' + name), 1800);
    }
  }

  function applyAvatar(gender) {
    ST.avatar = gender === 'male' ? 'male' : 'female';
    if (avatarImg) avatarImg.src = AVATAR_SRC[ST.avatar];
    avatar.setAttribute('aria-label', ST.avatar === 'male' ? '理理（男生形象）' : '理理');
    try { localStorage.setItem('ktc-avatar', ST.avatar); } catch (_) {}
  }

  function setAvatar(gender) {
    applyAvatar(gender);
    gesture('nod');
  }

  function setVoice(voice) {
    if (!voice) return;
    ST.voice = String(voice);
    try { localStorage.setItem('ktc-voice', ST.voice); } catch (_) {}
  }

  function voiceList() {
    return ST.voices.length ? ST.voices : VOICE_FALLBACK;
  }

  function getSettings() {
    return { avatar: ST.avatar, voice: ST.voice, voices: voiceList() };
  }

  function previewVoice(voice) {
    if (voice) setVoice(voice);
    speak('你好，我是理理。你想先弄懂哪一页？', true);
  }

  function status(text, warn) {
    statusEl.textContent = text || '学习伙伴 · 待命';
    dot.classList.toggle('warn', !!warn);
  }

  function log(who, text) {
    if (!logBox) return;
    const p = document.createElement('p');
    p.className = 'ktc-line';
    p.innerHTML = '<b>' + esc(who) + '：</b>' + esc(text);
    logBox.appendChild(p);
    if(window.KTMath)window.KTMath.render(p);
    while (logBox.children.length > 8) logBox.removeChild(logBox.firstChild);
    logBox.scrollTop = logBox.scrollHeight;
  }

  function showBubble(text, ms) {
    if (!text) return;
    bubble.textContent = text;
    bubble.classList.add('show');
    clearTimeout(ST.bubbleTimer);
    ST.bubbleTimer = setTimeout(() => bubble.classList.remove('show'), ms || 9000);
  }

  async function api(path, opt) {
    opt = opt || {};
    const headers = Object.assign({}, opt.headers || {});
    if (token()) headers['X-Token'] = token();
    if (opt.body && !(opt.body instanceof FormData)) headers['Content-Type'] = 'application/json';
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), opt.timeout || 30000);
    let r;
    try {
      r = await fetch(path, Object.assign({}, opt, { headers, signal: ctl.signal }));
    } catch (e) {
      clearTimeout(timer);
      if (e.name === 'AbortError') throw new Error('请求超时');
      throw new Error('无法连接服务');
    }
    clearTimeout(timer);
    const text = await r.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch (_) { data = {}; }
    if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : ('HTTP ' + r.status));
    return data;
  }

  function openPanel(open) {
    ST.opened = open == null ? !ST.opened : !!open;
    root.classList.toggle('open', ST.opened);
    if (ST.opened && window.innerWidth < 720) bubble.classList.remove('show');
  }

  function collectContext() {
    const h = location.hash || '#/home';
    let view = 'home';
    if (h.startsWith('#/lesson/')) view = 'lesson';
    else if (h.startsWith('#/levels')) view = 'levels';
    else if (h.startsWith('#/tutor')) view = 'tutor';
    else if (h.startsWith('#/mine')) view = 'mine';

    let lessonId = '';
    if (view === 'lesson') {
      try { lessonId = decodeURIComponent(h.slice(9).split('?')[0]); } catch (_) { lessonId = h.slice(9); }
    }
    const crumb = $('#crumb');
    const lessonTitle = crumb ? (crumb.querySelector('b') || crumb).textContent.trim() : '';
    let pageIndex = 0;
    const pos = $('#posText') ? $('#posText').textContent.match(/第\s*(\d+)/) : null;
    if (pos) pageIndex = Math.max(0, parseInt(pos[1], 10) - 1);
    const paper = $('#paper');
    const pageTitle = paper && paper.querySelector('h2') ? paper.querySelector('h2').textContent.trim() : '';

    let active = null;
    if (view === 'lesson') active = $('#v-lesson:not(.hidden) #paper');
    else if (view === 'levels') active = $('#v-levels:not(.hidden) #quizPanel');
    else if (view === 'home') active = $('#v-home:not(.hidden) .open-home');
    else if (view === 'tutor') active = $('#v-tutor:not(.hidden) .chat');
    else if (view === 'mine') active = $('#v-mine:not(.hidden)');
    const visible = active ? String(active.innerText || active.textContent || '').replace(/\n{3,}/g, '\n\n').slice(0, 2400) : '';

    let question = ST.qText || '';
    let options = ST.qOptions.slice();
    if (!question) {
      const qbox = document.querySelector('#v-lesson:not(.hidden) .qbox, #v-levels:not(.hidden) #quizPanel');
      if (qbox) {
        const stem = qbox.querySelector('.qstem');
        if (stem) question = stem.textContent.trim();
        const opts = Array.from(qbox.querySelectorAll('.opt')).map(x => x.textContent.replace(/^[A-H][.、]\s*/, '').trim());
        if (opts.length) options = opts;
      }
    }
    return {
      view: view,
      lesson_id: lessonId || ST.lessonId,
      lesson_title: lessonTitle || ST.lessonTitle,
      page_index: pageIndex,
      page_title: pageTitle || ST.pageTitle,
      visible_text: visible,
      question: question,
      options: options,
      selected: ST.selected,
      answer: '',
      explain: '',
      idle_seconds: ST.questionSince ? Math.max(0, Math.round((Date.now() - ST.questionSince) / 1000)) : 0
    };
  }

  function setUser(me) {
    ST.user = me || null;
    root.classList.toggle('hidden', !me);
    if (!me) {
      stopAudio();
      stopMic(true);
      stopScreen(true);
      return;
    }
    refreshStatus();
    if (!ST.greeting) {
      ST.greeting = true;
      setTimeout(() => {
        showBubble('我是理理。你学你的，我在旁边看着；卡住了、做错了，或者想让我讲讲这一页，就点我。', 12000);
        log('理理', '我是理理。卡住时点麦克风，或者直接打字。');
      }, 900);
    }
  }

  async function refreshStatus() {
    if (!token()) return;
    try {
      const r = await api('/api/coach/status', { timeout: 12000 });
      ST.voiceOk = !!(r.voice && r.voice.configured);
      ST.llmOk = !!r.llm;
      ST.ready = true;
      const vs = (r.voice && Array.isArray(r.voice.voices)) ? r.voice.voices : [];
      if (vs.length) ST.voices = vs;
      const list = voiceList();
      const allowed = list.map(x => x.id);
      const female = list.find(x => x.gender === 'female');
      if (!ST.voice) ST.voice = female ? female.id : ((r.voice && r.voice.tts_voice) || allowed[0] || '');
      if (!allowed.includes(ST.voice)) ST.voice = female ? female.id : (allowed[0] || '');
      if (!ST.voiceOk) status('语音未配置 · 可先用文字', true);
      else if (!ST.llmOk) status('语言模型未配置 · 可先用页面观察', true);
      else status('学习伙伴 · 待命');
      micBtn.title = ST.voiceOk ? '按住说话 / 点击开始' : '语音未配置，请先在 .env 配置 SILICONFLOW_API_KEY';
    } catch (e) {
      ST.ready = false;
      status('暂时连不上理理', true);
    }
  }

  function ensureAudioCtx() {
    if (!ST.audioCtx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      ST.audioCtx = new Ctx();
    }
    if (ST.audioCtx.state === 'suspended') ST.audioCtx.resume().catch(() => {});
    return ST.audioCtx;
  }

  function stopLipSync() {
    if (ST.raf) cancelAnimationFrame(ST.raf);
    ST.raf = 0;
    if (ST.fakeTimer) clearInterval(ST.fakeTimer);
    ST.fakeTimer = 0;
    const mouth = $('#ktcMouth');
    if (mouth) mouth.setAttribute('ry', '3.4');
  }

  function startLipSync() {
    stopLipSync();
    const mouth = $('#ktcMouth');
    if (!mouth) return;
    const an = ST.analyser;
    if (!an) {
      ST.fakeTimer = setInterval(() => mouth.setAttribute('ry', (3.2 + Math.random() * 5.2).toFixed(1)), 95);
      return;
    }
    const buf = new Uint8Array(an.fftSize);
    const frame = () => {
      if (!ST.speaking) return;
      an.getByteTimeDomainData(buf);
      let sum = 0;
      for (let i = 0; i < buf.length; i++) {
        const v = (buf[i] - 128) / 128;
        sum += v * v;
      }
      const rms = Math.sqrt(sum / buf.length);
      const ry = 3.1 + Math.min(1, rms * 9) * 6.4;
      mouth.setAttribute('ry', ry.toFixed(1));
      ST.raf = requestAnimationFrame(frame);
    };
    frame();
  }

  function bindAnalyser(audio) {
    try {
      const ctx = ensureAudioCtx();
      if (!ctx) return;
      if (ST.source) { try { ST.source.disconnect(); } catch (_) {} }
      ST.source = ctx.createMediaElementSource(audio);
      ST.analyser = ctx.createAnalyser();
      ST.analyser.fftSize = 256;
      ST.source.connect(ST.analyser);
      ST.analyser.connect(ctx.destination);
    } catch (_) {
      ST.analyser = null;
    }
  }

  function stopAudio() {
    ST.ttsSeq++;
    ST.speaking = false;
    if (ST.audio) {
      try { ST.audio.pause(); } catch (_) {}
      ST.audio.onended = null;
      ST.audio.onerror = null;
      ST.audio = null;
    }
    if (ST.audioUrl) {
      try { URL.revokeObjectURL(ST.audioUrl); } catch (_) {}
      ST.audioUrl = '';
    }
    if ('speechSynthesis' in window) {
      try { window.speechSynthesis.cancel(); } catch (_) {}
    }
    stopLipSync();
    if (ST.mood === 'speaking' || ST.mood === 'happy') setMood('idle');
  }

  function fallbackSpeech(text) {
    if (!('speechSynthesis' in window)) {
      setMood('idle');
      status('语音暂不可用，已显示文字', true);
      return;
    }
    const selected = voiceList().find(x => x.id === ST.voice) || {};
    const male = selected.gender === 'male' || (!selected.gender && ST.avatar === 'male');
    const u = new SpeechSynthesisUtterance(text);
    u.lang = 'zh-CN';
    u.rate = male ? 0.98 : 1.03;
    u.pitch = male ? 0.82 : 1.12;
    ST.speaking = true;
    setMood('speaking');
    startLipSync();
    u.onend = () => { ST.speaking = false; setMood('idle'); stopLipSync(); };
    u.onerror = () => { ST.speaking = false; setMood('idle'); stopLipSync(); };
    try { window.speechSynthesis.speak(u); } catch (_) { ST.speaking = false; setMood('idle'); }
  }

  async function speak(text, force) {
    if (!text || (ST.muted && !force)) return;
    stopAudio();
    const seq = ++ST.ttsSeq;
    ST.speaking = true;
    setMood('speaking');
    status('正在说…');
    try {
      const r = await fetch('/api/voice/tts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Token': token() },
        body: JSON.stringify({ text: text, voice: ST.voice || '' })
      });
      if (!r.ok) {
        let msg = '语音合成失败';
        try { const j = await r.json(); if (j.detail) msg = j.detail; } catch (_) {}
        throw new Error(msg);
      }
      if (seq !== ST.ttsSeq) return;
      const blob = await r.blob();
      if (!blob || blob.size < 200) throw new Error('语音为空');
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      ST.audio = audio;
      ST.audioUrl = url;
      bindAnalyser(audio);
      audio.onended = () => {
        if (seq !== ST.ttsSeq) return;
        ST.speaking = false;
        setMood('idle');
        stopLipSync();
        status('学习伙伴 · 待命');
        if (ST.continuous && ST.lastWasVoice && !ST.listening) setTimeout(() => startMic(), 600);
      };
      audio.onerror = () => {
        if (seq !== ST.ttsSeq) return;
        ST.speaking = false;
        fallbackSpeech(text);
      };
      await audio.play();
      startLipSync();
      status('理理正在说');
    } catch (e) {
      if (seq !== ST.ttsSeq) return;
      status('语音暂不可用，已显示文字', true);
      fallbackSpeech(text);
    }
  }

  async function ask(text, opts) {
    text = String(text || '').trim();
    if (!text || ST.busyAsk) return;
    ST.busyAsk = true;
    sendBtn.disabled = true;
    setMood('thinking');
    status('理理在想…');
    log('我', text);
    try {
      const ctx = collectContext();
      ctx.text = text;
      const r = await api('/api/coach/chat', {
        method: 'POST', timeout: 40000, body: JSON.stringify(ctx)
      });
      const reply = String(r.text || '').trim();
      if (!reply) throw new Error('没有返回内容');
      ST.lastWasVoice = !!(opts && opts.voice);
      showBubble(reply, 12000);
      log('理理', reply);
      setMood(r.emotion || 'speaking');
      gesture(r.gesture);
      await speak(reply);
    } catch (e) {
      const fallback = '我现在有点连不上。你可以先做一小步：把题目里的已知条件写下来，或者点“教我这页”，我换个方式陪你。';
      showBubble(fallback, 10000);
      log('理理', fallback);
      status('连接失败，已给本地提示', true);
      setMood('comfort');
    } finally {
      ST.busyAsk = false;
      sendBtn.disabled = false;
    }
  }

  function canObserve(trigger) {
    if (!ST.monitor || !ST.user) return false;
    const gap = { page: 0, idle: 32000, wrong: 6000, correct: 60000, view: 60000, screen: 18000 }[trigger] || 15000;
    const now = Date.now();
    if (ST.lastObs[trigger] && now - ST.lastObs[trigger] < gap) return false;
    ST.lastObs[trigger] = now;
    return true;
  }

  async function observe(trigger, extra) {
    if (!canObserve(trigger) || ST.busyObserve) return;
    const ctx = collectContext();
    Object.assign(ctx, extra || {}, { trigger: trigger });
    if (trigger === 'wrong') {
      ctx.selected = (extra && extra.selected) || ST.selected || '';
      ctx.answer = (extra && extra.answer) || '';
      ctx.explain = (extra && extra.explain) || '';
      ctx.correct = false;
    }
    if (ST.screen && ST.frame && ['page', 'idle', 'wrong', 'screen'].includes(trigger)) {
      ctx.screen_image = ST.frame;
    }
    ST.busyObserve = true;
    if (trigger === 'screen') {
      root.classList.add('observing');
      status('理理在看屏幕…');
    }
    try {
      const r = await api('/api/coach/tick', {
        method: 'POST', timeout: 70000, body: JSON.stringify(ctx)
      });
      if (r && r.action && r.action !== 'silent' && r.text) {
        showBubble(r.text, 12000);
        log('理理', r.text);
        setMood(r.emotion || 'speaking');
        gesture(r.gesture);
        await speak(r.text);
      } else if (trigger !== 'screen') {
        status('学习伙伴 · 待命');
      }
    } catch (e) {
      if (trigger === 'screen') status('屏幕观察暂时不可用', true);
    } finally {
      ST.busyObserve = false;
      if (!ST.screen) root.classList.remove('observing');
    }
  }

  function startQuestionWatch() {
    clearInterval(ST.qTimer);
    ST.qTimer = setInterval(() => {
      if (!ST.questionSince || ST.busyAsk) return;
      const sec = Math.round((Date.now() - ST.questionSince) / 1000);
      if (sec < 45) return;
      if (Date.now() - ST.lastIdlePrompt < 45000) return;
      ST.lastIdlePrompt = Date.now();
      observe('idle', { idle_seconds: sec });
    }, 5000);
  }

  function pageChanged(info) {
    info = info || {};
    ST.lessonId = info.lessonId || ST.lessonId;
    ST.lessonTitle = info.lessonTitle || ST.lessonTitle;
    ST.page = Number(info.page || 0);
    ST.pageTitle = info.title || '';
    ST.questionSince = 0;
    ST.qText = '';
    ST.qOptions = [];
    ST.selected = '';
    clearInterval(ST.qTimer);
    setTimeout(() => {
      const qbox = document.querySelector('#v-lesson:not(.hidden) .qbox');
      if (qbox) {
        const stem = qbox.querySelector('.qstem');
        ST.qText = stem ? stem.textContent.trim() : '';
        ST.qOptions = Array.from(qbox.querySelectorAll('.opt')).map(x => x.textContent.replace(/^[A-H][.、]\s*/, '').trim());
        ST.questionSince = Date.now();
        ST.lastIdlePrompt = 0;
        startQuestionWatch();
      }
    }, 80);
    if (ST.auto && ST.monitor) setTimeout(() => observe('page'), 1200);
  }

  function questionChanged(info) {
    info = info || {};
    ST.qText = info.text || '';
    ST.qOptions = (info.options || []).slice();
    ST.selected = '';
    ST.questionSince = Date.now();
    ST.lastIdlePrompt = 0;
    startQuestionWatch();
  }

  function answered(info) {
    info = info || {};
    ST.questionSince = 0;
    clearInterval(ST.qTimer);
    ST.selected = info.selected || '';
    if (info.correct) {
      observe('correct', info);
    } else {
      setMood('comfort');
      showBubble('没关系，我先看看你卡在哪一步。', 6500);
      observe('wrong', info);
    }
  }

  function viewChanged(view) {
    const v = view || 'home';
    if (!ST.user) return;
    if (!ST.viewSeen[v]) {
      ST.viewSeen[v] = true;
      if (v !== 'lesson') setTimeout(() => observe('view'), 900);
    }
  }

  function pickMime() {
    const list = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];
    for (const m of list) {
      if (window.MediaRecorder && MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(m)) return m;
    }
    return '';
  }

  function cleanupMic() {
    if (ST.vadTimer) clearInterval(ST.vadTimer);
    ST.vadTimer = 0;
    if (ST.vadCtx) {
      try { ST.vadCtx.close(); } catch (_) {}
      ST.vadCtx = null;
    }
    if (ST.stream) {
      try { ST.stream.getTracks().forEach(t => t.stop()); } catch (_) {}
      ST.stream = null;
    }
    ST.listening = false;
    micBtn.classList.remove('rec');
    if (!ST.speaking) setMood('idle');
  }

  function stopMic(quiet) {
    if (ST.rec) {
      try { ST.rec.stop(); } catch (_) {}
      ST.rec = null;
    } else {
      cleanupMic();
      if (!quiet) status('学习伙伴 · 待命');
    }
  }

  async function startMic() {
    if (ST.listening) { stopMic(); return; }
    if (!ST.user) return;
    if (!ST.voiceOk) {
      showBubble('语音还没配置好。先在 .env 里配置 SILICONFLOW_API_KEY，或者直接打字给我。', 10000);
      openPanel(true);
      return;
    }
    if (ST.speaking) stopAudio();
    ST.lastWasVoice = true;
    try {
      ST.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }
      });
    } catch (e) {
      status('没有麦克风权限', true);
      showBubble('我需要麦克风权限才能听你说话。也可以直接打字。', 8000);
      return;
    }
    const mime = pickMime();
    ST.recMime = mime || '';
    ST.chunks = [];
    try {
      ST.rec = mime ? new MediaRecorder(ST.stream, { mimeType: mime }) : new MediaRecorder(ST.stream);
    } catch (_) {
      ST.rec = new MediaRecorder(ST.stream);
    }
    ST.rec.ondataavailable = e => { if (e.data && e.data.size) ST.chunks.push(e.data); };
    ST.rec.onstop = finishMic;
    ST.listening = true;
    ST.hasSpeech = false;
    ST.noSpeech = false;
    ST.lastVoiceAt = 0;
    ST.micStart = Date.now();
    ST.rec.start(250);
    micBtn.classList.add('rec');
    setMood('listening');
    status('我在听，讲完停一下就好');
    setupVad();
  }

  function setupVad() {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx || !ST.stream) return;
    try {
      ST.vadCtx = new Ctx();
      const src = ST.vadCtx.createMediaStreamSource(ST.stream);
      const an = ST.vadCtx.createAnalyser();
      an.fftSize = 512;
      src.connect(an);
      const buf = new Uint8Array(an.fftSize);
      ST.vadTimer = setInterval(() => {
        if (!ST.listening) return;
        an.getByteTimeDomainData(buf);
        let sum = 0;
        for (let i = 0; i < buf.length; i++) {
          const v = (buf[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / buf.length);
        const now = Date.now();
        if (rms > 0.022) {
          ST.hasSpeech = true;
          ST.lastVoiceAt = now;
        }
        if (ST.hasSpeech && now - ST.lastVoiceAt > 1100) stopMic();
        else if (!ST.hasSpeech && now - ST.micStart > 7000) {
          ST.noSpeech = true;
          stopMic();
        } else if (now - ST.micStart > 25000) stopMic();
      }, 100);
    } catch (_) {
      ST.vadTimer = 0;
    }
  }

  async function finishMic() {
    const chunks = ST.chunks;
    const hadSpeech = ST.hasSpeech;
    const noSpeech = ST.noSpeech;
    const type = ST.recMime || 'audio/webm';
    ST.chunks = [];
    cleanupMic();
    if (!chunks.length || (noSpeech && !hadSpeech)) {
      status('没听到声音，再点一次麦克风', true);
      return;
    }
    const blob = new Blob(chunks, { type: type });
    if (blob.size < 1200) {
      status('录音太短，再说一次', true);
      return;
    }
    setMood('thinking');
    status('正在听清…');
    try {
      const fd = new FormData();
      fd.append('file', blob, type.indexOf('mp4') >= 0 ? 'voice.mp4' : 'voice.webm');
      const r = await fetch('/api/voice/asr', {
        method: 'POST', headers: { 'X-Token': token() }, body: fd
      });
      const text = await r.text();
      let data = {};
      try { data = text ? JSON.parse(text) : {}; } catch (_) {}
      if (!r.ok) throw new Error(data.detail || '语音识别失败');
      const said = String(data.text || '').trim();
      if (!said) throw new Error('没有识别到内容');
      log('我（语音）', said);
      await ask(said, { voice: true });
    } catch (e) {
      status('没听清，再说一次或打字', true);
      showBubble('刚才没听清。你可以再说一次，或者直接打字。', 7000);
      setMood('idle');
    }
  }

  async function startScreen() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia) {
      screenBox.checked = false;
      status('当前浏览器不支持屏幕共享', true);
      return;
    }
    try {
      ST.screenStream = await navigator.mediaDevices.getDisplayMedia({
        video: { frameRate: 2, width: { ideal: 1280 } },
        audio: false
      });
    } catch (_) {
      screenBox.checked = false;
      status('已取消屏幕共享');
      return;
    }
    const track = ST.screenStream.getVideoTracks()[0];
    if (track) track.onended = () => stopScreen();
    const video = document.createElement('video');
    video.muted = true;
    video.playsInline = true;
    video.srcObject = ST.screenStream;
    ST.screenVideo = video;
    try { await video.play(); } catch (_) {}
    ST.screenCanvas = document.createElement('canvas');
    ST.screen = true;
    screenBox.checked = true;
    root.classList.add('observing');
    status('屏幕观察中');
    captureFrame();
    ST.screenTimer = setInterval(captureFrame, 1500);
    setTimeout(() => observe('screen'), 1200);
  }

  function captureFrame() {
    const v = ST.screenVideo;
    const c = ST.screenCanvas;
    if (!v || !c || !v.videoWidth) return;
    const w = Math.min(960, v.videoWidth);
    const h = Math.round(v.videoHeight * w / v.videoWidth);
    c.width = w;
    c.height = h;
    const ctx = c.getContext('2d');
    try {
      ctx.drawImage(v, 0, 0, w, h);
      ST.frame = c.toDataURL('image/jpeg', 0.58);
    } catch (_) {}
  }

  function stopScreen(quiet) {
    if (ST.screenTimer) clearInterval(ST.screenTimer);
    ST.screenTimer = 0;
    if (ST.screenStream) {
      try { ST.screenStream.getTracks().forEach(t => t.stop()); } catch (_) {}
      ST.screenStream = null;
    }
    ST.screenVideo = null;
    ST.screenCanvas = null;
    ST.frame = '';
    ST.screen = false;
    if (screenBox) screenBox.checked = false;
    root.classList.remove('observing');
    if (!quiet) status('屏幕共享已关闭');
  }

  $('#ktcOpen').onclick = () => openPanel();
  $('#ktcClose').onclick = () => openPanel(false);
  avatar.onclick = () => openPanel();
  bubble.onclick = () => openPanel(true);
  $('#ktcMute').onclick = () => {
    ST.muted = !ST.muted;
    muteBtn.classList.toggle('muted', ST.muted);
    localStorage.setItem('ktc-muted', ST.muted ? '1' : '0');
    if (ST.muted) stopAudio();
    status(ST.muted ? '已静音 · 只显示文字' : '语音已开启');
  };
  micBtn.onclick = () => startMic();
  sendBtn.onclick = () => {
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    ask(text);
  };
  input.onkeydown = e => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendBtn.click();
    }
  };
  document.querySelectorAll('.ktc-chip').forEach(b => {
    b.onclick = () => {
      const act = b.dataset.act;
      if (act === 'teach') ask('理理，讲讲这一页的重点，用两三句话说。');
      else if (act === 'hint') ask('我卡住了，给我一个最小的提示，不要直接给答案。');
      else if (act === 'comfort') ask('我有点慌，陪我理一下下一步。');
      else if (act === 'how') ask('教我怎么用这个页面、怎么学这一科。');
      openPanel(true);
    };
  });
  autoBox.onchange = () => {
    ST.auto = autoBox.checked;
    localStorage.setItem('ktc-auto', ST.auto ? '1' : '0');
    status(ST.auto ? '会自动讲这一页' : '自动讲解已关闭');
  };
  monitorBox.onchange = () => {
    ST.monitor = monitorBox.checked;
    localStorage.setItem('ktc-monitor', ST.monitor ? '1' : '0');
    status(ST.monitor ? '课堂观察已开启' : '课堂观察已关闭');
    if (!ST.monitor) stopScreen(true);
  };
  continuousBox.onchange = () => {
    ST.continuous = continuousBox.checked;
    localStorage.setItem('ktc-continuous', ST.continuous ? '1' : '0');
    status(ST.continuous ? '连续对话已开启' : '连续对话已关闭');
  };
  screenBox.onchange = () => {
    if (screenBox.checked) startScreen();
    else stopScreen();
  };

  window.addEventListener('hashchange', () => {
    const h = location.hash || '#/home';
    let v = 'home';
    if (h.startsWith('#/lesson/')) v = 'lesson';
    else if (h.startsWith('#/levels')) v = 'levels';
    else if (h.startsWith('#/tutor')) v = 'tutor';
    else if (h.startsWith('#/mine')) v = 'mine';
    viewChanged(v);
  });

  setInterval(() => {
    if (ST.screen && ST.monitor && !ST.busyObserve) observe('screen');
  }, 18000);

  setInterval(() => {
    if (!ST.speaking && !ST.listening && !ST.opened && Math.random() < 0.32) {
      gesture(['wave', 'nod', 'think'][Math.floor(Math.random() * 3)]);
    }
  }, 11000);

  try {
    ST.muted = localStorage.getItem('ktc-muted') === '1';
    ST.auto = localStorage.getItem('ktc-auto') !== '0';
    ST.monitor = localStorage.getItem('ktc-monitor') !== '0';
    ST.continuous = localStorage.getItem('ktc-continuous') === '1';
    ST.voice = localStorage.getItem('ktc-voice') || '';
    ST.avatar = localStorage.getItem('ktc-avatar') === 'male' ? 'male' : 'female';
  } catch (_) {}
  applyAvatar(ST.avatar);
  muteBtn.classList.toggle('muted', ST.muted);
  autoBox.checked = ST.auto;
  monitorBox.checked = ST.monitor;
  continuousBox.checked = ST.continuous;

  window.KTCoach = {
    setUser: setUser,
    pageChanged: pageChanged,
    questionChanged: questionChanged,
    answered: answered,
    viewChanged: viewChanged,
    open: openPanel,
    say: (text) => { showBubble(text, 10000); log('理理', text); },
    getSettings,
    setAvatar,
    setVoice,
    previewVoice,
    stop: () => { stopAudio(); stopMic(true); stopScreen(true); }
  };

  try {
    const me = JSON.parse(localStorage.getItem('kt-me') || 'null');
    if (me && token()) setUser(me);
  } catch (_) {}
})();
