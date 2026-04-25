from flask import Blueprint, jsonify, request, current_app
from datetime import datetime

whatsapp_bp = Blueprint('whatsapp', __name__)

# In-memory notification store (últimas 20)
_notifications = []


def push_notification(data):
    """Adiciona notificação e emite via SocketIO."""
    from extensions import socketio
    notif = {
        'id':      len(_notifications) + 1,
        'from':    data.get('from', 'Desconhecido'),
        'phone':   data.get('phone', ''),
        'message': data.get('message', ''),
        'time':    datetime.now().strftime('%H:%M'),
        'read':    False,
        'avatar':  data.get('avatar', ''),
        'group':   data.get('group', ''),
    }
    _notifications.insert(0, notif)
    if len(_notifications) > 20:
        _notifications.pop()

    socketio.emit('whatsapp_notification', {
        'notification': notif,
        'unread': sum(1 for n in _notifications if not n['read']),
    }, namespace='/')
    return notif


# ─── Evolution API Webhook ─────────────────────────────────────────────────────

@whatsapp_bp.route('/whatsapp', methods=['POST'])
def whatsapp_webhook():
    """
    Recebe eventos da Evolution API.
    Autenticação: header `apikey` (configurável via WHATSAPP_WEBHOOK_TOKEN).
    Evento esperado: messages.upsert
    """
    # ─── Auth ──────────────────────────────────────────────────────────────────
    token = request.headers.get('apikey') or request.headers.get('X-Webhook-Token', '')
    expected = current_app.config['WHATSAPP_WEBHOOK_TOKEN']
    if expected and token != expected:
        return jsonify({'error': 'Unauthorized'}), 401

    payload = request.get_json(silent=True) or {}
    event = payload.get('event', '')

    # Ignora eventos que não são mensagem recebida
    if event != 'messages.upsert':
        return jsonify({'ok': True, 'ignored': event}), 200

    data = payload.get('data', {}) or {}
    key = data.get('key', {}) or {}

    # Ignora mensagens enviadas por mim mesmo
    if key.get('fromMe'):
        return jsonify({'ok': True, 'ignored': 'fromMe'}), 200

    # ─── Extrai texto da mensagem (cobre os tipos mais comuns) ────────────────
    msg = data.get('message', {}) or {}
    text = (
        msg.get('conversation')
        or msg.get('extendedTextMessage', {}).get('text')
        or msg.get('imageMessage', {}).get('caption')
        or msg.get('videoMessage', {}).get('caption')
        or msg.get('documentMessage', {}).get('caption')
        or ''
    )

    # Detecta tipo de mídia para mensagens sem texto
    if not text:
        if 'imageMessage' in msg:    text = '📷 Imagem'
        elif 'videoMessage' in msg:  text = '🎥 Vídeo'
        elif 'audioMessage' in msg:  text = '🎤 Áudio'
        elif 'documentMessage' in msg: text = '📄 Documento'
        elif 'stickerMessage' in msg: text = '💠 Sticker'
        elif 'locationMessage' in msg: text = '📍 Localização'
        else: text = '(mensagem)'

    # ─── Extrai remetente ─────────────────────────────────────────────────────
    remote_jid = key.get('remoteJid', '')
    is_group = remote_jid.endswith('@g.us')
    push_name = data.get('pushName', '') or 'Desconhecido'
    phone = remote_jid.split('@')[0] if remote_jid else ''

    notif = push_notification({
        'from':    push_name,
        'phone':   phone,
        'message': text,
        'group':   remote_jid if is_group else '',
    })
    return jsonify({'ok': True, 'id': notif['id']}), 200


# ─── REST endpoints ────────────────────────────────────────────────────────────

@whatsapp_bp.route('/whatsapp/notifications')
def get_notifications():
    return jsonify({
        'notifications': _notifications[:10],
        'unread': sum(1 for n in _notifications if not n['read']),
    })


@whatsapp_bp.route('/whatsapp/read', methods=['POST'])
def mark_read():
    notif_id = (request.get_json(silent=True) or {}).get('id')
    for n in _notifications:
        if n['id'] == notif_id:
            n['read'] = True
    return jsonify({'ok': True, 'unread': sum(1 for n in _notifications if not n['read'])})


@whatsapp_bp.route('/whatsapp/clear', methods=['POST'])
def clear_notifications():
    global _notifications
    _notifications = []
    return jsonify({'ok': True})


@whatsapp_bp.route('/whatsapp/test', methods=['POST'])
def test_notification():
    """Dispara uma notificação fake para testar o front."""
    notif = push_notification({
        'from':    'Mãe 👩',
        'phone':   '5511999999999',
        'message': 'Oi filho, tudo bem? Vai jantar aqui hoje? 🍝',
        'group':   '',
    })
    return jsonify({'ok': True, 'notification': notif})