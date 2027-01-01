from errno import ENOSPC
from typing import Annotated

import pytest
from nicegui import ui
from pydantic import Field, model_validator

from markcom.config import Seconds, StrictModel
from markcom.settings_form import draw_settings


class Rail(StrictModel):
    length: Annotated[float, Field(title="Length (m)", gt=0, le=100)]
    tilt: Annotated[float, Field(title="Tilt (°)", ge=0, lt=90)]
    burn: Annotated[Seconds, Field(title="Burn (s)")]


class Risk(StrictModel):
    runs: Annotated[int, Field(title="Launches", ge=1)]


class ExampleSettings(StrictModel):
    rail: Annotated[Rail, Field(title="Launch rail")]
    risk: Risk

    @model_validator(mode="after")
    def check_runs_suit_the_rail(self):
        if self.risk.runs > 1000 and self.rail.length > 50:
            too_slow = "too many launches for this rail"
            raise ValueError(too_slow)
        return self


DEFAULTS = ExampleSettings(rail=Rail(length=6, tilt=0, burn=3), risk=Risk(runs=500))
CURRENT = ExampleSettings(rail=Rail(length=8, tilt=0, burn=3), risk=Risk(runs=500))


class Store:
    def __init__(self):
        self.stored = CURRENT
        self.saves = 0
        self.is_full = False

    def load(self):
        return self.stored

    def save(self, changed):
        if self.is_full:
            raise OSError(ENOSPC, "disk full")
        self.stored = changed
        self.saves += 1


@pytest.fixture
def store():
    return Store()


@pytest.fixture
async def user(serve, store):
    async with serve(lambda: draw_settings(store.load, store.save, DEFAULTS)) as user:
        await user.open("/")
        yield user


def find_input(user, value):
    (found,) = [number for number in user.find(ui.number).elements if number.value == value]
    return found


async def test_shows_the_current_values(user):
    values = [number.value for number in user.find(ui.number).elements]
    assert sorted(values) == [0, 3, 8, 500]


@pytest.mark.parametrize("name", ["Launch rail", "Length (m)", "Tilt (°)", "risk", "Launches"])
async def test_shows_each_name_and_unit(user, name):
    await user.should_see(name)


@pytest.mark.parametrize(
    ("value", "hint"),
    [
        (8, "> 0; ≤ 100; default 6.0"),
        (0, "≥ 0; < 90; default 0.0"),
        (3, "> 0; default 3.0"),
    ],
)
async def test_shows_the_range_and_default(user, value, hint):
    assert find_input(user, value).props["hint"] == hint


async def test_saves_a_valid_change_and_keeps_the_other_settings(user, store):
    find_input(user, 8).set_value(12)
    find_input(user, 500).set_value(50)
    assert store.stored == ExampleSettings(rail=Rail(length=12, tilt=0, burn=3), risk=Risk(runs=50))


@pytest.mark.parametrize("value", [-1, 101, None])
async def test_refuses_an_invalid_value_and_says_so(user, store, value):
    find_input(user, 8).set_value(value)
    assert find_input(user, value).error
    assert store.saves == 0


async def test_a_refused_value_does_not_reach_a_later_save(user, store):
    find_input(user, 8).set_value(101)
    find_input(user, 0).set_value(5)
    assert store.stored == ExampleSettings(rail=Rail(length=8, tilt=5, burn=3), risk=Risk(runs=500))


async def test_refuses_a_value_that_clashes_with_another_group(user, store):
    find_input(user, 8).set_value(60)
    find_input(user, 500).set_value(2000)
    assert find_input(user, 2000).error
    assert store.stored.risk.runs == 500


async def test_a_whole_number_setting_takes_a_whole_float_only(user, store):
    launches = find_input(user, 500)
    launches.set_value(50.0)
    launches.set_value(50.5)
    assert launches.error
    assert store.stored.risk.runs == 50


async def test_a_failed_save_is_shown_and_can_be_tried_again(user, store):
    length = find_input(user, 8)
    store.is_full = True
    length.set_value(12)
    assert length.error
    store.is_full = False
    length.validate()
    assert not length.error
    assert store.stored.rail.length == 12


async def test_a_change_made_elsewhere_survives_a_save(user, store):
    store.stored = ExampleSettings(rail=CURRENT.rail, risk=Risk(runs=9))
    find_input(user, 8).set_value(12)
    assert store.stored.risk.runs == 9
