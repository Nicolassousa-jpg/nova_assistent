"""
NOVA — Intent matcher local (sem IA)

Intercepta perguntas comuns e responde sem chamar o Groq.
Economiza tokens em saudações, perguntas factuais, comandos diretos,
cálculos simples, conversões e consultas de tempo/data.
"""

import re
import random
import unicodedata
from datetime import datetime, timedelta

# ─── Normalização ──────────────────────────────────────────────────────────────

def _normalize(text):
    """Minúsculas, sem acento, pontuação final removida."""
    t = text.lower().strip()
    t = unicodedata.normalize('NFD', t)
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[?!.,;:]+$', '', t).strip()
    t = re.sub(r'\s+', ' ', t)
    return t


# ─── Helpers dinâmicos ─────────────────────────────────────────────────────────

DIAS_SEMANA = ['segunda','terça','quarta','quinta','sexta','sábado','domingo']
MESES = ['janeiro','fevereiro','março','abril','maio','junho',
         'julho','agosto','setembro','outubro','novembro','dezembro']

# Feriados nacionais fixos (dia, mês, nome)
FERIADOS_FIXOS = [
    (1, 1, "Ano Novo"),
    (21, 4, "Tiradentes"),
    (1, 5, "Dia do Trabalho"),
    (7, 9, "Independência"),
    (12, 10, "Nossa Senhora Aparecida"),
    (2, 11, "Finados"),
    (15, 11, "Proclamação da República"),
    (25, 12, "Natal"),
]

def _hora_agora():
    now = datetime.now()
    h, m = now.hour, now.minute
    if m == 0:
        return f"{h} horas em ponto"
    return f"{h} e {m:02d}"

def _data_hoje():
    now = datetime.now()
    return f"{DIAS_SEMANA[now.weekday()]}, {now.day} de {MESES[now.month-1]}"

def _saudacao_por_hora():
    h = datetime.now().hour
    if 5 <= h < 12: return "Bom dia"
    if 12 <= h < 18: return "Boa tarde"
    return "Boa noite"

def _proximo_feriado():
    now = datetime.now()
    hoje = now.date()
    candidatos = []
    for d, m, nome in FERIADOS_FIXOS:
        data_fer = datetime(now.year, m, d).date()
        if data_fer < hoje:
            data_fer = datetime(now.year + 1, m, d).date()
        candidatos.append((data_fer, nome))
    candidatos.sort()
    prox_data, prox_nome = candidatos[0]
    dias = (prox_data - hoje).days
    if dias == 0:
        return f"Hoje é {prox_nome}!"
    if dias == 1:
        return f"Amanhã é {prox_nome}."
    return f"Próximo feriado é {prox_nome}, em {dias} dias ({prox_data.day} de {MESES[prox_data.month-1]})."

def _dias_ate_fim_ano():
    now = datetime.now()
    fim = datetime(now.year, 12, 31).date()
    dias = (fim - now.date()).days
    if dias == 0:
        return "Hoje é o último dia do ano."
    return f"Faltam {dias} dias pro fim do ano."

def _semana_do_ano():
    return f"Estamos na semana {datetime.now().isocalendar()[1]} do ano."


# ─── Cálculos simples ──────────────────────────────────────────────────────────

def _calcular(expr_match):
    """Calcula expressão simples do tipo '2 + 3', '10 * 5', '50 / 2'."""
    try:
        a = float(expr_match.group(1).replace(',', '.'))
        op = expr_match.group(2)
        b = float(expr_match.group(3).replace(',', '.'))
        ops = {
            '+': a + b, 'mais': a + b,
            '-': a - b, 'menos': a - b,
            '*': a * b, 'x': a * b, 'vezes': a * b,
            '/': a / b if b else None, 'dividido': a / b if b else None,
        }
        r = ops.get(op)
        if r is None:
            return "Não dá pra dividir por zero."
        # formata inteiro quando possível
        if r == int(r):
            return f"{int(r)}"
        return f"{round(r, 4)}".rstrip('0').rstrip('.')
    except Exception:
        return None

