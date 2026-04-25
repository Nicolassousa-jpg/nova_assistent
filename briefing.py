"""
NOVA — Briefing automático (cron interno).

Dispara uma saudação contextualizada em horários configuráveis.
Usa a IA pra compor a mensagem com base em clima + agenda + emails.
"""

import threading
import time
from datetime import datetime


def start_briefing_scheduler(app, socketio):
    """
    Inicia thread que roda em background verificando se chegou a hora do briefing.
    Config vem do .env:
      BRIEFING_ENABLED=true
      BRIEFING_TIMES=07:30,18:00   (horários separados por vírgula)
    """
    cfg = app.config

    def _loop():
        last_fired = set()  # evita disparar 2x no mesmo minuto

        while True:
            try:
                if not cfg.get('BRIEFING_ENABLED', True):
                    time.sleep(30); continue

                times_str = cfg.get('BRIEFING_TIMES', '07:30')
                times = [t.strip() for t in times_str.split(',') if t.strip()]

                now = datetime.now()
                current = now.strftime('%H:%M')
                key = now.strftime('%Y-%m-%d %H:%M')

                if current in times and key not in last_fired:
                    last_fired.add(key)
                    # mantém só os últimos 10 registros
                    if len(last_fired) > 10:
                        last_fired = set(sorted(last_fired)[-10:])
                    _fire_briefing(app, socketio)

            except Exception as e:
                print(f'[NOVA Briefing] loop error: {e}')

            time.sleep(30)  # checa a cada 30s

    t = threading.Thread(target=_loop, daemon=True)
    t.start()
    print('[NOVA] 📅 Briefing scheduler iniciado')


def _fire_briefing(app, socketio):
    """Gera o briefing via IA e emite pra todos os clientes."""
    print('[NOVA Briefing] 🌅 disparando briefing automático...')
    try:
        with app.app_context():
            from routes.ai import chat

            hour = datetime.now().hour
            if hour < 12:
                prompt = "Faça um briefing matinal pra mim. Use get_daily_briefing pra ter os dados reais. Seja breve e acolhedora, como um bom dia."
            elif hour < 18:
                prompt = "Faça um briefing de tarde pra mim. Use get_daily_briefing. Foque no que ainda tem pela frente."
            else:
                prompt = "Faça um briefing de noite pra mim. Use get_daily_briefing. Resuma o dia e me ajude a relaxar."

            result = chat(prompt)
            text = result.get('text', '') if isinstance(result, dict) else str(result)

            if text:
                socketio.emit('nova_speak', {
                    'text': text,
                    'source': 'briefing',  # front decide se fala ou só mostra
                })
                print(f'[NOVA Briefing] ✅ enviado: {text[:80]}...')
    except Exception as e:
        print(f'[NOVA Briefing] fire error: {e}')
        import traceback; traceback.print_exc()


def fire_now(app, socketio):
    """Dispara briefing imediatamente (pra teste)."""
    threading.Thread(target=_fire_briefing, args=(app, socketio), daemon=True).start()