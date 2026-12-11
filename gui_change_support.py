"""Job paths, Excel viewlists, and error handling shared by GUIChange."""

import os
import re
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from zipfile import BadZipFile


VIEWLIST_FOLDER = Path("Management/Project_Details/001_View_List")
DPLATE_FOLDER = Path("Data/Images/Photography/Dplates")
WINDOWS_ROOTS = {
    "live": ("N:/", "//fs8.cs.local/LiveJobs/"),
    "archive": ("J:/", "//cs.local/closedjobs/"),
    "assets": ("L:/", "//cs.local/Assets/"),
}
MAC_ROOTS = {"live": "/Volumes/LiveJobs", "archive": "/Volumes/ClosedJobs", "assets": "/Volumes/Assets"}
HEADINGS = {
    "dplate": "Dplate",
    "internal": "INTERNAL View No.",
    "external": "EXTERNAL View No.",
    "render": "Render (AVR3)",
    "wireline": "Wireline (AVR1)",
}


def roots(kind):
    override = os.environ.get(f"GUICHANGE_{kind.upper()}_ROOT")
    if override:
        return (Path(override).expanduser(),)
    if sys.platform == "darwin":
        return (Path(MAC_ROOTS[kind]),)
    return tuple(map(Path, WINDOWS_ROOTS[kind]))


def add_snippets_path():
    relative = Path("16_Scripting/Python/## WIP Scripts (In House)/Anthony_Python_WIP/Snippets")
    for root in roots("assets"):
        candidate = str(root / relative)
        if candidate not in sys.path:
            sys.path.append(candidate)


