/* ═══════════════════════════════════════════
   NOVA — Clock Module
   Real-time clock with greeting and date
   ═══════════════════════════════════════════ */

(function() {
  'use strict';

  const DAYS_PT = [
    'Domingo', 'Segunda-feira', 'Terça-feira', 'Quarta-feira',
    'Quinta-feira', 'Sexta-feira', 'Sábado'
  ];
  const MONTHS_PT = [
    'Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho',
    'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'
  ];

  function getGreeting(hour, name) {
    let base;
    if (hour >= 5 && hour < 12)       base = '☀️ Bom dia';
    else if (hour >= 12 && hour < 18) base = '🌤️ Boa tarde';
    else if (hour >= 18 && hour < 22) base = '🌆 Boa noite';
    else                              base = '🌙 Boa madrugada';

    const n = name || (window.NOVA_SETTINGS && window.NOVA_SETTINGS.username);
    return n ? `${base}, ${n}` : base;
  }

  function pad(n) { return String(n).padStart(2, '0'); }

  function tick() {
    const now = new Date();
    const h = now.getHours();
    const m = now.getMinutes();
    const s = now.getSeconds();

    const timeEl  = document.getElementById('clock-time');
    const dateEl  = document.getElementById('clock-date');
    const greetEl = document.getElementById('clock-greeting');

    if (timeEl) timeEl.textContent = `${pad(h)}:${pad(m)}:${pad(s)}`;

    if (dateEl) {
      const day   = DAYS_PT[now.getDay()];
      const date  = now.getDate();
      const month = MONTHS_PT[now.getMonth()];
      const year  = now.getFullYear();
      dateEl.textContent = `${day}, ${date} de ${month} de ${year}`;
    }

    if (greetEl) greetEl.textContent = getGreeting(h);

    // Modo noturno automático
    checkAutoNightMode(h, m);
  }

  function checkAutoNightMode(h, m) {
    const s = window.NOVA_SETTINGS || {};
    if (!s.autoNight) return;

    const [fh, fm] = (s.nightFrom || '22:00').split(':').map(Number);
    const [th, tm] = (s.nightTo   || '07:00').split(':').map(Number);
    const nowMin  = h * 60 + m;
    const fromMin = fh * 60 + fm;
    const toMin   = th * 60 + tm;

    let shouldBeDark;
    if (fromMin > toMin) {
      // Faixa cruza a meia-noite (ex: 22:00 → 07:00)
      shouldBeDark = nowMin >= fromMin || nowMin < toMin;
    } else {
      shouldBeDark = nowMin >= fromMin && nowMin < toMin;
    }

    const currentTheme = document.documentElement.getAttribute('data-theme');
    const currentDark  = currentTheme === 'dark';

    if (shouldBeDark !== currentDark && window.NOVA_UI) {
      window.NOVA_UI.setTheme(shouldBeDark ? 'dark' : 'light');
    }
  }

  // Inicia
  tick();
  setInterval(tick, 1000);

  // Expõe para settings/voice
  window.getGreeting = getGreeting;
})();