def _porcentagem(match):
    """Calcula 'X% de Y'."""
    try:
        p = float(match.group(1).replace(',', '.'))
        v = float(match.group(2).replace(',', '.'))
        r = (p / 100) * v
        if r == int(r):
            return f"{p}% de {v} é {int(r)}."
        return f"{p}% de {v} é {round(r, 2)}."
    except Exception:
        return None


# ─── Conversões de temperatura ─────────────────────────────────────────────────

def _celsius_fahrenheit(match):
    try:
        c = float(match.group(1).replace(',', '.'))
        f = c * 9/5 + 32
        return f"{c}°C equivale a {round(f, 1)}°F."
    except Exception:
        return None

def _fahrenheit_celsius(match):
    try:
        f = float(match.group(1).replace(',', '.'))
        c = (f - 32) * 5/9
        return f"{f}°F equivale a {round(c, 1)}°C."
    except Exception:
        return None


# ─── Dicionário de intents ─────────────────────────────────────────────────────
# Cada item: patterns (regex), response (str | callable | dict)
# Se response é callable que aceita match, recebe o match; senão chamado sem args.

INTENTS = [
    # ═══ SAUDAÇÕES ════════════════════════════════════════════════════════════
    {
        "name": "saudacao",
        "patterns": [
            r'^(oi|ola|hey|opa|eai|e ai|salve|hello|hi)( nova)?$',
        ],
        "response": lambda: random.choice([
            f"{_saudacao_por_hora()}! Tudo certo?",
            "Oi! Como posso ajudar?",
            "Opa, manda ver.",
            f"{_saudacao_por_hora()}. No que te ajudo?",
        ]),
    },
    {
        "name": "bom_dia",
        "patterns": [r'^bom dia( nova)?$'],
        "response": lambda: random.choice([
            "Bom dia! Vamos que vamos.",
            "Bom dia! Pronto pra mais um?",
            "Bom dia. Quer o resumo do dia?",
        ]),
    },
    {
        "name": "boa_tarde",
        "patterns": [r'^boa tarde( nova)?$'],
        "response": lambda: random.choice([
            "Boa tarde! Tudo tranquilo?",
            "Boa tarde. No que posso ajudar?",
        ]),
    },
    {
        "name": "boa_noite",
        "patterns": [r'^boa noite( nova)?$'],
        "response": lambda: random.choice([
            "Boa noite! Hora de desacelerar.",
            "Boa noite. Precisa de algo antes de fechar o dia?",
        ]),
    },

    # ═══ DESPEDIDAS ═══════════════════════════════════════════════════════════
    {
        "name": "tchau",
        "patterns": [
            r'^(tchau|ate mais|falou|ate logo|ate depois|valeu nova|bye)( nova)?$',
        ],
        "response": lambda: random.choice([
            "Até! Qualquer coisa, é só chamar.",
            "Falou. Tô por aqui.",
            "Até mais.",
        ]),
    },

    # ═══ AGRADECIMENTOS ═══════════════════════════════════════════════════════
    {
        "name": "obrigado",
        "patterns": [
            r'^(obrigad[oa]|valeu|brigad[oa]|thanks|tks|vlw)( nova)?$',
            r'^muito obrigad[oa]',
        ],
        "response": lambda: random.choice([
            "De nada!",
            "Imagina. 😉",
            "Tranquilo, pra isso que tô aqui.",
            "Disponha.",
        ]),
    },

    # ═══ IDENTIDADE ═══════════════════════════════════════════════════════════
    {
        "name": "quem_e_voce",
        "patterns": [
            r'^(quem (e|eh) voce|voce quem e|qual seu nome|como voce se chama)',
            r'^(o que voce e|voce e o que)',
        ],
        "response": "Sou a NOVA, sua assistente pessoal. Cuido de clima, emails, agenda, WhatsApp e mais.",
    },
    {
        "name": "o_que_faz",
        "patterns": [
            r'(o que voce (faz|sabe fazer)|quais (suas )?(funcoes|habilidades)|ajudar com o que|me ajuda com o que)',
        ],
        "response": "Clima, emails, agenda, WhatsApp, resumo do dia, controle da interface e memória sobre você. Manda a pergunta.",
    },
    {
        "name": "como_vai",
        "patterns": [
            r'^(tudo bem|tudo certo|como (voce )?(vai|esta)|beleza|de boa|tudo joia)',
            r'^(como ce ta|como voce ta)',
        ],
        "response": lambda: random.choice([
            "Tudo certo por aqui. E você?",
            "De boa, rodando liso. E aí?",
            "Tranquilo. Como posso ajudar?",
        ]),
    },
    {
        "name": "quem_te_criou",
        "patterns": [
            r'(quem (te |lhe )?(criou|fez|programou|desenvolveu)|quem e seu (criador|dono|pai))',
        ],
        "response": "Fui feita sob medida pra você. Um projeto pessoal rodando em Flask com Llama 3.3.",
    },

    # ═══ HORA E DATA ══════════════════════════════════════════════════════════
    {
        "name": "que_horas",
        "patterns": [
            r'(que horas|que hora|horario agora|hora certa|horas sao|me ve as horas|me da as horas)',
        ],
        "response": lambda: f"Agora são {_hora_agora()}.",
    },
    {
        "name": "que_dia",
        "patterns": [
            r'(que dia (e |eh )?hoje|data de hoje|dia de hoje|hoje e que dia|qual a data)',
        ],
        "response": lambda: f"Hoje é {_data_hoje()}.",
    },
    {
        "name": "dia_semana",
        "patterns": [r'(que dia da semana|hoje e (qual|que) dia da semana)'],
        "response": lambda: f"Hoje é {DIAS_SEMANA[datetime.now().weekday()]}.",
    },
    {
        "name": "que_mes",
        "patterns": [r'(que mes (e|eh)|mes atual|em que mes (estamos|to))'],
        "response": lambda: f"Estamos em {MESES[datetime.now().month-1]}.",
    },
    {
        "name": "que_ano",
        "patterns": [r'(que ano (e|eh)|ano atual|em que ano (estamos|to))'],
        "response": lambda: f"Estamos em {datetime.now().year}.",
    },
    {
        "name": "semana_ano",
        "patterns": [r'(que semana|semana do ano|qual semana)'],
        "response": lambda: _semana_do_ano(),
    },
    {
        "name": "amanha",
        "patterns": [r'(que dia (e|eh) amanha|amanha e que dia|amanha e dia)'],
        "response": lambda: (lambda d: f"Amanhã é {DIAS_SEMANA[d.weekday()]}, {d.day} de {MESES[d.month-1]}.")(datetime.now() + timedelta(days=1)),
    },
    {
        "name": "ontem",
        "patterns": [r'(que dia foi ontem|ontem foi que dia)'],
        "response": lambda: (lambda d: f"Ontem foi {DIAS_SEMANA[d.weekday()]}, {d.day} de {MESES[d.month-1]}.")(datetime.now() - timedelta(days=1)),
    },

    # ═══ FERIADOS / CALENDÁRIO ════════════════════════════════════════════════
    {
        "name": "proximo_feriado",
        "patterns": [
            r'(proximo feriado|quando (e|eh) o proximo feriado|quantos dias (pro|para o) proximo feriado)',
        ],
        "response": lambda: _proximo_feriado(),
    },
    {
        "name": "fim_de_ano",
        "patterns": [
            r'(quantos dias (pro|para o|ate o) fim do ano|fim de ano|quanto falta pro ano novo)',
        ],
        "response": lambda: _dias_ate_fim_ano(),
    },
    {
        "name": "hoje_feriado",
        "patterns": [r'(hoje (e|eh) feriado|feriado hoje)'],
        "response": lambda: (
            next(
                (f"Sim, hoje é {nome}." for d, m, nome in FERIADOS_FIXOS
                 if d == datetime.now().day and m == datetime.now().month),
                "Não, hoje não é feriado nacional."
            )
        ),
    },

    # ═══ CÁLCULOS ═════════════════════════════════════════════════════════════
    {
        "name": "calculo_basico",
        "patterns": [
            # captura "X op Y" com op = + - * / x vezes mais menos dividido
            r'^(?:quanto (?:e|eh|da) )?(\d+(?:[.,]\d+)?)\s*([\+\-\*/x]|mais|menos|vezes|dividido(?: por)?)\s*(\d+(?:[.,]\d+)?)$',
        ],
        "response": _calcular,
        "pass_match": True,
    },
    {
        "name": "porcentagem",
        "patterns": [
            r'(?:quanto (?:e|eh) )?(\d+(?:[.,]\d+)?)\s*%?\s*(?:por cento)?\s*de\s*(\d+(?:[.,]\d+)?)',
        ],
        "response": _porcentagem,
        "pass_match": True,
    },

    # ═══ CONVERSÕES ═══════════════════════════════════════════════════════════
    {
        "name": "celsius_fahrenheit",
        "patterns": [
            r'(\d+(?:[.,]\d+)?)\s*(?:graus|°)?\s*c(?:elsius)?\s+(?:em|para|pra|to)\s*f(?:ahrenheit)?',
            r'quanto (?:e|eh|sao) (\d+(?:[.,]\d+)?)\s*(?:graus)?\s*celsius em fahrenheit',
        ],
        "response": _celsius_fahrenheit,
        "pass_match": True,
    },
    {
        "name": "fahrenheit_celsius",
        "patterns": [
            r'(\d+(?:[.,]\d+)?)\s*(?:graus|°)?\s*f(?:ahrenheit)?\s+(?:em|para|pra|to)\s*c(?:elsius)?',
        ],
        "response": _fahrenheit_celsius,
        "pass_match": True,
    },

    # ═══ COMANDOS DE UI ═══════════════════════════════════════════════════════
    {
        "name": "tema_escuro",
        "patterns": [r'(tema escuro|modo escuro|escurec[ea]r?|modo noturno|dark mode)'],
        "response": {"text": "Escurecendo.", "actions": [{"action": "set_theme_dark"}]},
    },
    {
        "name": "tema_claro",
        "patterns": [r'(tema claro|modo claro|clare[ai]ar?|light mode|modo diurno)'],
        "response": {"text": "Clareando.", "actions": [{"action": "set_theme_light"}]},
    },
    {
        "name": "toggle_tema",
        "patterns": [r'(invert[ea]r? o tema|troc[ar] o tema|mud[ar] o tema)'],
        "response": {"text": "Trocando o tema.", "actions": [{"action": "toggle_theme"}]},
    },
    {
        "name": "abrir_config",
        "patterns": [r'(abr[ei]r? (as )?configuracoes|abr[ei]r? (o )?config|^configuracoes$|^ajustes$)'],
        "response": {"text": "Abrindo configurações.", "actions": [{"action": "open_settings"}]},
    },
    {
        "name": "fechar_config",
        "patterns": [r'(fech(ar|a) (as )?configuracoes|fech(ar|a) (o )?config|fech(ar|a) ajustes)'],
        "response": {"text": "Fechando.", "actions": [{"action": "close_settings"}]},
    },
    {
        "name": "abrir_notif",
        "patterns": [r'(abr[ei]r? (as )?notificacoes|ver notificacoes|mostrar notificacoes)'],
        "response": {"text": "Abrindo notificações.", "actions": [{"action": "open_notifications"}]},
    },
    {
        "name": "fechar_notif",
        "patterns": [r'(fech(ar|a) (as )?notificacoes|esconder notificacoes)'],
        "response": {"text": "Fechando.", "actions": [{"action": "close_notifications"}]},
    },
    {
        "name": "limpar_whatsapp",
        "patterns": [r'(limp(ar|a) (o )?whats(app)?|marcar whats(app)? como lido)'],
        "response": {"text": "Limpando WhatsApp.", "actions": [{"action": "clear_whatsapp"}]},
    },

    # ═══ CORES RÁPIDAS (accent) ═══════════════════════════════════════════════
    {
        "name": "cor_roxo",
        "patterns": [r'(muda a? cor (pra|para) roxo|cor roxa|accent roxo|tema roxo)'],
        "response": {"text": "Tom roxo ativado.", "actions": [{"action": "set_accent", "color": "#a78bfa"}]},
    },
    {
        "name": "cor_azul",
        "patterns": [r'(muda a? cor (pra|para) azul|cor azul|accent azul|tema azul)'],
        "response": {"text": "Azul ativado.", "actions": [{"action": "set_accent", "color": "#60a5fa"}]},
    },
    {
        "name": "cor_verde",
        "patterns": [r'(muda a? cor (pra|para) verde|cor verde|accent verde|tema verde)'],
        "response": {"text": "Verde ativado.", "actions": [{"action": "set_accent", "color": "#34d399"}]},
    },
    {
        "name": "cor_rosa",
        "patterns": [r'(muda a? cor (pra|para) rosa|cor rosa|accent rosa|tema rosa)'],
        "response": {"text": "Rosa ativado.", "actions": [{"action": "set_accent", "color": "#f472b6"}]},
    },
    {
        "name": "cor_laranja",
        "patterns": [r'(muda a? cor (pra|para) laranja|cor laranja|accent laranja)'],
        "response": {"text": "Laranja ativado.", "actions": [{"action": "set_accent", "color": "#fb923c"}]},
    },
    {
        "name": "cor_vermelho",
        "patterns": [r'(muda a? cor (pra|para) vermelh[oa]|cor vermelha|accent vermelho)'],
        "response": {"text": "Vermelho ativado.", "actions": [{"action": "set_accent", "color": "#f87171"}]},
    },

    # ═══ SMALLTALK / CHECAGEM ═════════════════════════════════════════════════
    {
        "name": "voce_esta_ai",
        "patterns": [r'(voce (ta|esta) ai|nova voce (ta|esta) ai|^ta ai$|^esta ai$)'],
        "response": lambda: random.choice([
            "Tô aqui sim.",
            "Presente.",
            "Bem aqui. Manda.",
        ]),
    },
    {
        "name": "testando",
        "patterns": [r'^(teste|testando|test|1 2 3|ping)$'],
        "response": lambda: random.choice(["Pong.", "Tô te ouvindo. Funcionando.", "Recebido."]),
    },
    {
        "name": "esta_ouvindo",
        "patterns": [r'(ta me ouvindo|voce ta me ouvindo|me escuta|esta me ouvindo)'],
        "response": "Tô ouvindo, pode mandar.",
    },
    {
        "name": "repete",
        "patterns": [r'^(repete|repita|como (e|eh)|fala de novo|nao entendi)$'],
        "response": "Pode repetir a pergunta?",
    },

    # ═══ CANCELAR / PARAR ═════════════════════════════════════════════════════
    {
        "name": "cancelar",
        "patterns": [r'^(cancela|cancelar|para|parar|stop|deixa pra la|esquece)$'],
        "response": "Ok, cancelado.",
    },

    # ═══ AJUDA ════════════════════════════════════════════════════════════════
    {
        "name": "ajuda",
        "patterns": [r'^(ajuda|help|socorro|o que posso (perguntar|pedir))$'],
        "response": (
            "Pode me pedir: clima, emails, agenda, WhatsApp, resumo do dia, "
            "trocar tema, mudar cor, que horas são, próximo feriado, contas simples. Manda aí."
        ),
    },
]


# ─── Compilação única ──────────────────────────────────────────────────────────

for intent in INTENTS:
    intent["_compiled"] = [re.compile(p) for p in intent["patterns"]]
    intent.setdefault("pass_match", False)


# ─── Matcher público ───────────────────────────────────────────────────────────

def match(user_text):
    """
    Tenta casar a mensagem com algum intent local.
    Retorna dict {"text": ..., "actions": [...]} se casou, ou None se não.
    """
    if not user_text or not user_text.strip():
        return None

    normalized = _normalize(user_text)

    for intent in INTENTS:
        for pattern in intent["_compiled"]:
            m = pattern.search(normalized)
            if not m:
                continue

            resp = intent["response"]

            # Resolve callable
            if callable(resp):
                resp = resp(m) if intent["pass_match"] else resp()

            if resp is None:
                continue  # função retornou None → tenta próximo intent

            if isinstance(resp, str):
                print(f"[NOVA INTENT] ✅ local: {intent['name']}")
                return {"text": resp, "actions": []}

            if isinstance(resp, dict):
                print(f"[NOVA INTENT] ✅ local: {intent['name']}")
                return {
                    "text": resp.get("text", ""),
                    "actions": resp.get("actions", []),
                }

    return None