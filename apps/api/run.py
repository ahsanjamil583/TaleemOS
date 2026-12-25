"""Canonical API entrypoint ensuring Windows uses SelectorEventLoop for psycopg async."""

import asyncio
import sys

import uvicorn

from app.core.config import get_settings

if __name__ == "__main__":
    settings = get_settings()
    config = uvicorn.Config("app.main:app", host=settings.api_host, port=settings.api_port)
    server = uvicorn.Server(config)
    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(server.serve())
