import numpy as np
import pytest

from color_split import dowels, notes, paint, pipeline, threemf
from color_split.__main__ import main
from color_split.solids import edge_components, stl_defects, to_mesh
from color_split.stl import read_stl
from tests.fixtures.make_3mf import TOP, Obj, cube, write_3mf
from tests.test_features import PART, in_tower, tower


def tower_3mf(tmp_path, state=2, extruder=1, name="tower"):
    V, F = to_mesh(tower())
    c = V[F].mean(axis=1)
    painted = in_tower(c) & (c[:, 2] > 10 + 1e-6)
    codes = [format(state << 2, "X") if p else None for p in painted]
    write_3mf(tmp_path / "p.3mf", [Obj(name, V, F, codes, extruder=extruder)])
    return tmp_path / "p.3mf"


def test_writes_base_and_colour_part(tmp_path):
    summary = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out")
    assert sorted(p.name for p in summary.files) == ["tower_base.stl", "tower_color2.stl", "tower_dowels.stl"]
    hole = np.pi * (dowels.DOWEL_DIAMETER_MM / 2 + dowels.CLEARANCE_MM) ** 2 * (max(dowels.DEPTHS_MM) + dowels.RELIEF_MM)
    assert summary.volumes["tower_color2.stl"] == pytest.approx(PART - hole, rel=0.01)
    assert any("1 dowel, 3 mm thick" in w for w in summary.warnings)
    for path in summary.files:
        V, F = read_stl(path)
        assert stl_defects(V, F) == 0, path.name
        assert len(np.unique(edge_components(F))) == 1, path.name  # as OrcaSlicer splits


def test_own_extruder_paint_merges_into_base(tmp_path):
    summary = pipeline.run(tower_3mf(tmp_path, state=1, extruder=1), 0, tmp_path / "out")
    assert [p.name for p in summary.files] == ["tower_base.stl"]
    assert summary.warnings  # tells the user there was nothing to split


def test_surface_paint_is_reported(tmp_path):
    V, F = cube(20)
    codes = [None] * 12
    for i in TOP:
        codes[i] = "8"
    write_3mf(tmp_path / "p.3mf", [Obj("cube", V, F, codes)])
    summary = pipeline.run(tmp_path / "p.3mf", 0, tmp_path / "out")
    assert [p.name for p in summary.files] == ["cube_base.stl"]
    assert any("stays painted on the base" in w for w in summary.warnings)


def test_cancel_writes_nothing(tmp_path):
    with pytest.raises(pipeline.Cancelled):
        pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out",
                     progress=lambda step, total, msg: step < 2)
    assert not (tmp_path / "out").exists() or not any((tmp_path / "out").iterdir())


def test_cli_list_and_run(tmp_path, capsys):
    path = tower_3mf(tmp_path)
    assert main([str(path), "--list"]) == 0
    assert "tower" in capsys.readouterr().out
    assert main([str(path), "--object", "0", "--out", str(tmp_path / "cli")]) == 0
    assert (tmp_path / "cli" / "tower_color2.stl").exists()


def test_stale_files_removed(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "tower_color3.stl").write_bytes(b"old")
    pipeline.run(tower_3mf(tmp_path), 0, out)
    assert not (out / "tower_color3.stl").exists()


def test_project_3mf_holds_every_part_on_its_extruder(tmp_path):
    import xml.etree.ElementTree as ET
    import zipfile

    from color_split import threemf
    summary = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out")
    assert summary.project.name == "tower_split.3mf"
    # the part objects together have the volume of the original
    volume = 0.0
    for index, _ in threemf.list_objects(summary.project):
        back = threemf.read_object(summary.project, index)
        c = back.V[back.F]
        volume += np.einsum("ij,ij->i", c[:, 0], np.cross(c[:, 1], c[:, 2])).sum() / 6
    assert volume == pytest.approx(sum(summary.volumes.values()), rel=1e-4)
    with zipfile.ZipFile(summary.project) as z:
        root = ET.fromstring(z.read("Metadata/model_settings.config"))
        app = z.read("3D/3dmodel.model").decode()
    extruders = {p.find("metadata[@key='name']").get("value"): p.find("metadata[@key='extruder']").get("value")
                 for p in root.iter("part")}
    assert extruders == {"tower base": "1", "tower #1 (filament 2)": "2",
                         "tower dowel for #1 (8 mm)": "1"}
    assert "BambuStudio-02." in app  # older versions load as geometry only


