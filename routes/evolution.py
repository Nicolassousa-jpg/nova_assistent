"""
NOVA — Proxy/Cliente da Evolution API.

Cuida de toda integração com WhatsApp via Evolution:
- Criar instância
- Conectar (gerar QR code)
- Ver status
- Desconectar / reset
- Configurar webhook automaticamente
"""

import requests
from flask import Blueprint, jsonify, request, current_app

evolution_bp = Blueprint('evolution', __name__)


# ═══════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════

def _cfg():
    """Pega config do app atual."""
    cfg = current_app.config
    return {
        'url':      cfg.get('EVOLUTION_API_URL', '').rstrip('/'),
        'key':      cfg.get('EVOLUTION_API_KEY', ''),
        'instance': cfg.get('EVOLUTION_INSTANCE', 'nova'),
        'public':   cfg.get('NOVA_PUBLIC_URL', '').rstrip('/'),
        'wh_token': cfg.get('WHATSAPP_WEBHOOK_TOKEN', ''),
    }


def _headers(api_key):
    """Headers padrão da Evolution API."""
    return {
        'apikey': api_key,
        'Content-Type': 'application/json',
    }


def _evo_request(method, path, **kwargs):
    """Faz request pra Evolution API e trata erros bonito."""
    cfg = _cfg()
    if not cfg['url'] or not cfg['key']:
        return None, {'error': 'Evolution API não configurada (.env)'}, 500

    url = f"{cfg['url']}{path}"
    headers = _headers(cfg['key'])
    headers.update(kwargs.pop('headers', {}))

    try:
        r = requests.request(method, url, headers=headers, timeout=20, **kwargs)
        # Evolution às vezes retorna 200 com erro no body, então sempre tenta JSON
        try:
            data = r.json()
        except Exception:
            data = {'raw': r.text}
        return r, data, r.status_code
    except requests.exceptions.Timeout:
        return None, {'error': 'Evolution API timeout'}, 504
    except requests.exceptions.ConnectionError:
        return None, {'error': 'Não foi possível conectar à Evolution API'}, 502
    except Exception as e:
        return None, {'error': str(e)}, 500


def _instance_exists(instance):
    """Verifica se a instância existe."""
    _, data, status = _evo_request('GET', '/instance/fetchInstances')
    if status != 200 or not isinstance(data, list):
        return False
    for inst in data:
        # A estrutura varia: pode ser inst['instance']['instanceName'] ou inst['name']
        name = (
            inst.get('instance', {}).get('instanceName')
            or inst.get('instance', {}).get('name')
            or inst.get('name')
            or inst.get('instanceName')
        )
        if name == instance:
            return True
    return False


def _create_instance(instance, webhook_url=None, webhook_token=None):
    """Cria a instância na Evolution."""
    payload = {
        'instanceName': instance,
        'integration': 'WHATSAPP-BAILEYS',
        'qrcode': True,
    }

    # Se tiver URL pública, já configura webhook na criação
    if webhook_url:
        payload['webhook'] = {
            'url': webhook_url,
            'webhook_by_events': False,
            'webhook_base64': False,
            'events': [
                'MESSAGES_UPSERT',
                'CONNECTION_UPDATE',
                'QRCODE_UPDATED',
            ],
        }
        if webhook_token:
            payload['webhook']['headers'] = {'apikey': webhook_token}

    return _evo_request('POST', '/instance/create', json=payload)


def _set_webhook(instance, webhook_url, webhook_token=None):
    """Configura/atualiza webhook de uma instância existente."""
    payload = {
        'webhook': {
            'enabled': True,
            'url': webhook_url,
            'webhook_by_events': False,
            'webhook_base64': False,
            'events': [
                'MESSAGES_UPSERT',
                'CONNECTION_UPDATE',
                'QRCODE_UPDATED',
            ],
        }
    }
    if webhook_token:
        payload['webhook']['headers'] = {'apikey': webhook_token}

    return _evo_request('POST', f'/webhook/set/{instance}', json=payload)


# ═══════════════════════════════════════════════════════════════════
# Endpoints
# ═══════════════════════════════════════════════════════════════════

