import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # ─── Flask ─────────────────────────────────────────────────────────────────
    SECRET_KEY = os.environ.get('SECRET_KEY', 'nova-change-this-in-production-please')
    DEBUG = os.environ.get('DEBUG', 'True').lower() == 'true'

    # ─── OpenWeatherMap ────────────────────────────────────────────────────────
    OPENWEATHER_API_KEY = os.environ.get('OPENWEATHER_API_KEY', '')
    DEFAULT_CITY = os.environ.get('DEFAULT_CITY', 'São Paulo')
    DEFAULT_LAT  = os.environ.get('DEFAULT_LAT', '-23.5505')
    DEFAULT_LON  = os.environ.get('DEFAULT_LON', '-46.6333')

    # ─── Google OAuth ──────────────────────────────────────────────────────────
    GOOGLE_CLIENT_ID     = os.environ.get('GOOGLE_CLIENT_ID', '')
    GOOGLE_CLIENT_SECRET = os.environ.get('GOOGLE_CLIENT_SECRET', '')
    GOOGLE_REDIRECT_URI  = os.environ.get('GOOGLE_REDIRECT_URI', 'http://localhost:5000/auth/google/callback')
    GOOGLE_SCOPES = [
        'openid',
        'https://www.googleapis.com/auth/gmail.readonly',
        'https://www.googleapis.com/auth/calendar.readonly',
        'https://www.googleapis.com/auth/userinfo.email',
        'https://www.googleapis.com/auth/userinfo.profile',
    ]
    GOOGLE_TOKEN_FILE = os.environ.get('GOOGLE_TOKEN_FILE', 'google_token.json')

    # ─── WhatsApp Webhook (interno) ────────────────────────────────────────────
    WHATSAPP_WEBHOOK_TOKEN = os.environ.get('WHATSAPP_WEBHOOK_TOKEN', 'nova-webhook-secret')

    # ─── Evolution API (WhatsApp) ──────────────────────────────────────────────
    EVOLUTION_API_URL  = os.environ.get('EVOLUTION_API_URL', '').rstrip('/')
    EVOLUTION_API_KEY  = os.environ.get('EVOLUTION_API_KEY', '')
    EVOLUTION_INSTANCE = os.environ.get('EVOLUTION_INSTANCE', 'nova')
    NOVA_PUBLIC_URL    = os.environ.get('NOVA_PUBLIC_URL', '').rstrip('/')

    # ─── IA Groq ───────────────────────────────────────────────────────────────
    GROQ_API_KEY = os.environ.get('GROQ_API_KEY', '')
    GROQ_MODEL   = os.environ.get('GROQ_MODEL', 'llama-3.3-70b-versatile')
    
    # ─── Briefing automático ───────────────────────────────────────────────────
    BRIEFING_ENABLED = os.environ.get('BRIEFING_ENABLED', 'True').lower() == 'true'
    BRIEFING_TIMES   = os.environ.get('BRIEFING_TIMES', '07:30,18:00')

    # ─── ElevenLabs ────────────────────────────────────────────────────────────
    ELEVENLABS_API_KEY  = os.environ.get('ELEVENLABS_API_KEY', '')
    ELEVENLABS_VOICE_ID = os.environ.get('ELEVENLABS_VOICE_ID', 'EXAVITQu4vr4xnSDxMaL')
    ELEVENLABS_MODEL    = os.environ.get('ELEVENLABS_MODEL', 'eleven_multilingual_v2')

    # ─── App Settings ──────────────────────────────────────────────────────────
    USER_NAME = os.environ.get('USER_NAME', 'Você')