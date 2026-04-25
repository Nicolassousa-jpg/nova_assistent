/* ═══════════════════════════════════════════
   NOVA — Voice Module (v2: Wake Word + ElevenLabs)
   ═══════════════════════════════════════════ */

(function() {
  'use strict';

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;

  // ── Estado ──────────────────────────────────────────────────
  let recognition = null;
  let isListening = false;
  let mode = 'idle';         // 'idle' | 'wake' | 'command' | 'followup'
  let synthVoice = null;
  let hideTimeout = null;
  let followupTimeout = null;
  let elevenlabsEnabled = false;
  let currentAudio = null;

  const WAKE_WORDS = ['nova', 'nóva', 'ei nova', 'hey nova'];
  const FOLLOWUP_WINDOW_MS = 6000;

  // ── Init ─────────────────────────────────────────────────────

  function initRecognition() {
    if (!SpeechRecognition) {
      console.warn('[NOVA Voice] Web Speech API não suportada.');
      const fab = document.getElementById('voice-fab');
      if (fab) { fab.title = 'Voz não suportada'; fab.style.opacity = '0.4'; fab.disabled = true; }
      return null;
    }
    const rec = new SpeechRecognition();
    rec.lang = 'pt-BR';
    rec.continuous = false;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    rec.onstart = () => {
      isListening = true;
      const fab = document.getElementById('voice-fab');
      fab?.classList.add('listening');
      if (mode === 'wake') {
        fab?.classList.add('wake-mode');
        showBubble('🌙 Modo ativo — diga "NOVA" pra começar', 'listening');
      } else {
        showBubble('Ouvindo...', 'listening');
      }
    };

    rec.onresult = (e) => {
      const result = e.results[e.results.length - 1];
      const transcript = result[0].transcript.trim();
      const lower = transcript.toLowerCase();

      if (mode === 'wake') {
        // Procura wake word no que ele tá captando
        if (WAKE_WORDS.some(w => lower.includes(w))) {
          console.log('[NOVA Voice] 🔔 wake word detectada:', transcript);
          mode = 'command';
          // Pausa o wake e inicia comando
          stopRecognition();
          navigator.vibrate?.(50);
          window.NOVA_UI?.showToast('Estou ouvindo...', 'info');
          setTimeout(() => startCommandListen(), 200);
        }
        return;
      }

      if (mode === 'command' || mode === 'followup') {
        showBubble(transcript, 'listening');
        if (result.isFinal) {
          processCommand(transcript);
        }
      }
    };

    rec.onerror = (e) => {
      if (e.error !== 'no-speech' && e.error !== 'aborted') {
        console.warn('[NOVA Voice] error:', e.error);
      }
      handleRecognitionEnd();
    };

    rec.onend = () => handleRecognitionEnd();

    return rec;
  }

  function handleRecognitionEnd() {
    isListening = false;
    const fab = document.getElementById('voice-fab');
    fab?.classList.remove('listening');

    if (mode === 'wake') {
      // Reinicia o loop de wake word automaticamente
      setTimeout(() => { if (mode === 'wake') startRecognition(); }, 400);
    } else if (mode === 'followup') {
      // Fim do followup sem resposta, volta pro wake mode se estiver ativo
      clearTimeout(followupTimeout);
      if (isWakeModeEnabled()) {
        mode = 'wake';
        setTimeout(startRecognition, 400);
      } else {
        mode = 'idle';
        fab?.classList.remove('wake-mode');
      }
    } else {
      mode = 'idle';
      fab?.classList.remove('wake-mode');
      clearTimeout(hideTimeout);
      hideTimeout = setTimeout(hideBubble, 3000);
    }
  }

  function startRecognition() {
    if (!recognition) recognition = initRecognition();
    if (!recognition || isListening) return;
    try { recognition.start(); } catch (err) { console.error('[NOVA Voice] start error:', err); }
  }

  function stopRecognition() {
    if (recognition && isListening) {
      try { recognition.stop(); } catch (_) {}
    }
  }

  // ── Fluxos de modo ───────────────────────────────────────────

  function startCommandListen() {
    mode = 'command';
    startRecognition();
  }

  function startFollowupListen() {
    mode = 'followup';
    startRecognition();
    clearTimeout(followupTimeout);
    followupTimeout = setTimeout(() => {
      // Timeout do followup: encerra e volta pro wake mode se ativo
      stopRecognition();
    }, FOLLOWUP_WINDOW_MS);
  }

  function isWakeModeEnabled() {
    const s = window.NOVA_SETTINGS || {};
    return s.wakeWordEnabled === true;
  }

  function toggleWakeMode(enabled) {
    const s = window.NOVA_SETTINGS || {};
    s.wakeWordEnabled = enabled;
    if (window.saveSettingsData) window.saveSettingsData(s);
    else localStorage.setItem('nova_settings', JSON.stringify(s));

    if (enabled) {
      mode = 'wake';
      startRecognition();
      window.NOVA_UI?.showToast('👂 Modo escuta ativa ligado — diga "NOVA"', 'success');
    } else {
      mode = 'idle';
      stopRecognition();
      const fab = document.getElementById('voice-fab');
      fab?.classList.remove('wake-mode');
      window.NOVA_UI?.showToast('Modo escuta desligado', 'info');
    }
  }

  // ── Botão do mic (aperta pra falar uma vez) ───────────────────

  function manualStart() {
    const s = window.NOVA_SETTINGS || {};
    if (s.voiceEnabled === false) {
      window.NOVA_UI?.showToast('Voz desativada', 'info');
      return;
    }

    if (isListening && (mode === 'command' || mode === 'followup')) {
      stopRecognition();
      return;
    }

    // Se tá no wake mode, para temporariamente e escuta comando direto
    if (mode === 'wake') stopRecognition();
    setTimeout(() => {
      mode = 'command';
      startRecognition();
    }, 100);
  }

  // ── Processa comando ──────────────────────────────────────────

  function processCommand(text) {
    console.log('[NOVA Voice] Command:', text);
    showBubble(`🗣️ ${text}`, 'user');
    if (window.novaSocket?.connected) {
      window.novaSocket.emit('voice_command', { text });
    } else {
      speak('Sem conexão com o servidor.');
    }
  }

  // ── TTS (ElevenLabs com fallback) ─────────────────────────────

  async function speak(text, showOnly = false) {
    showBubble(text, 'assistant');

    if (showOnly) {
      scheduleHideAndMaybeFollowup(text);
      return;
    }

    const s = window.NOVA_SETTINGS || {};
    if (s.voiceEnabled === false) {
      scheduleHideAndMaybeFollowup(text);
      return;
    }

    // Para qualquer áudio rolando
    stopAllAudio();

    let played = false;

    if (elevenlabsEnabled && s.premiumVoice !== false) {
      played = await tryElevenLabs(text);
    }
    if (!played) {
      speakBrowser(text);
    }
  }

  async function tryElevenLabs(text) {
    try {
      const res = await fetch('/api/tts/speak', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({text}),
      });
      if (res.status === 204 || !res.ok) return false;

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      currentAudio = audio;

      audio.onended = () => {
        URL.revokeObjectURL(url);
        currentAudio = null;
        scheduleHideAndMaybeFollowup(text);
      };
      audio.onerror = () => {
        URL.revokeObjectURL(url);
        currentAudio = null;
      };
      await audio.play();
      return true;
    } catch (e) {
      console.warn('[NOVA Voice] ElevenLabs falhou:', e);
      return false;
    }
  }

function speakBrowser(text) {
  if (!window.speechSynthesis) {
    scheduleHideAndMaybeFollowup(text);
    return;
  }
  window.speechSynthesis.cancel();

  const utt = new SpeechSynthesisUtterance(text);
  utt.lang = 'pt-BR';
  const s = window.NOVA_SETTINGS || {};
  utt.rate   = parseFloat(s.voiceRate || 1);
  utt.pitch  = 1.0;
  utt.volume = 1.0;

  // Tenta achar a melhor voz PT-BR disponível
  if (!synthVoice) synthVoice = pickBestVoice();
  if (synthVoice) utt.voice = synthVoice;

  utt.onend = () => scheduleHideAndMaybeFollowup(text);
  window.speechSynthesis.speak(utt);
}

function pickBestVoice() {
  const voices = window.speechSynthesis.getVoices();
  if (!voices.length) return null;

  // Ordem de preferência: vozes premium do Windows/Google em PT-BR
  const preferences = [
    /Microsoft Francisca.*pt-BR/i,    // Windows 11 (muito boa)
    /Microsoft Antonio.*pt-BR/i,      // Windows 11 (masc)
    /Microsoft Maria.*pt-BR/i,        // Windows 10
    /Google português do Brasil/i,    // Chrome (boa)
    /Luciana/i,                       // macOS
    /.*pt-BR.*/i,                     // qualquer pt-BR
    /.*pt.*/i,                        // qualquer português
  ];

  for (const re of preferences) {
    const v = voices.find(v => re.test(v.name) || re.test(v.lang));
    if (v) {
      console.log('[NOVA Voice] usando voz:', v.name);
      return v;
    }
  }
  return voices[0];
}

  function stopAllAudio() {
    if (currentAudio) {
      try { currentAudio.pause(); } catch (_) {}
      currentAudio = null;
    }
    if (window.speechSynthesis) window.speechSynthesis.cancel();
  }

  function scheduleHideAndMaybeFollowup(text) {
    clearTimeout(hideTimeout);
    hideTimeout = setTimeout(hideBubble, 3500);

    // Depois de falar, se wake mode tiver ligado E a resposta não foi vazia,
    // abre janela de follow-up (6s) pra seguir a conversa sem dizer "NOVA" de novo
    if (text && isWakeModeEnabled()) {
      setTimeout(startFollowupListen, 300);
    }
  }

  // ── Bubble ──────────────────────────────────────────────────

  function showBubble(text, type = 'assistant') {
    const bubble = document.getElementById('voice-bubble');
    const transcript = document.getElementById('voice-transcript');
    if (!bubble || !transcript) return;
    transcript.textContent = text;
    bubble.dataset.type = type;
    bubble.classList.add('visible');
    clearTimeout(hideTimeout);
  }

  function hideBubble() {
    const bubble = document.getElementById('voice-bubble');
    if (bubble && !isListening) bubble.classList.remove('visible');
  }

  // ── Status do ElevenLabs ─────────────────────────────────────

  async function checkElevenLabsStatus() {
    try {
      const res = await fetch('/api/tts/status');
      const data = await res.json();
      elevenlabsEnabled = !!data.elevenlabs_enabled;
      console.log(`[NOVA Voice] ElevenLabs: ${elevenlabsEnabled ? 'ON' : 'OFF (fallback browser)'}`);
    } catch (_) { elevenlabsEnabled = false; }
  }

  // ── Voices load ─────────────────────────────────────────────

  if (window.speechSynthesis) {
    window.speechSynthesis.addEventListener('voiceschanged', () => {
      const voices = window.speechSynthesis.getVoices();
      synthVoice = voices.find(v => v.lang === 'pt-BR')
                || voices.find(v => v.lang.startsWith('pt')) || null;
    });
  }

  // ── DOM ─────────────────────────────────────────────────────

  document.addEventListener('DOMContentLoaded', () => {
    recognition = initRecognition();
    checkElevenLabsStatus();

    document.getElementById('voice-fab')?.addEventListener('click', manualStart);

    document.addEventListener('keydown', (e) => {
      const tag = (e.target.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea') return;

      if (e.key === 'v' || e.key === 'V') {
        e.preventDefault();
        manualStart();
      }
      if (e.key === 'n' || e.key === 'N') {
        // Toggle wake mode
        e.preventDefault();
        toggleWakeMode(!isWakeModeEnabled());
      }
    });

    // Auto-inicia wake mode se estava ligado
    if (isWakeModeEnabled()) {
      setTimeout(() => toggleWakeMode(true), 500);
    }
  });

  // ── API pública ─────────────────────────────────────────────

  window.NOVA_VOICE = {
    speak,
    manualStart,
    toggleWakeMode,
    isWakeModeEnabled,
    showBubble,
    hideBubble,
  };
})();