@evolution_bp.route('/health', methods=['GET'])
def health():
    """Verifica se a Evolution tá no ar."""
    cfg = _cfg()
    if not cfg['url']:
        return jsonify({'ok': False, 'error': 'EVOLUTION_API_URL não configurada'}), 500

    _, data, status = _evo_request('GET', '/')
    return jsonify({
        'ok': status == 200,
        'evolution_url': cfg['url'],
        'instance': cfg['instance'],
        'public_url': cfg['public'] or None,
        'data': data,
    }), status if status else 500


@evolution_bp.route('/status', methods=['GET'])
def status():
    """
    Status da conexão WhatsApp.
    Retorna: {state: 'open'|'connecting'|'close', number, profile_name, ...}
    """
    cfg = _cfg()
    instance = cfg['instance']

    # Tenta pegar status detalhado
    _, data, http_status = _evo_request('GET', f'/instance/connectionState/{instance}')

    if http_status == 404:
        return jsonify({
            'state': 'not_created',
            'instance': instance,
            'connected': False,
        }), 200

    if http_status != 200:
        return jsonify({
            'state': 'error',
            'instance': instance,
            'connected': False,
            'error': data.get('error', 'Erro desconhecido'),
        }), 200

    # Estrutura típica: {instance: {instanceName, state}}
    inst_data = data.get('instance', data) if isinstance(data, dict) else {}
    state = inst_data.get('state', 'unknown')

    # Pega info adicional (número, nome) se conectado
    number = None
    profile_name = None
    if state == 'open':
        _, fetch_data, _ = _evo_request('GET', '/instance/fetchInstances')
        if isinstance(fetch_data, list):
            for inst in fetch_data:
                inst_info = inst.get('instance', inst)
                name = inst_info.get('instanceName') or inst_info.get('name')
                if name == instance:
                    number = (
                        inst_info.get('owner')
                        or inst_info.get('number')
                        or inst_info.get('wuid')
                    )
                    if number and '@' in str(number):
                        number = number.split('@')[0]
                    profile_name = inst_info.get('profileName') or inst_info.get('profile_name')
                    break

    return jsonify({
        'state': state,
        'connected': state == 'open',
        'instance': instance,
        'number': number,
        'profile_name': profile_name,
    }), 200


@evolution_bp.route('/connect', methods=['POST'])
def connect():
    """
    Cria a instância (se não existir) e retorna o QR code pra escanear.
    Já configura o webhook automaticamente se NOVA_PUBLIC_URL estiver setado.
    """
    cfg = _cfg()
    instance = cfg['instance']
    webhook_url = f"{cfg['public']}/webhook/whatsapp" if cfg['public'] else None
    webhook_token = cfg['wh_token']

    # 1) Cria instância se não existir
    if not _instance_exists(instance):
        print(f'[Evolution] criando instância "{instance}"')
        _, create_data, create_status = _create_instance(instance, webhook_url, webhook_token)
        if create_status not in (200, 201):
            return jsonify({
                'error': 'Falha ao criar instância',
                'detail': create_data,
            }), 500

        # A resposta do create geralmente já vem com o QR
        qrcode_data = create_data.get('qrcode', {})
        qr_base64 = qrcode_data.get('base64') or create_data.get('base64')
        qr_code = qrcode_data.get('code') or create_data.get('code')

        if qr_base64:
            return jsonify({
                'state': 'qr',
                'qr': qr_base64,
                'code': qr_code,
                'instance': instance,
                'webhook_configured': bool(webhook_url),
            }), 200

    # 2) Já existia (ou create não retornou QR direto) → pega QR via /connect
    _, data, http_status = _evo_request('GET', f'/instance/connect/{instance}')

    if http_status != 200:
        return jsonify({
            'error': 'Falha ao gerar QR code',
            'detail': data,
        }), 500

    # Resposta típica: {pairingCode, code, base64, count}
    qr_base64 = data.get('base64')
    qr_code = data.get('code')
    pairing_code = data.get('pairingCode')

    # Se já tá conectado, base64 vem null/vazio
    if not qr_base64:
        # Verifica status real
        _, st_data, _ = _evo_request('GET', f'/instance/connectionState/{instance}')
        st_state = (st_data.get('instance') or st_data or {}).get('state')
        if st_state == 'open':
            return jsonify({
                'state': 'open',
                'connected': True,
                'instance': instance,
                'message': 'Já está conectado',
            }), 200

    # Configura webhook se tiver URL pública e ainda não configurou
    if webhook_url:
        _set_webhook(instance, webhook_url, webhook_token)

    return jsonify({
        'state': 'qr',
        'qr': qr_base64,
        'code': qr_code,
        'pairing_code': pairing_code,
        'instance': instance,
        'webhook_configured': bool(webhook_url),
    }), 200


