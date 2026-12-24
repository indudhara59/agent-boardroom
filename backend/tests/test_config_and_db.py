import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.config import Settings
from app.db import connect_args_for, normalize_database_url
from app.llm.factory import build_models, parse_chain


def test_production_requires_a_long_access_code() -> None:
    with pytest.raises(ValidationError, match="ACCESS_CODE"):
        Settings(environment="production")
    with pytest.raises(ValidationError, match="ACCESS_CODE"):
        Settings(environment="production", access_code=SecretStr("short"))
    Settings(environment="production", access_code=SecretStr("long-enough-code"))


def test_empty_environment_values_count_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    assert Settings().gemini_api_key is None


def test_hosted_database_url_is_converted_for_asyncpg() -> None:
    url = normalize_database_url(
        "postgresql://user:p%40ss@ep-x-pooler.eu.neon.tech/db?sslmode=require&channel_binding=require"
    )
    assert url.drivername == "postgresql+asyncpg"
    assert dict(url.query) == {"ssl": "require"}
    assert url.password == "p@ss"
    assert connect_args_for(url)["statement_cache_size"] == 0


def test_direct_database_keeps_statement_cache() -> None:
    assert connect_args_for(normalize_database_url("postgres://u:p@localhost/db")) == {}


def test_other_databases_are_refused() -> None:
    with pytest.raises(ValueError, match="PostgreSQL"):
        normalize_database_url("sqlite:///file.db")


def test_chain_keeps_order_and_slashes_in_model_names() -> None:
    assert parse_chain("groq:openai/gpt-oss-120b, gemini:model-a,") == [
        ("groq", "openai/gpt-oss-120b"),
        ("gemini", "model-a"),
    ]


@pytest.mark.parametrize("chain", ["gemini", "gemini:", "unknown:model"])
def test_invalid_chain_is_refused(chain: str) -> None:
    with pytest.raises(ValueError, match="LLM_CHAIN"):
        parse_chain(chain)


async def test_only_providers_with_a_key_are_used() -> None:
    async with httpx.AsyncClient() as http_client:
        with_key = build_models(Settings(groq_api_key=SecretStr("key")), http_client)
        without_key = build_models(Settings(), http_client)
        production = build_models(
            Settings(environment="production", access_code=SecretStr("long-enough-code")),
            http_client,
        )
    assert [m.provider for m in with_key] == ["groq"]
    assert [m.provider for m in without_key] == ["mock"]
    assert production == []
