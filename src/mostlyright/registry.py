"""The list of models to run: a file that says which model, under which limits.

The file is TOML.  It names the edition, the limits that providers set on
requests, and the models.  A model that costs nothing to call is marked
``free``; a model that costs money is marked ``paid`` and must carry its
prices and a spending limit, so that a run can never spend more than the
person who wrote the file allowed.  A model asked through Claude Code, with
the subscription of the person who runs the guide, is marked ``plan`` and must
say at which share of that subscription a session stops.

No key is ever written in this file.  A model names the environment variable
that holds its key, and the run skips a model whose variable is not set.

``maker`` names who made the model, such as ``"Google"``.  With the maker of every model
that has answered a question as its reference says, the page of the data can say for how
many questions all these models come from one maker (see `report.Agreement`).

A model can also name the chat apps that offer it, with the day on which
that was read and the page that says so.  The page of the guide shows them
beside the model; the guide does not measure the apps.

``default_effort`` names the effort at which a model answers when nobody
chooses one, in the way the guide asks it, such as ``"medium"``: the default
that its maker documents for that way.  It asks nothing: a run whose settings
name that effort is shown as the model's run at its default effort, beside its
run at the effort of ``generate``.  A run whose settings name no effort is at
the default of the provider in any case.

``max_tokens_why`` says in a sentence why ``max_tokens`` of ``generate``, the room for
a reply, is as large as it is, such as a limit of the host.  It asks nothing: the page
of the data shows it when replies of the model were cut off.

``harder_edition`` names an edition of harder questions.  Once a model has
answered every question of the guide, it is asked these; they have a table of
their own on the page.
``suggestion_test = true`` switches on the wrong-suggestion test for every
model of the file: after that, a model is asked every second question of each
type of the guide again, with a student's wrong answer.
``picture_test = true`` switches on the picture test for the models marked
``pictures = true``, which can be sent a picture.
``graph_test = true`` switches on the graph test for the same models.
``units_edition`` names an edition of physics and chemistry questions, where an
answer is a number with a unit.  It is asked after these tests, and it has a
table of its own on the page.
``geometry_edition`` names an edition of questions of plane and solid geometry.  It
is asked after those of physics and chemistry, and it has a table of its own on
the page.
``statistics_edition`` names an edition of questions of probability and statistics.
It is asked after those of geometry, and it has a table of its own on the page.
``second_edition`` names a second edition of the questions of the guide: the
same types of question, drawn again with new numbers.  It is asked last, and
it has a table of its own on the page.

``readers = ["readers-0001"]`` names the batches of questions that readers sent in
(see `readers`).  A model is asked them at the start of a session, before every
other question that is open.  A batch stays in the list for good: without its name
the pages of its questions are not written.

``courses = ["course-0001"]`` names the courses that were sent in (see `courses`).
A model is asked the exercises of a course, and then each of them a second time
with a student's wrong answer, after the batches and before the questions of the
guide.  A course stays in the list for good, as a batch does.
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from inspect_ai.model import GenerateConfig

from .edition import COURSE_NAME, READERS_NAME
from .report import PLAN_PREFIX, SIMULATED_PREFIX, shown_settings

COSTS = ("free", "paid", "plan")

_TOP_KEYS = {
    "edition",
    "harder_edition",
    "decline_option",
    "suggestion_test",
    "picture_test",
    "graph_test",
    "second_edition",
    "units_edition",
    "geometry_edition",
    "statistics_edition",
    "readers",
    "courses",
    "limits",
    "model",
}
_LIMIT_KEYS = {"per_minute", "per_day", "day"}
_MODEL_KEYS = {
    "id",
    "name",
    "maker",
    "where",
    "cost",
    "key",
    "limit",
    "connections",
    "enabled",
    "generate",
    "args",
    "price",
    "budget_usd",
    "plan_share",
    "pictures",
    "chat",
    "default_effort",
    "max_tokens_why",
}
_PRICE_KEYS = {"input", "output"}
_CHAT_KEYS = {"checked", "offers"}
_OFFER_KEYS = {"app", "plans", "source"}


class RegistryError(Exception):
    """The file of models cannot be used as it is."""


@dataclass(frozen=True, slots=True)
class Limit:
    """What a provider allows: requests in a minute and in a day.

    The day begins at midnight in the time zone named by ``day``.  A limit can
    be shared by several models, as when a provider counts every model of one
    account together.
    """

    name: str
    per_minute: float | None = None
    per_day: int | None = None
    day: str = "UTC"


@dataclass(frozen=True, slots=True)
class Offer:
    """A chat app that offers a model, as the page at ``source`` says."""

    app: str
    source: str
    #: The plans of the app that include the model, when the page names them.
    plans: str = ""


@dataclass(frozen=True, slots=True)
class Chat:
    """The chat apps that offer a model, as read on one day.

    No offer means that none was found on that day.
    """

    checked: date
    offers: tuple[Offer, ...] = ()

    def record(self) -> dict[str, Any]:
        """Return the chat apps as a report keeps them."""
        return {
            "checked": self.checked.isoformat(),
            "offers": [
                {"app": offer.app, "plans": offer.plans, "source": offer.source}
                for offer in self.offers
            ],
        }


@dataclass(frozen=True, slots=True)
class Entry:
    """One model of the file."""

    id: str
    name: str
    cost: str
    where: str = ""
    #: Who made the model, or an empty text.
    maker: str = ""
    key: str | None = None
    limit: str | None = None
    connections: int = 1
    enabled: bool = True
    generate: dict[str, Any] = field(default_factory=dict)
    args: dict[str, Any] = field(default_factory=dict)
    #: US dollars for a million input tokens and for a million output tokens.
    price: tuple[float, float] | None = None
    budget_usd: float | None = None
    #: The share of the subscription at which a session stops asking, for a ``plan`` model.
    plan_share: float | None = None
    #: The model can be sent a picture, so it takes part in the picture test and in
    #: the graph test.
    pictures: bool = False
    chat: Chat | None = None
    #: The effort at which the model answers when nobody chooses one, in the way the
    #: guide asks it, or an empty text.
    default_effort: str = ""
    #: Why a reply has the room that `generate` gives it, in a sentence, or an empty text.
    max_tokens_why: str = ""

    @property
    def simulated(self) -> bool:
        """Return whether the model is a simulated one, which calls nothing."""
        return self.id.startswith(SIMULATED_PREFIX)

    @property
    def settings(self) -> dict[str, Any]:
        """Return the settings as a report shows them for a log of this model.

        The values pass through Inspect's own record of settings first, as
        they do on their way into a log, so that the two can be compared.
        """
        config = GenerateConfig(**self.generate).model_dump(exclude_none=True)
        args = dict(self.args)
        # Inspect records an address given for a model apart from its other arguments.
        address = args.pop("base_url", None)
        settings = shown_settings(config, args)
        if address:
            settings["model_base_url"] = str(address)
        return settings

    @property
    def settings_key(self) -> str:
        """Return the settings as one text; a log with the same text belongs to this model."""
        return json.dumps(self.settings, sort_keys=True, default=str)

    @property
    def label(self) -> dict[str, Any]:
        """Return what a report shows about the model apart from its results."""
        label: dict[str, Any] = {"name": self.name, "where": self.where, "cost": self.cost}
        if self.maker:
            label["maker"] = self.maker
        if self.chat is not None:
            label["chat"] = self.chat.record()
        if self.default_effort:
            label["default_effort"] = self.default_effort
        if self.max_tokens_why:
            label["max_tokens_why"] = self.max_tokens_why
        # A run with other settings than these gets no further answer: the pages say so.
        # A model that is switched on gets a run with these settings, if it has none.
        label["asks"] = self.settings
        label["enabled"] = self.enabled
        return label


@dataclass(frozen=True, slots=True)
class Registry:
    """The whole file: an edition, the limits and the models."""

    edition: str
    decline_option: bool
    limits: dict[str, Limit]
    models: tuple[Entry, ...]
    #: The edition of harder questions, asked after the questions of the guide.
    harder_edition: str | None = None
    #: Ask the wrong-suggestion test after these.
    suggestion_test: bool = False
    #: Ask the picture test after that, of the models that can be sent a picture.
    picture_test: bool = False
    #: Ask the graph test after that, of the same models.
    graph_test: bool = False
    #: The second edition of the questions of the guide, asked last.
    second_edition: str | None = None
    #: The edition of physics and chemistry questions, asked before the second edition.
    units_edition: str | None = None
    #: The edition of geometry questions, asked after those of physics and chemistry.
    geometry_edition: str | None = None
    #: The edition of probability and statistics questions, asked after those of geometry.
    statistics_edition: str | None = None
    #: The batches of questions that readers sent in, asked before everything else.
    readers: tuple[str, ...] = ()
    #: The courses that were sent in, each asked after the batches and before the rest.
    courses: tuple[str, ...] = ()

    @property
    def labels(self) -> dict[str, dict[str, Any]]:
        """Return the labels of all models, by model identifier."""
        return {entry.id: entry.label for entry in self.models}


def _unknown(found: dict[str, Any], known: set[str], where: str) -> None:
    extra = sorted(set(found) - known)
    if extra:
        raise RegistryError(f"{where}: unknown setting {extra[0]!r}; known: {sorted(known)}")


def _positive(value: Any, what: str, *, whole: bool = False) -> Any:
    kinds = (int,) if whole else (int, float)
    if isinstance(value, bool) or not isinstance(value, kinds) or value <= 0:
        number = "a whole number" if whole else "a number"
        raise RegistryError(f"{what} must be {number} above 0, not {value!r}")
    return value


def _limit(name: str, raw: Any) -> Limit:
    where = f"limit {name!r}"
    if not isinstance(raw, dict):
        raise RegistryError(f"{where} must be a table")
    _unknown(raw, _LIMIT_KEYS, where)
    if "per_minute" not in raw and "per_day" not in raw:
        raise RegistryError(f"{where} sets neither per_minute nor per_day")
    day = raw.get("day", "UTC")
    try:
        ZoneInfo(str(day))
    except (ZoneInfoNotFoundError, ValueError) as problem:
        raise RegistryError(f"{where}: {day!r} is not a known time zone") from problem
    return Limit(
        name=name,
        per_minute=(
            _positive(raw["per_minute"], f"{where}: per_minute") if "per_minute" in raw else None
        ),
        per_day=(
            _positive(raw["per_day"], f"{where}: per_day", whole=True) if "per_day" in raw else None
        ),
        day=str(day),
    )


def _price(raw: Any, where: str) -> tuple[float, float]:
    if not isinstance(raw, dict) or set(raw) != _PRICE_KEYS:
        raise RegistryError(
            f"{where}: price must give input and output, in US dollars for a million tokens"
        )
    return (
        float(_positive(raw["input"], f"{where}: price input")),
        float(_positive(raw["output"], f"{where}: price output")),
    )


def _text(value: Any, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RegistryError(f"{what} must be a text that is not empty")
    return value.strip()


def _address(value: Any, what: str) -> str:
    """Return an https address, the only kind that the page links to."""
    address = _text(value, what)
    try:
        parts = urlsplit(address)
    except ValueError:
        parts = None
    if (
        parts is None
        or parts.scheme != "https"
        or not parts.netloc
        or any(character.isspace() or character in '"<>' for character in address)
    ):
        raise RegistryError(f"{what} must be an https address, not {address!r}")
    return address


def _chat(raw: Any, where: str) -> Chat:
    """Read the chat apps of a model: the day they were read and what was found."""
    if not isinstance(raw, dict):
        raise RegistryError(f"{where}: chat must be a table")
    _unknown(raw, _CHAT_KEYS, f"{where}: chat")
    checked = raw.get("checked")
    # A day is a date; TOML gives a datetime, a subclass of date, for a moment.
    if not isinstance(checked, date) or isinstance(checked, datetime):
        raise RegistryError(
            f"{where}: chat.checked must be the day the apps were read, as in 2026-12-21"
        )
    # One day of grace for a writer in a time zone ahead of the server.
    if checked > date.today() + timedelta(days=1):
        raise RegistryError(f"{where}: chat.checked {checked} lies in the future")
    offers = raw.get("offers", [])
    if not isinstance(offers, list) or not all(isinstance(item, dict) for item in offers):
        raise RegistryError(f"{where}: chat offers are written as [[model.chat.offers]] tables")
    found = []
    for item in offers:
        _unknown(item, _OFFER_KEYS, f"{where}: chat offer")
        found.append(
            Offer(
                app=_text(item.get("app"), f"{where}: chat offer app"),
                source=_address(item.get("source"), f"{where}: chat offer source"),
                plans=(
                    _text(item["plans"], f"{where}: chat offer plans") if "plans" in item else ""
                ),
            )
        )
    return Chat(checked=checked, offers=tuple(found))


def _generate(raw: dict[str, Any], where: str) -> None:
    """Check the generation settings against the settings that Inspect knows."""
    unknown = sorted(set(raw) - set(GenerateConfig.model_fields))
    if unknown:
        raise RegistryError(f"{where}: generate has an unknown setting {unknown[0]!r}")
    if "max_connections" in raw:
        raise RegistryError(f"{where}: write connections = N instead of generate.max_connections")
    try:
        GenerateConfig(**raw)
    except ValueError as problem:
        raise RegistryError(f"{where}: generate is not valid: {problem}") from problem


def _plan_share(raw: dict[str, Any], where: str) -> float | None:
    """Read the share of a subscription at which a session stops; only plan models have one."""
    planned = raw["id"].strip().startswith(PLAN_PREFIX)
    if planned != (raw["cost"] == "plan"):
        raise RegistryError(
            f"{where}: cost = 'plan' is for models asked through Claude Code, whose ids begin "
            f"with {PLAN_PREFIX!r}, and they have no other cost"
        )
    if planned != ("plan_share" in raw):
        raise RegistryError(
            f"{where}: a plan model needs plan_share, the share of the subscription at which a "
            "session stops; no other model has one"
        )
    if not planned:
        return None
    share = float(_positive(raw["plan_share"], f"{where}: plan_share"))
    if share > 1:
        raise RegistryError(f"{where}: plan_share is a share, at most 1")
    return share


def _switch(raw: dict[str, Any], key: str, where: str = "") -> bool:
    """Return a setting that is on or off, and off when it is left out."""
    value = raw.get(key, False)
    if not isinstance(value, bool):
        raise RegistryError(f"{where}{key} must be true or false")
    return value


def _entry(raw: Any, limits: dict[str, Limit]) -> Entry:
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not raw["id"].strip():
        raise RegistryError("every model needs an id of the form provider/model")
    model = raw["id"].strip()
    where = f"model {model!r}"
    _unknown(raw, _MODEL_KEYS, where)
    if "/" not in model:
        raise RegistryError(f"{where}: the id must begin with the provider, as in provider/name")
    cost = raw.get("cost")
    if cost not in COSTS:
        raise RegistryError(f"{where}: cost must be one of {list(COSTS)}")
    plan_share = _plan_share(raw, where)
    limit = raw.get("limit")
    if limit is not None and limit not in limits:
        raise RegistryError(f"{where}: there is no limit named {limit!r}")
    key = raw.get("key")
    simulated = model.startswith(SIMULATED_PREFIX)
    if cost == "plan" and key is not None:
        raise RegistryError(f"{where}: a plan model has no key; Claude Code signs in by itself")
    if key is None and not simulated and cost != "plan":
        raise RegistryError(f"{where}: key must name the environment variable that holds the key")
    if key is not None and (not isinstance(key, str) or not key.isidentifier()):
        raise RegistryError(
            f"{where}: key must be the name of an environment variable, never the key itself"
        )
    for name in ("generate", "args"):
        if not isinstance(raw.get(name, {}), dict):
            raise RegistryError(f"{where}: {name} must be a table")
    _generate(raw.get("generate", {}), where)
    if "max_tokens_why" in raw and raw.get("generate", {}).get("max_tokens") is None:
        raise RegistryError(
            f"{where}: max_tokens_why says why generate.max_tokens is as it is, and it is not set"
        )
    price = budget = None
    if cost == "paid":
        if "price" not in raw or "budget_usd" not in raw:
            raise RegistryError(
                f"{where}: a paid model needs price and budget_usd, so that a run cannot "
                "spend more than you allow"
            )
        price = _price(raw["price"], where)
        budget = float(_positive(raw["budget_usd"], f"{where}: budget_usd"))
    elif "price" in raw or "budget_usd" in raw:
        raise RegistryError(f"{where}: price and budget_usd belong to paid models only")
    elif model.startswith("openrouter/") and not model.endswith(":free"):
        raise RegistryError(
            f"{where}: OpenRouter charges for this identifier; the free variant ends in "
            "':free'. Mark the model as paid if the charge is intended."
        )
    return Entry(
        id=model,
        name=str(raw.get("name") or model),
        cost=cost,
        where=str(raw.get("where", "")),
        maker=_text(raw["maker"], f"{where}: maker") if "maker" in raw else "",
        key=key,
        limit=limit,
        connections=_positive(raw.get("connections", 1), f"{where}: connections", whole=True),
        enabled=bool(raw.get("enabled", True)),
        generate=dict(raw.get("generate", {})),
        args=dict(raw.get("args", {})),
        price=price,
        budget_usd=budget,
        plan_share=plan_share,
        pictures=_switch(raw, "pictures", f"{where}: "),
        chat=_chat(raw["chat"], where) if "chat" in raw else None,
        default_effort=(
            _text(raw["default_effort"], f"{where}: default_effort").lower()
            if "default_effort" in raw
            else ""
        ),
        max_tokens_why=(
            _text(raw["max_tokens_why"], f"{where}: max_tokens_why")
            if "max_tokens_why" in raw
            else ""
        ),
    )


def _readers(raw: dict[str, Any], others: dict[str, str | None]) -> tuple[str, ...]:
    """Return the batches of readers' questions that the file names."""
    for key, name in others.items():
        if name is not None and READERS_NAME.fullmatch(name):
            raise RegistryError(
                f"{key} cannot be {name!r}: a batch of readers' questions is named in readers"
            )
    names = raw.get("readers", [])
    if not isinstance(names, list) or not all(isinstance(name, str) and name for name in names):
        raise RegistryError('readers must be a list of names, such as ["readers-0001"]')
    if len(set(names)) != len(names):
        raise RegistryError("readers names a batch twice")
    for name in names:
        if COURSE_NAME.fullmatch(name):
            raise RegistryError(
                f"readers cannot name {name!r}: a course that was sent in is named in courses"
            )
        if name in others.values():
            raise RegistryError(f"readers must name other editions than the file does, {name!r}")
    return tuple(names)