def test_parts_keep_their_own_filament(tmp_path):
    from color_split import project3mf, threemf
    from color_split.solids import to_mesh
    # one object, two parts: a tower block on filament 1 (painted tower on 2) and a
    # separate cube set to filament 3, unpainted
    V, F = to_mesh(tower())
    c = V[F].mean(axis=1)
    codes = ["8" if p else None for p in in_tower(c) & (c[:, 2] > 10 + 1e-6)]
    Vc, Fc = cube(5)
    path = project3mf.write_project(tmp_path / "two.3mf", "two", [
        project3mf.Part("block", V, F, 1, codes),
        project3mf.Part("cube", Vc + [30, 0, 0], Fc, 3)])
    obj = threemf.read_object(path, 0)
    assert sorted(set(obj.part_extruders.tolist())) == [1, 3]
    summary = pipeline.run(path, 0, tmp_path / "out")
    names = sorted(p.name for p in summary.files)
    assert names == ["two_base.stl", "two_color2.stl", "two_color3.stl", "two_dowels.stl"]
    assert summary.volumes["two_color3.stl"] == pytest.approx(125, rel=1e-6)


def test_every_piece_is_its_own_part_in_the_project(tmp_path):
    import xml.etree.ElementTree as ET
    import zipfile

    from color_split import project3mf
    from color_split.solids import to_mesh
    V, F = to_mesh(tower())
    c = V[F].mean(axis=1)
    codes = ["8" if p else None for p in in_tower(c) & (c[:, 2] > 10 + 1e-6)]
    Vc, Fc = cube(5)
    # a second, separate painted cube: color 2 has two pieces
    codes2 = ["8"] * len(Fc)
    path = project3mf.write_project(tmp_path / "p.3mf", "p", [
        project3mf.Part("block", V, F, 1, codes), project3mf.Part("cube", Vc + [30, 0, 0], Fc, 1, codes2)])
    summary = pipeline.run(path, 0, tmp_path / "out")
    with zipfile.ZipFile(summary.project) as z:
        root = ET.fromstring(z.read("Metadata/model_settings.config"))
    names = [p.find("metadata[@key='name']").get("value") for p in root.iter("part")]
    assert names == ["p base", "p #1 (filament 2)", "p #2 (filament 2)", "p dowel for #1 (8 mm)"]


def test_project_3mf_bakes_the_layout_into_the_meshes(tmp_path):
    """OrcaSlicer drops a build item's placement when it imports into an open project, so the
    rows are written into the vertices and every item keeps an identity placement."""
    import zipfile

    from color_split import threemf
    summary = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out")
    with zipfile.ZipFile(summary.project) as z:
        model = z.read("3D/3dmodel.model").decode()
    assert model.count('transform="1 0 0 0 1 0 0 0 1 0.000000 0.000000 0.000000"') == model.count("<item ")
    base = threemf.read_object(summary.project, 0)
    assert base.V.min(axis=0) == pytest.approx([0, 0, 0], abs=1e-6)  # OrcaSlicer centers the file


def painted_areas(project):
    """{state: area} over every object of a written project, decoded the way OrcaSlicer does."""
    totals = {}
    for index, _ in threemf.list_objects(project):
        obj = threemf.read_object(project, index)
        leaves, states = paint.split_mesh(obj.V, obj.F, obj.codes)
        area = 0.5 * np.linalg.norm(np.cross(leaves[:, 1] - leaves[:, 0], leaves[:, 2] - leaves[:, 0]), axis=1)
        for s in np.unique(states):
            totals[int(s)] = totals.get(int(s), 0.0) + float(area[states == s].sum())
    return totals


def test_surface_paint_stays_painted_in_project(tmp_path):
    V, F = cube(20)
    codes = [None] * 12
    for i in TOP:
        codes[i] = "8"
    write_3mf(tmp_path / "p.3mf", [Obj("cube", V, F, codes)])
    summary = pipeline.run(tmp_path / "p.3mf", 0, tmp_path / "out")
    assert painted_areas(summary.project).get(2) == pytest.approx(400)


def test_brush_detail_survives_in_project(tmp_path):
    V, F = cube(20)
    codes = [None] * 12
    codes[TOP[0]] = "00083"  # split in four, one child painted with filament 2
    write_3mf(tmp_path / "p.3mf", [Obj("cube", V, F, codes)])
    summary = pipeline.run(tmp_path / "p.3mf", 0, tmp_path / "out")
    assert painted_areas(summary.project).get(2) == pytest.approx(200 / 4)


