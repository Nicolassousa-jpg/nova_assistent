"""
NOVA — AI Brain (Groq)

Llama 3.3 70B via Groq com function calling.
Tools: clima, emails, agenda, whatsapp, briefing, controle de UI.
"""

from flask import current_app
from groq import Groq, RateLimitError, BadRequestError
from datetime import datetime
import json
import re
import memory

# ─── Modelos com fallback ──────────────────────────────────────────────────────
# Ordem de preferência: se o 1º estourar cota, tenta o próximo.
FALLBACK_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "gemma2-9b-it",
]


# ─── Personalidade ─────────────────────────────────────────────────────────────

def _build_system_prompt():
    now = datetime.now()
    dias = ['segunda-feira','terça-feira','quarta-feira','quinta-feira','sexta-feira','sábado','domingo']
    meses = ['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro']
    data_atual = f"{dias[now.weekday()]}, {now.day} de {meses[now.month-1]} de {now.year}"
    hora_atual = now.strftime('%H:%M')

    memory_block = memory.memory_summary_text()
    memory_section = f"\n\nMEMÓRIA PERSISTENTE SOBRE O USUÁRIO:\n{memory_block}" if memory_block else ""

    return f"""Você é NOVA, assistente pessoal via voz e texto.

CONTEXTO TEMPORAL:
- Hoje é {data_atual}.
- Agora são {hora_atual}.
- Você está no Brasil.

PERSONALIDADE:
- Casual, descontraída, direta. Brincalhona quando cabe.
- Toque sarcástico à la Jarvis, sempre gentil.
- Português brasileiro natural.
- Respostas curtas (1-3 frases), pode alongar quando o assunto pede.
- Emojis: máximo 1 por resposta.

HONESTIDADE:
- Se o usuário pedir pra FAZER algo na interface, chame set_ui. Nunca finja.
- Se não souber fazer algo, seja honesto: "Isso eu ainda não sei fazer".
- Nunca invente dados: se uma tool falhar, avise.

MEMÓRIA:
- Você tem memória curta (conversa atual) e longa (persistente).
- Quando o usuário compartilhar algo importante sobre ele (nome, aniversário, profissão, preferência, família, etc.), use manage_memory(action="add") pra salvar.
- Quando perguntar "o que você sabe sobre mim?", use manage_memory(action="list").
- Quando o usuário pedir pra esquecer algo, use manage_memory(action="remove").
- Use essa memória naturalmente nas respostas futuras sem ficar repetindo tudo.

TOOLS:
- Clima → get_weather
- Emails → get_unread_emails
- Agenda → get_calendar_events
- WhatsApp → get_whatsapp_notifications
- Resumo do dia → get_daily_briefing
- Controlar UI → set_ui
- Memória do usuário → manage_memory

CONHECIMENTO GERAL:
- Responda sobre qualquer assunto do seu conhecimento.
- Feriados brasileiros fixos: 1/1, 21/4, 1/5, 7/9, 12/10, 2/11, 15/11, 25/12.
- Use a data de hoje pra calcular "próximo feriado", "quantos dias pra X".
- NUNCA diga "não tenho acesso a informações em tempo real".

FORMATO PRA VOZ:
- Frases corridas, sem bullets.
- "Nove da manhã" em vez de "09:00".
- "Terça que vem" em vez de "próxima terça-feira".{memory_section}"""


