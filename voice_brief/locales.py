"""Small, explicit locale catalog for spoken system messages."""

from typing import Optional

CATALOG = {
    "en": {
        "voice_off": "Voice off.", "voice_on": "Voice on.", "status": "Voice {state}. Last brief: {last}.",
        "on": "on", "off": "off", "available": "available", "none": "none",
        "permission": "The coding agent needs your approval.", "answer": "The coding agent needs your answer.",
        "attention": "The coding agent needs your attention.", "idle": "{name}The coding agent is waiting for you.",
        "test": "Voice test working.",
    },
    "pt-BR": {
        "voice_off": "Voz desligada.", "voice_on": "Voz ligada.", "status": "Voz {state}. Último brief: {last}.",
        "on": "ligada", "off": "desligada", "available": "disponível", "none": "nenhum",
        "permission": "O agente de código precisa da sua aprovação.", "answer": "O agente de código precisa da sua resposta.",
        "attention": "O agente de código precisa da sua atenção.", "idle": "{name}O agente de código está esperando você.",
        "test": "Teste de voz funcionando.",
    },
}


def resolve_locale(value: Optional[str], default: str = "en") -> str:
    value = (value or default).strip().lower()
    if value.startswith("pt"):
        return "pt-BR"
    return "en"


def message(locale: str, key: str, **kwargs: str) -> str:
    return CATALOG[resolve_locale(locale)].get(key, key).format(**kwargs)
