import stat
from enum import Enum, IntEnum, StrEnum
from typing import Literal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, SecretStr

from markcom.config import BaseAppConfig
from markcom.kconfig import (
    KconfigNameClashError,
    UnprintableValueError,
    render_kconfig_defaults,
    write_kconfig_defaults,
)
from markcom.secrets import BaseSecrets


class AppConfig(BaseAppConfig):
    tank_g: int
    broker_uri: str


class AppSecrets(BaseSecrets):
    wifi_password: SecretStr


class Inner(BaseModel):
    depth: int


class Middle(BaseModel):
    b: int
    inner: Inner


class Outer(BaseModel):
    x: Middle
    c: int


class Mode(StrEnum):
    FAST = "fast"


class Level(IntEnum):
    HIGH = 3


class Shade(Enum):
    DARK = 0.5


class Choices(BaseModel):
    mode: Mode
    level: Level
    literal: Literal["slow"]
    number: Literal[7]


class Single[T](BaseModel):
    value: T


def secrets(password: str) -> AppSecrets:
    return AppSecrets.model_validate({"wifi_password": password})


GOLDEN = """\
CONFIG_ROCKET_TANK_G=5000
CONFIG_ROCKET_BROKER_URI="mqtt://192.0.2.1:1883"
CONFIG_ROCKET_WIFI_PASSWORD="pa\\"ss\\\\word"
"""


def config() -> AppConfig:
    return AppConfig(log_level="INFO", tank_g=5000, broker_uri="mqtt://192.0.2.1:1883")


def test_renders_ints_strings_and_secrets_without_markcom_keys():
    assert render_kconfig_defaults("ROCKET_", [config(), secrets('pa"ss\\word')]) == GOLDEN


def test_no_models_render_nothing():
    assert render_kconfig_defaults("ROCKET_", []) == ""


def test_nested_models_flatten_in_field_order():
    outer = Outer(x=Middle(b=10, inner=Inner(depth=2)), c=12)
    assert render_kconfig_defaults("P_", [outer]) == (
        "CONFIG_P_X_B=10\nCONFIG_P_X_INNER_DEPTH=2\nCONFIG_P_C=12\n"
    )


def test_enum_and_literal_fields_render_by_value():
    choices = Choices(mode=Mode.FAST, level=Level.HIGH, literal="slow", number=7)
    assert render_kconfig_defaults("P_", [choices]) == (
        'CONFIG_P_MODE="fast"\nCONFIG_P_LEVEL=3\nCONFIG_P_LITERAL="slow"\nCONFIG_P_NUMBER=7\n'
    )


class LoggedSecrets(BaseModel):
    log_level: str


class NestedLog(BaseModel):
    log_level: str


class AppWithNestedLog(BaseAppConfig):
    child: NestedLog


def test_markcom_keys_are_kept_outside_base_app_config_models():
    nested = AppWithNestedLog(log_level="INFO", child=NestedLog(log_level="x"))
    assert render_kconfig_defaults("P_", [nested, LoggedSecrets(log_level="y")]) == (
        'CONFIG_P_CHILD_LOG_LEVEL="x"\nCONFIG_P_LOG_LEVEL="y"\n'
    )


class OnlyB(BaseModel):
    b: int


class Flat(BaseModel):
    x_b: int
    x: OnlyB


class Upper(BaseModel):
    X_B: int


class Lower(BaseModel):
    x_b: int


@pytest.mark.parametrize(
    "models",
    [
        [Flat(x_b=1, x=OnlyB(b=2))],
        [Upper(X_B=1), Lower(x_b=2)],
        [Lower(x_b=1), Lower(x_b=2)],
    ],
)
def test_two_fields_with_one_name_raise(models):
    with pytest.raises(KconfigNameClashError):
        render_kconfig_defaults("P_", models)


class Switches(BaseModel):
    on: bool
    off: bool


def test_bools_render_as_y_or_not_set():
    assert render_kconfig_defaults("P_", [Switches(on=True, off=False)]) == (
        "CONFIG_P_ON=y\n# CONFIG_P_OFF is not set\n"
    )


@pytest.mark.parametrize("value", [1.5, None, [1], Shade.DARK])
def test_unsupported_types_raise(value):
    with pytest.raises(TypeError):
        render_kconfig_defaults("P_", [Single[object](value=value)])


@pytest.mark.parametrize(
    "bad", ["a\nb", "a\tb", "a\x00b", "a\x7fb", "a\u00a0b", "a\u2028b", "a\u200bb", "a\ud800b"]
)
def test_unprintable_characters_raise_without_showing_the_value(bad):
    with pytest.raises(UnprintableValueError) as raised:
        render_kconfig_defaults("P_", [secrets(bad)])
    assert bad not in str(raised.value)


@given(
    text=st.text(min_size=1).filter(str.isprintable),
)
def test_text_round_trips_through_one_quoted_line(text):
    line = render_kconfig_defaults("P_", [Single[str](value=text)])
    quoted = line.removeprefix("CONFIG_P_VALUE=").removesuffix("\n")
    assert line.count("\n") == 1
    assert quoted.startswith('"')
    assert quoted.endswith('"')
    assert quoted[1:-1].replace("\\\\", "\0").replace('\\"', '"').replace("\0", "\\") == text


def test_write_creates_an_owner_only_file_with_the_rendered_text(tmp_path):
    out = tmp_path / "sdkconfig.defaults.local"
    write_kconfig_defaults(out, "ROCKET_", [config(), secrets('pa"ss\\word')])
    assert out.read_text(encoding="utf-8") == GOLDEN
    assert stat.S_IMODE(out.stat().st_mode) == 0o600


def test_write_narrows_an_existing_file_to_owner_only(tmp_path):
    out = tmp_path / "sdkconfig.defaults.local"
    out.write_text("old\n", encoding="utf-8")
    out.chmod(0o644)
    write_kconfig_defaults(out, "ROCKET_", [config()])
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    assert out.read_text(encoding="utf-8").startswith("CONFIG_ROCKET_TANK_G=5000\n")


@pytest.mark.parametrize(
    ("model", "error"),
    [
        (Single[object](value=1.5), TypeError),
        (Single[str](value="\ud800"), UnprintableValueError),
    ],
)
def test_bad_value_leaves_an_existing_file_unchanged(tmp_path, model, error):
    out = tmp_path / "sdkconfig.defaults.local"
    out.write_text("old\n", encoding="utf-8")
    with pytest.raises(error):
        write_kconfig_defaults(out, "P_", [model])
    assert out.read_text(encoding="utf-8") == "old\n"


def test_write_into_a_missing_folder_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        write_kconfig_defaults(tmp_path / "missing" / "out", "P_", [config()])
