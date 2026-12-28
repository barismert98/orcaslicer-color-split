# SPDX-License-Identifier: GPL-3.0-or-later
"""Color Split for OrcaSlicer: a "Color Split" tab (Pages capability) and the same split in the
Plugins menu (Script capability, a dialog).

Thread rules (OrcaSlicer v2.5): ``execute()`` runs on its own worker thread and only opens the
dialog. Window and page messages arrive on the UI thread, which is the only place the model
may be read and ``export_3mf_copy`` may be called. The heavy split runs on a background thread
(``request_permissions(threading=True)`` at load); the page hears about progress through
``post_message``, which OrcaSlicer forwards to the UI thread.
"""
from __future__ import annotations

import base64
import json
import logging
import logging.handlers
import os
import re
import threading
from dataclasses import dataclass
from functools import partial
from importlib import resources
from pathlib import Path

import orca

from . import fit_test, guide, landing, layout, messages, pipeline, plate, settings_advice, view
from .pipeline import _safe
from .solids import NotManifoldError
from .threemf import ThreeMFError

TITLE = "Color Split"
log = logging.getLogger("color_split")

# Apply on a suggested setting: a yes/no box, then the write on its own short-lived thread.
CONFIRM_BUTTONS = "yes_no"
CONFIRM_ICON = "question"
CONFIRM_YES = "yes"
USER_CANCELED_MARK = "was canceled"  # the host's RuntimeError text when the user stops a write
APPLY_JOIN_TIMEOUT_SECONDS = 2.0
APPLY_CANCELED = {"type": "apply_canceled"}
BED_SHAPE_KEY = "printable_area"  # the bed's corners in the printer preset

# The two ways the tab lands a split, and how the 3MF of each is named.
LAND_AS_PROJECT, LAND_ON_PLATE = "project", "plate"
LANDING_FILES = {LAND_AS_PROJECT: "plates", LAND_ON_PLATE: "parts"}
NO_ROOM = ("There is no room beside what stands on the plate, so nothing was sent. Make room and press "
           "“Add to this plate” again, or press “Open as a project”: it gives the parts plates of their own.")
PATH_COPIED = "Path copied."
PATH_NOT_COPIED = "Couldn't copy the path. Open the folder to find your file."


def _start_thread(fn) -> None:
    threading.Thread(target=fn, name="color_split", daemon=True).start()


def _open_folder(path: str) -> None:
    os.startfile(path)  # noqa: S606 — opens Explorer; OrcaSlicer asks the user for permission


def _copy_to_clipboard(text: str) -> bool:
    """Put ``text`` on the Windows clipboard; False when that is not possible."""
    try:
        import ctypes
        from ctypes import wintypes
        user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
        # 64-bit handles: without explicit types ctypes truncates them to int
        kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
        kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
        user32.SetClipboardData.restype = wintypes.HANDLE
        data = text.encode("utf-16-le") + b"\0\0"
        handle = kernel32.GlobalAlloc(0x0042, len(data))  # GMEM_MOVEABLE | GMEM_ZEROINIT
        ctypes.memmove(kernel32.GlobalLock(handle), data, len(data))
        kernel32.GlobalUnlock(handle)
        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            return bool(user32.SetClipboardData(13, handle))  # CF_UNICODETEXT
        finally:
            user32.CloseClipboard()
    except Exception:  # noqa: BLE001 - not Windows, or the host blocks it: just skip
        return False


def _storage() -> Path:
    # Only valid inside a plugin callback (execute, on_load, ...): OrcaSlicer resolves the
    # plugin from a thread-local context that window callbacks and plugin threads do not have.
    return Path(orca.host.plugin.storage())


def _setup_logging(storage: Path) -> None:
    target = str(storage / "color_split.log")
    for h in list(log.handlers):
        if getattr(h, "_color_split", False):
            if getattr(h, "baseFilename", None) == target:
                return
            log.removeHandler(h)  # left by another version of the plugin in this session
    try:
        handler = logging.handlers.RotatingFileHandler(storage / "color_split.log",
                                                       maxBytes=1_000_000, backupCount=1)
    except OSError:
        return
    handler._color_split = True
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def _icon_name() -> str:
    """The tab icon. OrcaSlicer strips the extension, adds ".svg" and uses the path as it is
    when that file exists (Slic3r::var), so the plugin's own file works."""
    return Path(str(resources.files("color_split.ui").joinpath("icon.svg"))).as_posix()


