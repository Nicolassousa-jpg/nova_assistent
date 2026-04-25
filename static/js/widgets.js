/* ═══════════════════════════════════════════
   NOVA — Widgets Module
   Renderização dos widgets (Weather, Gmail,
   Calendar, WhatsApp) a partir dos dados
   recebidos via Socket.IO.
   ═══════════════════════════════════════════ */

(function() {
  'use strict';

  const $ = (id) => document.getElementById(id);

  // ── Helpers ──────────────────────────────────────────────────

  function escapeHtml(str) {
    if (str == null) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#039;');
  }

  function initials(name) {
    if (!name) return '?';
    return name.trim()
      .split(/\s+/)
      .slice(0, 2)
      .map(p => p[0])
      .join('')
      .toUpperCase();
  }

  // ── Weather ─────────────────────────────────────────────────

  function renderWeather(data) {
    if (!data) return;

    const set = (id, val) => { const el = $(id); if (el) el.textContent = val; };

    set('weather-temp',     `${Math.round(data.temp)}°`);
    set('weather-city',     data.city || '—');
    set('weather-desc',     data.description || '—');
    set('weather-humidity', `${data.humidity ?? '--'}%`);
    set('weather-wind',     `${data.wind ?? '--'} km/h`);
    set('weather-feels',    `${Math.round(data.feels_like ?? data.temp)}°`);

    const iconEl = $('weather-icon');
    if (iconEl && data.icon) iconEl.textContent = data.icon;

    // Forecast
    const forecastEl = $('weather-forecast');
    if (forecastEl && Array.isArray(data.forecast)) {
      forecastEl.innerHTML = data.forecast.map(f => `
        <div class="forecast-item">
          <div class="forecast-time">${escapeHtml(f.time)}</div>
          <div class="forecast-icon">${f.icon || '🌡️'}</div>
          <div class="forecast-temp">${Math.round(f.temp)}°</div>
        </div>
      `).join('');
    }
  }

  // ── Gmail ───────────────────────────────────────────────────

  function renderGmail(data) {
    if (!data) return;

    const badge = $('gmail-badge');
    if (badge) {
      if (data.unread > 0) {
        badge.textContent = data.unread > 99 ? '99+' : data.unread;
        badge.style.display = 'inline-flex';
      } else {
        badge.style.display = 'none';
      }
    }

    // Esconde botão "Conectar" se já tem dados reais (não-mock)
    const connectBtn = $('btn-google-connect');
    if (connectBtn && !data.mock) connectBtn.style.display = 'none';

    const list = $('email-list');
    if (!list) return;

    const emails = data.emails || [];
    if (emails.length === 0) {
      list.innerHTML = `<div class="placeholder-text">Nenhum email não lido 🎉</div>`;
      return;
    }

    list.innerHTML = emails.map(e => `
      <div class="email-item" data-id="${escapeHtml(e.id)}">
        <div class="email-header-row">
          <div class="email-from">${escapeHtml(e.from)}</div>
          <div class="email-date">${escapeHtml(e.date)}</div>
        </div>
        <div class="email-subject">${escapeHtml(e.subject)}</div>
        <div class="email-snippet">${escapeHtml(e.snippet)}</div>
      </div>
    `).join('');
  }

  // ── Calendar ────────────────────────────────────────────────

  function renderCalendar(data) {
    if (!data) return;

    const list = $('event-list');
    if (!list) return;

    const events = data.events || [];
    if (events.length === 0) {
      list.innerHTML = `<div class="placeholder-text">Sem eventos próximos</div>`;
      return;
    }

    list.innerHTML = events.map(ev => {
      const dotClass = `dot-${ev.color || '1'}`;
      const loc = ev.location
        ? `<div class="event-loc">📍 ${escapeHtml(ev.location)}</div>`
        : '';
      return `
        <div class="event-item" data-id="${escapeHtml(ev.id)}">
          <div class="event-dot ${dotClass}"></div>
          <div class="event-info">
            <div class="event-title">${escapeHtml(ev.title)}</div>
            <div class="event-time">${escapeHtml(ev.start)}</div>
            ${loc}
          </div>
        </div>
      `;
    }).join('');
  }

  // ── WhatsApp ────────────────────────────────────────────────

  function renderWhatsApp(data) {
    if (!data) return;

    // Payload pode vir de 'whatsapp_data' (lista completa)
    // ou de 'whatsapp_notification' (push individual)
    const notifications = data.notifications || [];
    const unread = data.unread ?? 0;

    // Badge no widget
    const waBadge = $('wa-badge');
    if (waBadge) {
      if (unread > 0) {
        waBadge.textContent = unread > 99 ? '99+' : unread;
        waBadge.style.display = 'inline-flex';
      } else {
        waBadge.style.display = 'none';
      }
    }

    // Badge global no topbar
    const topBadge = $('notif-badge');
    if (topBadge) {
      if (unread > 0) {
        topBadge.textContent = unread > 99 ? '99+' : unread;
        topBadge.style.display = 'flex';
      } else {
        topBadge.style.display = 'none';
      }
    }

    // Lista no widget
    const list = $('wa-list');
    if (list) {
      if (notifications.length === 0) {
        list.innerHTML = `<div class="placeholder-text">Aguardando notificações via Evolution API...</div>`;
      } else {
        list.innerHTML = notifications.map(n => `
          <div class="wa-item" data-id="${n.id}">
            <div class="wa-avatar">${escapeHtml(initials(n.from))}</div>
            <div class="wa-info">
              <div class="wa-from">${escapeHtml(n.from)}</div>
              <div class="wa-msg">${escapeHtml(n.message)}</div>
            </div>
            <div class="wa-time">${escapeHtml(n.time)}</div>
          </div>
        `).join('');
      }
    }

    // Painel lateral de notificações
    const panel = $('notif-panel-list');
    if (panel) {
      if (notifications.length === 0) {
        panel.innerHTML = `<div class="placeholder-text">Nenhuma notificação</div>`;
      } else {
        panel.innerHTML = notifications.map(n => `
          <div class="wa-item" data-id="${n.id}">
            <div class="wa-avatar">${escapeHtml(initials(n.from))}</div>
            <div class="wa-info">
              <div class="wa-from">${escapeHtml(n.from)}</div>
              <div class="wa-msg">${escapeHtml(n.message)}</div>
            </div>
            <div class="wa-time">${escapeHtml(n.time)}</div>
          </div>
        `).join('');
      }
    }
  }

  // ── Public API ──────────────────────────────────────────────

  window.NOVA_WIDGETS = {
    renderWeather,
    renderGmail,
    renderCalendar,
    renderWhatsApp,
  };
})();