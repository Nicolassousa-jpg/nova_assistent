from flask import Blueprint, redirect, session, request, current_app, jsonify
from google_auth_oauthlib.flow import Flow
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
import json
import os

auth_bp = Blueprint('auth', __name__)

# Dev only — remova em produção com HTTPS
# Só ativa modo inseguro em dev (localhost). Em produção (HTTPS) desativa.
if os.environ.get('FLASK_ENV') != 'production':
    os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'

def get_google_flow():
    return Flow.from_client_config(
        {
            "web": {
                "client_id": current_app.config['GOOGLE_CLIENT_ID'],
                "client_secret": current_app.config['GOOGLE_CLIENT_SECRET'],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [current_app.config['GOOGLE_REDIRECT_URI']],
            }
        },
        scopes=current_app.config['GOOGLE_SCOPES'],
        redirect_uri=current_app.config['GOOGLE_REDIRECT_URI'],
    )


def _load_user_info_from_token():
    """
    Tenta carregar info do usuário a partir do token salvo,
    pra sobreviver entre reinícios do servidor (session reseta, token não).
    """
    token_file = current_app.config['GOOGLE_TOKEN_FILE']
    if not os.path.exists(token_file):
        return None

    try:
        with open(token_file, 'r') as f:
            token_data = json.load(f)

        # Se tiver info do usuário cacheada no próprio token, retorna
        if token_data.get('user_info'):
            return token_data['user_info']

        # Senão, tenta buscar via API com o token
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials(
            token=token_data['token'],
            refresh_token=token_data.get('refresh_token'),
            token_uri=token_data['token_uri'],
            client_id=token_data['client_id'],
            client_secret=token_data['client_secret'],
            scopes=token_data.get('scopes', []),
        )

        service = build('oauth2', 'v2', credentials=creds, cache_discovery=False)
        info = service.userinfo().get().execute()

        user_info = {
            'name': info.get('name', ''),
            'email': info.get('email', ''),
            'picture': info.get('picture', ''),
            'given_name': info.get('given_name', ''),
        }

        # Cacheia no token pra evitar request toda vez
        token_data['user_info'] = user_info
        with open(token_file, 'w') as f:
            json.dump(token_data, f)

        return user_info
    except Exception as e:
        print(f'[NOVA] _load_user_info_from_token error: {e}')
        return None


# ─── Google OAuth ──────────────────────────────────────────────────────────────

@auth_bp.route('/google')
def google_login():
    if not current_app.config['GOOGLE_CLIENT_ID']:
        return jsonify({'error': 'Google Client ID not configured'}), 400
    flow = get_google_flow()
    auth_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true',
        prompt='consent',
    )
    session['google_state'] = state
    return redirect(auth_url)


@auth_bp.route('/google/callback')
def google_callback():
    try:
        flow = get_google_flow()
        flow.fetch_token(authorization_response=request.url)
        credentials = flow.credentials

        token_data = {
            'token': credentials.token,
            'refresh_token': credentials.refresh_token,
            'token_uri': credentials.token_uri,
            'client_id': credentials.client_id,
            'client_secret': credentials.client_secret,
            'scopes': list(credentials.scopes) if credentials.scopes else [],
        }

        # Decodifica info do usuário (id_token)
        id_info = {}
        if getattr(credentials, 'id_token', None):
            try:
                id_info = google_id_token.verify_oauth2_token(
                    credentials.id_token,
                    google_requests.Request(),
                    current_app.config['GOOGLE_CLIENT_ID'],
                    clock_skew_in_seconds=10,
                )
            except Exception as e:
                print(f'[NOVA] id_token verify failed: {e}')

        # Cacheia info do user no próprio arquivo de token (sobrevive a restart)
        user_info = {
            'name': id_info.get('name', 'Usuário'),
            'email': id_info.get('email', ''),
            'picture': id_info.get('picture', ''),
            'given_name': id_info.get('given_name', ''),
        }
        token_data['user_info'] = user_info

        token_file = current_app.config['GOOGLE_TOKEN_FILE']
        with open(token_file, 'w') as f:
            json.dump(token_data, f)

        # Também guarda na session (rápido, mas perde no restart)
        session['google_user']    = user_info['name']
        session['google_email']   = user_info['email']
        session['google_picture'] = user_info['picture']

    except Exception as e:
        return redirect(f'/?error=google_auth_failed&msg={str(e)}')
    return redirect('/?connected=google')


@auth_bp.route('/google/status')
def google_status():
    """
    Retorna status da conexão Google.
    Tenta primeiro a session (rápido), depois o arquivo de token (sobrevive a restart).
    """
    token_file = current_app.config['GOOGLE_TOKEN_FILE']
    connected = os.path.exists(token_file)

    # Pega da session primeiro (mais rápido)
    user    = session.get('google_user', '')
    email   = session.get('google_email', '')
    picture = session.get('google_picture', '')

    # Se conectado mas session vazia (restart do server), busca do token
    if connected and not email:
        user_info = _load_user_info_from_token()
        if user_info:
            user    = user_info.get('name', '')
            email   = user_info.get('email', '')
            picture = user_info.get('picture', '')
            # Repõe na session pra próximas requests
            session['google_user']    = user
            session['google_email']   = email
            session['google_picture'] = picture

    return jsonify({
        'connected': connected,
        'user':    user,
        'email':   email,
        'picture': picture,
    })


@auth_bp.route('/google/disconnect', methods=['GET', 'POST'])
def google_disconnect():
    """Desconecta a conta Google. Aceita GET (link) e POST (fetch)."""
    token_file = current_app.config['GOOGLE_TOKEN_FILE']
    if os.path.exists(token_file):
        os.remove(token_file)
    session.pop('google_user', None)
    session.pop('google_email', None)
    session.pop('google_picture', None)

    # Se for POST (fetch do front), retorna JSON. Se GET, redireciona.
    if request.method == 'POST':
        return jsonify({'ok': True, 'message': 'Google desconectado'}), 200
    return redirect('/?disconnected=google')