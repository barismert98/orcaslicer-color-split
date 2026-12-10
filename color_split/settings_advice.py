# SPDX-License-Identifier: GPL-3.0-or-later
"""Print settings a split makes wrong, and how Apply changes them. No `orca` imports, so the
rules are tested without OrcaSlicer; the plugin reads the preset and does the write.

Only the prime tower is suggested. It is the one process setting the split itself makes
wrong: before the split the object prints in one filament, afterwards in several, and with the
tower off each color change leaves the old color in the nozzle to smear into the new one.
"""
from __future__ import annotations

from dataclasses import dataclass

PRIME_TOWER_KEY = "enable_prime_tower"
PRIME_TOWER_LABEL = "Prime tower"
PRIME_TOWER_REASON = ("The parts print in more than one filament; the tower wipes the nozzle at "
                      "each color change so the old color does not bleed into the new one.")
BOOL_ON, BOOL_OFF = "1", "0"     # Orca stores coBool options as "1" / "0" and parses "true" too
_TRUE_SPELLINGS = {"1", "true"}
_FALSE_SPELLINGS = {"0", "false"}
MIN_FILAMENTS_FOR_TOWER = 2


@dataclass(frozen=True)
class ApplyPlan:
    """One change to the active process preset: `key` goes from `before` to `after`."""
    key: str
    label: str
    before: str
    after: str
    reason: str


def filaments_used(parts: list[dict], base_filament: int) -> int:
    """How many filaments the split's parts print in; a part with filament None is the base."""
    return len({base_filament if part.get("filament") is None else part["filament"]
                for part in parts})


def advise(filament_count: int, prime_tower_value: str | None) -> list[ApplyPlan]:
    """The changes to suggest for a split printing in `filament_count` filaments.

    An unreadable tower value suggests nothing: Apply would write a key the preset may lack.
    """
    tower = str(prime_tower_value or "").strip().lower()
    if filament_count < MIN_FILAMENTS_FOR_TOWER or tower not in _FALSE_SPELLINGS:
        return []
    return [ApplyPlan(PRIME_TOWER_KEY, PRIME_TOWER_LABEL, BOOL_OFF, BOOL_ON, PRIME_TOWER_REASON)]


def _shown(value: str) -> str:
    return "On" if value in _TRUE_SPELLINGS else "Off" if value in _FALSE_SPELLINGS else value


def confirm_text(plan: ApplyPlan, preset_name: str) -> str:
    turn = "on" if plan.after == BOOL_ON else "off"
    return (f'Turn the {plan.label.lower()} {turn} in process preset "{preset_name}"?\n\n'
            "This affects every object that uses this preset. The preset is changed, not saved: "
            "save it in OrcaSlicer to keep the change.")


def row_message(plan: ApplyPlan) -> dict:
    """What the page shows for one suggestion."""
    return {"key": plan.key, "label": plan.label, "before": _shown(plan.before),
            "after": _shown(plan.after), "reason": plan.reason}
