import importlib
import json
import re
import sys

import pytest

from tests import fake_orca
from color_split.solids import to_mesh
from tests.fixtures.make_3mf import Obj, cube, write_3mf
from tests.test_features import in_tower, tower

PAGE_HANDLER = r"(?m)^  {}(?:\(|: )"  # an entry of the page's table of message handlers


def load_plugin(monkeypatch, state):
    sys.modules.pop("color_split.plugin", None)
    plugin = importlib.import_module("color_split.plugin")
    monkeypatch.setattr(plugin, "_open_folder", state.startfile)
    state.clipboard = []
    monkeypatch.setattr(plugin, "_copy_to_clipboard", lambda text: state.clipboard.append(text) or True)
    monkeypatch.setattr(plugin, "_start_thread", lambda fn: fn())  # run the job synchronously
    state.package().register_capabilities()
    return plugin, state.capabilities[0]()


@pytest.fixture
def env(monkeypatch, tmp_path):
    V, F = to_mesh(tower())
    c = V[F].mean(axis=1)
    codes = ["8" if p else None for p in in_tower(c) & (c[:, 2] > 10 + 1e-6)]  # state 2
    fixture = tmp_path / "fixture.3mf"
    Vc, Fc = cube(20)
    write_3mf(fixture, [Obj("plain", Vc, Fc), Obj("cube", V, F, codes)])
    state = fake_orca.install(monkeypatch, tmp_path, fixture, [("plain", False), ("cube", True)])
    plugin, cap = load_plugin(monkeypatch, state)
    return state, cap, tmp_path


def open_dialog(state, cap):
    state.in_callback = True  # execute() is a plugin callback; the window callbacks are not
    try:
        assert cap.execute().status == "Success"
    finally:
        state.in_callback = False
    win = state.windows[-1]
    win.on_message({"type": "ready"})
    return win


def test_registers_and_requests_threading(env):
    state, cap, _ = env
    assert state.permissions == {"threading": True}
    assert cap.get_name() == "Color Split"


def test_ready_lists_only_painted_objects(env):
    state, cap, _ = env
    init = open_dialog(state, cap).posts[-1]
    assert init == {"type": "init", "objects": [{"index": 1, "name": "cube"}]}
    assert state.exports == []  # export only happens on submit


def test_submit_writes_files_and_opens_folder(env):
    state, cap, tmp = env
    win = open_dialog(state, cap)
    win.on_submit({"index": 1})
    out = tmp / "storage" / "out" / "cube"
    assert (out / "cube_base.stl").exists() and (out / "cube_color2.stl").exists()
    assert state.startfiles == [str(out)]
    assert not (tmp / "storage" / "tmp" / "project.3mf").exists()
    assert win.closed
    project = out / "cube_split.3mf"
    assert project.exists() and state.clipboard == [str(project)]
    assert any("Import" in text and "cube_split.3mf" in text for text, _ in state.messages)


def test_startfile_denied_still_shows_path(env):
    state, cap, tmp = env
    state.deny_startfile = True
    open_dialog(state, cap).on_submit({"index": 1})
    assert any(str(tmp / "storage" / "out" / "cube") in text for text, _ in state.messages)


def test_invalid_input_reports_error_without_export(env):
    state, cap, _ = env
    open_dialog(state, cap).on_submit({"index": "x"})
    assert state.exports == [] and state.messages[-1][1] == "error"


def test_no_painted_objects_message(monkeypatch, tmp_path):
    state = fake_orca.install(monkeypatch, tmp_path, tmp_path / "x.3mf", [("plain", False)])
    _, cap = load_plugin(monkeypatch, state)
    win = open_dialog(state, cap)
    assert state.messages and win.closed


def test_progress_dialog_can_be_cancelled(env):
    state, cap, _ = env
    open_dialog(state, cap).on_submit({"index": 1})
    assert state.progress_styles and state.progress_styles[-1] & fake_orca.PD_CAN_ABORT


def test_unexpected_error_is_reported(env, monkeypatch):
    state, cap, _ = env
    import color_split.plugin as plugin
    monkeypatch.setattr(plugin.pipeline, "run", lambda *a, **k: (_ for _ in ()).throw(MemoryError()))
    open_dialog(state, cap).on_submit({"index": 1})
    assert state.messages[-1][1] == "error"


