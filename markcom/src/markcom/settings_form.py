import logging
from collections.abc import Callable
from functools import partial
from pathlib import PurePosixPath
from typing import Any

from nicegui import ui
from pydantic import ValidationError
from pydantic.json_schema import JsonSchemaValue

from markcom.config import StrictModel

logger: logging.Logger = logging.getLogger(__name__)

# JSON schema's own key names, which pydantic has no constants for
SCHEMA_DEFINITIONS: str = "$defs"
SCHEMA_PROPERTIES: str = "properties"
SCHEMA_REFERENCE: str = "$ref"
LIMIT_SYMBOLS: dict[str, str] = {
    "exclusiveMinimum": ">",
    "minimum": "≥",
    "exclusiveMaximum": "<",
    "maximum": "≤",
}
HINT_SEPARATOR: str = "; "
GROUP_TITLE_STYLE: str = "text-h6"


def _describe_fields(group: StrictModel, defaults: StrictModel) -> dict[str, str]:
    schema: JsonSchemaValue = type(group).model_json_schema()
    definitions: JsonSchemaValue = schema.get(SCHEMA_DEFINITIONS, {})

    # a type alias, such as markcom's Seconds, holds its limits in a shared definition
    def find_limits(field: JsonSchemaValue) -> JsonSchemaValue:
        definition: JsonSchemaValue = definitions.get(
            PurePosixPath(field.get(SCHEMA_REFERENCE, "")).name, {}
        )
        return definition | field

    return {
        name: HINT_SEPARATOR.join(
            [
                f"{symbol} {limits[limit]}"
                for limits in [find_limits(field)]
                for limit, symbol in LIMIT_SYMBOLS.items()
                if limit in limits
            ]
            + [f"default {getattr(defaults, name)}"]
        )
        for name, field in schema[SCHEMA_PROPERTIES].items()
    }


def draw_settings[TSettings: StrictModel](
    load: Callable[[], TSettings], save: Callable[[TSettings], None], defaults: TSettings
) -> None:
    def save_number(group_name: str, name: str, value: float | None) -> str | None:
        # loaded each time, so another tab's changes are kept
        current: TSettings = load()
        content: dict[str, Any] = current.model_dump()
        content[group_name][name] = value
        try:
            # lax: the browser sends a whole number as either int or float
            changed: TSettings = type(current).model_validate(content, strict=False)
            if changed != current:
                save(changed)
        except ValidationError as error:
            logger.warning("refused %s.%s: %s", group_name, name, error)
            return error.errors()[0]["msg"]
        except OSError as error:
            logger.exception("could not save %s.%s", group_name, name)
            return str(error)
        return None

    settings: TSettings = load()
    for group_name, group_field in type(settings).model_fields.items():
        group: StrictModel = getattr(settings, group_name)
        hints: dict[str, str] = _describe_fields(group, getattr(defaults, group_name))
        ui.label(group_field.title or group_name).classes(GROUP_TITLE_STYLE)
        for name, field in type(group).model_fields.items():
            ui.number(
                field.title or name,
                value=getattr(group, name),
                validation=partial(save_number, group_name, name),
            ).props["hint"] = hints[name]