def test_cut_feature_leaves_no_paint_but_other_paint_stays(tmp_path):
    V, F = to_mesh(tower())
    c = V[F].mean(axis=1)
    codes = np.full(len(F), None, dtype=object)
    codes[in_tower(c) & (c[:, 2] > 10 + 1e-6)] = "8"
    bottom = c[:, 2] < 1e-6
    codes[bottom] = "0C"  # filament 3 on the underside: surface paint
    write_3mf(tmp_path / "p.3mf", [Obj("tower", V, F, list(codes))])
    summary = pipeline.run(tmp_path / "p.3mf", 0, tmp_path / "out")
    assert "tower_color2.stl" in summary.volumes
    corners = V[F[bottom]]
    want = 0.5 * np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1).sum()
    areas = painted_areas(summary.project)  # the base and the color-2 part
    assert areas.get(3) == pytest.approx(want)
    assert areas.get(2, 0) == 0  # the color-2 part is a part on its filament, not paint


def test_raised_surface_paint_is_not_also_painted(tmp_path):
    V, F = cube(20)
    codes = [None] * 12
    for i in TOP:
        codes[i] = "8"
    write_3mf(tmp_path / "p.3mf", [Obj("cube", V, F, codes)])
    summary = pipeline.run(tmp_path / "p.3mf", 0, tmp_path / "out", surface_mode="raise")
    assert "cube_color2.stl" in summary.volumes
    assert 2 not in painted_areas(summary.project)


def sphere_3mf(tmp_path, pupil_z):
    """A sphere with a painted cap (color 3) and, inside it, a smaller cap of color 2."""
    import manifold3d
    V, F = to_mesh(manifold3d.Manifold.sphere(10, 256).translate((0, 0, 10)))
    c = V[F].mean(axis=1)
    codes = np.full(len(F), None, dtype=object)
    codes[c[:, 2] > 17] = "0C"
    codes[c[:, 2] > pupil_z] = "8"
    write_3mf(tmp_path / "p.3mf", [Obj("ball", V, F, list(codes))])
    return tmp_path / "p.3mf", 2 * np.pi * 10 * (20 - pupil_z)


def test_paint_on_a_smooth_body_is_cut_along_its_border(tmp_path):
    path, _ = sphere_3mf(tmp_path, 25.0)  # no pupil: every triangle above 17 is color 3
    summary = pipeline.run(path, 0, tmp_path / "out")
    assert "ball_color3.stl" in summary.volumes
    cap = np.pi * 3 ** 2 * (3 * 10 - 3) / 3
    assert summary.volumes["ball_color3.stl"] == pytest.approx(cap, rel=0.25)
    for p in summary.files:
        V, F = read_stl(p)
        assert stl_defects(V, F) == 0, p.name


def test_too_thin_colour_stays_painted_on_its_part(tmp_path):
    path, area = sphere_3mf(tmp_path, 19.97)
    summary = pipeline.run(path, 0, tmp_path / "out")
    assert "ball_color2.stl" not in summary.volumes and "ball_color3.stl" in summary.volumes
    assert any("too thin" in w for w in summary.warnings)
    assert painted_areas(summary.project).get(2, 0) == pytest.approx(area, rel=0.3)


def spotted_sphere_3mf(tmp_path, ring_hole=0.0):
    """A sphere with a painted half (color 3) and two spots of color 2 on it. `ring_hole` leaves
    the middle of the spots in color 3, which makes them rings."""
    import manifold3d
    V, F = to_mesh(manifold3d.Manifold.sphere(10, 128).translate((0, 0, 10)))
    c = V[F].mean(axis=1)
    codes = np.full(len(F), None, dtype=object)
    codes[c[:, 2] > 10] = "0C"
    for side in (-1, 1):
        away = np.linalg.norm(c - (side * 7.07, 0, 17.07), axis=1)
        codes[(away < 3) & (away >= ring_hole)] = "8"
    write_3mf(tmp_path / "p.3mf", [Obj("ball", V, F, list(codes))])
    return tmp_path / "p.3mf"


def test_every_spot_on_a_colored_part_is_cut_out(tmp_path):
    summary = pipeline.run(spotted_sphere_3mf(tmp_path), 0, tmp_path / "out")
    assert summary.pieces["ball_color2.stl"] == 2 and summary.pieces["ball_color3.stl"] == 1
    for p in summary.files:
        V, F = read_stl(p)
        assert stl_defects(V, F) == 0, p.name


