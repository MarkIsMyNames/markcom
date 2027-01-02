import json
from pathlib import Path

import pytest
from pydantic import HttpUrl, ValidationError

from markcom.config import (
    CONFIG_PATH,
    BaseAppConfig,
    ConfigError,
    ExternalModel,
    LocalServerConfig,
    LogFormat,
    MarkcomConfig,
    NonEmptyText,
    StrictModel,
    load_config,
)


class ExampleConfig(BaseAppConfig):
    api_url: HttpUrl
    output_dir: Path
    workers: int


VALID = {
    "log_level": "DEBUG",
    "api_url": "https://api.example.test/",
    "output_dir": "out",
    "workers": 4,
}


def write(tmp_path, content) -> Path:
    path = tmp_path / "config.json"
    path.write_bytes(json.dumps(content).encode())
    return path


def test_loads_typed_values(tmp_path):
    config = load_config(write(tmp_path, VALID), ExampleConfig)
    assert config.log_level == "DEBUG"
    assert config.api_url.host == "api.example.test"
    assert config.output_dir == Path("out")
    assert config.workers == 4


@pytest.mark.parametrize(
    "content",
    [
        {**VALID, "api_url": None},
        {"log_level": "DEBUG", "output_dir": "out", "workers": 4},
        {**VALID, "extra": True},
        {**VALID, "log_level": "LOUD"},
        {**VALID, "workers": "4"},
        {**VALID, "api_url": "not a url"},
    ],
)
def test_rejects_invalid_config(tmp_path, content):
    path = write(tmp_path, content)
    with pytest.raises(ConfigError, match=r"config\.json"):
        load_config(path, ExampleConfig)


def test_rejects_a_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "absent.json", ExampleConfig)


def test_config_is_immutable(tmp_path):
    config = load_config(write(tmp_path, VALID), ExampleConfig)
    with pytest.raises(ValueError, match="frozen"):
        config.workers = 8


def test_markcom_config_without_its_ui_server_section_is_rejected(tmp_path):
    content = json.loads(CONFIG_PATH.read_bytes())
    del content["ui_server"]
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, content), MarkcomConfig)


class FormatConfig(StrictModel):
    log_format: LogFormat


def test_accepts_a_valid_log_format(tmp_path):
    path = write(tmp_path, {"log_format": "%(asctime)s %(levelname)s: %(message)s"})
    assert load_config(path, FormatConfig).log_format == "%(asctime)s %(levelname)s: %(message)s"


@pytest.mark.parametrize(
    "log_format", ["%(nope)s", "100% %(message)s", "plain text", "%(message)d"]
)
def test_rejects_an_invalid_log_format(tmp_path, log_format):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, {"log_format": log_format}), FormatConfig)


class ExternalRelease(ExternalModel):
    tag_name: str


def test_external_model_ignores_fields_it_does_not_name() -> None:
    release: ExternalRelease = ExternalRelease.model_validate_json(
        '{"tag_name": "v1", "draft": false}'
    )
    assert release == ExternalRelease(tag_name="v1")


def test_external_model_is_immutable() -> None:
    release: ExternalRelease = ExternalRelease(tag_name="v1")
    with pytest.raises(ValidationError):
        release.tag_name = "v2"


class TextHolder(StrictModel):
    name: NonEmptyText


def test_non_empty_text_accepts_text_and_refuses_an_empty_string():
    assert TextHolder(name="x").name == "x"
    with pytest.raises(ValidationError):
        TextHolder(name="")


@pytest.mark.parametrize(
    ("port", "is_allowed"), [(80, False), (1024, True), (65535, True), (65536, False)]
)
def test_a_local_server_takes_only_a_port_open_to_every_user(port, is_allowed):
    content = json.dumps({"host": "127.0.0.1", "port": port})
    if is_allowed:
        assert LocalServerConfig.model_validate_json(content).port == port
    else:
        with pytest.raises(ValidationError):
            LocalServerConfig.model_validate_json(content)
