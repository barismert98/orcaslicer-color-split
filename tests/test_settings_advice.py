from color_split.settings_advice import (PRIME_TOWER_KEY, advise, confirm_text, filaments_used,
                                         row_message)


def test_tower_off_with_two_filaments_suggests_turning_it_on():
    [plan] = advise(2, "0")
    assert (plan.key, plan.before, plan.after) == (PRIME_TOWER_KEY, "0", "1")
    assert plan.label == "Prime tower"


def test_tower_already_on_needs_nothing():
    assert advise(2, "1") == []


def test_one_filament_needs_no_tower():
    assert advise(1, "0") == []
    assert advise(0, "0") == []


def test_unknown_tower_value_suggests_nothing():
    """A preset that does not know the key is not one this plugin can safely change."""
    assert advise(3, None) == []
    assert advise(3, "") == []


def test_boolean_spellings_are_read():
    assert advise(2, "true") == []
    assert len(advise(2, "false")) == 1


def test_filaments_used_counts_the_base_and_each_part_once():
    parts = [{"filament": None}, {"filament": 2}, {"filament": 2}, {"filament": 3}]
    assert filaments_used(parts, base_filament=1) == 3


def test_filaments_used_without_a_base_part():
    assert filaments_used([{"filament": 2}], base_filament=1) == 1


def test_confirm_text_names_the_preset_and_the_change():
    [plan] = advise(2, "0")
    text = confirm_text(plan, "0.20mm Standard @BBL X1C")
    assert 'Turn the prime tower on in process preset "0.20mm Standard @BBL X1C"?' in text
    assert "every object" in text


def test_row_message_shows_words_not_raw_values():
    [plan] = advise(2, "0")
    row = row_message(plan)
    assert row["label"] == "Prime tower" and row["before"] == "Off" and row["after"] == "On"
    assert row["key"] == PRIME_TOWER_KEY and row["reason"]
