from hmac import compare_digest
import json

from fastapi import HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from campusmatch.db.core import epoch

from .store import receive

WEBHOOK_PATH = "/v1/telegram/webhook"


def install_webhook(app, engine, config):
    if config.mode != "webhook":
        return

    @app.post(WEBHOOK_PATH, include_in_schema=False)
    async def telegram_webhook(request: Request):
        provided = request.headers.get("x-telegram-bot-api-secret-token", "")
        if not compare_digest(provided.encode(), config.secret.encode()):
            raise HTTPException(403, "Invalid webhook secret")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 64 * 1024:
                raise HTTPException(413, "Webhook request too large")
            body.extend(chunk)
        try:
            update = json.loads(body)
        except (ValueError, RecursionError):
            raise HTTPException(400, "Malformed Telegram update") from None
        await run_in_threadpool(receive, engine, config, update, epoch())
        return Response(status_code=200)
