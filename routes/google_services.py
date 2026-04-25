from flask import Blueprint, jsonify, current_app
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import json
import os
from datetime import datetime, timezone, timedelta, date
from email.utils import parsedate_to_datetime

google_bp = Blueprint('google', __name__)


def load_credentials():
    token_file = current_app.config['GOOGLE_TOKEN_FILE']
    if not os.path.exists(token_file):
        return None
    try:
        with open(token_file) as f:
            data = json.load(f)
        creds = Credentials(
            token=data.get('token'),
            refresh_token=data.get('refresh_token'),
            token_uri=data.get('token_uri', 'https://oauth2.googleapis.com/token'),
            client_id=data.get('client_id', current_app.config['GOOGLE_CLIENT_ID']),
            client_secret=data.get('client_secret', current_app.config['GOOGLE_CLIENT_SECRET']),
            scopes=data.get('scopes'),
        )
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            data['token'] = creds.token
            with open(token_file, 'w') as f:
                json.dump(data, f)
        return creds
    except Exception as e:
        print(f'[NOVA] load_credentials error: {e}')
        return None


# ─── Gmail ────────────────────────────────────────────────────────────────────

def get_gmail_unread():
    creds = load_credentials()
    if not creds:
        return _mock_gmail()
    try:
        service = build('gmail', 'v1', credentials=creds, cache_discovery=False)
        result = service.users().messages().list(
            userId='me', q='is:unread in:inbox', maxResults=10
        ).execute()
        messages = result.get('messages', [])
        emails = []
        for msg in messages[:8]:
            detail = service.users().messages().get(
                userId='me', id=msg['id'], format='metadata',
                metadataHeaders=['From', 'Subject', 'Date']
            ).execute()
            headers = {h['name']: h['value'] for h in detail['payload']['headers']}
            snippet = detail.get('snippet', '')[:120]
            emails.append({
                'id':      msg['id'],
                'from':    _clean_email(headers.get('From', 'Desconhecido')),
                'subject': headers.get('Subject', '(Sem assunto)'),
                'date':    _format_date(headers.get('Date', '')),
                'snippet': snippet,
            })
        return {'unread': len(messages), 'emails': emails}
    except Exception as e:
        print(f'[NOVA] Gmail fetch error: {e}')
        return _mock_gmail()


def _clean_email(from_str):
    if '<' in from_str:
        return from_str.split('<')[0].strip().strip('"')
    return from_str.split('@')[0]


def _format_date(date_str):
    try:
        dt = parsedate_to_datetime(date_str)
        now = datetime.now(timezone.utc)
        diff = now - dt
        if diff.days == 0:
            return dt.strftime('%H:%M')
        elif diff.days == 1:
            return 'Ontem'
        elif diff.days < 7:
            days = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']
            return days[dt.weekday()]
        return dt.strftime('%d/%m')
    except Exception:
        return ''


def _mock_gmail():
    return {
        'unread': 3,
        'emails': [
            {'id': '1', 'from': 'GitHub', 'subject': 'New PR opened: feature/nova-dashboard',
             'date': '10:23', 'snippet': 'A new pull request was opened in your repository...'},
            {'id': '2', 'from': 'Notion', 'subject': 'Weekly digest: 5 updates in your workspace',
             'date': '08:15', 'snippet': 'Here is your weekly summary of activity...'},
            {'id': '3', 'from': 'João Silva', 'subject': 'Re: Reunião amanhã',
             'date': 'Ontem', 'snippet': 'Perfeito, confirmo presença às 14h!'},
        ],
        'mock': True,
    }


@google_bp.route('/gmail')
def gmail():
    return jsonify(get_gmail_unread())


# ─── Calendar ─────────────────────────────────────────────────────────────────

def get_calendar_events():
    creds = load_credentials()
    if not creds:
        return _mock_calendar()
    try:
        service = build('calendar', 'v3', credentials=creds, cache_discovery=False)
        now = datetime.now(timezone.utc).isoformat()
        end = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        result = service.events().list(
            calendarId='primary',
            timeMin=now,
            timeMax=end,
            maxResults=8,
            singleEvents=True,
            orderBy='startTime',
        ).execute()
        events = []
        for item in result.get('items', []):
            start = item['start'].get('dateTime', item['start'].get('date', ''))
            end_t = item['end'].get('dateTime', item['end'].get('date', ''))
            events.append({
                'id':        item['id'],
                'title':     item.get('summary', 'Evento sem título'),
                'start':     _format_event_time(start),
                'end':       _format_event_time(end_t),
                'start_raw': start,
                'location':  item.get('location', ''),
                'color':     item.get('colorId', '1'),
                'all_day':   'T' not in start,
            })
        return {'events': events, 'count': len(events)}
    except Exception as e:
        print(f'[NOVA] Calendar fetch error: {e}')
        return _mock_calendar()


def _format_event_time(dt_str):
    try:
        if 'T' in dt_str:
            dt = datetime.fromisoformat(dt_str.replace('Z', '+00:00'))
            local = dt.astimezone()
            now = datetime.now(local.tzinfo)
            if local.date() == now.date():
                return f"Hoje {local.strftime('%H:%M')}"
            elif (local.date() - now.date()).days == 1:
                return f"Amanhã {local.strftime('%H:%M')}"
            return local.strftime('%d/%m %H:%M')
        else:
            d = date.fromisoformat(dt_str)
            if d == date.today():
                return 'Hoje (dia todo)'
            return d.strftime('%d/%m') + ' (dia todo)'
    except Exception:
        return dt_str


def _mock_calendar():
    return {
        'events': [
            {'id': '1', 'title': 'Daily Standup',     'start': 'Hoje 09:00',    'end': 'Hoje 09:30',    'start_raw': '', 'location': 'Google Meet',       'color': '1', 'all_day': False},
            {'id': '2', 'title': 'Almoço com equipe', 'start': 'Hoje 12:30',    'end': 'Hoje 14:00',    'start_raw': '', 'location': 'Restaurante Central','color': '2', 'all_day': False},
            {'id': '3', 'title': 'Review de sprint',  'start': 'Amanhã 15:00',  'end': 'Amanhã 16:00',  'start_raw': '', 'location': '',                   'color': '3', 'all_day': False},
            {'id': '4', 'title': 'Dentista',          'start': 'Amanhã 17:30',  'end': 'Amanhã 18:30',  'start_raw': '', 'location': 'Clínica Odonto',     'color': '5', 'all_day': False},
        ],
        'count': 4,
        'mock': True,
    }


@google_bp.route('/calendar')
def calendar():
    return jsonify(get_calendar_events())