def test_a_color_that_cannot_be_cut_out_of_a_part_stays_painted_on_it(tmp_path):
    summary = pipeline.run(spotted_sphere_3mf(tmp_path, ring_hole=1.5), 0, tmp_path / "out")
    assert "ball_color2.stl" not in summary.volumes
    rings = 2 * np.pi * (3 ** 2 - 1.5 ** 2)
    assert painted_areas(summary.project).get(2, 0) == pytest.approx(rings, rel=0.3)
    assert any("stays painted on the color 3 part" in w for w in summary.warnings)


@pytest.mark.parametrize("small_radius", [0.7, 0.9])
def test_a_detail_too_small_to_cut_out_stays_painted_beside_a_large_one(tmp_path, small_radius):
    """One color, two spots on another colored part: the large one becomes a part, the small one
    is under the smallest part's volume and must not lose its color without a word."""
    import manifold3d
    V, F = to_mesh(manifold3d.Manifold.sphere(10, 256).translate((0, 0, 10)))
    c = V[F].mean(axis=1)
    codes = np.full(len(F), None, dtype=object)
    codes[c[:, 2] > 10] = "0C"
    codes[np.linalg.norm(c - (7.07, 0, 17.07), axis=1) < 3] = "8"
    small = np.linalg.norm(c - (-7.07, 0, 17.07), axis=1) < small_radius
    codes[small] = "8"
    area = 0.5 * np.linalg.norm(np.cross(V[F[small, 1]] - V[F[small, 0]],
                                         V[F[small, 2]] - V[F[small, 0]]), axis=1).sum()
    write_3mf(tmp_path / "p.3mf", [Obj("ball", V, F, list(codes))])
    summary = pipeline.run(tmp_path / "p.3mf", 0, tmp_path / "out")
    assert summary.pieces["ball_color2.stl"] == 1
    assert painted_areas(summary.project).get(2, 0) == pytest.approx(area, rel=0.3)
    assert any("stays painted on the color 3 part" in w for w in summary.warnings)


def object_boxes(project) -> dict:
    """name -> (lowest corner, highest corner) of every object in a split project."""
    from color_split import threemf
    boxes = {}
    for index, name in threemf.list_objects(project):
        obj = threemf.read_object(project, index)
        assert len(set(obj.part_extruders.tolist())) == 1
        boxes[name] = (obj.V.min(axis=0), obj.V.max(axis=0))
    return boxes


def test_each_part_is_its_own_object_in_a_row_on_the_bed(tmp_path):
    """Color Split is for printing the parts apart: every part is an object of its own, resting
    on the bed, set side by side with a gap between neighbors."""
    summary = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out")
    boxes = object_boxes(summary.project)
    assert list(boxes) == ["tower base", "tower #1 (filament 2)", "tower dowel for #1 (8 mm)"]
    for lo, _ in boxes.values():
        assert lo[2] == pytest.approx(0, abs=1e-6)
    row = list(boxes.values())
    for left, right in zip(row, row[1:]):
        assert right[0][0] >= left[1][0] + pipeline.PART_GAP_MM - 1e-6
        assert right[1][1] == pytest.approx(left[1][1], abs=1e-6)  # back edges on one line


def test_parts_wrap_into_rows_that_fit_the_bed(tmp_path):
    """OrcaSlicer centers what it imports on the bed, so the parts must fit it as a group."""
    bed = 40.0
    summary = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out", bed_width=bed)
    boxes = object_boxes(summary.project)
    lo = np.min([b[0] for b in boxes.values()], axis=0)
    hi = np.max([b[1] for b in boxes.values()], axis=0)
    assert hi[0] - lo[0] <= bed - 2 * pipeline.BED_MARGIN_MM + 1e-6
    base, colour, dowel = boxes.values()
    assert colour[1][1] <= base[0][1] - pipeline.PART_GAP_MM + 1e-6  # the next row, in front
    assert dowel[1][1] == pytest.approx(colour[1][1], abs=1e-6)       # shares it with the dowel
    assert dowel[0][0] >= colour[1][0] + pipeline.PART_GAP_MM - 1e-6


def _model_xml(project) -> str:
    import zipfile
    with zipfile.ZipFile(project) as archive:
        return archive.read("3D/3dmodel.model").decode("utf-8")


