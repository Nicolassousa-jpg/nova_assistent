"""
NOVA — Text-to-Speech via ElevenLabs.

Endpoint REST que recebe texto e retorna áudio MP3.
Se ELEVENLABS_API_KEY estiver vazia, retorna 204 (front usa fallback do navegador).
"""

from flask import Blueprint, request, Response, current_app, jsonify
import requests

tts_bp = Blueprint('tts', __name__, url_prefix='/api/tts')


@tts_bp.route('/status')
def status():
    """Front consulta pra saber qual TTS usar."""
    key = current_app.config.get('ELEVENLABS_API_KEY', '')
    return jsonify({
        'elevenlabs_enabled': bool(key),
        'voice_id': current_app.config.get('ELEVENLABS_VOICE_ID', ''),
    })


@tts_bp.route('/speak', methods=['POST'])
def speak():
    """
    POST /api/tts/speak
    Body: { "text": "..." }
    Retorna: áudio MP3 (audio/mpeg) ou 204 se ElevenLabs desativado.
    """
    data = request.get_json(silent=True) or {}
    text = (data.get('text') or '').strip()
    if not text:
        return jsonify({'error': 'text is required'}), 400

    api_key = current_app.config.get('ELEVENLABS_API_KEY', '')
    if not api_key:
        # Front faz fallback pro navegador
        return '', 204

    voice_id = data.get('voice_id') or current_app.config.get('ELEVENLABS_VOICE_ID')
    model    = current_app.config.get('ELEVENLABS_MODEL', 'eleven_multilingual_v2')

    # Limita pra não estourar quota (10k chars/mês no free)
    text = text[:500]

    url = f'https://api.elevenlabs.io/v1/text-to-speech/{voice_id}'
    headers = {
        'xi-api-key': api_key,
        'Content-Type': 'application/json',
        'Accept': 'audio/mpeg',
    }
    payload = {
        'text': text,
        'model_id': model,
        'voice_settings': {
            'stability': 0.5,
            'similarity_boost': 0.75,
            'style': 0.3,
            'use_speaker_boost': True,
        },
    }

    try:
        r = requests.post(url, headers=headers, json=payload, timeout=15)
        if r.status_code != 200:
            print(f'[NOVA TTS] ElevenLabs error {r.status_code}: {r.text[:200]}')
            return '', 204  # força fallback

        return Response(r.content, mimetype='audio/mpeg')
    except Exception as e:
        print(f'[NOVA TTS] request error: {e}')
        return '', 204