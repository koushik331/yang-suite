"""Sanity tests for the synthetic-state generator.

These are not a correctness proof — they just pin down the invariants
we care about: same seed → same state; generated ints land in declared
ranges; list sizes respect min/max-elements.
"""

from pathlib import Path

import pytest

from yangsim_core.loader import load_module
from yangsim_core.state_gen import StateGenerator

EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.fixture(scope="module")
def schema():
    return load_module(EXAMPLES / "interfaces-mini.yang")


def test_deterministic_with_seed(schema):
    a = StateGenerator(seed=42).generate(schema)
    b = StateGenerator(seed=42).generate(schema)
    assert a == b


def test_mtu_in_declared_range(schema):
    state = StateGenerator(seed=7).generate(schema)
    for ifc in state["interfaces"]["interface"]:
        assert 68 <= ifc["mtu"] <= 9216


def test_enum_values_only(schema):
    state = StateGenerator(seed=11).generate(schema)
    for ifc in state["interfaces"]["interface"]:
        assert ifc["type"] in {"ethernet", "loopback", "tunnel"}


def test_list_size_default(schema):
    state = StateGenerator(seed=3, list_default_size=(2, 5)).generate(schema)
    n = len(state["interfaces"]["interface"])
    assert 2 <= n <= 5
