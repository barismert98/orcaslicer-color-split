"""What the wheel asks OrcaSlicer to install next to it."""
import tomllib
from pathlib import Path

from packaging.requirements import Requirement

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"
TESTED_MANIFOLD3D = "3.5.4"
BROKEN_MANIFOLD3D = "4.0.0"  # dropped FillRule, which the cutter in features.py needs


def requirement(name: str) -> Requirement:
    dependencies = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["dependencies"]
    return next(found for found in map(Requirement, dependencies) if found.name == name)


def test_a_fresh_install_does_not_take_a_manifold3d_the_cutter_cannot_use():
    """OrcaSlicer installs the newest version a requirement allows. With no upper bound a
    fresh install took 4.0.0 and every split of a painted feature failed."""
    allowed = requirement("manifold3d").specifier
    assert not allowed.contains(BROKEN_MANIFOLD3D)
    assert allowed.contains(TESTED_MANIFOLD3D)
