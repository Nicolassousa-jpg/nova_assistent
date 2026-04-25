import os
import threading
import time
from flask import Flask, render_template, jsonify
from config import Config
from extensions import socketio


app = Flask(__name__)
app.config.from_object(Config)

# Init SocketIO via extensions (evita import circular)
socketio.init_app(
    app,
    cors_allowed_origins="*",
    async_mode='threading',
    logger=False,
    engineio_logger=False,
)

# ─── Register Blueprints ───────────────────────────────────────────────────────
# ─── Register Blueprints ───────────────────────────────────────────────────────
from routes.auth import auth_bp
from routes.weather import weather_bp
from routes.google_services import google_bp
from routes.whatsapp import whatsapp_bp
from routes.evolution import evolution_bp   # ⬅️ NOVO

app.register_blueprint(auth_bp, url_prefix='/auth')
app.register_blueprint(weather_bp, url_prefix='/api')
app.register_blueprint(google_bp, url_prefix='/api/google')
app.register_blueprint(whatsapp_bp, url_prefix='/webhook')
app.register_blueprint(evolution_bp, url_prefix='/api/evolution')   # ⬅️ NOVO

# ─── Register Socket Events ───────────────────────────────────────────────────
from sockets.events import register_events
register_events(socketio)

# ─── Background Tasks ──────────────────────────────────────────────────────────
def background_gmail_poll():
    from routes.google_services import get_gmail_unread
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
    while True:
        try:
            with app.app_context():
                data = get_weather_data()
                if data:
                    socketio.emit('weather_data', data, namespace='/')
        except Exception as e:
            print(f'[NOVA] Weather poll error: {e}')
        time.sleep(600)  # 10 min

def start_background_tasks():
    threading.Thread(target=background_gmail_poll, daemon=True).start()
    threading.Thread(target=background_calendar_poll, daemon=True).start()
    threading.Thread(target=background_weather_poll, daemon=True).start()

# ─── Briefing scheduler ────────────────────────────────────────────────────
from briefing import start_briefing_scheduler
start_briefing_scheduler(app, socketio)

# ─── Routes ────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('main.html')

@app.route('/api/status')
def status():
    return jsonify({'status': 'ok', 'version': '1.0.0', 'name': 'NOVA'})

@app.route('/api/briefing/now', methods=['POST'])
def trigger_briefing():
    from briefing import fire_now
    fire_now(app, socketio)
    return {'ok': True, 'message': 'Briefing disparado'}

# ─── Main ──────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    start_background_tasks()
    socketio.run(
        app,
        debug=Config.DEBUG,
        host='0.0.0.0',
        port=int(os.environ.get('PORT', 5000)),
        use_reloader=False,
        allow_unsafe_werkzeug=True,
    )