def open_page(state):
    page = state.capabilities[1]()
    state.in_callback = True  # get_ui and on_message are capability callbacks
    try:
        assert "Color Split" in page.get_ui()
    finally:
        state.in_callback = False
    return page


def last(state, kind):
    """The newest message of one kind: a split answers with several, one after the other."""
    return [post for post in state.page_posts if post["type"] == kind][-1]


def test_page_is_registered_as_a_tab(env):
    state, _, _ = env
    assert len(state.capabilities) == 2
    assert open_page(state).get_name() == "Color Split"


def record_landings(monkeypatch, taken=True):
    """Files handed to OrcaSlicer, in order; ``taken`` is OrcaSlicer's answer."""
    import color_split.plugin as plugin
    added = []
    monkeypatch.setattr(plugin.plate, "add_to_plate", lambda paths: added.extend(paths) or taken)
    return added


def test_page_lists_objects_and_a_split_leaves_the_plate_alone(env, monkeypatch):
    state, _, _ = env
    added = record_landings(monkeypatch)
    page = open_page(state)
    page.on_message(json.dumps({"type": "refresh"}))
    assert state.page_posts[-1] == {"type": "objects", "objects": [{"index": 1, "name": "cube"}],
                                    "all": ["plain", "cube"]}
    page.on_message(json.dumps({"type": "split", "index": 1, "surface_mode": "paint",
                                "surface_thickness": 0.6, "split_joints": False}))
    kinds = [post["type"] for post in state.page_posts]
    assert "progress" in kinds and kinds.index("done") < kinds.index("ready_to_land")
    assert added == []


@pytest.mark.parametrize("way, file", [("project", "cube_plates.3mf"), ("plate", "cube_parts.3mf")])
def test_the_parts_land_the_way_the_user_picks(env, monkeypatch, way, file):
    state, _, _ = env
    added = record_landings(monkeypatch)
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1}))
    page.on_message(json.dumps({"type": "land", "way": way}))
    assert [path.name for path in added] == [file] and added[0].exists()
    landed = last(state, "landed")
    assert landed["sent"] is True and landed["way"] == way


def test_a_full_plate_is_said_and_gets_nothing(env, monkeypatch):
    """Parts sent without a free place would come in through the model that stands there."""
    import color_split.plugin as plugin
    from color_split.layout import Rect
    state, _, _ = env
    added = record_landings(monkeypatch)
    monkeypatch.setattr(plugin, "_standing", lambda: [Rect(0, 0, 400, 400)])
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1}))
    page.on_message(json.dumps({"type": "land", "way": "plate"}))
    landed = last(state, "landed")
    assert added == [] and landed["sent"] is False
    assert "no room" in landed["message"] and "Open as a project" in landed["message"]


def test_nothing_lands_before_a_split(env, monkeypatch):
    state, _, _ = env
    added = record_landings(monkeypatch)
    open_page(state).on_message(json.dumps({"type": "land", "way": "project"}))
    assert added == []


def test_page_falls_back_to_import_hint(env, monkeypatch):
    state, _, _ = env
    record_landings(monkeypatch, taken=False)
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1}))
    page.on_message(json.dumps({"type": "land", "way": "plate"}))
    landed = last(state, "landed")
    assert landed["sent"] is False and "Ctrl+I" in json.dumps(landed)


def refuse_landing(state, monkeypatch, way, before_landing=lambda: None):
    """Split, then land while OrcaSlicer does not take the file; returns what the page is told."""
    record_landings(monkeypatch, taken=False)
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1}))
    before_landing()
    page.on_message(json.dumps({"type": "land", "way": way}))
    return last(state, "landed")


OPEN_BY_HAND = {"project": ("File → Open Project", "cube_plates.3mf", "to keep the plates separate"),
                "plate": ("File → Import → Import 3MF/STL… (Ctrl+I)", "cube_parts.3mf",
                          "Import geometry only")}