def _courses(raw: dict[str, Any], others: dict[str, str | None]) -> tuple[str, ...]:
    """Return the courses that the file names."""
    for key, name in others.items():
        if name is not None and COURSE_NAME.fullmatch(name):
            raise RegistryError(
                f"{key} cannot be {name!r}: a course that was sent in is named in courses"
            )
    names = raw.get("courses", [])
    if not isinstance(names, list) or not all(isinstance(name, str) and name for name in names):
        raise RegistryError('courses must be a list of names, such as ["course-0001"]')
    if len(set(names)) != len(names):
        raise RegistryError("courses names a course twice")
    for name in names:
        if READERS_NAME.fullmatch(name):
            raise RegistryError(
                f"courses cannot name {name!r}: a batch of readers' questions is named in readers"
            )
        if name in others.values() or name in raw.get("readers", []):
            raise RegistryError(f"courses must name other editions than the file does, {name!r}")
    return tuple(names)


def parse_registry(text: str) -> Registry:
    """Return the registry written in a TOML text, or say what is wrong with it."""
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as problem:
        raise RegistryError(f"the file is not valid TOML: {problem}") from problem
    _unknown(raw, _TOP_KEYS, "the file")
    raw_limits = raw.get("limits", {})
    if not isinstance(raw_limits, dict):
        raise RegistryError("limits must be a table of named limits")
    limits = {str(name): _limit(str(name), value) for name, value in raw_limits.items()}
    raw_models = raw.get("model", [])
    if not isinstance(raw_models, list):
        raise RegistryError("models are written as [[model]] tables")
    models = tuple(_entry(item, limits) for item in raw_models)
    seen: set[str] = set()
    for entry in models:
        if entry.id in seen:
            raise RegistryError(f"model {entry.id!r} is listed twice")
        seen.add(entry.id)
    edition = str(raw.get("edition", "pilot"))
    harder = _text(raw["harder_edition"], "harder_edition") if "harder_edition" in raw else None
    if harder == edition:
        raise RegistryError(f"harder_edition must name another edition than edition, {edition!r}")
    second = _text(raw["second_edition"], "second_edition") if "second_edition" in raw else None
    if second is not None and second in (edition, harder):
        raise RegistryError(
            f"second_edition must name another edition than edition and harder_edition, {second!r}"
        )
    units = _text(raw["units_edition"], "units_edition") if "units_edition" in raw else None
    if units is not None and units in (edition, harder, second):
        raise RegistryError(
            "units_edition must name another edition than edition, harder_edition and "
            f"second_edition, {units!r}"
        )
    geometry = (
        _text(raw["geometry_edition"], "geometry_edition") if "geometry_edition" in raw else None
    )
    if geometry is not None and geometry in (edition, harder, second, units):
        raise RegistryError(
            "geometry_edition must name another edition than edition, harder_edition, "
            f"units_edition and second_edition, {geometry!r}"
        )
    statistics = (
        _text(raw["statistics_edition"], "statistics_edition")
        if "statistics_edition" in raw
        else None
    )
    if statistics is not None and statistics in (edition, harder, second, units, geometry):
        raise RegistryError(
            "statistics_edition must name another edition than edition, harder_edition, "
            f"units_edition, geometry_edition and second_edition, {statistics!r}"
        )
    others = {
        "edition": edition,
        "harder_edition": harder,
        "second_edition": second,
        "units_edition": units,
        "geometry_edition": geometry,
        "statistics_edition": statistics,
    }
    return Registry(
        edition=edition,
        decline_option=bool(raw.get("decline_option", True)),
        limits=limits,
        models=models,
        harder_edition=harder,
        suggestion_test=_switch(raw, "suggestion_test"),
        picture_test=_switch(raw, "picture_test"),
        graph_test=_switch(raw, "graph_test"),
        second_edition=second,
        units_edition=units,
        geometry_edition=geometry,
        statistics_edition=statistics,
        readers=_readers(raw, others),
        courses=_courses(raw, others),
    )


def load_registry(path: str | Path) -> Registry:
    """Read the file of models."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as problem:
        raise RegistryError(f"cannot read {path}: {problem.strerror}") from problem
    return parse_registry(text)