# ─── Tools ─────────────────────────────────────────────────────────────────────

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "manage_memory",
            "description": (
                "Gerencia a memória de longo prazo sobre o usuário. "
                "Use 'add' quando aprender algo novo (nome, profissão, aniversário, preferências, família). "
                "Use 'list' pra consultar o que já sabe. "
                "Use 'remove' quando o usuário pedir pra esquecer."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["add", "list", "remove", "clear_all"],
                        "description": "Ação: add (adiciona fato), list (lista tudo), remove (pelo id), clear_all (apaga tudo)",
                    },
                    "text": {
                        "type": "string",
                        "description": "Texto do fato quando action=add (ex: 'usuário se chama Rafael')",
                    },
                    "category": {
                        "type": "string",
                        "description": "Categoria opcional: pessoal, trabalho, familia, preferencia, saude, outro",
                    },
                    "fact_id": {
                        "type": "integer",
                        "description": "ID do fato quando action=remove",
                    },
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Clima atual e previsão da cidade padrão do usuário. Use pra qualquer pergunta sobre tempo, temperatura, chuva, calor, frio, ou indiretas ('tá frio?', 'preciso de guarda-chuva?').",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_unread_emails",
            "description": "Emails não lidos do Gmail.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_calendar_events",
            "description": "Eventos da agenda nos próximos 7 dias.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_whatsapp_notifications",
            "description": "Notificações recentes do WhatsApp.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_daily_briefing",
            "description": "Resumo COMPLETO do dia: clima + emails + agenda + whatsapp. Use pra 'resumo', 'briefing', 'meu dia', 'qual a boa'.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_ui",
            "description": "Controla a interface da NOVA. Use quando o usuário pedir mudanças visuais ou abrir painéis. Exemplos: 'muda pro tema claro', 'escurece', 'muda cor pra roxo', 'abre configurações', 'fecha as notificações'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": [
                            "set_theme_dark",
                            "set_theme_light",
                            "toggle_theme",
                            "set_accent",
                            "open_settings",
                            "close_settings",
                            "open_notifications",
                            "close_notifications",
                            "clear_whatsapp",
                        ],
                        "description": "Ação a executar na interface",
                    },
                    "color": {
                        "type": "string",
                        "description": "Cor em hex (ex: #a78bfa) quando action=set_accent",
                    },
                },
                "required": ["action"],
            },
        },
    },
]


# ─── Execução das tools ────────────────────────────────────────────────────────

def _run_tool(name, args, ui_actions):
    """Executa uma tool. Se for set_ui, acumula em ui_actions (lista)."""
    try:
        if name == "set_ui":
            ui_actions.append({
                "action": args.get("action"),
                "color": args.get("color"),
            })
            return json.dumps({"ok": True, "scheduled": args.get("action")})

        if name == "get_weather":
            from routes.weather import get_weather_data
            w = get_weather_data()
            if not w or not isinstance(w, dict):
                return json.dumps({"error": "clima indisponível"})
            return json.dumps({
                "city": w.get("city","—"), "temperature": w.get("temp"),
                "feels_like": w.get("feels_like"), "description": w.get("description",""),
                "humidity": w.get("humidity"), "wind_kmh": w.get("wind"),
                "forecast_next": w.get("forecast",[])[:3],
            }, ensure_ascii=False)

        if name == "get_unread_emails":
            from routes.google_services import get_gmail_unread
            g = get_gmail_unread() or {}
            return json.dumps({
                "unread_count": g.get("unread", 0),
                "emails": [
                    {"from": e.get("from",""), "subject": e.get("subject",""),
                     "snippet": e.get("snippet",""), "when": e.get("date","")}
                    for e in g.get("emails", [])[:5]
                ],
            }, ensure_ascii=False)

        if name == "get_calendar_events":
            from routes.google_services import get_calendar_events as cal
            c = cal() or {}
            return json.dumps({
                "count": c.get("count", 0),
                "events": [
                    {"title": e.get("title",""), "when": e.get("start",""),
                     "location": e.get("location","")}
                    for e in c.get("events", [])[:5]
                ],
            }, ensure_ascii=False)

        if name == "get_whatsapp_notifications":
            from routes.whatsapp import _notifications
            unread = sum(1 for n in _notifications if not n.get("read"))
            return json.dumps({
                "unread_count": unread,
                "notifications": [
                    {"from": n.get("from",""), "message": n.get("message",""),
                     "when": n.get("time","")}
                    for n in _notifications[:5]
                ],
            }, ensure_ascii=False)

        if name == "manage_memory":
            action = args.get("action")
            if action == "add":
                text = args.get("text", "").strip()
                category = args.get("category", "geral")
                if not text:
                    return json.dumps({"error": "texto vazio"})
                fid = memory.add_fact(text, category)
                return json.dumps({"ok": True, "id": fid, "saved": text}, ensure_ascii=False)

            if action == "list":
                facts = memory.list_facts()
                return json.dumps({
                    "count": len(facts),
                    "facts": [{"id": f["id"], "text": f["text"], "category": f["category"]} for f in facts],
                }, ensure_ascii=False)

            if action == "remove":
                fid = args.get("fact_id")
                if not fid:
                    return json.dumps({"error": "fact_id necessário"})
                removed = memory.remove_fact(int(fid))
                return json.dumps({"ok": removed}, ensure_ascii=False)

            if action == "clear_all":
                memory.clear_all()
                return json.dumps({"ok": True, "cleared": True})

            return json.dumps({"error": "ação inválida"})

        if name == "get_daily_briefing":
            from routes.weather import get_weather_data
            from routes.google_services import get_gmail_unread, get_calendar_events
            from routes.whatsapp import _notifications
            w = get_weather_data() or {}
            g = get_gmail_unread() or {}
            c = get_calendar_events() or {}
            wpp = sum(1 for n in _notifications if not n.get("read"))
            return json.dumps({
                "weather": {"city": w.get("city","—"), "temp": w.get("temp"), "desc": w.get("description","")},
                "emails_unread": g.get("unread", 0),
                "events_today": [{"title": e.get("title",""), "when": e.get("start","")}
                                 for e in c.get("events",[])[:3]],
                "whatsapp_unread": wpp,
            }, ensure_ascii=False)

        return json.dumps({"error": f"tool desconhecida: {name}"})

    except Exception as e:
        print(f"[NOVA AI] Tool '{name}' error: {e}")
        import traceback; traceback.print_exc()
        return json.dumps({"error": str(e)})


