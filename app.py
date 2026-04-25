"""
NOVA — Aplicação principal.

Compatível com:
- Localhost: python app.py
- Render/Fly.io/Koyeb: gunicorn ... app:app
"""

import os
import threading
import time
from flask import Flask, render_template, jsonify, request
from config import Config
from extensions import socketio


# ═══════════════════════════════════════════════════════════════════════════════
# App Setup
# ═══════════════════════════════════════════════════════════════════════════════

app = Flask(__name__)
app.config.from_object(Config)

# Detecta se está em produção
IS_PRODUCTION = (
    os.environ.get('FLASK_ENV') == 'production'
    or os.environ.get('RENDER') == 'true'
    or bool(os.environ.get('RENDER_EXTERNAL_URL'))
    or not Config.DEBUG
)
print(f'[NOVA] Modo: {"PRODUÇÃO" if IS_PRODUCTION else "DESENVOLVIMENTO"}')

# Init SocketIO
socketio.init_app(app)


# ═══════════════════════════════════════════════════════════════════════════════
# Blueprints
# ═══════════════════════════════════════════════════════════════════════════════

from routes.auth import auth_bp
from routes.weather import weather_bp
from routes.google_services import google_bp
from routes.whatsapp import whatsapp_bp
from routes.evolution import evolution_bp

app.register_blueprint(auth_bp, url_prefix='/auth')
app.register_blueprint(weather_bp, url_prefix='/api')
app.register_blueprint(google_bp, url_prefix='/api/google')
app.register_blueprint(whatsapp_bp, url_prefix='/webhook')
app.register_blueprint(evolution_bp, url_prefix='/api/evolution')


# ═══════════════════════════════════════════════════════════════════════════════
# Socket Events
# ═══════════════════════════════════════════════════════════════════════════════

from sockets.events import register_events
register_events(socketio)


# ═══════════════════════════════════════════════════════════════════════════════
# Background Polling
# ═══════════════════════════════════════════════════════════════════════════════

# Flag pra garantir que só inicia 1 vez (mesmo com gunicorn workers múltiplos)
_BG_STARTED = threading.Event()


def background_gmail_poll():
    from routes.google_services import get_gmail_unread
    print('[NOVA] 📧 Gmail poll iniciado (90s)')
    while True:
        try:
            with app.app_context():
                data = get_gmail_unread()
                if data:
                    socketio.emit('gmail_update', data, namespace='/')
        except Exception as e:
            print(f'[NOVA] Gmail poll error: {e}')
        time.sleep(90)


def background_calendar_poll():
    from routes.google_services import get_calendar_events
    print('[NOVA] 📅 Calendar poll iniciado (300s)')
    while True:
        try:
            with app.app_context():
                data = get_calendar_events()
                if data:
                    socketio.emit('calendar_update', data, namespace='/')
        except Exception as e:
            print(f'[NOVA] Calendar poll error: {e}')
        time.sleep(300)


def background_weather_poll():
    from routes.weather import get_weather_data
    print('[NOVA] 🌤️ Weather poll iniciado (600s)')
    while True:
        try:
            with app.app_context():
                data = get_weather_data()
                if data:
                    socketio.emit('weather_data', data, namespace='/')
        except Exception as e:
            print(f'[NOVA] Weather poll error: {e}')
        time.sleep(600)


def start_background_tasks():
    """Inicia threads de polling. Idempotente — só roda 1x."""
    if _BG_STARTED.is_set():
        return
    _BG_STARTED.set()

    threading.Thread(target=background_gmail_poll, daemon=True, name='gmail-poll').start()
    threading.Thread(target=background_calendar_poll, daemon=True, name='calendar-poll').start()
    threading.Thread(target=background_weather_poll, daemon=True, name='weather-poll').start()
    print('[NOVA] ✅ Background tasks rodando')


# ─── Inicia background tasks AO IMPORTAR o módulo ─────────────────────────────
# Isso garante que os polls rodem TANTO em `python app.py` QUANTO em
# `gunicorn app:app` (que é como Render/Fly.io vão executar).
start_background_tasks()


# ═══════════════════════════════════════════════════════════════════════════════
# Briefing Scheduler
# ═══════════════════════════════════════════════════════════════════════════════

from briefing import start_briefing_scheduler
start_briefing_scheduler(app, socketio)


# ═══════════════════════════════════════════════════════════════════════════════
# Routes
# ═══════════════════════════════════════════════════════════════════════════════

@app.route('/')
def index():
    return render_template('main.html')


@app.route('/api/status')
def status():
    return jsonify({
        'status': 'ok',
        'version': '1.0.0',
        'name': 'NOVA',
        'production': IS_PRODUCTION,
    })


@app.route('/api/briefing/now', methods=['POST'])
def trigger_briefing():
    from briefing import fire_now
    fire_now(app, socketio)
    return jsonify({'ok': True, 'message': 'Briefing disparado'})


# ─── Endpoint dedicado pra keep-alive (UptimeRobot) ──────────────────────────
@app.route('/ping')
def ping():
    """Endpoint leve pra serviços de keep-alive (UptimeRobot, etc)."""
    return jsonify({'pong': True, 'ts': int(time.time())}), 200


# ─── Health check ────────────────────────────────────────────────────────────
@app.route('/healthz')
def healthz():
    """Health check pra plataformas de hospedagem."""
    return jsonify({
        'ok': True,
        'service': 'nova',
        'production': IS_PRODUCTION,
    }), 200


# ═══════════════════════════════════════════════════════════════════════════════
# Main (apenas pra desenvolvimento local)
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f'[NOVA] 🚀 Iniciando servidor de desenvolvimento na porta {port}')
    socketio.run(
        app,
        host='0.0.0.0',
        port=port,
        debug=Config.DEBUG and not IS_PRODUCTION,
        use_reloader=False,
        allow_unsafe_werkzeug=True,
    )