@pytest.mark.parametrize("copied", [True, False])
@pytest.mark.parametrize("way", ["project", "plate"])
def test_the_hint_keeps_the_chosen_way(env, monkeypatch, way, copied):
    import color_split.plugin as plugin
    state, _, _ = env
    offered = []
    monkeypatch.setattr(plugin, "_copy_to_clipboard", lambda text: offered.append(text) or copied)
    landed = refuse_landing(state, monkeypatch, way)
    hint = " ".join(landed["hint"])
    assert landed["sent"] is False
    for needed in OPEN_BY_HAND[way]:
        assert needed in hint
    other_way = "plate" if way == "project" else "project"
    assert OPEN_BY_HAND[other_way][0] not in hint
    assert [text.endswith(OPEN_BY_HAND[way][1]) for text in offered] == [True]
    assert ("Path copied." in hint) is copied
    assert ("Couldn't copy the path. Open the folder to find your file." in hint) is not copied


def test_the_hint_names_the_file_really_written(env, monkeypatch):
    """A file from an earlier landing is kept, so the new one gets a number."""
    state, _, tmp = env
    earlier = tmp / "storage" / "out" / "cube" / "cube_plates.3mf"
    landed = refuse_landing(state, monkeypatch, "project", lambda: earlier.write_bytes(b"kept"))
    assert landed["file"] == "cube_plates_2.3mf"
    assert "cube_plates_2.3mf" in " ".join(landed["hint"])
    assert state.clipboard == [str(earlier.with_name("cube_plates_2.3mf"))]


def test_no_hint_when_the_file_could_not_be_written(env, monkeypatch):
    import color_split.plugin as plugin
    state, _, _ = env

    def disk_full(*args):
        raise OSError("disk full")
    monkeypatch.setattr(plugin.landing, "as_project", disk_full)
    landed = refuse_landing(state, monkeypatch, "project")
    assert landed["sent"] is False and "disk full" in landed["message"]
    assert not landed.get("hint") and state.clipboard == []


def test_no_hint_when_the_plate_has_no_room(env, monkeypatch):
    import color_split.plugin as plugin
    from color_split.layout import Rect
    state, _, _ = env
    monkeypatch.setattr(plugin, "_standing", lambda: [Rect(0, 0, 400, 400)])
    landed = refuse_landing(state, monkeypatch, "plate")
    assert landed["sent"] is False and "no room" in landed["message"]
    assert not landed.get("hint") and state.clipboard == []


def test_the_hint_without_a_way_is_the_dialogs(env, tmp_path):
    import color_split.plugin as plugin
    state, _, _ = env
    project = tmp_path / "cube_split.3mf"
    hint = " ".join(plugin._import_hint(project))
    assert "To add the parts to the plate: File → Import" in hint and "cube_split.3mf" in hint
    assert "its path is on the clipboard" in hint and state.clipboard == [str(project)]


def ask_fit_test(state, page):
    page.on_message(json.dumps({"type": "fit_test"}))
    return state.page_posts[-1]


def test_the_fit_test_needs_no_split_and_stays_off_the_plate(env, monkeypatch):
    state, _, tmp = env
    added = record_landings(monkeypatch)
    page = open_page(state)
    out = tmp / "storage" / "out"
    assert ask_fit_test(state, page) == {"type": "fit_test_saved", "folder": str(out),
                                         "file": "color-split-dowel-fit-test.3mf"}
    assert (out / "color-split-dowel-fit-test.3mf").is_file()
    assert state.startfiles == [str(out)]
    assert added == [] and state.exports == []


def test_a_second_fit_test_keeps_the_first_file(env):
    state, _, tmp = env
    page = open_page(state)
    ask_fit_test(state, page)
    assert ask_fit_test(state, page)["file"] == "color-split-dowel-fit-test_2.3mf"
    assert len(list((tmp / "storage" / "out").glob("*.3mf"))) == 2


def test_the_fit_test_leaves_the_split_ready_to_land(env, monkeypatch):
    state, _, _ = env
    added = record_landings(monkeypatch)
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1}))
    made = page._made
    ask_fit_test(state, page)
    assert page._made is made and page._busy is False
    page.on_message(json.dumps({"type": "land", "way": "project"}))
    assert [path.name for path in added] == ["cube_plates.3mf"]


def test_a_fit_test_that_cannot_be_written_is_reported(env, monkeypatch):
    import color_split.plugin as plugin
    state, _, _ = env

    def disk_full(*args):
        raise OSError("disk full")
    monkeypatch.setattr(plugin.fit_test, "write", disk_full)
    reply = ask_fit_test(state, open_page(state))
    assert reply["type"] == "fit_test_error" and "disk full" in reply["message"]
    assert state.startfiles == []