def _painted_objects() -> list[dict]:
    return [{"index": i, "name": obj.name}
            for i, obj in enumerate(orca.host.model().objects()) if obj.is_mm_painted()]


def _options(data) -> tuple[int, dict]:
    """(object index, pipeline options) from a dialog or page request; ValueError if invalid."""
    try:
        index = int(data["index"])
        options = {"split_joints": bool(data.get("split_joints", False)),
                   "surface_mode": str(data.get("surface_mode", "paint")),
                   "surface_thickness": float(data.get("surface_thickness", 0.6)),
                   "lay_flat": bool(data.get("lay_flat", True)),
                   "dowel_fit": str(data.get("dowel_fit", "normal"))}
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"invalid request: {exc}") from exc
    if options["surface_mode"] not in ("paint", "raise", "inlay"):
        raise ValueError(f"unknown surface paint mode {options['surface_mode']!r}")
    lo, hi = pipeline.surface.THICKNESS_RANGE
    if not lo <= options["surface_thickness"] <= hi:
        raise ValueError(f"thickness must be between {lo} and {hi} mm")
    fits = (pipeline.DOWELS_OFF, *pipeline.dowels.FITS_MM)
    if options["dowel_fit"] not in fits:
        raise ValueError(f"unknown dowel fit {options['dowel_fit']!r}")
    return index, options


def _host_options() -> dict:
    """UI thread: what the split takes from the running OrcaSlicer, not from the request."""
    try:
        version = str(orca.host.app_info()["version"])
    except Exception:  # noqa: BLE001 - an older host: the project names a built-in version
        version = None
    return {"orca_version": version, "bed_width": _bed_width()}


def _bed_width() -> float | None:
    """UI thread: the bed's size along x from the printer preset's ``printable_area``
    ("0x0,256x0,256x256,0x256"), or None when it cannot be read."""
    try:
        area = str(orca.host.preset_bundle().full_config_value(BED_SHAPE_KEY))
        xs = [float(x) for x in re.findall(r"(-?\d+(?:\.\d+)?)x-?\d+(?:\.\d+)?", area)]
    except Exception:  # noqa: BLE001 - the rows then use a width that fits most beds
        return None
    width = max(xs) - min(xs) if xs else 0.0
    return width if width > 0 else None


def _filaments() -> tuple[list, list]:
    """UI thread: the project's (preset names, hex colors) in slot order; empty if unknown."""
    try:
        bundle = orca.host.preset_bundle()
    except Exception:  # noqa: BLE001 - the numbers are enough without the names
        return [], []
    try:
        names = list(bundle.current_filament_preset_names())
    except Exception:  # noqa: BLE001
        names = []
    try:
        colours = re.findall(r"#[0-9A-Fa-f]{6}", str(bundle.full_config_value("filament_colour")))
    except Exception:  # noqa: BLE001
        colours = []
    return names, colours


def _standing() -> list[layout.Rect]:
    """The ground every object on the plates takes, one rectangle per instance."""
    boxes = [instance.bounding_box() for obj in orca.host.model().objects()
             for instance in obj.instances()]
    return [layout.Rect(box.min[0], box.min[1], box.max[0], box.max[1]) for box in boxes]


def _export(storage_dir: Path, index: int, name: str = "project.3mf") -> tuple[Path, Path]:
    """UI thread: copy the project for the split; return (temporary 3MF, output folder)."""
    tmp = storage_dir / "tmp" / name
    tmp.parent.mkdir(parents=True, exist_ok=True)
    orca.host.plater().export_3mf_copy(str(tmp))
    name = next((o.name for i, o in enumerate(orca.host.model().objects()) if i == index), "object")
    return tmp, storage_dir / "out" / _safe(name)


