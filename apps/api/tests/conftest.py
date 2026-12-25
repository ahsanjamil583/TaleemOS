import asyncio
import sys

import pytest


@pytest.fixture
def anyio_backend():
    if sys.platform == "win32":
        return ("asyncio", {"loop_factory": asyncio.SelectorEventLoop})
    return "asyncio"