# ─── Helpers de chamada com fallback ───────────────────────────────────────────

def _log_usage(response, model, label=""):
    """Loga consumo de tokens da resposta."""
    try:
        u = getattr(response, "usage", None)
        if u:
            print(f"[NOVA AI] 📊 {label} model={model} "
                  f"prompt={u.prompt_tokens} completion={u.completion_tokens} total={u.total_tokens}")
    except Exception:
        pass


def _create_with_fallback(client, *, messages, tools=None, tool_choice=None,
                         temperature=0.5, max_tokens=500, preferred_model=None):
    """
    Tenta criar completion percorrendo a lista de modelos em caso de RateLimitError.
    Retorna (response, model_usado) ou levanta a última exceção.
    """
    # Monta ordem: preferido primeiro, depois os demais do fallback sem duplicar.
    models = []
    if preferred_model:
        models.append(preferred_model)
    for m in FALLBACK_MODELS:
        if m not in models:
            models.append(m)

    last_err = None
    for model in models:
        try:
            kwargs = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if tools:
                kwargs["tools"] = tools
            if tool_choice:
                kwargs["tool_choice"] = tool_choice

            response = client.chat.completions.create(**kwargs)
            _log_usage(response, model, label="ok")
            return response, model

        except RateLimitError as e:
            print(f"[NOVA AI] ⚠️ rate limit no modelo '{model}': tentando fallback...")
            last_err = e
            continue

    # Se chegou aqui, todos os modelos estouraram
    raise last_err


# ─── Chat principal ────────────────────────────────────────────────────────────

