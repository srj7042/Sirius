import secrets
from typing import Optional

import httpx


def verify_webhook_secret(header_secret: Optional[str], configured_secret: str) -> bool:
    """Verify Telegram's X-Telegram-Bot-Api-Secret-Token header in constant time."""
    if not configured_secret:
        return False
    if not header_secret:
        return False
    return secrets.compare_digest(header_secret, configured_secret)


async def send_telegram_message(bot_token: str, chat_id: str, text: str) -> bool:
    """Send a message via the official Telegram Bot API."""
    if not bot_token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            url,
            json={
                "chat_id": chat_id,
                "text": text[:4096],
                "disable_web_page_preview": True,
            },
        )
        return resp.status_code == 200


HELP_TEXT = (
    "SIRIUS — Personal Technology Intelligence Engine\n"
    "Stay Ahead. Build Smarter.\n\n"
    "Available commands:\n"
    "/start <token> — Link your SIRIUS dashboard account\n"
    "/briefing — Your personalized daily briefing\n"
    "/trending — Top trending technologies & stories\n"
    "/github — Trending GitHub repositories\n"
    "/projects — Active project alerts & stack matches\n"
    "/career — Verified internships, jobs & hackathons\n"
    "/search <query> — Search collected intelligence\n"
    "/save <n> — Bookmark item #n from your last briefing\n"
    "/feedback <n> up|down — Train your SIRIUS ranking\n"
    "/settings — View your notification schedule\n"
    "/help — Show this help message"
)
