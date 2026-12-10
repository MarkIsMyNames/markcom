import json
from collections import Counter
from collections.abc import Iterator, Sequence
from enum import Enum
from pathlib import Path
from typing import Final

from pydantic import BaseModel, SecretStr

from markcom.config import BaseAppConfig

KCONFIG_PREFIX: Final = "CONFIG_"
NAME_SEPARATOR: Final = "_"
# holds secrets, so only the owner reads it
OWNER_ONLY: Final = 0o600
MARKCOM_KEYS: Final = frozenset(BaseAppConfig.model_fields)


class KconfigNameClashError(ValueError): ...


class UnprintableValueError(ValueError): ...


def _quote(name: str, text: str) -> str:
    if not text.isprintable():
        # name only: the value may be a secret
        unprintable: str = f"{name}: unprintable character in value"
        raise UnprintableValueError(unprintable)
    # JSON escapes only \ and " in printable text, as Kconfig does
    return json.dumps(text, ensure_ascii=False)


def _render_line(name: str, value: object) -> str:
    plain: object = value.value if isinstance(value, Enum) else value
    # bool before int: bool is a subclass of int
    if isinstance(plain, bool):
        return f"{name}=y" if plain else f"# {name} is not set"
    if isinstance(plain, int):
        return f"{name}={plain}"
    if isinstance(plain, SecretStr):
        return f"{name}={_quote(name, plain.get_secret_value())}"
    if isinstance(plain, str):
        return f"{name}={_quote(name, plain)}"
    unsupported: str = f"{name}: unsupported type {type(plain).__name__}"
    raise TypeError(unsupported)


def _settings(
    name_prefix: str, model: BaseModel, skipped: frozenset[str]
) -> Iterator[tuple[str, str]]:
    for field in type(model).model_fields:
        if field in skipped:
            continue
        name: str = f"{name_prefix}{field.upper()}"
        value: object = getattr(model, field)
        if isinstance(value, BaseModel):
            yield from _settings(f"{name}{NAME_SEPARATOR}", value, frozenset())
        else:
            yield name, _render_line(name, value)


def render_kconfig_defaults(prefix: str, models: Sequence[BaseModel]) -> str:
    settings: list[tuple[str, str]] = [
        setting
        for model in models
        for setting in _settings(
            f"{KCONFIG_PREFIX}{prefix}",
            model,
            MARKCOM_KEYS if isinstance(model, BaseAppConfig) else frozenset(),
        )
    ]
    clashes: list[str] = [
        name for name, count in Counter(name for name, _ in settings).items() if count > 1
    ]
    if clashes:
        clash: str = f"more than one field becomes {', '.join(clashes)}"
        raise KconfigNameClashError(clash)
    return "".join(f"{line}\n" for _, line in settings)


def write_kconfig_defaults(path: Path, prefix: str, models: Sequence[BaseModel]) -> None:
    text: str = render_kconfig_defaults(prefix, models)
    path.touch(mode=OWNER_ONLY)
    path.chmod(OWNER_ONLY)
    path.write_text(text, encoding="utf-8", newline="\n")