def _part_rows(summary, filaments: tuple[list, list] = ([], [])) -> list[dict]:
    """One row per written part for the page: what it is, its filament, size and pieces."""
    rows = []
    for path in summary.files:
        stem = path.stem
        if stem.endswith("_base"):
            label, filament = "Base", None
        elif stem.endswith("_dowels"):
            label, filament = "Dowels", None  # printed in the base's filament
        else:
            filament = int(stem.rsplit("_color", 1)[-1]) if "_color" in stem else None
            label = f"Filament {filament}" if filament is not None else stem
        slot = summary.base if filament is None else filament
        rows.append({"label": label, "filament": filament, "file": path.name,
                     "color": messages.swatch(slot, filaments)["color"],
                     "preset": messages.swatch(slot, filaments)["preset"],
                     "volume": round(summary.volumes.get(path.name, 0.0), 1),
                     "pieces": summary.pieces.get(path.name, 1)})
    return rows


def _process_preset() -> tuple[str, str | None]:
    """UI thread: the active process preset's name and its prime-tower value."""
    bundle = orca.host.preset_bundle()
    preset = bundle.current_process_preset()
    return str(preset.name), bundle.full_config_value(settings_advice.PRIME_TOWER_KEY)


def _user_canceled(error: Exception) -> bool:
    return isinstance(error, RuntimeError) and USER_CANCELED_MARK in str(error)


def _import_hint(project: Path, way: str | None = None) -> list[str]:
    """How to open ``project`` by hand, keeping the ``way`` the user picked in the tab; without
    one, how the dialog's file is imported. Puts the path on the clipboard."""
    copied = _copy_to_clipboard(str(project))
    if way is not None:
        steps = {LAND_AS_PROJECT: f"File → Open Project and choose {project.name} "
                                  "to keep the plates separate.",
                 LAND_ON_PLATE: "File → Import → Import 3MF/STL… (Ctrl+I), choose "
                                f"{project.name}, then Import geometry only."}
        return [f"OrcaSlicer did not open the file. Open it yourself: {steps[way]}",
                PATH_COPIED if copied else PATH_NOT_COPIED]
    return ["To add the parts to the plate: File → Import → Import 3MF/STL… (Ctrl+I) and choose "
            f"{project.name}" + (" — its path is on the clipboard, paste it into the file name "
                                 "box." if copied else "."),
            "Each part arrives as its own object, on its own filament.", ""]


def _failure(exc: BaseException) -> str:
    if isinstance(exc, pipeline.Cancelled):
        return "Canceled; nothing was written."
    if isinstance(exc, NotManifoldError):
        return ("The object's mesh is not closed. Repair it first (right-click → Fix model) "
                "and try again.")
    if isinstance(exc, (ThreeMFError, ValueError, OSError)):
        return f"Split failed: {exc}"
    return f"Split failed: {type(exc).__name__}: {exc}"


