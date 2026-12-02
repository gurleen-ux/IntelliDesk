import json
import logging
import secrets

from app.core.config import settings

logger = logging.getLogger(__name__)


def _file():
    return settings.DOCUMENT_PATH.parent / "staff_signup_codes.json"


def _stored():
    try:
        return json.loads(_file().read_text())
    except (OSError, ValueError):
        return {}


def get_code(role: str) -> str:
    configured = settings.ADMIN_SIGNUP_CODE if role == "admin" else settings.AGENT_SIGNUP_CODE
    if configured:
        return configured
    data = _stored()
    if not data.get(role):
        data[role] = f"{role}-{secrets.token_hex(4)}"
        try:
            _file().parent.mkdir(parents=True, exist_ok=True)
            _file().write_text(json.dumps(data, indent=2))
        except OSError:
            logger.warning("could not save staff signup codes")
    return data[role]


def announce() -> None:
    lines = [
        "",
        "=" * 64,
        " Staff sign-up codes (needed to create an Agent or Admin account)",
        f"   Admin : {get_code('admin')}",
        f"   Agent : {get_code('agent')}",
        f" Saved in {_file()}. Set ADMIN_SIGNUP_CODE / AGENT_SIGNUP_CODE in .env to choose your own.",
        "=" * 64,
    ]
    print("\n".join(lines), flush=True)
