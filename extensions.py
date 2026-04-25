"""
NOVA — SocketIO instance compartilhada.
Configurações otimizadas pra Render Free + ambientes com latência variável.
"""

from flask_socketio import SocketIO

socketio = SocketIO(
    cors_allowed_origins="*",
    async_mode='threading',

    # ⚡ Heartbeats — críticos pra evitar desconexão em hosts free
    ping_timeout=60,        # Aguarda 60s antes de considerar morto
    ping_interval=25,       # Manda heartbeat a cada 25s

    # Tolerância a payloads grandes (notificações com texto longo)
    max_http_buffer_size=10_000_000,

    # Logs
    logger=False,
    engineio_logger=False,

    # Permite WebSocket + fallback automático pra polling
    # (sem isso, Render Free pode derrubar WS sem fallback)
    always_connect=False,
)