def test_the_fit_test_is_saved_even_if_its_folder_does_not_open(env):
    state, _, _ = env
    state.deny_startfile = True
    assert ask_fit_test(state, open_page(state))["type"] == "fit_test_saved"


def test_page_reports_bad_input_and_cancel(env):
    state, _, _ = env
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1, "surface_thickness": 50}))
    assert state.page_posts[-1]["type"] == "error"
    page._cancel = False
    import color_split.plugin as plugin
    original = plugin.pipeline.run

    def cancelling(*a, progress, **k):
        page.on_message(json.dumps({"type": "cancel"}))
        return original(*a, progress=progress, **k)
    plugin.pipeline.run = cancelling
    try:
        page.on_message(json.dumps({"type": "split", "index": 1}))
    finally:
        plugin.pipeline.run = original
    assert state.page_posts[-1] == {"type": "error", "message": "Canceled; nothing was written."}


def test_page_shows_only_measured_motion_and_handles_every_reply():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "color_split" / "ui" / "page.html").read_text("utf-8")
    assert "@keyframes" not in html and "transition:" not in html and "animation" not in html
    for reply in ("objects", "colors", "scan_error", "scene", "scene_chunk", "scene_error", "progress",
                  "done", "ready_to_land", "landed", "fit_test_saved", "fit_test_error", "error"):
        assert re.search(PAGE_HANDLER.format(reply), html), reply


def test_wheel_config_ships_every_page():
    # the tab's page and the dialog must both be packaged (a missing one gives a blank tab)
    import tomllib
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    patterns = tomllib.loads((root / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]["color_split.ui"]
    pages = sorted(p.name for p in (root / "color_split" / "ui").glob("*.html"))
    assert pages == ["dialog.html", "guide.html", "page.html"]
    assert all(any(Path(p).match(pattern) for pattern in patterns) for p in ("icon.svg", "viewer.js"))
    assert all(any(Path(p).match(pattern) for pattern in patterns) for p in pages)


def test_tab_icon_is_the_packaged_svg(env):
    import os
    import color_split.plugin as plugin
    name = plugin._icon_name()
    assert name.endswith("icon.svg") and os.path.exists(name)


def fixture_shares(tmp):
    """The surface shares of the env fixture, in percent, measured here independently."""
    import numpy as np
    V, F = to_mesh(tower())
    tri = V[F]
    area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    c = tri.mean(axis=1)
    painted = in_tower(c) & (c[:, 2] > 10 + 1e-6)
    return 100 * area[~painted].sum() / area.sum(), 100 * area[painted].sum() / area.sum()


def test_page_scan_reports_the_colours_found(env):
    state, _, tmp = env
    page = open_page(state)
    page.on_message(json.dumps({"type": "scan", "index": 1, "seq": 7}))
    reply = last(state, "colors")
    base, painted = fixture_shares(tmp)
    assert reply["type"] == "colors" and reply["seq"] == 7 and reply["index"] == 1
    assert reply["name"] == "cube"
    assert reply["base"]["filament"] == 1
    assert reply["base"]["color"] == "#F2F2F2" and reply["base"]["preset"] == "Generic PLA"
    assert reply["base"]["share"] == pytest.approx(base, abs=0.05)
    assert [c["filament"] for c in reply["colors"]] == [2]
    assert reply["colors"][0]["color"] == "#E53935"
    assert reply["colors"][0]["preset"] == "Generic PETG"
    assert reply["colors"][0]["share"] == pytest.approx(painted, abs=0.05)
    assert list((tmp / "storage" / "tmp").glob("*.3mf")) == []  # the scan leaves nothing behind


def test_page_scan_failure_is_reported_with_its_seq(env, monkeypatch):
    state, _, _ = env
    import color_split.plugin as plugin
    monkeypatch.setattr(plugin.pipeline, "scan",
                        lambda *a: (_ for _ in ()).throw(ValueError("bad paint")))
    page = open_page(state)
    page.on_message(json.dumps({"type": "scan", "index": 1, "seq": 3}))
    assert state.page_posts[-1]["type"] == "scan_error"
    assert state.page_posts[-1]["seq"] == 3 and "bad paint" in state.page_posts[-1]["message"]


def test_page_scan_is_refused_while_splitting(env):
    state, _, _ = env
    page = open_page(state)
    page._busy = True
    exports = len(state.exports)
    page.on_message(json.dumps({"type": "scan", "index": 1, "seq": 1}))
    assert len(state.exports) == exports  # the plate is not exported in the middle of a split
    assert state.page_posts == []


def test_page_scan_bad_index_is_a_message_not_a_crash(env):
    state, _, _ = env
    page = open_page(state)
    page.on_message(json.dumps({"type": "scan", "index": 9, "seq": 2}))
    assert state.page_posts[-1]["type"] == "scan_error"


def test_filament_colours_missing_still_scans(env):
    state, _, _ = env
    state.filaments = []
    page = open_page(state)
    page.on_message(json.dumps({"type": "scan", "index": 1, "seq": 1}))
    reply = last(state, "colors")
    assert reply["colors"][0]["color"] is None and reply["colors"][0]["preset"] is None


def test_done_says_what_became_of_each_colour(env, monkeypatch):
    state, _, _ = env
    import color_split.plugin as plugin
    monkeypatch.setattr(plugin.plate, "add_to_plate", lambda paths: True)
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1}))
    done = last(state, "done")
    assert done["type"] == "done" and done["base"]["filament"] == 1
    assert [(c["filament"], c["outcome"]) for c in done["found"]] == [(2, "part")]
    assert done["project"] == "cube_split.3mf"
    rows = {p["filament"]: p for p in done["parts"]}
    assert rows[None]["color"] == "#F2F2F2" and rows[2]["color"] == "#E53935"