@evolution_bp.route('/qr', methods=['GET'])
def get_qr():
    """Atalho pra pegar só o QR code (faz mesma coisa que connect)."""
    return connect()


@evolution_bp.route('/disconnect', methods=['POST'])
def disconnect():
    """
    Desconecta a instância do WhatsApp.

    Estratégia em 2 etapas:
    1. Logout (mais limpo, mantém instância pra reconectar fácil)
    2. Delete (fallback — remove instância completamente)
    """
    cfg = _cfg()
    instance = cfg['instance']

    if not cfg['url'] or not cfg['key']:
        return jsonify({
            'ok': False,
            'error': 'Evolution API não configurada'
        }), 500

    errors = []

    # ─── Tentativa 1: Logout (preserva instância) ─────────────
    _, data, http_status = _evo_request('DELETE', f'/instance/logout/{instance}')
    print(f'[Evolution] Logout: {http_status} - {str(data)[:200]}')

    if http_status in (200, 201):
        return jsonify({
            'ok': True,
            'message': 'WhatsApp desconectado com sucesso',
            'method': 'logout',
        }), 200
    else:
        errors.append(f'logout: HTTP {http_status} - {data}')

    # ─── Tentativa 2: Delete (fallback) ───────────────────────
    _, data, http_status = _evo_request('DELETE', f'/instance/delete/{instance}')
    print(f'[Evolution] Delete: {http_status} - {str(data)[:200]}')

    if http_status in (200, 201):
        return jsonify({
            'ok': True,
            'message': 'WhatsApp desconectado (instância removida)',
            'method': 'delete',
        }), 200
    else:
        errors.append(f'delete: HTTP {http_status} - {data}')

    # ─── Se chegou aqui, ambas falharam ──────────────────────
    return jsonify({
        'ok': False,
        'error': 'Não foi possível desconectar',
        'details': errors,
    }), 500

@evolution_bp.route('/restart', methods=['POST'])
def restart():
    """Reinicia a sessão (reconectar)."""
    cfg = _cfg()
    instance = cfg['instance']

    _, data, http_status = _evo_request('POST', f'/instance/restart/{instance}')

    if http_status not in (200, 201):
        return jsonify({'error': 'Falha ao reiniciar', 'detail': data}), http_status

    return jsonify({'ok': True, 'message': 'Instância reiniciada'}), 200


@evolution_bp.route('/instance', methods=['DELETE'])
def delete_instance():
    """Deleta totalmente a instância (reset full). Use com cuidado!"""
    cfg = _cfg()
    instance = cfg['instance']

    _, data, http_status = _evo_request('DELETE', f'/instance/delete/{instance}')

    if http_status not in (200, 201):
        return jsonify({'error': 'Falha ao deletar', 'detail': data}), http_status

    return jsonify({'ok': True, 'message': 'Instância deletada'}), 200


@evolution_bp.route('/webhook/configure', methods=['POST'])
def configure_webhook():
    """Configura/atualiza o webhook manualmente."""
    cfg = _cfg()

    # Body opcional pode override a URL
    body = request.get_json(silent=True) or {}
    webhook_url = body.get('url') or (
        f"{cfg['public']}/webhook/whatsapp" if cfg['public'] else None
    )

    if not webhook_url:
        return jsonify({
            'error': 'NOVA_PUBLIC_URL não configurada e nenhuma URL fornecida no body',
        }), 400

    _, data, http_status = _set_webhook(
        cfg['instance'], webhook_url, cfg['wh_token']
    )

    if http_status not in (200, 201):
        return jsonify({'error': 'Falha ao configurar webhook', 'detail': data}), http_status

    return jsonify({
        'ok': True,
        'webhook_url': webhook_url,
        'message': 'Webhook configurado',
    }), 200