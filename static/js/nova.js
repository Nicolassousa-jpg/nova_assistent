/* ═══════════════════════════════════════════
   NOVA — Main Module
   Socket.IO, Settings, UI, Controls
   ═══════════════════════════════════════════ */

(function() {
  'use strict';

  // ── Settings (localStorage) ────────────────────────────────

  const DEFAULT_SETTINGS = {
    username: '',
    theme: 'dark',
    accent: '#4facfe',
    autoNight: false,
    nightFrom: '22:00',
    nightTo: '07:00',
    city: 'São Paulo',
    voiceEnabled: true,
    voiceRate: 1,
  };

  function loadSettings() {
    try {
      const saved = JSON.parse(localStorage.getItem('nova_settings') || '{}');
      return { ...DEFAULT_SETTINGS, ...saved };
    } catch {
      return { ...DEFAULT_SETTINGS };
    }
  }

  function saveSettingsData(s) {
    localStorage.setItem('nova_settings', JSON.stringify(s));
    window.NOVA_SETTINGS = s;
    
  }

  window.NOVA_SETTINGS = loadSettings();

  // ── Apply settings ─────────────────────────────────────────

  function applySettings(s) {
    setTheme(s.theme || 'dark');
    setAccentColor(s.accent || '#4facfe');

    const el = id => document.getElementById(id);
    if (el('s-username'))     el('s-username').value     = s.username || '';
    if (el('s-city'))         el('s-city').value         = s.city || 'São Paulo';
    if (el('s-color-custom')) el('s-color-custom').value = s.accent || '#4facfe';
    if (el('s-auto-night'))   el('s-auto-night').checked = !!s.autoNight;
    if (el('s-night-from'))   el('s-night-from').value   = s.nightFrom || '22:00';
    if (el('s-night-to'))     el('s-night-to').value     = s.nightTo || '07:00';
    if (el('s-voice-enabled'))el('s-voice-enabled').checked = s.voiceEnabled !== false;
    if (el('s-voice-rate'))   el('s-voice-rate').value   = s.voiceRate || 1;
    if (el('s-wake-word'))     el('s-wake-word').checked     = !!s.wakeWordEnabled;
if (el('s-premium-voice')) el('s-premium-voice').checked = s.premiumVoice !== false;

    document.querySelectorAll('.color-swatch').forEach(sw => {
      sw.classList.toggle('active', sw.dataset.color === s.accent);
    });

    // Atualiza saudação se o username mudar
    const greetEl = document.getElementById('clock-greeting');
    if (greetEl && s.username && window.getGreeting) {
      const h = new Date().getHours();
      greetEl.textContent = window.getGreeting(h, s.username);
    }
  }

  // ── Theme ─────────────────────────────────────────────────

  function setTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    const moon = document.querySelector('.icon-moon');
    const sun  = document.querySelector('.icon-sun');
    if (moon) moon.style.display = theme === 'dark'  ? 'block' : 'none';
    if (sun)  sun.style.display  = theme === 'light' ? 'block' : 'none';

    const s = window.NOVA_SETTINGS || {};
    s.theme = theme;
    saveSettingsData(s);
  }

  function setAccentColor(color) {
    document.documentElement.style.setProperty('--accent', color);
    document.documentElement.style.setProperty('--accent-glow', color + '40');
    document.documentElement.style.setProperty('--accent-2', lightenColor(color, 20));
  }

  function lightenColor(hex, pct) {
    const n = parseInt(hex.replace('#', ''), 16);
    const r = Math.min(255, ((n >> 16) & 0xff) + pct);
    const g = Math.min(255, ((n >> 8)  & 0xff) + pct);
    const b = Math.min(255, ( n        & 0xff) + pct);
    return `#${((1 << 24) | (r << 16) | (g << 8) | b).toString(16).slice(1)}`;
  }

  // ── Settings panel ─────────────────────────────────────────

  function openSettings() {
    document.getElementById('settings-panel')?.classList.add('open');
    document.getElementById('settings-overlay')?.classList.add('visible');
    checkIntegrationStatus();
  }

  function closeSettings() {
    document.getElementById('settings-panel')?.classList.remove('open');
    document.getElementById('settings-overlay')?.classList.remove('visible');
  }

  window.saveSettings = function() {
    const get = id => document.getElementById(id);
    const s = {
      ...window.NOVA_SETTINGS,
      username:     get('s-username')?.value || '',
      city:         get('s-city')?.value || 'São Paulo',
      accent:       get('s-color-custom')?.value || '#4facfe',
      autoNight:    get('s-auto-night')?.checked || false,
      nightFrom:    get('s-night-from')?.value || '22:00',
      nightTo:      get('s-night-to')?.value || '07:00',
      voiceEnabled: get('s-voice-enabled')?.checked !== false,
      voiceRate:    parseFloat(get('s-voice-rate')?.value || 1),
      wakeWordEnabled: get('s-wake-word')?.checked || false,
      premiumVoice:    get('s-premium-voice')?.checked !== false,
    };
    saveSettingsData(s);
    applySettings(s);
    // Aplica wake mode imediatamente
window.NOVA_VOICE?.toggleWakeMode(!!s.wakeWordEnabled);

    if (s.city) {
      window.novaSocket?.emit('request_weather', { city: s.city });
    }
    closeSettings();
    showToast('Configurações salvas!', 'success');
  };

  window.useGeoLocation = function() {
    if (!navigator.geolocation) {
      showToast('Geolocalização não disponível', 'error');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      pos => {
        window.novaSocket?.emit('request_weather', {
          lat: pos.coords.latitude,
          lon: pos.coords.longitude,
        });
        showToast('Usando sua localização para o clima', 'success');
      },
      () => showToast('Permissão de localização negada', 'error')
    );
  };

  // ── Toast notifications ─────────────────────────────────────

  let toastTimeout = null;
  function showToast(msg, type = 'info') {
    let toast = document.getElementById('nova-toast');
    if (!toast) {
      toast = document.createElement('div');
      toast.id = 'nova-toast';
      toast.style.cssText = `
        position:fixed;bottom:96px;left:24px;z-index:9999;
        padding:10px 16px;border-radius:10px;font-size:0.8rem;font-weight:500;
        backdrop-filter:blur(20px);border:1px solid;
        transition:all 0.3s;transform:translateY(20px);opacity:0;
        font-family:var(--font-body);max-width:320px;pointer-events:none;
      `;
      document.body.appendChild(toast);
    }
    const colors = {
      success: 'background:rgba(52,211,153,0.15);color:#34d399;border-color:rgba(52,211,153,0.3)',
      error:   'background:rgba(248,113,113,0.15);color:#f87171;border-color:rgba(248,113,113,0.3)',
      info:    'background:rgba(79,172,254,0.15);color:#4facfe;border-color:rgba(79,172,254,0.3)',
    };
    toast.style.cssText += colors[type] || colors.info;
    toast.textContent = msg;

    clearTimeout(toastTimeout);
    requestAnimationFrame(() => {
      toast.style.transform = 'translateY(0)';
      toast.style.opacity = '1';
    });
    toastTimeout = setTimeout(() => {
      toast.style.transform = 'translateY(20px)';
      toast.style.opacity = '0';
    }, 3500);
  }

  // ── Integration status ─────────────────────────────────────

  async function checkIntegrationStatus() {
    try {
      const res = await fetch('/auth/google/status');
      const data = await res.json();
      const text = document.getElementById('google-status-text');
      const btn  = document.getElementById('btn-google-toggle');
      const gmailConnect = document.getElementById('btn-google-connect');

      if (data.connected) {
        if (text) text.textContent = `Conectado como ${data.email || 'usuário'}`;
        if (btn)  { btn.textContent = 'Desconectar'; btn.className = 'btn-integration connected'; }
        if (gmailConnect) gmailConnect.style.display = 'none';
      } else {
        if (text) text.textContent = 'Não conectado';
        if (btn)  { btn.textContent = 'Conectar'; btn.className = 'btn-integration'; }
        if (gmailConnect) gmailConnect.style.display = '';
      }
    } catch (err) {
      console.error('[NOVA] checkIntegrationStatus error:', err);
    }
  }

  window.toggleGoogle = function() {
    fetch('/auth/google/status')
      .then(r => r.json())
      .then(d => {
        window.location = d.connected ? '/auth/google/disconnect' : '/auth/google';
      });
  };

  window.testWhatsApp = function() {
    fetch('/webhook/whatsapp/test', { method: 'POST' })
      .then(() => showToast('Notificação de teste enviada!', 'success'))
      .catch(() => showToast('Erro ao enviar teste', 'error'));
  };

  window.clearWhatsApp = function() {
    fetch('/webhook/whatsapp/clear', { method: 'POST' })
      .then(() => {
        window.novaSocket?.emit('request_whatsapp');
        showToast('Notificações limpas', 'info');
      });
  };

  // ── URL params feedback ─────────────────────────────────────

  function handleUrlParams() {
    const params = new URLSearchParams(location.search);
    if (params.get('connected') === 'google') showToast('Google conectado com sucesso! 🎉', 'success');
    if (params.get('disconnected')) showToast('Desconectado com sucesso', 'info');
    if (params.get('error')) showToast(`Erro: ${params.get('msg') || 'falha na autenticação'}`, 'error');
    if (params.toString()) history.replaceState({}, '', location.pathname);
  }

  // ── Socket.IO ─────────────────────────────────────────────

  function initSocket() {
    const socket = io({ transports: ['websocket', 'polling'] });
    window.novaSocket = socket;

    socket.on('connect', () => {
      console.log('[NOVA] Socket connected:', socket.id);
      showToast('NOVA conectada', 'success');
    });

    socket.on('disconnect', () => {
      console.log('[NOVA] Socket disconnected');
      showToast('NOVA desconectada', 'error');
    });

    socket.on('weather_data',   data => window.NOVA_WIDGETS?.renderWeather(data));
    socket.on('gmail_update',   data => window.NOVA_WIDGETS?.renderGmail(data));
    socket.on('calendar_update', data => window.NOVA_WIDGETS?.renderCalendar(data));
    socket.on('whatsapp_data',  data => window.NOVA_WIDGETS?.renderWhatsApp(data));

    socket.on('whatsapp_notification', data => {
      window.NOVA_WIDGETS?.renderWhatsApp(data);
      const n = data.notification || {};
      showToast(`💬 ${n.from}: ${(n.message || '').slice(0, 60)}`, 'info');
      navigator.vibrate?.([100, 50, 100]);
    });

    socket.on('nova_speak', data => {
  if (!data?.text) return;
  const showOnly = data.source === 'text' || data.show_only === true;
  window.NOVA_VOICE?.speak(data.text, showOnly);
});

socket.on('nova_action', data => {
  const action = data?.action;
  if (!action) return;
  console.log('[NOVA] 🎨 UI action:', data);

  switch (action) {
    case 'set_theme_dark':  setTheme('dark'); break;
    case 'set_theme_light': setTheme('light'); break;
    case 'toggle_theme': {
      const cur = document.documentElement.getAttribute('data-theme');
      setTheme(cur === 'dark' ? 'light' : 'dark');
      break;
    }
    case 'set_accent':
      if (data.color) {
        setAccentColor(data.color);
        const s = window.NOVA_SETTINGS || {};
        s.accent = data.color;
        saveSettingsData(s);
        document.querySelectorAll('.color-swatch').forEach(sw => {
          sw.classList.toggle('active', sw.dataset.color === data.color);
        });
      }
      break;
    case 'open_settings':         openSettings(); break;
    case 'close_settings':        closeSettings(); break;
    case 'open_notifications':    document.getElementById('notif-panel')?.classList.add('open'); break;
    case 'close_notifications':   document.getElementById('notif-panel')?.classList.remove('open'); break;
    case 'clear_whatsapp':        window.clearWhatsApp?.(); break;
    default: console.warn('[NOVA] ação desconhecida:', action);
  }
});

    socket.on('nova_error', data => showToast(data?.message || 'Erro', 'error'));
  }

  // ── DOM Ready ─────────────────────────────────────────────

  document.addEventListener('DOMContentLoaded', () => {
    applySettings(window.NOVA_SETTINGS);
    initSocket();
    handleUrlParams();

    // Topbar
    document.getElementById('btn-theme')?.addEventListener('click', () => {
      const current = document.documentElement.getAttribute('data-theme');
      setTheme(current === 'dark' ? 'light' : 'dark');
    });
    document.getElementById('btn-settings')?.addEventListener('click', openSettings);
    document.getElementById('btn-close-settings')?.addEventListener('click', closeSettings);
    document.getElementById('settings-overlay')?.addEventListener('click', closeSettings);
    document.getElementById('btn-notifications')?.addEventListener('click', () => {
      document.getElementById('notif-panel')?.classList.toggle('open');
    });

    // Color swatches
    document.querySelectorAll('.color-swatch').forEach(sw => {
      sw.addEventListener('click', () => {
        const color = sw.dataset.color;
        setAccentColor(color);
        const custom = document.getElementById('s-color-custom');
        if (custom) custom.value = color;
        document.querySelectorAll('.color-swatch').forEach(s => s.classList.remove('active'));
        sw.classList.add('active');
        const s = window.NOVA_SETTINGS || {};
        s.accent = color;
        saveSettingsData(s);
      });
    });

    document.getElementById('s-color-custom')?.addEventListener('input', e => {
      setAccentColor(e.target.value);
      document.querySelectorAll('.color-swatch').forEach(s => s.classList.remove('active'));
    });

    // Webhook URL hint
    const hookEl = document.getElementById('webhook-url');
    if (hookEl) hookEl.textContent = `${location.origin}/webhook/whatsapp`;

    // Atalho: "T" = tema, "S" = settings, "Esc" = fechar settings
    document.addEventListener('keydown', (e) => {
      const tag = (e.target.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea') return;

      if (e.key === 't' || e.key === 'T') {
        const current = document.documentElement.getAttribute('data-theme');
        setTheme(current === 'dark' ? 'light' : 'dark');
      } else if (e.key === 's' || e.key === 'S') {
        openSettings();
      } else if (e.key === 'Escape') {
        closeSettings();
      }
    });

    checkIntegrationStatus();
  });

  // ── Public API ────────────────────────────────────────────

  window.NOVA_UI = { setTheme, setAccentColor, showToast };
})();