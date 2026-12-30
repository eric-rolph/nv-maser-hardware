"""The modules of this package keep apart from those of other packages in one test process."""

from __future__ import annotations

import sys
import types

import pytest

LIBRARIES = {
    "base_unit_params": "cad/base-unit/base_unit_params.py",
    "gradient_channel": "pcb/gradient-amp/gradient_channel.py",
    "gradient_characterise": "pcb/gradient-amp/gradient_characterise.py",
}


def test_foreign_modules_of_common_names_do_not_get_in_the_way(repo, load, monkeypatch):
    """Another package has its own ``params``, ``channel`` or ``circuit``, imported before ours."""
    for name in ("params", "channel", "characterise", "circuit"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    for name in (*LIBRARIES, "base_unit_script_generate_budget"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    channel = load(LIBRARIES["gradient_channel"])
    assert channel.params.GRADIENT_RAIL_V == 28.0
    assert load(LIBRARIES["gradient_characterise"]).channel is channel
    assert load("cad/base-unit/generate_budget.py").p is channel.params


def test_a_foreign_module_under_our_name_is_refused(load, monkeypatch):
    foreign = types.ModuleType("base_unit_params")
    foreign.__file__ = "elsewhere/base_unit_params.py"
    monkeypatch.setitem(sys.modules, "base_unit_params", foreign)
    with pytest.raises(ImportError, match="base_unit_params"):
        load(LIBRARIES["base_unit_params"])


@pytest.mark.parametrize("name", LIBRARIES)
def test_no_other_file_has_the_name_of_a_library(repo, name):
    found = [path for top in ("cad", "pcb", "tests", "tools") for path in (repo / top).rglob(f"{name}.py")]
    assert found == [repo / LIBRARIES[name]]
