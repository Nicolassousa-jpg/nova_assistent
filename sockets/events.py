from flask_socketio import emit
from flask import request, current_app
from datetime import datetime
import threading
import time

# ─── Memória de conversa por sessão (sid → lista de mensagens) ────────────────
# Máx 12 mensagens (6 rodadas de pergunta+resposta) por sessão.
_conversations = {}
MAX_HISTORY = 12


def register_events(socketio):

    @socketio.on('connect')
    def on_connect():
        sid = request.sid
        print(f'[NOVA] ✅ Client connected: {sid}')
        _conversations[sid] = []
        app = current_app._get_current_object()
        _push_initial_data(app, socketio, sid)

    @socketio.on('disconnect')
    def on_disconnect():
        sid = request.sid
        print(f'[NOVA] ❌ Client disconnected: {sid}')
        _conversations.pop(sid, None)

    @socketio.on('request_weather')
    def on_weather(data=None):
        from routes.weather import get_weather_data
        data = data or {}
        emit('weather_data', get_weather_data(
            lat=data.get('lat'), lon=data.get('lon'), city=data.get('city')))

    @socketio.on('request_gmail')
    def on_gmail(data=None):
        from routes.google_services import get_gmail_unread
        emit('gmail_update', get_gmail_unread())

    @socketio.on('request_calendar')
    def on_calendar(data=None):
        from routes.google_services import get_calendar_events
        emit('calendar_update', get_calendar_events())

    @socketio.on('request_whatsapp')
    def on_whatsapp(data=None):
        from routes.whatsapp import _notifications
        unread = sum(1 for n in _notifications if not n['read'])
        emit('whatsapp_data', {'notifications': _notifications[:10], 'unread': unread})

    @socketio.on('voice_command')
    def on_voice_command(data):
        print(f'[NOVA] 🎤 voice_command: {data}')
        text = (data or {}).get('text', '').strip()
        app = current_app._get_current_object()
        _process_command(app, text, socketio, request.sid)

    @socketio.on('text_command')
    def on_text_command(data):
        """Mesma coisa que voice_command mas pra input de texto."""
        text = (data or {}).get('text', '').strip()
        app = current_app._get_current_object()
        _process_command(app, text, socketio, request.sid, source='text')

    @socketio.on('clear_history')
    def on_clear_history():
        _conversations[request.sid] = []
        emit('nova_speak', {'text': 'Memória limpa. Recomeçando do zero!', 'show_only': True})


# ─── Helpers ───────────────────────────────────────────────────────────────────

def _push_initial_data(app, socketio, sid):
    def _push():
        time.sleep(0.3)
        try:
            with app.app_context():
                from routes.weather import get_weather_data
                from routes.google_services import get_gmail_unread, get_calendar_events
                from routes.whatsapp import _notifications
                socketio.emit('weather_data', get_weather_data(), to=sid)
                socketio.emit('gmail_update', get_gmail_unread(), to=sid)
                socketio.emit('calendar_update', get_calendar_events(), to=sid)
                unread = sum(1 for n in _notifications if not n['read'])
                socketio.emit('whatsapp_data', {
                    'notifications': _notifications[:10], 'unread': unread,
                }, to=sid)
        except Exception as e:
            print(f'[NOVA] push_initial_data error: {e}')
    threading.Thread(target=_push, daemon=True).start()


def _process_command(app, text, socketio, sid, source='voice'):
    """Processa comando vindo de voz OU texto."""
    if not text:
        return

    text_lower = text.lower()
    print(f'[NOVA] 🧠 processando: "{text}" (source={source})')

    with app.app_context():
        response_text = None
        actions = []

        # ─── Comandos locais (instantâneos) ────────────────────────────────────
        if any(w in text_lower for w in ['que horas', 'horas agora', 'hora atual']):
            now = datetime.now()
            response_text = f"São {now.strftime('%H horas e %M minutos')}."
            print('[NOVA] → rota: hora (local)')

        elif text_lower in ['oi', 'olá', 'ola', 'hey', 'nova']:
            h = datetime.now().hour
            g = "Bom dia" if h < 12 else ("Boa tarde" if h < 18 else "Boa noite")
            response_text = f"{g}! O que manda?"
            print('[NOVA] → rota: saudação (local)')

        else:
            # ─── IA com memória ────────────────────────────────────────────────
            print('[NOVA] → rota: IA Groq 🤖')
            history = _conversations.get(sid, [])
            try:
                from routes.ai import chat
                result = chat(text, history=history)
                response_text = result.get('text', '')
                actions = result.get('actions', [])

                # Salva na memória
                history.append({"role": "user", "content": text})
                history.append({"role": "assistant", "content": response_text})
                _conversations[sid] = history[-MAX_HISTORY:]

                if actions:
                    print(f'[NOVA] 🎨 ações UI: {actions}')
            except Exception as e:
                print(f'[NOVA] ❌ erro IA: {e}')
                import traceback; traceback.print_exc()
                response_text = "Tive um problema pra pensar. Tenta de novo?"

        # ─── Envia resposta ───────────────────────────────────────────────────
        if response_text:
            socketio.emit('nova_speak', {
                'text': response_text,
                'source': source,  # 'voice' = fala + bolha, 'text' = só bolha
            }, to=sid)

        # ─── Envia ações de UI ────────────────────────────────────────────────
        for action in actions:
            socketio.emit('nova_action', action, to=sid)