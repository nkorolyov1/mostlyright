"""The file of models: what it may say, and what it refuses."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from knownanswer.registry import Chat, RegistryError, load_registry, parse_registry

GOOD = """
edition = "demo"

[limits.small]
per_minute = 12
per_day = 400
day = "America/Los_Angeles"

[[model]]
id = "google/some-model"
name = "Some Model"
where = "The free plan of an assistant."
cost = "free"
key = "GOOGLE_API_KEY"
limit = "small"

[model.generate]
max_tokens = 20000
temperature = 0

[[model]]
id = "openai/another-model"
cost = "paid"
key = "OPENAI_API_KEY"
connections = 4
enabled = false
price = { input = 0.1, output = 0.5 }
budget_usd = 2

[model.args]
service_tier = "default"
"""

FREE = '[[model]]\nid = "provider/model"\ncost = "free"\nkey = "SOME_KEY"\n'

OFFER = FREE + "[model.chat]\nchecked = 2026-12-21\n[[model.chat.offers]]\n"

CHAT = (
    FREE
    + """
[model.chat]
checked = 2026-12-21

[[model.chat.offers]]
app = "Some App"
plans = "Free plan"
source = "https://example.org/models"

[[model.chat.offers]]
app = "Another App"
source = "https://example.org/other"
"""
)


def test_a_file_is_read() -> None:
    registry = parse_registry(GOOD)
    assert registry.edition == "demo"
    assert registry.decline_option is True
    limit = registry.limits["small"]
    assert (limit.per_minute, limit.per_day, limit.day) == (12, 400, "America/Los_Angeles")
    first, second = registry.models
    assert (first.id, first.name, first.limit, first.connections) == (
        "google/some-model",
        "Some Model",
        "small",
        1,
    )
    assert first.enabled
    assert first.price is None
    assert first.budget_usd is None
    assert (second.name, second.enabled, second.connections) == ("openai/another-model", False, 4)
    assert second.price == (0.1, 0.5)
    assert second.budget_usd == 2.0
    assert registry.labels["google/some-model"] == {
        "name": "Some Model",
        "where": "The free plan of an assistant.",
        "cost": "free",
        "asks": {"max_tokens": 20000, "temperature": 0.0},
        "enabled": True,
    }
    # A model that is switched off says so: the pages expect no new run of it.
    assert registry.labels["openai/another-model"]["enabled"] is False


def test_settings_are_compared_as_inspect_records_them() -> None:
    first, second = parse_registry(GOOD).models
    # The whole number 0 of the file is the 0.0 of a log.
    assert first.settings == {"max_tokens": 20000, "temperature": 0.0}
    assert first.settings_key == '{"max_tokens": 20000, "temperature": 0.0}'
    assert second.settings == {"model_args": {"service_tier": "default"}}


def test_the_default_effort_of_a_model_is_read() -> None:
    text = FREE + 'default_effort = "Medium"\n[model.generate]\nreasoning_effort = "high"\n'
    [entry] = parse_registry(text).models
    assert entry.default_effort == "medium"
    assert entry.label["default_effort"] == "medium"
    # The label says with which settings the model is asked now: a run with others has ended.
    assert entry.label["asks"] == entry.settings == {"reasoning_effort": "high"}
    [plain] = parse_registry(FREE).models
    assert not plain.default_effort and "default_effort" not in plain.label
    assert plain.label["asks"] == {}
    for wrong in ("default_effort = 3\n", 'default_effort = " "\n'):
        with pytest.raises(RegistryError, match="default_effort must be a text"):
            parse_registry(FREE + wrong)


def test_defaults() -> None:
    registry = parse_registry("")
    assert (registry.edition, registry.models, registry.limits) == ("pilot", (), {})
    assert parse_registry("decline_option = false").decline_option is False
    simulated = parse_registry('[[model]]\nid = "mockllm/model"\ncost = "free"\n').models[0]
    assert simulated.simulated
    assert simulated.key is None


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("edition = ", "not valid TOML"),
        ('colour = "red"', "unknown setting 'colour'"),
        ("[limits.a]\nday = 'UTC'", "neither per_minute nor per_day"),
        ("[limits.a]\nper_day = 0", "per_day must be a whole number above 0"),
        ("[limits.a]\nper_day = 2.5", "per_day must be a whole number above 0"),
        ("[limits.a]\nper_minute = true", "per_minute must be a number above 0"),
        ("[limits.a]\nper_day = 5\nday = 'Mars/Olympus'", "not a known time zone"),
        ("[limits.a]\nper_day = 5\nper_hour = 1", "unknown setting 'per_hour'"),
        ("[[model]]\ncost = 'free'", "every model needs an id"),
        ("[[model]]\nid = 'model'\ncost = 'free'\nkey = 'K'", "must begin with the provider"),
        ("[[model]]\nid = 'p/m'\nkey = 'K'", "cost must be one of"),
        ("[[model]]\nid = 'p/m'\ncost = 'cheap'\nkey = 'K'", "cost must be one of"),
        ("[[model]]\nid = 'p/m'\ncost = 'free'", "key must name the environment variable"),
        (
            "[[model]]\nid = 'p/m'\ncost = 'free'\nkey = 'sk-abc-123'",
            "never the key itself",
        ),
        (FREE + "limit = 'absent'", "no limit named 'absent'"),
        (FREE + "colour = 'red'", "unknown setting 'colour'"),
        (FREE + "connections = 0", "connections must be a whole number above 0"),
        (FREE + "budget_usd = 3", "belong to paid models only"),
        (FREE + FREE, "listed twice"),
        (FREE + "[model.generate]\nmax_token = 5", "unknown setting 'max_token'"),
        (FREE + "[model.generate]\nmax_connections = 5", "write connections = N"),
        (FREE + "[model.generate]\nmax_tokens = 'many'", "generate is not valid"),
        (
            "[[model]]\nid = 'p/m'\ncost = 'paid'\nkey = 'K'\nbudget_usd = 1",
            "a paid model needs price and budget_usd",
        ),
        (
            "[[model]]\nid = 'p/m'\ncost = 'paid'\nkey = 'K'\nprice = { input = 1 }\nbudget_usd = 1",
            "price must give input and output",
        ),
        (
            "[[model]]\nid = 'p/m'\ncost = 'paid'\nkey = 'K'\n"
            "price = { input = 1, output = 2 }\nbudget_usd = -1",
            "budget_usd must be a number above 0",
        ),
        (
            "[[model]]\nid = 'openrouter/maker/model'\ncost = 'free'\nkey = 'K'",
            "the free variant ends in ':free'",
        ),
        (FREE + "chat = 'yes'", "chat must be a table"),
        (FREE + "[model.chat]\noffers = []", "chat.checked must be the day"),
        (FREE + "[model.chat]\nchecked = '2026-12-21'", "chat.checked must be the day"),
        (FREE + "[model.chat]\nchecked = 2026-12-21T10:00:00", "chat.checked must be the day"),
        (FREE + "[model.chat]\nchecked = 2999-01-01", "lies in the future"),
        (FREE + "[model.chat]\nchecked = 2026-12-21\nseen = true", "unknown setting 'seen'"),
        (
            FREE + "[model.chat]\nchecked = 2026-12-21\noffers = ['Some App']",
            "chat offers are written as",
        ),
        (OFFER + "source = 'https://example.org/'", "chat offer app must be a text"),
        (OFFER + "app = ' '\nsource = 'https://example.org/'", "chat offer app must be a text"),
        (OFFER + "app = 'A'", "chat offer source must be a text"),
        (OFFER + "app = 'A'\nsource = 'http://example.org/'", "must be an https address"),
        (OFFER + "app = 'A'\nsource = 'javascript:alert(1)'", "must be an https address"),
        (OFFER + "app = 'A'\nsource = 'https://example.org/a b'", "must be an https address"),
        (OFFER + "app = 'A'\nsource = 'https://'", "must be an https address"),
        (OFFER + "app = 'A'\nsource = 'https://[broken'", "must be an https address"),
        (
            OFFER + "app = 'A'\nplans = ''\nsource = 'https://example.org/'",
            "chat offer plans must be a text",
        ),
        (
            OFFER + "app = 'A'\nsource = 'https://example.org/'\nprice = 0",
            "unknown setting 'price'",
        ),
    ],
)
def test_what_is_refused(text: str, message: str) -> None:
    with pytest.raises(RegistryError, match=message):
        parse_registry(text)


def test_the_free_variant_of_openrouter_is_accepted() -> None:
    text = "[[model]]\nid = 'openrouter/maker/model:free'\ncost = 'free'\nkey = 'K'"
    assert parse_registry(text).models[0].cost == "free"


def test_a_file_that_is_missing(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="cannot read"):
        load_registry(tmp_path / "absent.toml")
    path = tmp_path / "models.toml"
    path.write_text(GOOD, encoding="utf-8")
    assert len(load_registry(path).models) == 2


def test_the_chat_apps_of_a_model_are_read() -> None:
    registry = parse_registry(CHAT)
    chat = registry.models[0].chat
    assert chat is not None
    assert chat.checked == date(2026, 12, 21)
    assert [(offer.app, offer.plans) for offer in chat.offers] == [
        ("Some App", "Free plan"),
        ("Another App", ""),
    ]
    assert registry.labels["provider/model"]["chat"] == {
        "checked": "2026-12-21",
        "offers": [
            {"app": "Some App", "plans": "Free plan", "source": "https://example.org/models"},
            {"app": "Another App", "plans": "", "source": "https://example.org/other"},
        ],
    }
    # A day without offers says that none was found on that day.
    none_found = parse_registry(FREE + "[model.chat]\nchecked = 2026-12-20\n").models[0]
    assert none_found.chat == Chat(checked=date(2026, 12, 20))
    assert none_found.label["chat"] == {"checked": "2026-12-20", "offers": []}
    assert "chat" not in parse_registry(FREE).labels["provider/model"]