def test_the_project_carries_the_running_orcaslicer_version(tmp_path):
    """OrcaSlicer opens a "generated by an old OrcaSlicer version" box for a project older
    than itself (Plater.cpp, load_files); one naming the running version imports without it."""
    summary = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out", orca_version="2.5.2")
    assert '<metadata name="OrcaSlicer">2.5.2</metadata>' in _model_xml(summary.project)


def test_a_version_that_is_not_a_version_is_not_written(tmp_path):
    from color_split import project3mf
    summary = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out", orca_version='2.5"><x')
    assert f'<metadata name="OrcaSlicer">{project3mf.ORCA_VERSION}</metadata>' in _model_xml(summary.project)


def sideways_tower_3mf(tmp_path):
    """The tower fixture turned so its tower sticks out of the block's +x wall."""
    V, F = to_mesh(tower())
    V = np.column_stack([V[:, 2], V[:, 1], 20 - V[:, 0]])  # a quarter turn about y, back on z=0
    c = V[F].mean(axis=1)
    painted = (c[:, 0] > 10 + 1e-6) & np.all((c[:, 1:] > 7 - 1e-6) & (c[:, 1:] < 13 + 1e-6), axis=1)
    write_3mf(tmp_path / "side.3mf", [Obj("side", V, F, ["8" if p else None for p in painted])])
    return tmp_path / "side.3mf"


def colour_part_height(project) -> float:
    from color_split import threemf
    [index] = [i for i, name in threemf.list_objects(project) if "#" in name and "dowel" not in name]
    part = threemf.read_object(project, index)
    assert part.V[:, 2].min() == pytest.approx(0, abs=1e-6)
    return float(part.V[:, 2].max())


def test_a_colour_part_from_a_side_wall_is_laid_on_the_face_that_met_the_base(tmp_path):
    from color_split import features
    summary = pipeline.run(sideways_tower_3mf(tmp_path), 0, tmp_path / "out")
    assert colour_part_height(summary.project) == pytest.approx(8 - features.LIFT, abs=0.05)
    assert any("1 color part" in w and "flat" in w for w in summary.warnings)


def test_laying_flat_can_be_turned_off(tmp_path):
    summary = pipeline.run(sideways_tower_3mf(tmp_path), 0, tmp_path / "out", lay_flat=False)
    assert colour_part_height(summary.project) == pytest.approx(6, abs=0.05)  # as on the model
    assert not any("flat on the bed" in w for w in summary.warnings)


def test_dowels_can_be_turned_off(tmp_path):
    summary = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out", dowel_fit="off")
    assert sorted(p.name for p in summary.files) == ["tower_base.stl", "tower_color2.stl"]
    assert summary.volumes["tower_color2.stl"] == pytest.approx(PART, rel=1e-3)
    assert not any("dowel" in w for w in summary.warnings)


def test_a_looser_dowel_fit_takes_more_out_of_the_parts(tmp_path):
    snug = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "snug", dowel_fit="snug")
    loose = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "loose", dowel_fit="loose")
    assert loose.volumes["tower_color2.stl"] < snug.volumes["tower_color2.stl"]


def test_an_unknown_dowel_fit_is_refused(tmp_path):
    with pytest.raises(ValueError, match="dowel"):
        pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out", dowel_fit="tight")


def test_supports_are_named_in_the_notes_and_only_for_parts_that_need_them(tmp_path):
    flat = pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "flat")
    assert not any(part.part.supports for part in flat.parts)
    assert not any("supports" in note for note in flat.warnings)
    flat.parts[1].part.supports = True
    assert notes.about_supports(flat.parts) == [
        "supports are turned on for #1: part of it starts in mid-air"]


def test_progress_only_moves_forward_and_counts_the_cuts(tmp_path):
    heard = []
    pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out",
                 progress=lambda *said: heard.append(said) or True)
    places = [step for step, _, _ in heard]
    assert places == sorted(places) and places[-1] < pipeline.STEPS + 1
    cuts = [message for _, _, message in heard if message.startswith("cutting piece")]
    assert cuts == [f"cutting piece {n} of {len(cuts)}" for n in range(1, len(cuts) + 1)] != []


@pytest.mark.parametrize("message", ["cutting piece", "fitting dowels", "preparing the parts"])
def test_a_cancel_is_heard_during_the_long_steps(tmp_path, message):
    with pytest.raises(pipeline.Cancelled):
        pipeline.run(tower_3mf(tmp_path), 0, tmp_path / "out",
                     progress=lambda step, total, said: not said.startswith(message))
    assert not list((tmp_path / "out").glob("*.stl"))