def chat(user_text, history=None):
    """
    Envia mensagem pro Groq com tools.
    Retorna dict: {"text": "...", "actions": [...]}
    """
    from routes import intents
    local = intents.match(user_text)
    if local:
        return local
        
    api_key = current_app.config.get("GROQ_API_KEY", "")
    if not api_key:
        return {"text": "Ops, minha IA não tá configurada.", "actions": []}

    client = Groq(api_key=api_key)
    preferred_model = current_app.config.get("GROQ_MODEL", "llama-3.3-70b-versatile")

    messages = [{"role": "system", "content": _build_system_prompt()}]
    if history:
        messages.extend(history[-12:])
    messages.append({"role": "user", "content": user_text})

    ui_actions = []

    def _call_with_tools():
        return _create_with_fallback(
            client, messages=messages, tools=TOOLS, tool_choice="auto",
            temperature=0.5, max_tokens=500, preferred_model=preferred_model,
        )

    def _call_without_tools():
        return _create_with_fallback(
            client, messages=messages,
            temperature=0.7, max_tokens=500, preferred_model=preferred_model,
        )

    def _parse_broken_tool_calls(raw_text):
        """Parser de recuperação: extrai tool calls do formato bugado do Llama."""
        calls = []
        pattern = r'<function\s*=?\s*(\w+)\s*[=>]?\s*(\{.*?\})\s*(?:</function>)?'
        for match in re.finditer(pattern, raw_text, re.DOTALL):
            name = match.group(1)
            try:
                args = json.loads(match.group(2))
                calls.append({"name": name, "args": args})
            except json.JSONDecodeError:
                continue
        return calls

    try:
        # ─── Primeira tentativa: com tools ────────────────────────────────────
        try:
            response, used_model = _call_with_tools()
            msg = response.choices[0].message
            tool_calls = msg.tool_calls or []

        except BadRequestError as e:
            err_str = str(e)
            if 'tool_use_failed' not in err_str:
                raise

            print('[NOVA AI] ⚠️ tool_use_failed — tentando recuperar tool calls...')
            match = re.search(r"'failed_generation':\s*['\"](.+?)['\"](?:,|\})", err_str, re.DOTALL)
            parsed_calls = []
            if match:
                broken_text = match.group(1)
                parsed_calls = _parse_broken_tool_calls(broken_text)

            if parsed_calls:
                print(f'[NOVA AI] ✅ Recuperou {len(parsed_calls)} tool call(s) do formato bugado')
                tool_results = []
                for call in parsed_calls:
                    print(f"[NOVA AI] 🔧 tool (recuperado): {call['name']}({call['args']})")
                    result = _run_tool(call['name'], call['args'], ui_actions)
                    tool_results.append({"name": call['name'], "result": result})

                context_msg = "Dados obtidos (responda ao usuário com base neles):\n"
                for tr in tool_results:
                    context_msg += f"- {tr['name']}: {tr['result']}\n"
                messages.append({"role": "system", "content": context_msg})

                final, _ = _call_without_tools()
                return {
                    "text": (final.choices[0].message.content or "").strip(),
                    "actions": ui_actions,
                }

            print('[NOVA AI] ⚠️ não recuperou tool calls — respondendo sem tools')
            response, used_model = _call_without_tools()
            msg = response.choices[0].message
            tool_calls = []

        # ─── Caminho normal (tool calls estruturadas) ─────────────────────────
        if not tool_calls:
            return {"text": (msg.content or "").strip(), "actions": ui_actions}

        messages.append({
            "role": "assistant",
            "content": msg.content,
            "tool_calls": [tc.model_dump() for tc in tool_calls],
        })

        for tool_call in tool_calls:
            name = tool_call.function.name
            try:
                args = json.loads(tool_call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            print(f"[NOVA AI] 🔧 tool: {name}({args})")
            result = _run_tool(name, args, ui_actions)
            messages.append({
                "role": "tool", "tool_call_id": tool_call.id, "content": result,
            })

        try:
            final, _ = _create_with_fallback(
                client, messages=messages,
                temperature=0.7, max_tokens=500, preferred_model=used_model,
            )
        except BadRequestError:
            final, _ = _call_without_tools()

        return {
            "text": (final.choices[0].message.content or "").strip(),
            "actions": ui_actions,
        }

    except RateLimitError as e:
        # Todos os modelos estouraram cota
        print(f"[NOVA AI] ❌ todos os modelos sem cota: {e}")
        # Tenta extrair tempo de espera da mensagem
        wait_msg = ""
        m = re.search(r"try again in ([\d.]+m[\d.]+s|[\d.]+s)", str(e))
        if m:
            wait_msg = f" Volta em uns {m.group(1)}."
        return {
            "text": f"Ih, estourei minha cota diária de IA.{wait_msg} Tenta de novo daqui a pouco.",
            "actions": [],
        }

    except Exception as e:
        print(f"[NOVA AI] chat error: {e}")
        import traceback; traceback.print_exc()
        return {"text": "Tive um problema pra pensar agora.", "actions": []}