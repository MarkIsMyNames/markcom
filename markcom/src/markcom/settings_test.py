from typing import Annotated

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from pydantic import Field

from markcom.config import ConfigError, StrictModel
from markcom.settings import SettingsStore


class Rail(StrictModel):
    length: Annotated[float, Field(gt=0, le=100)] = 6.0


class ExampleSettings(StrictModel):
    rail: Rail = Rail()
    runs: Annotated[int, Field(ge=1)] = 500
    tanks: Annotated[dict[str, float], Field(default_factory=dict)]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "settings.json"


@pytest.fixture
def store(path):
    return SettingsStore(path, ExampleSettings)


def test_rejects_a_missing_file_and_does_not_create_it(store, path):
    with pytest.raises(ConfigError):
        store.load()
    assert not path.exists()


@given(saved=st.builds(ExampleSettings))
@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_loads_what_was_saved(store, saved):
    store.save(saved)
    assert store.load() == saved


@pytest.mark.parametrize("content", [b"{", b'{"runs": 0}', b'{"unknown": 1}', b"\xff"])
def test_rejects_an_invalid_file_and_leaves_it_unchanged(store, path, content):
    path.write_bytes(content)
    with pytest.raises(ConfigError):
        store.load()
    assert path.read_bytes() == content


def test_refuses_to_save_invalid_settings_and_keeps_the_old_ones(store):
    store.save(ExampleSettings(runs=7))
    with pytest.raises(ValueError, match="runs"):
        store.save(ExampleSettings().model_copy(update={"runs": 0}))
    assert store.load().runs == 7


def test_a_reader_part_way_through_the_old_file_still_gets_all_of_it(store, path):
    store.save(ExampleSettings(runs=7))
    old = path.read_text(encoding="utf-8")
    with path.open(encoding="utf-8") as reader:
        store.save(ExampleSettings(runs=8))
        assert reader.read() == old


def test_a_failed_write_leaves_nothing_behind(store, path):
    path.mkdir()
    with pytest.raises(IsADirectoryError):
        store.save(ExampleSettings())
    assert list(path.parent.iterdir()) == [path]