class SplitPaintedPart(orca.script.ScriptPluginCapabilityBase):
    def get_name(self) -> str:
        return TITLE

    def execute(self):
        self._storage_dir = _storage()  # resolve here: window callbacks have no plugin context
        _setup_logging(self._storage_dir)
        html = resources.files("color_split.ui").joinpath("dialog.html").read_text(encoding="utf-8")
        holder = {}
        holder["window"] = orca.host.ui.create_window(
            html, TITLE, 460, 330,
            on_message=lambda data: self._on_message(holder["window"], data),
            on_close=None, style=orca.host.ui.WINDOW_MODAL,
            on_submit=lambda data: self._on_submit(holder["window"], data))
        return orca.ExecutionResult.success()

    # --- UI thread -------------------------------------------------------------------------
    def _on_message(self, window, data) -> None:
        if not isinstance(data, dict) or data.get("type") != "ready":
            return
        objects = _painted_objects()
        if not objects:
            orca.host.ui.message("No object in this project has color painting.", TITLE)
            window.close()
            return
        window.post({"type": "init", "objects": objects})

    def _on_submit(self, window, data) -> None:
        try:
            index, options = _options(data)
        except ValueError as exc:
            orca.host.ui.message(f"Invalid input: {exc}", TITLE, icon="error")
            return
        options.update(_host_options())
        window.close()
        try:
            tmp, out_dir = _export(self._storage_dir, index)
            _start_thread(lambda: self._run(tmp, index, out_dir, options))
        except Exception as exc:  # noqa: BLE001 - a raise here would only reach OrcaSlicer's log
            log.exception("split could not start")
            orca.host.ui.message(f"Could not start the split: {type(exc).__name__}: {exc}",
                                 TITLE, icon="error")

    # --- background thread -------------------------------------------------------------------
    def _run(self, tmp: Path, index: int, out_dir: Path, options: dict | None = None) -> None:
        try:
            ui = orca.host.ui
            progress = ui.ProgressDialog(TITLE, "Splitting…", pipeline.STEPS + 1,
                                         style=ui.PD_APP_MODAL | ui.PD_CAN_ABORT | ui.PD_AUTO_HIDE)
            try:
                summary = pipeline.run(tmp, index, out_dir,
                                       progress=lambda step, total, msg: progress.update(int(step), msg),
                                       **(options or {}))
            finally:
                progress.close()
        except pipeline.Cancelled:
            orca.host.ui.message("Canceled; nothing was written.", TITLE)
            return
        except NotManifoldError:
            orca.host.ui.message("The object's mesh is not closed. Repair it first "
                                 "(right-click → Fix model) and try again.", TITLE, icon="error")
            return
        except (ThreeMFError, ValueError, OSError) as exc:
            log.exception("split failed")
            orca.host.ui.message(f"Split failed: {exc}", TITLE, icon="error")
            return
        except RuntimeError:
            return  # OrcaSlicer is closing
        except Exception as exc:  # noqa: BLE001 - never let the job thread die silently
            log.exception("split failed")
            try:
                orca.host.ui.message(f"Split failed: {type(exc).__name__}: {exc}", TITLE, icon="error")
            except RuntimeError:
                pass
            return
        finally:
            tmp.unlink(missing_ok=True)
        lines = []
        if summary.project is not None:
            if plate.add_to_plate([summary.project]):
                lines += ["Each part was added to the plate as its own object, on its own "
                          "filament (unsaved: save the project to keep them).", ""]
            else:
                lines += _import_hint(summary.project)
        lines += [f"{p.name}: {summary.volumes[p.name]:.0f} mm³" for p in summary.files]
        lines += [f"Note: {w}" for w in summary.warnings]
        try:
            _open_folder(str(out_dir))
            lines.append(f"Saved to {out_dir}")
        except Exception:  # noqa: BLE001 — permission denied or no shell
            lines.append(f"Saved to {out_dir} (open the folder and drag the files onto the plate)")
        orca.host.ui.message("\n".join(lines), TITLE)


_pages = getattr(orca, "pages", None)

