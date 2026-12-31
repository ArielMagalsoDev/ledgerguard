from .config import settings

def llm_enabled() -> bool:
    return bool(settings().openai_api_key)