"""
NOVA — Memória de longo prazo.

Persiste fatos sobre o usuário num JSON.
Estrutura:
{
  "facts": [
    {"id": 1, "category": "pessoal", "text": "Usuário se chama Rafael", "created_at": "2025-..."},
    ...
  ],
  "preferences": {
    "favorite_color": "roxo",
    "diet": "vegetariano",
    ...
  }
}
"""

import json
import os
from datetime import datetime
from threading import Lock

_lock = Lock()
MEMORY_FILE = 'nova_memory.json'


def _load():
    if not os.path.exists(MEMORY_FILE):
        return {"facts": [], "preferences": {}}
    try:
        with open(MEMORY_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f'[NOVA Memory] load error: {e}')
        return {"facts": [], "preferences": {}}


def _save(data):
    try:
        with open(MEMORY_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f'[NOVA Memory] save error: {e}')


def add_fact(text, category='geral'):
    """Adiciona um fato novo. Retorna o id criado."""
    with _lock:
        data = _load()
        next_id = max((f['id'] for f in data['facts']), default=0) + 1
        data['facts'].append({
            'id': next_id,
            'category': category,
            'text': text.strip(),
            'created_at': datetime.now().isoformat(),
        })
        _save(data)
        return next_id


def remove_fact(fact_id):
    """Remove um fato pelo id. Retorna True se removeu."""
    with _lock:
        data = _load()
        before = len(data['facts'])
        data['facts'] = [f for f in data['facts'] if f['id'] != fact_id]
        removed = len(data['facts']) < before
        if removed:
            _save(data)
        return removed


def list_facts(category=None, limit=50):
    """Lista os fatos (mais recentes primeiro)."""
    data = _load()
    facts = data['facts']
    if category:
        facts = [f for f in facts if f['category'] == category]
    facts = sorted(facts, key=lambda f: f['id'], reverse=True)[:limit]
    return facts


def set_preference(key, value):
    """Define uma preferência (key/value simples)."""
    with _lock:
        data = _load()
        data['preferences'][key] = value
        _save(data)


def get_preference(key, default=None):
    data = _load()
    return data['preferences'].get(key, default)


def get_all_preferences():
    return _load()['preferences']


def clear_all():
    """Apaga TUDO (usa com cuidado)."""
    with _lock:
        _save({"facts": [], "preferences": {}})


def memory_summary_text():
    """
    Retorna um texto curto resumindo a memória, pra injetar no prompt da IA.
    Ex: 'Usuário se chama Rafael. É vegetariano. Chefe se chama João.'
    """
    data = _load()
    facts = data['facts']
    prefs = data['preferences']

    parts = []
    if facts:
        parts.append('Fatos sobre o usuário:')
        for f in facts[-20:]:  # últimos 20
            parts.append(f"- {f['text']}")
    if prefs:
        parts.append('Preferências:')
        for k, v in prefs.items():
            parts.append(f"- {k}: {v}")

    return '\n'.join(parts) if parts else ''