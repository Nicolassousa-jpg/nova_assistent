/* ═══════════════════════════════════════════════════════════════════
   NOVA — Modo Idle (v2 - corrigido)
   ✅ Timeout configurável via window.NOVA_IDLE_CONFIG.timeout
   ✅ Sem mousemove (só clique/tecla/touch/scroll)
   ✅ Logs detalhados pra debug
   ✅ Tecla "I" força entrar no idle (debug)
   ✅ Não entra se settings/notif panel ou audio-unlock estiverem abertos
   ═══════════════════════════════════════════════════════════════════ */

(function () {
  // ─── Config (com override via window.NOVA_IDLE_CONFIG) ──────────
  const CFG = window.NOVA_IDLE_CONFIG || {};
  const IDLE_TIMEOUT  = CFG.timeout       || 30 * 1000;        // 30s default
  const WEATHER_REFRESH = CFG.weatherMs   || 10 * 60 * 1000;   // 10 min
  const NOTIF_REFRESH   = CFG.notifMs     || 30 * 1000;        // 30s
  const NOTIF_MAX_VISIBLE = 3;
  const DEBUG = CFG.debug ?? true;

  const log = (...args) => DEBUG && console.log('[idle]', ...args);

  // Endpoints reais do NOVA2
  const NOTIF_ENDPOINTS = {
    gmail: [
      '/api/google/gmail',
      '/gmail',
      '/api/gmail/unread',
    ],
    whatsapp: [
      '/webhook/whatsapp/notifications',
      '/whatsapp/notifications',
      '/api/whatsapp/notifications',
    ],
  };
  const resolvedEndpoints = { gmail: null, whatsapp: null };

  let idleTimer = null;
  let clockInterval = null;
  let weatherInterval = null;
  let notifInterval = null;
  let lastDigits = { h1: '', h2: '', m1: '', m2: '' };

  const shownNotifIds = new Set();

  // ─── Montagem do DOM (lazy) ─────────────────────────────────────
  function buildIdleDOM() {
    if (document.getElementById('idle-mode')) return;

    const root = document.createElement('div');
    root.id = 'idle-mode';
    root.innerHTML = `
      <div class="idle-clock">
        <div class="flip-unit" data-unit="h1"><div class="flip-card"><div class="flip-digit">0</div></div></div>
        <div class="flip-unit" data-unit="h2"><div class="flip-card"><div class="flip-digit">0</div></div></div>
        <div class="flip-separator">:</div>
        <div class="flip-unit" data-unit="m1"><div class="flip-card"><div class="flip-digit">0</div></div></div>
        <div class="flip-unit" data-unit="m2"><div class="flip-card"><div class="flip-digit">0</div></div></div>
      </div>

      <div class="idle-date"></div>

      <div class="idle-weather" style="display:none">
        <div class="idle-weather-icon">☁️</div>
        <div class="idle-weather-info">
          <div class="idle-weather-temp">--°</div>
          <div class="idle-weather-city">—</div>
          <div class="idle-weather-desc"></div>
        </div>
      </div>

      <div class="idle-notif-stack"></div>
    `;
    document.body.appendChild(root);
    log('DOM construído');
  }

  // ─── Verifica se é seguro entrar no idle ────────────────────────
  function canEnterIdle() {
    // Não entra se overlay de áudio ainda tá visível
    const audioUnlock = document.getElementById('audio-unlock');
    if (audioUnlock && !audioUnlock.classList.contains('hidden')) {
      log('⏸️ bloqueado: audio-unlock visível');
      return false;
    }
    // Não entra se settings ou notif panel abertos
    if (document.getElementById('settings-panel')?.classList.contains('open')) {
      log('⏸️ bloqueado: settings aberto');
      return false;
    }
    if (document.getElementById('notif-panel')?.classList.contains('open')) {
      log('⏸️ bloqueado: notif panel aberto');
      return false;
    }
    // Não entra se ta falando/ouvindo
    if (document.getElementById('voice-bubble')?.classList.contains('visible')) {
      log('⏸️ bloqueado: voice bubble ativa');
      return false;
    }
    return true;
  }

  // ─── Relógio ────────────────────────────────────────────────────
  function updateClock() {
    const now = new Date();
    const hh = String(now.getHours()).padStart(2, '0');
    const mm = String(now.getMinutes()).padStart(2, '0');
    const digits = { h1: hh[0], h2: hh[1], m1: mm[0], m2: mm[1] };

    for (const k of Object.keys(digits)) {
      if (digits[k] !== lastDigits[k]) {
        flipDigit(k, digits[k]);
      }
    }
    lastDigits = digits;

    const dias = ['domingo','segunda','terça','quarta','quinta','sexta','sábado'];
    const meses = ['janeiro','fevereiro','março','abril','maio','junho',
                   'julho','agosto','setembro','outubro','novembro','dezembro'];
    const dateEl = document.querySelector('.idle-date');
    if (dateEl) {
      dateEl.textContent = `${dias[now.getDay()]}, ${now.getDate()} de ${meses[now.getMonth()]}`;
    }
  }

  function flipDigit(unit, value) {
    const el = document.querySelector(`.flip-unit[data-unit="${unit}"]`);
    if (!el) return;
    const digitEl = el.querySelector('.flip-digit');
    el.classList.add('flipping');
    setTimeout(() => { digitEl.textContent = value; }, 275);
    setTimeout(() => { el.classList.remove('flipping'); }, 600);
  }

  // ─── Clima ──────────────────────────────────────────────────────
  function weatherIcon(desc) {
    const d = (desc || '').toLowerCase();
    if (d.includes('chuv') || d.includes('rain')) return '🌧️';
    if (d.includes('tempest') || d.includes('trov')) return '⛈️';
    if (d.includes('neve') || d.includes('snow')) return '❄️';
    if (d.includes('nublad') || d.includes('cloud')) return '☁️';
    if (d.includes('limpo') || d.includes('clear') || d.includes('sol')) return '☀️';
    if (d.includes('neblin') || d.includes('fog') || d.includes('mist')) return '🌫️';
    return '🌤️';
  }

  async function refreshWeather() {
    try {
      // Tenta usar weather já cacheado pelo bootstrap
      if (window.LAST_WEATHER) {
        renderWeather(window.LAST_WEATHER);
        return;
      }
      const r = await fetch('/api/weather');
      if (!r.ok) return;
      const w = await r.json();
      renderWeather(w);
    } catch (e) {
      console.warn('[idle] weather fail', e);
    }
  }

  function renderWeather(w) {
    const el = document.querySelector('.idle-weather');
    if (!el || !w) return;
    el.style.display = 'flex';
    el.querySelector('.idle-weather-icon').textContent = w.icon || weatherIcon(w.description);
    el.querySelector('.idle-weather-temp').textContent =
      w.temp !== undefined ? `${Math.round(w.temp)}°` : '--°';
    el.querySelector('.idle-weather-city').textContent = w.city || '—';
    el.querySelector('.idle-weather-desc').textContent = w.description || '';
  }

  // ─── Notificações ───────────────────────────────────────────────
  function notifIcon(source) {
    const s = (source || '').toLowerCase();
    if (s.includes('mail') || s.includes('email')) return '📧';
    if (s.includes('whats')) return '💬';
    if (s.includes('cal') || s.includes('agenda')) return '📅';
    return '🔔';
  }

  async function tryFetch(kind) {
    if (resolvedEndpoints[kind] && resolvedEndpoints[kind] !== 'none') {
      try {
        const r = await fetch(resolvedEndpoints[kind]);
        if (r.ok) return r.json();
      } catch (_) {}
      return null;
    }
    if (resolvedEndpoints[kind] === 'none') return null;

    for (const url of NOTIF_ENDPOINTS[kind]) {
      try {
        const r = await fetch(url);
        if (r.ok) {
          resolvedEndpoints[kind] = url;
          log(`${kind} endpoint: ${url}`);
          return r.json();
        }
      } catch (_) {}
    }
    resolvedEndpoints[kind] = 'none';
    return null;
  }

  async function refreshNotifs() {
    try {
      const items = [];

      const g = await tryFetch('gmail');
      if (g) {
        (g.emails || []).slice(0, 2).forEach((e, i) => {
          items.push({
            id: 'mail_' + (e.id || i + '_' + (e.subject || '')),
            source: 'email',
            title: e.from || 'Email',
            text: e.subject || e.snippet || '',
            time: e.date || '',
          });
        });
      }

      const w = await tryFetch('whatsapp');
      if (w) {
        const notifs = w.notifications || w || [];
        (Array.isArray(notifs) ? notifs : []).slice(0, 2).forEach((n, i) => {
          if (n.read) return;
          items.push({
            id: 'wpp_' + (n.id || i + '_' + (n.time || '')),
            source: 'whatsapp',
            title: n.from || 'WhatsApp',
            text: n.message || '',
            time: n.time || '',
          });
        });
      }

      items.forEach(it => {
        if (!shownNotifIds.has(it.id)) {
          shownNotifIds.add(it.id);
          pushNotif(it);
        }
      });
    } catch (e) {
      console.warn('[idle] notifs fail', e);
    }
  }

  function pushNotif(n) {
    const stack = document.querySelector('.idle-notif-stack');
    if (!stack) return;

    const el = document.createElement('div');
    el.className = 'idle-notif';
    el.innerHTML = `
      <div class="idle-notif-icon">${notifIcon(n.source)}</div>
      <div class="idle-notif-body">
        <div class="idle-notif-title"></div>
        <div class="idle-notif-text"></div>
        <div class="idle-notif-time"></div>
      </div>
    `;
    el.querySelector('.idle-notif-title').textContent = n.title;
    el.querySelector('.idle-notif-text').textContent = n.text;
    el.querySelector('.idle-notif-time').textContent = n.time;
    stack.appendChild(el);

    while (stack.children.length > NOTIF_MAX_VISIBLE) {
      const old = stack.firstElementChild;
      old.classList.add('leaving');
      setTimeout(() => old.remove(), 400);
    }

    setTimeout(() => {
      el.classList.add('leaving');
      setTimeout(() => el.remove(), 400);
    }, 15000);
  }

  // ─── Socket.IO: notificações em tempo real ──────────────────────
  function hookSocket() {
    if (typeof io === 'undefined') {
      log('socket.io não carregado — usando só polling');
      return;
    }
// Reusa o socket criado pelo nova.js (sempre).
  // Se ainda não existe, cria um com a mesma config robusta.
  const socket = window.novaSocket || window.NOVA_SOCKET || io({
    transports: ['websocket', 'polling'],
    reconnection: true,
    reconnectionAttempts: Infinity,
    reconnectionDelay: 1000,
    reconnectionDelayMax: 10000,
    timeout: 30000,
    upgrade: true,
  });
      window.NOVA_SOCKET = socket;

    socket.on('whatsapp_notification', (payload) => {
      const n = payload && payload.notification;
      if (!n) return;

      const item = {
        id: 'wpp_' + n.id,
        source: 'whatsapp',
        title: n.from || 'WhatsApp',
        text: n.message || '',
        time: n.time || '',
      };

      const root = document.getElementById('idle-mode');
      if (root && root.classList.contains('active')) {
        if (!shownNotifIds.has(item.id)) {
          shownNotifIds.add(item.id);
          pushNotif(item);
        }
      }
    });

    log('socket hooked');
  }

  // ─── Entrar / sair do modo idle ─────────────────────────────────
  function enterIdle() {
    if (!canEnterIdle()) {
      // Reagenda
      clearTimeout(idleTimer);
      idleTimer = setTimeout(enterIdle, 5000);
      return;
    }

    buildIdleDOM();
    const root = document.getElementById('idle-mode');
    if (!root || root.classList.contains('active')) return;

    log('🌙 entrando no idle');
    root.classList.add('active');
    updateClock();
    refreshWeather();
    refreshNotifs();

    clockInterval = setInterval(updateClock, 1000);
    weatherInterval = setInterval(refreshWeather, WEATHER_REFRESH);
    notifInterval = setInterval(refreshNotifs, NOTIF_REFRESH);
  }

  function exitIdle() {
    const root = document.getElementById('idle-mode');
    if (!root || !root.classList.contains('active')) return;
    log('☀️ saindo do idle');
    root.classList.remove('active');

    clearInterval(clockInterval); clockInterval = null;
    clearInterval(weatherInterval); weatherInterval = null;
    clearInterval(notifInterval); notifInterval = null;
    shownNotifIds.clear();
    const stack = document.querySelector('.idle-notif-stack');
    if (stack) stack.innerHTML = '';
  }

  function resetIdleTimer() {
    if (document.getElementById('idle-mode')?.classList.contains('active')) {
      exitIdle();
    }
    clearTimeout(idleTimer);
    idleTimer = setTimeout(enterIdle, IDLE_TIMEOUT);
  }

  // ─── Listeners de atividade ─────────────────────────────────────
  // ⚠️ REMOVIDO 'mousemove' (era ele que sabotava o timer com micro-movimentos)
  const events = ['mousedown', 'keydown', 'touchstart', 'wheel', 'click'];
  events.forEach(evt => window.addEventListener(evt, resetIdleTimer, { passive: true }));

  // Interação com a NOVA reseta timer
  window.addEventListener('nova:activity', resetIdleTimer);

  // Tecla "I" força entrar no idle (debug)
  window.addEventListener('keydown', (e) => {
    const tag = (e.target.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea') return;
    if (e.key === 'i' || e.key === 'I') {
      e.preventDefault();
      log('🎹 tecla I: forçando idle');
      enterIdle();
    }
  });

  // Hook Socket.IO
  hookSocket();

  // Inicia timer
  resetIdleTimer();
  log(`⏰ timer iniciado (${IDLE_TIMEOUT/1000}s)`);

  // Expõe pra debug no console
  window.NOVA_IDLE = {
    enter: enterIdle,
    exit: exitIdle,
    reset: resetIdleTimer,
    config: { timeout: IDLE_TIMEOUT, weatherMs: WEATHER_REFRESH, notifMs: NOTIF_REFRESH },
    canEnter: canEnterIdle,
  };

  console.log(
    '%c🌙 NOVA Idle pronto',
    'font-weight:700;color:#a78bfa;',
    `\n  • Timeout: ${IDLE_TIMEOUT/1000}s` +
    `\n  • Forçar entrada: tecla I  ou  NOVA_IDLE.enter()` +
    `\n  • Forçar saída: clique/tecla  ou  NOVA_IDLE.exit()` +
    `\n  • Reset manual: NOVA_IDLE.reset()`
  );
})();