def test_done_marks_a_colour_with_no_part_as_paint(env, monkeypatch):
    state, _, tmp = env
    import color_split.plugin as plugin
    original = plugin.pipeline.run

    def no_part(*a, **k):
        summary = original(*a, **k)
        summary.files = [f for f in summary.files if "_color" not in f.stem]
        return summary
    monkeypatch.setattr(plugin.pipeline, "run", no_part)
    monkeypatch.setattr(plugin.plate, "add_to_plate", lambda paths: True)
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1}))
    assert [(c["filament"], c["outcome"]) for c in last(state, "done")["found"]] == [(2, "paint")]


# --- suggested print settings ----------------------------------------------------------------

def split_on_plate(state, monkeypatch):
    import color_split.plugin as plugin
    monkeypatch.setattr(plugin.plate, "add_to_plate", lambda paths: True)
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1}))
    assert last(state, "done")
    return page


def ask_advice(state, page):
    page.on_message(json.dumps({"type": "advice"}))
    reply = state.page_posts[-1]
    assert reply["type"] == "advice"
    return reply


def apply_first(state, page):
    page.on_message(json.dumps({"type": "apply_suggestion", "index": 0, "key": "enable_prime_tower"}))
    assert page.wait_for_apply(2.0)
    return state.page_posts[-1]


def test_advice_before_any_split_is_empty(env):
    state, _, _ = env
    assert ask_advice(state, open_page(state))["rows"] == []


def test_two_filament_split_with_tower_off_suggests_the_tower(env, monkeypatch):
    state, _, _ = env
    reply = ask_advice(state, split_on_plate(state, monkeypatch))
    assert reply["preset"] == "0.20mm Standard @BBL X1C"
    [row] = reply["rows"]
    assert (row["key"], row["before"], row["after"]) == ("enable_prime_tower", "Off", "On")


def test_tower_already_on_suggests_nothing(env, monkeypatch):
    state, _, _ = env
    state.process["enable_prime_tower"] = "1"
    assert ask_advice(state, split_on_plate(state, monkeypatch))["rows"] == []


def test_apply_yes_writes_a_string_and_the_row_goes(env, monkeypatch):
    state, _, _ = env
    page = split_on_plate(state, monkeypatch)
    state.reply = "yes"
    assert apply_first(state, page) == {"type": "applied", "index": 0}
    assert state.commits == [{"enable_prime_tower": "1"}]
    text, icon = state.messages[-1]
    assert icon == "question" and '"0.20mm Standard @BBL X1C"' in text
    assert ask_advice(state, page)["rows"] == []