def job_folder(number, *, archived=False):
    number = str(number).strip()
    if not number.isascii() or not number.isdecimal():
        raise ValueError("Enter a numeric job number.")
    kind = "archive" if archived else "live"
    candidates = roots(kind)
    unavailable = []
    for root in candidates:
        container = root / str(int(number) // 500 * 500) if archived else root
        try:
            matches = sorted(path for path in container.iterdir() if path.name.startswith(number + "_") and path.is_dir())
        except OSError as error:
            unavailable.append(str(error))
            continue
        if len(matches) > 1:
            raise ValueError(f"More than one job folder matches {number} in {container}.")
        if matches:
            return matches[0]
    detail = f" {unavailable[0]}" if len(unavailable) == len(candidates) else ""
    raise FileNotFoundError(f"Job {number} was not found in the {kind} job folders.{detail}")


def old_job_folder(number):
    try:
        return job_folder(number, archived=True)
    except FileNotFoundError as archive_error:
        try:
            return job_folder(number)
        except FileNotFoundError as live_error:
            raise FileNotFoundError(f"{archive_error}\n{live_error}") from live_error


def latest_viewlist(job):
    folder = job / VIEWLIST_FOLDER
    number = job.name.split("_", 1)[0]
    candidates = {}
    for path in folder.iterdir():
        parts = path.stem.split("_")
        if (path.is_file() and path.suffix.lower() == ".xlsx" and len(parts) > 2
                and parts[0] == number and parts[2].isdecimal()):
            candidates[path] = int(parts[2])
    if not candidates:
        raise FileNotFoundError(f"No numbered Excel viewlist found in {folder}.")
    return max(candidates, key=lambda path: (candidates[path], path.name))


def project_for_viewlist(path):
    path = Path(path).expanduser().absolute()
    for parent in path.parents:
        number, separator, _ = parent.name.partition("_")
        if separator and number.isdecimal() and (parent / DPLATE_FOLDER).is_dir():
            return parent
    if len(path.parents) > len(VIEWLIST_FOLDER.parts):
        candidate = path.parents[len(VIEWLIST_FOLDER.parts)]
        number, separator, _ = candidate.name.partition("_")
        if separator and number.isdecimal() and path.parent == candidate / VIEWLIST_FOLDER:
            return job_folder(number)
    number = path.stem.partition("_")[0]
    if number.isdecimal():
        return job_folder(number)
    raise ValueError(f"Cannot determine the job number from {path.name} or its parent folders.")


def component(value):
    if value in (".", "..") or any(character in value for character in '\\/:*?"<>|'):
        raise ValueError(f"Invalid file or folder name in the viewlist: {value!r}")
    return value


def _excel_text(cell, *, preserve_padding):
    value = cell.value
    if value is None:
        return None
    if (preserve_padding and isinstance(value, int) and not isinstance(value, bool)
            and re.fullmatch(r"0+", cell.number_format or "")):
        return f"{value:0{len(cell.number_format)}d}"
    return str(value).strip() or None


@dataclass(frozen=True)
class View:
    dplate: str | None
    internal: str | None
    external: str | None
    render: str | None = None
    wireline: str | None = None


def read_viewlist(path, *, archive=False):
    from openpyxl import load_workbook
    from openpyxl.utils.exceptions import InvalidFileException

    path = Path(path)
    if not path.is_file() or path.suffix.lower() != ".xlsx":
        raise ValueError(f"Choose an existing .xlsx viewlist: {path}")
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, OSError) as error:
        raise ValueError(f"Could not open Excel viewlist {path.name}: {error}") from error
    try:
        sheet = workbook.active
        header = next(sheet.iter_rows(min_row=8, max_row=8, values_only=True), ())
        columns = {}
        for index, name in enumerate(header):
            key = str(name).strip().casefold()
            columns.setdefault(key, index)
        wanted = HEADINGS if archive else {name: HEADINGS[name] for name in ("dplate", "internal", "external")}
        missing = [heading for heading in wanted.values() if heading.casefold() not in columns]
        if missing:
            raise ValueError(f"{path.name} is missing headings on row 8: {', '.join(missing)}")
        indices = {name: columns[heading.casefold()] for name, heading in wanted.items()}
        rows = []
        for cells in sheet.iter_rows(min_row=9, max_col=max(indices.values()) + 1):
            if any(str(cell.value).strip().casefold() == "views/options dropped" for cell in cells):
                break
            values = {name: _excel_text(cells[index], preserve_padding=name in ("dplate", "internal", "external"))
                      for name, index in indices.items()}
            for name in ("dplate", "internal", "external"):
                if values[name]:
                    component(values[name])
            rows.append(View(**values))
        return rows
    finally:
        workbook.close()


def archive_views(path):
    views = {}
    for row in read_viewlist(path, archive=True):
        if row.dplate is None:
            continue
        previous_style = views.get(row.dplate, (None, None, None))[2]
        style = "render" if row.render == "1" else "wireline" if row.wireline == "1" else previous_style
        views[row.dplate] = (row.internal, row.external, style)
    return views


def run_copy(command):
    name, *arguments = (part.removeprefix('"').removesuffix('"') for part in shlex.split(command, posix=False))
    if name == "copy":
        source, destination = map(Path, arguments)
        if not destination.is_dir():
            raise FileNotFoundError(f"Copy destination folder does not exist: {destination}")
        shutil.copy2(source, destination)
        return
    if name == "robocopy":
        arguments.extend(("/R:1", "/W:1"))
    result = subprocess.run([name, *arguments], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
    ok = 0 <= result.returncode < 8 if name == "robocopy" else result.returncode == 0
    if not ok:
        lines = (result.stderr or result.stdout).strip().splitlines()
        detail = f" {lines[-1]}" if lines else ""
        raise OSError(f"{name} failed ({result.returncode}) for {arguments[0]}.{detail}")


def report_worker_error(window, is_running, task, *args):
    try:
        task(*args)
    except SystemExit as error:
        if is_running():
            window.write_event_value("Error", str(error) if error.code else "The operation stopped. Check its retrieval log.")
    except Exception as error:
        if is_running():
            window.write_event_value("Error", f"{type(error).__name__}: {error}")
