"""Groq and NVIDIA readers against a local stand-in server; nothing leaves this machine."""

import dataclasses

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.modules.imports import ocr_engine
from tests.claude_stub import ClaudeStub, page, record

ALI = record(admission_no="R-1", student_name="احمد علی", roll_no="12")


def settings(**values) -> Settings:
    return Settings(
        _env_file=None,
        app_secret_key="test-secret-key-long-enough",
        database_url="postgresql+psycopg://x:x@localhost/x",
        **{"groq_api_key": None, "nvidia_api_key": None, "anthropic_api_key": None, **values},
    )


@pytest.fixture
def stub(monkeypatch):
    server = ClaudeStub()
    for name in ("groq", "nvidia"):
        monkeypatch.setitem(
            ocr_engine.PROVIDERS,
            name,
            dataclasses.replace(ocr_engine.PROVIDERS[name], base_url=server.url),
        )
    yield server
    server.close()


GROQ = {"groq_api_key": "test-groq"}
NVIDIA = {"nvidia_api_key": "test-nvidia", "ocr_provider": "nvidia"}


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("config", "model", "option"),
    [
        (GROQ, "qwen/qwen3.8-27b", ("reasoning_effort", "none")),
        (
            NVIDIA,
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
            ("chat_template_kwargs", {"enable_thinking": False}),
        ),
    ],
)
async def test_reads_a_page(stub, config, model, option) -> None:
    stub.replies = [page(ALI)]
    result, used = await ocr_engine.read_page(settings(**config), b"picture", "image/jpeg")
    assert (used, result.records[0].student_name) == (model, "احمد علی")
    sent = stub.requests[0]
    headers = {name.lower(): value for name, value in sent["headers"].items()}
    assert headers["authorization"].startswith("Bearer test-")
    body = sent["body"]
    assert (body["model"], body[option[0]]) == (model, option[1])
    assert body["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert body["temperature"] == 0
    schema = body["response_format"]["json_schema"]
    assert schema["strict"] is True
    for part in (schema["schema"], *schema["schema"]["$defs"].values()):
        assert part["additionalProperties"] is False
        assert set(part["required"]) == set(part["properties"])


@pytest.mark.anyio
async def test_small_plan_gets_a_smaller_request(stub) -> None:
    stub.replies = [{"error": 413, "message": "Request too large"}, page(ALI)]
    await ocr_engine.read_page(settings(**GROQ), b"x", "image/jpeg")
    assert [r["body"]["max_tokens"] for r in stub.requests] == [16_000, 4_500]


@pytest.mark.anyio
async def test_free_plan_size_refusals_step_down(stub) -> None:
    refused = {"error": 429, "message": "Request too large for model: Limit 1000"}
    # The SDK sends each refused size three times before giving up on it.
    stub.replies = [refused] * 6 + [page(ALI)]
    result, _ = await ocr_engine.read_page(settings(**GROQ), b"x", "image/jpeg")
    assert result.records[0].roll_no == "12"
    assert stub.requests[-1]["body"]["max_tokens"] == 1_000
    stub.requests.clear()
    stub.replies = [refused] * 6 + [{"text": "{", "stop": "length"}]
    with pytest.raises(ocr_engine.PageError, match="about 10 students"):
        await ocr_engine.read_page(settings(**GROQ), b"x", "image/jpeg")


@pytest.mark.anyio
async def test_real_usage_limit_does_not_shrink_the_request(stub) -> None:
    stub.replies = [{"error": 429, "message": "Rate limit reached"}]
    with pytest.raises(ocr_engine.PageError, match="usage limit"):
        await ocr_engine.read_page(settings(**GROQ), b"x", "image/jpeg")
    assert {r["body"]["max_tokens"] for r in stub.requests} == {16_000}


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("reply", "text"),
    [
        ({"error": 401, "message": "bad"}, "Check GROQ_API_KEY"),
        ({"error": 404, "message": "gone"}, "Set OCR_MODEL"),
        ({"error": 503, "message": "down"}, "problem on its side right now"),
        ({"text": '{"year": "Y', "stop": "length"}, "two photos"),
        ({"text": '{"year": "Y'}, "incomplete"),
        (page(record(admission_no="R-1", student_name="Ali", roll_no="}, {")), "incomplete"),
    ],
)
async def test_failures_are_explained(stub, reply, text) -> None:
    stub.replies = [reply]
    with pytest.raises(ocr_engine.PageError, match=text):
        await ocr_engine.read_page(settings(**GROQ), b"x", "image/jpeg")


def test_nvidia_is_used_only_when_named() -> None:
    both = {"groq_api_key": "g", "nvidia_api_key": "n"}
    assert ocr_engine.chosen_provider(settings(**both)) == "groq"
    assert ocr_engine.chosen_provider(settings(nvidia_api_key="n")) is None
    assert "OCR_PROVIDER=nvidia" in ocr_engine.setup_notice(settings(nvidia_api_key="n"))
    named = settings(**both, ocr_provider="nvidia")
    assert ocr_engine.chosen_provider(named) == "nvidia"
    assert "TEST PAGES ONLY" in ocr_engine.setup_notice(named)
    missing = settings(groq_api_key="g", ocr_provider="nvidia")
    assert ocr_engine.chosen_provider(missing) is None
    assert "NVIDIA_API_KEY is missing" in ocr_engine.setup_notice(missing)
    assert ocr_engine.chosen_provider(settings(groq_api_key="your-groq-api-key", ocr_provider="")) is None
    with pytest.raises(ValidationError):
        settings(ocr_provider="other")