def test_apply_no_changes_nothing(env, monkeypatch):
    state, _, _ = env
    page = split_on_plate(state, monkeypatch)
    state.reply = "no"
    assert apply_first(state, page) == {"type": "apply_canceled"}
    assert state.commits == [] and state.process["enable_prime_tower"] == "0"


def test_apply_a_row_no_longer_shown_is_refused(env, monkeypatch):
    state, _, _ = env
    page = split_on_plate(state, monkeypatch)
    state.process["enable_prime_tower"] = "1"  # the user turned it on by hand meanwhile
    state.reply = "yes"
    assert apply_first(state, page) == {"type": "apply_canceled"}
    assert state.commits == [] and len(state.messages) == 0


def test_apply_write_failure_is_reported(env, monkeypatch):
    state, _, _ = env
    page = split_on_plate(state, monkeypatch)
    state.reply, state.commit_error = "yes", ValueError("bad value")
    reply = apply_first(state, page)
    assert reply["type"] == "apply_error" and "bad value" in reply["text"]


def test_apply_canceled_by_host_is_not_an_error(env, monkeypatch):
    state, _, _ = env
    page = split_on_plate(state, monkeypatch)
    state.reply, state.commit_error = "yes", RuntimeError("the update was canceled")
    assert apply_first(state, page) == {"type": "apply_canceled"}


def test_page_handles_the_apply_replies():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "color_split" / "ui" / "page.html").read_text("utf-8")
    for reply in ("advice", "applied", "apply_canceled", "apply_error"):
        assert re.search(PAGE_HANDLER.format(reply), html), reply


def test_the_dowels_file_is_shown_as_dowels_in_the_base_filament(env):
    from pathlib import Path
    from types import SimpleNamespace
    plugin = sys.modules["color_split.plugin"]  # loaded by env
    summary = SimpleNamespace(files=[Path("cube_base.stl"), Path("cube_dowels.stl")], base=1,
                              volumes={"cube_dowels.stl": 112.0}, pieces={"cube_dowels.stl": 2})
    rows = plugin._part_rows(summary)
    assert rows[1]["label"] == "Dowels" and rows[1]["filament"] is None and rows[1]["pieces"] == 2


def test_the_split_project_names_the_host_version(env, monkeypatch):
    import zipfile
    state, _, tmp = env
    sys.modules["orca"].host.app_info = lambda: {"version": "2.5.2"}
    split_on_plate(state, monkeypatch)
    project = tmp / "storage" / "out" / "cube" / "cube_split.3mf"
    with zipfile.ZipFile(project) as archive:
        assert '<metadata name="OrcaSlicer">2.5.2</metadata>' in archive.read("3D/3dmodel.model").decode()


def test_page_options_for_dowels_and_laying_flat_reach_the_split(env, monkeypatch):
    state, _, _ = env
    import color_split.plugin as plugin
    monkeypatch.setattr(plugin.plate, "add_to_plate", lambda paths: True)
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1, "dowel_fit": "off", "lay_flat": False}))
    done = last(state, "done")
    assert done["type"] == "done" and done["laid_flat"] is False
    assert [row["label"] for row in done["parts"]] == ["Base", "Filament 2"]  # no Dowels row
    page.on_message(json.dumps({"type": "split", "index": 1}))
    done = last(state, "done")
    assert done["laid_flat"] is True and done["parts"][-1]["label"] == "Dowels"


def test_page_refuses_an_unknown_dowel_fit(env):
    state, _, _ = env
    page = open_page(state)
    page.on_message(json.dumps({"type": "split", "index": 1, "dowel_fit": "tight"}))
    assert state.page_posts[-1]["type"] == "error" and "dowel" in state.page_posts[-1]["message"]
    assert state.exports == []


def test_the_parts_are_set_in_rows_as_wide_as_the_printers_bed(env, monkeypatch):
    from color_split import threemf
    state, _, tmp = env
    state.process["printable_area"] = "0x0,40x0,40x40,0x40"
    split_on_plate(state, monkeypatch)
    project = tmp / "storage" / "out" / "cube" / "cube_split.3mf"
    xs = [threemf.read_object(project, index).V[:, 0] for index, _ in threemf.list_objects(project)]
    assert max(x.max() for x in xs) - min(x.min() for x in xs) <= 20 + 1e-6  # 40 less the margins