if _pages is not None:
    @dataclass
    class Made:
        """A finished split, kept until the next one so its parts can be put on plates."""
        name: str
        parts: list
        project: Path
        folder: Path
        guide: Path | None       # None when there was no 3D view to put in it
        settings: dict           # the project's settings when it was split, {} if unknown
        orca_version: str | None

    class SplitPaintedPage(_pages.PagesPluginCapabilityBase):
        """The "Color Split" tab: the painted model in 3D, the split as a preview, then the
        parts put on plates in the way the user picks, and a guide to put them together."""

        _storage_dir: Path | None = None
        _cancel = False
        _busy = False
        _scan_no = 0
        _filaments_used = 0     # filaments the last split's parts print in; 0 before a split
        _apply_thread: threading.Thread | None = None   # the one preset write in flight
        _made: Made | None = None   # the last split, for landing its parts

        def get_name(self) -> str:
            return TITLE

        def get_icon(self) -> str:
            try:
                return _icon_name()
            except Exception:  # noqa: BLE001 - a tab without an icon is fine
                return ""

        def _storage(self) -> Path:
            if self._storage_dir is None:
                self._storage_dir = _storage()  # a capability callback: the plugin is known
                _setup_logging(self._storage_dir)
            return self._storage_dir

        def get_ui(self) -> str:
            try:
                self._storage()
            except Exception:  # noqa: BLE001 - resolved again on the first message
                pass
            ui = resources.files("color_split.ui")
            logo = base64.b64encode(ui.joinpath("icon.svg").read_bytes()).decode("ascii")
            page = ui.joinpath("page.html").read_text(encoding="utf-8")
            return page.replace("__ICON__", logo).replace("__VIEWER__", guide.viewer_script())

        def _post(self, data: dict) -> None:
            try:
                self.post_message(data)
            except RuntimeError:
                pass  # the page or OrcaSlicer is closing

        # --- UI thread ---------------------------------------------------------------------
        def on_message(self, message) -> None:
            try:
                data = json.loads(message) if isinstance(message, str) else message
            except ValueError:
                return
            if not isinstance(data, dict):
                return
            kind = data.get("type")
            if kind == "refresh":
                self._post({"type": "objects", "objects": _painted_objects(),
                            "all": [obj.name for obj in orca.host.model().objects()]})
            elif kind == "cancel":
                self._cancel = True
            elif kind == "open_folder" and self._made:
                self._open(self._made.folder)
            elif kind == "open_guide" and self._made and self._made.guide:
                self._open(self._made.guide)
            elif kind == "scan" and not self._busy:
                self._start_scan(data)
            elif kind == "advice":
                self._post_advice()
            elif kind == "apply_suggestion":
                self._apply(data)
            elif kind == "split" and not self._busy:
                try:
                    index, options = _options(data)
                    options.update(_host_options())
                    filaments = _filaments()
                    tmp, out_dir = _export(self._storage(), index)
                except Exception as exc:  # noqa: BLE001 - reported on the page
                    log.exception("split could not start")
                    self._post({"type": "error", "message": f"Could not start the split: {exc}"})
                    return
                self._busy, self._cancel = True, False
                _start_thread(lambda: self._run(tmp, index, out_dir, options, filaments,
                                                data.get("seq")))
            elif kind == "land" and self._made and not self._busy:
                self._start_landing(data.get("way"))
            elif kind == "fit_test":
                self._save_fit_test()

        def _save_fit_test(self) -> None:
            """Write the dowel test print and show its folder. It is not sent to OrcaSlicer: there
            it could land inside the model that is open. It needs no split and leaves the last
            one as it is."""
            try:
                file = landing.unused(self._storage() / "out" / fit_test.FILE_NAME)
                fit_test.write(file, _host_options()["orca_version"])
            except Exception as exc:  # noqa: BLE001 - reported on the page
                log.exception("fit test failed")
                self._post({"type": "fit_test_error", "message": f"Could not write the fit test: {exc}"})
                return
            self._open(file.parent)
            self._post({"type": "fit_test_saved", "file": file.name, "folder": str(file.parent)})

        def _open(self, path: Path) -> None:
            try:
                _open_folder(str(path))
            except Exception:  # noqa: BLE001 - permission denied: the path is on the page
                log.exception("could not open %s", path)

        def _start_landing(self, way) -> None:
            """Read what the way needs from OrcaSlicer, then write and send in the background."""
            made = self._made
            try:
                if way == LAND_AS_PROJECT:
                    # Read again: the presets may have changed since the split.
                    tmp, _ = _export(self._storage(), 0, "landing.3mf")
                    write = partial(self._as_project, made, tmp)
                elif way == LAND_ON_PLATE:
                    write = partial(self._on_plate, made, _standing())
                else:
                    return
            except Exception as exc:  # noqa: BLE001 - reported on the page
                log.exception("landing could not start")
                self._post({"type": "landed", "way": way, "sent": False,
                            "message": f"Could not read the plate: {exc}"})
                return
            self._busy = True
            _start_thread(lambda: self._land(way, write))

        def on_unload(self) -> None:
            # The host does not know the write thread, so it is waited for here.
            self.wait_for_apply(APPLY_JOIN_TIMEOUT_SECONDS)

        def _plans(self) -> tuple[str, list]:
            name, tower = _process_preset()
            return name, settings_advice.advise(self._filaments_used, tower)

        def _post_advice(self) -> None:
            try:
                name, plans = self._plans()
            except Exception:  # noqa: BLE001 - no preset to read: nothing to suggest
                log.exception("could not read the process preset")
                name, plans = "", []
            self._post({"type": "advice", "preset": name,
                        "rows": [settings_advice.row_message(plan) for plan in plans]})

        def _apply(self, data: dict) -> None:
            """Apply suggestion row `index`, after a yes. The rows are read again, so a row the
            page still shows but that no longer applies (changed by hand) is not written."""
            index, key = data.get("index"), data.get("key")
            try:
                name, plans = self._plans()
            except Exception as exc:  # noqa: BLE001 - reported on the page
                self._post({"type": "apply_error", "text": f"Could not read the process preset: {exc}"})
                return
            in_range = isinstance(index, int) and not isinstance(index, bool) and 0 <= index < len(plans)
            if not in_range or plans[index].key != key or not self.wait_for_apply(0.0):
                self._post(APPLY_CANCELED)
                return
            plan = plans[index]
            answer = orca.host.ui.message(settings_advice.confirm_text(plan, name), TITLE,
                                          buttons=CONFIRM_BUTTONS, icon=CONFIRM_ICON)
            if answer != CONFIRM_YES:
                self._post(APPLY_CANCELED)
                return
            # commit() hands the change to the UI thread and waits for it: never on this thread.
            self._apply_thread = threading.Thread(target=self._write, args=(plan, index),
                                                  name="color_split_apply", daemon=True)
            self._apply_thread.start()

        def wait_for_apply(self, timeout_seconds: float) -> bool:
            """Wait for the preset write in flight; returns whether none is running afterwards."""
            thread = self._apply_thread
            if thread is None:
                return True
            thread.join(timeout_seconds)
            return not thread.is_alive()

        def _start_scan(self, data: dict) -> None:
            seq = data.get("seq")
            try:
                index = int(data["index"])
                self._scan_no += 1  # its own file: a newer scan must not disturb one still reading
                tmp, _ = _export(self._storage(), index, f"scan{self._scan_no}.3mf")
                filaments = _filaments()
            except Exception as exc:  # noqa: BLE001 - reported on the page
                log.exception("color scan could not start")
                self._post({"type": "scan_error", "seq": seq,
                            "message": f"Could not read the colors: {exc}"})
                return
            _start_thread(lambda: self._scan(tmp, index, seq, filaments))

        # --- background threads ------------------------------------------------------------
        def _write(self, plan, index: int) -> None:
            try:
                transaction = orca.host.preset.process.begin_update()
                transaction.set(plan.key, plan.after)
                transaction.commit()
            except Exception as exc:  # noqa: BLE001 - the host raises ValueError or RuntimeError
                if _user_canceled(exc):
                    self._post(APPLY_CANCELED)
                else:
                    log.exception("could not change %s", plan.key)
                    self._post({"type": "apply_error", "text": f"Could not change {plan.label}: {exc}"})
                return
            log.info("process preset: %s %s -> %s", plan.key, plan.before, plan.after)
            self._post({"type": "applied", "index": index})

        def _scan(self, tmp: Path, index: int, seq, filaments: tuple[list, list]) -> None:
            try:
                found = pipeline.scan(tmp, index)
            except Exception as exc:  # noqa: BLE001 - reported on the page
                log.exception("color scan failed")
                self._post({"type": "scan_error", "seq": seq,
                            "message": f"Could not read the colors: {exc}"})
                return
            finally:
                tmp.unlink(missing_ok=True)
            self._post({"type": "colors", "seq": seq, "index": index, "name": found.name,
                        "base": messages.surface(found.base, found.shares, filaments),
                        "colors": messages.painted_colours(found.base, found.shares, filaments)})
            self._show("painted", seq, lambda: view.of_painted(found.name, found.leaves,
                                                               found.states, found.base))

        def _show(self, what: str, seq, build) -> view.Scene | None:
            """Send a 3D scene. The tab works without it, so a failure only leaves it empty."""
            try:
                made = build()
                for message in messages.scene(what, made, seq):
                    self._post(message)
            except Exception:  # noqa: BLE001 - see above
                log.exception("no 3D view of the %s model", what)
                self._post({"type": "scene_error", "what": what, "seq": seq})
                return None
            return made

        def _run(self, tmp: Path, index: int, out_dir: Path, options: dict,
                 filaments: tuple[list, list] = ([], []), seq=None) -> None:
            def progress(step, total, message):
                self._post({"type": "progress", "step": step, "total": total, "message": message})
                return not self._cancel
            try:
                summary = pipeline.run(tmp, index, out_dir, progress=progress, **options)
                settings = landing.project_settings(tmp)
                self._report(summary, settings, out_dir, options, filaments, seq)
            except Exception as exc:  # noqa: BLE001 - reported on the page
                if not isinstance(exc, (pipeline.Cancelled, NotManifoldError, ThreeMFError)):
                    log.exception("split failed")
                self._post({"type": "error", "message": _failure(exc)})
            finally:
                tmp.unlink(missing_ok=True)
                self._busy = False

        def _report(self, summary, settings: dict, out_dir: Path, options: dict,
                    filaments: tuple[list, list], seq) -> None:
            """Everything the page shows about a finished split, and the guide beside the parts."""
            parts = _part_rows(summary, filaments)
            self._filaments_used = settings_advice.filaments_used(parts, summary.base)
            made_in = {row["filament"] for row in parts}
            left = messages.paint_left(summary.parts, summary.shares, summary.surface)
            found = [{**c, "outcome": "part" if c["filament"] in made_in else "paint",
                      "left": round(left.get(c["filament"], 0.0), 3)}
                     for c in messages.painted_colours(summary.base, summary.shares, filaments)]
            plates = messages.plate_rows(
                summary.parts, landing.plan(summary.parts, layout.bed_from_settings(settings)),
                filaments)
            rows = messages.piece_rows(summary.parts, filaments)
            log.info("split: %d pieces, %d plates, project settings: %s", len(rows), len(plates),
                     bool(settings))
            self._post({"type": "done", "seq": seq, "name": summary.object_name, "found": found,
                        "project": summary.project.name if summary.project is not None else None,
                        "base": messages.surface(summary.base, summary.shares, filaments),
                        "folder": str(out_dir), "own_project": bool(settings),
                        "laid_flat": bool(options.get("lay_flat", True)),
                        "parts": parts, "pieces": rows, "plates": plates,
                        "warnings": summary.warnings})
            scene = self._show("pieces", seq, lambda: view.of_pieces(summary.parts))
            if summary.project is None:
                self._made = None
                return
            file = None
            if scene is not None:
                file = landing.file_beside(summary.project, "assembly").with_suffix(".html")
                guide.write(file, summary.object_name, scene, rows, plates)
            self._made = Made(summary.object_name, summary.parts, summary.project, out_dir, file,
                              settings, options.get("orca_version"))
            self._post({"type": "ready_to_land", "seq": seq, "guide": file.name if file else None})

        def _as_project(self, made: Made, tmp: Path, file: Path) -> bool:
            try:
                settings = landing.project_settings(tmp)
            finally:
                tmp.unlink(missing_ok=True)
            landing.as_project(file, made.name, made.parts, settings, made.orca_version)
            return True

        def _on_plate(self, made: Made, standing: list, file: Path) -> bool:
            bed = layout.bed_from_settings(made.settings)
            return landing.on_open_plate(file, made.name, made.parts, standing, bed,
                                         made.orca_version)

        def _land(self, way: str, write) -> None:
            """Write the 3MF of one way to land and hand it to OrcaSlicer."""
            try:
                file = landing.unused(landing.file_beside(self._made.project, LANDING_FILES[way]))
                if not write(file):
                    self._post({"type": "landed", "way": way, "sent": False, "message": NO_ROOM})
                    return
                sent = plate.add_to_plate([file])
            except Exception as exc:  # noqa: BLE001 - reported on the page
                log.exception("landing failed")
                self._post({"type": "landed", "way": way, "sent": False,
                            "message": f"Could not write the parts: {exc}"})
                return
            finally:
                self._busy = False
            log.info("land %s: %s -> %s (%s)", way, file, sent, plate.last_note)
            self._post({"type": "landed", "way": way, "sent": bool(sent), "file": file.name,
                        "message": "",
                        "hint": [] if sent else _import_hint(file, way)})


@orca.plugin
class SplitPaintedPackage(orca.base):
    def register_capabilities(self):
        orca.request_permissions(threading=True)
        orca.register_capability(SplitPaintedPart)
        if _pages is not None:
            orca.register_capability(SplitPaintedPage)
