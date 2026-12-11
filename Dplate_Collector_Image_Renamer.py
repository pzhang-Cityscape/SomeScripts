# Tkinter controls for this script's existing window layouts and event handlers.
from functools import partial as _tk_partial
from queue import Empty as _TkEmpty, Queue as _TkQueue
from threading import get_ident as _tk_thread_id
from time import monotonic as _tk_now
import tkinter as _tk
from tkinter import filedialog as _tk_files, messagebox as _tk_messages, ttk as _ttk


class _TkField:
    def __init__(self, window, variable):
        self.window = window
        self.variable = variable

    def update(self, value):
        if self.window._closed:
            return
        if _tk_thread_id() == self.window._thread_id:
            self.variable.set(value)
        else:
            self.window._events.put((self.variable.set, value))

    update_bar = update


class _TkWindow:
    _root = None
    _active = None

    def __init__(self, title, layout, *, font):
        if _TkWindow._root is None:
            _TkWindow._root = self._widget = _tk.Tk()
        else:
            self._widget = _tk.Toplevel(_TkWindow._root)
        self._widget.title(title)
        self._widget.protocol("WM_DELETE_WINDOW", self._request_close)
        self._thread_id = _tk_thread_id()
        self._events = _TkQueue()
        self._wake = _tk.IntVar(master=self._widget)
        self._closed = False
        self._destroyed = False
        self._fields = {}
        self._values = {}
        self._next_key = 0
        self._font = font

        body = _ttk.Frame(self._widget, padding=8)
        body.pack(fill="both", expand=True)
        for row in layout:
            self._add_row(body, row)

    def _add_row(self, body, elements):
        row = _ttk.Frame(body)
        row.pack(fill="x")
        browse_target = None
        for kind, value, options in elements:
            widget, field_value = self._make_control(row, kind, value, options, browse_target)
            is_entry = kind == "input"
            widget.pack(side="left", padx=3, pady=3, expand=is_entry, fill="x" if is_entry else "none")
            if is_entry:
                browse_target = field_value

    def _make_control(self, parent, kind, value, options, browse_target):
        font = options.get("font", self._font)
        variable = None
        if kind == "input":
            variable = _tk.StringVar(master=parent, value=value)
            state = "readonly" if options.get("readonly") else "normal"
            widget = _tk.Entry(parent, textvariable=variable, font=font, width=44, state=state)
        elif kind == "check":
            variable = _tk.BooleanVar(master=parent, value=options.get("default", False))
            widget = _tk.Checkbutton(parent, text=value, variable=variable, font=font)
        elif kind == "text":
            variable = _tk.StringVar(master=parent, value=value)
            widget = _tk.Label(parent, textvariable=variable, font=font, fg=options.get("text_color"))
        elif kind == "progress":
            variable = _tk.DoubleVar(master=parent)
            orient = "horizontal" if options.get("orientation") == "h" else "vertical"
            widget = _ttk.Progressbar(parent, variable=variable, maximum=value, orient=orient,
                                      length=10 * options["size"][0])
        elif kind in ("file", "folder"):
            widget = _tk.Button(parent, text="Browse", font=font,
                                command=_tk_partial(self._browse, kind, browse_target, options))
        else:
            widget = _tk.Button(parent, text=value, font=font,
                                command=_tk_partial(self.write_event_value, value, None))

        key = options.get("key")
        if kind in ("input", "check"):
            if key is None:
                key = self._next_key
                self._next_key += 1
            self._values[key] = variable
        if key is not None and variable is not None:
            self._fields[key] = _TkField(self, variable)
        return widget, variable

    def _browse(self, kind, target, options):
        args = dict(parent=self._widget, initialdir=options.get("initial_folder"))
        if kind == "file":
            path = _tk_files.askopenfilename(filetypes=options["file_types"], **args)
        else:
            path = _tk_files.askdirectory(**args)
        if path and target is not None:
            target.set(path)

    def __getitem__(self, key):
        return self._fields[key]

    def _snapshot(self):
        return {key: variable.get() for key, variable in self._values.items()}

    def write_event_value(self, event, value):
        self._events.put((None, (event, value)))

    def _next_event(self):
        while True:
            try:
                setter, data = self._events.get_nowait()
            except _TkEmpty:
                return None
            if setter is None:
                return data
            setter(data)

    def read(self, timeout=None):
        _TkWindow._active = self
        deadline = None if timeout is None else _tk_now() + timeout / 1000
        while not self._closed:
            pending = self._next_event()
            if pending is not None:
                event, value = pending
                values = self._snapshot()
                values[event] = value
                return event, values
            delay = 20 if deadline is None else max(0, min(20, round((deadline - _tk_now()) * 1000)))
            if delay == 0:
                return "__TIMEOUT__", self._snapshot()
            # Wait in Tk so control events are serviced while workers post to the queue.
            self._widget.after(delay, self._wake.set, 0)
            self._widget.wait_variable(self._wake)
        self.close()
        return None, {}

    def _request_close(self):
        self._closed = True
        self._widget.withdraw()

    def hide(self):
        self._widget.withdraw()

    def un_hide(self):
        self._widget.deiconify()

    def close(self):
        self._closed = True
        if not self._destroyed:
            self._destroyed = True
            if _TkWindow._root is self._widget:
                _TkWindow._root = None
            self._widget.destroy()

    @classmethod
    def popup(cls, message):
        active = cls._active
        parent = active._widget if active is not None and not active._closed else cls._root
        _tk_messages.showinfo("Message", message, parent=parent)


def _tk_control(kind, value="", **options):
    return kind, value, options


class _TkUI:
    Window = _TkWindow
    WINDOW_CLOSED = WIN_CLOSED = None
    Text = staticmethod(_tk_partial(_tk_control, "text"))
    Input = InputText = staticmethod(_tk_partial(_tk_control, "input"))
    Checkbox = staticmethod(_tk_partial(_tk_control, "check"))
    Button = staticmethod(_tk_partial(_tk_control, "button"))
    Cancel = staticmethod(_tk_partial(_tk_control, "button", "Cancel"))
    FileBrowse = staticmethod(_tk_partial(_tk_control, "file"))
    FolderBrowse = staticmethod(_tk_partial(_tk_control, "folder"))
    ProgressBar = staticmethod(_tk_partial(_tk_control, "progress"))
    popup = staticmethod(_TkWindow.popup)


ui = _TkUI

import os
import sys
import threading
from pathlib import Path

from gui_change_support import (
    DPLATE_FOLDER, add_snippets_path, job_folder, latest_viewlist, project_for_viewlist,
    read_viewlist, report_worker_error, run_copy,
)

add_snippets_path()
try:
    import tracking
except ImportError as error:
    raise SystemExit(f"Could not load tracking from the Assets share: {error}") from error

# Define the main layout
main_layout = [
    [ui.Button("Dplate Collector"), ui.Button("Image Renamer")]
]

# Create the main window
main_window = ui.Window("Dplate Collector/Image Renamer Tool", main_layout, font=('Arial', 12, 'bold'))



def dplate_collector_ext(viewlist_path, dest_folder):
    collect_dplates(viewlist_path, dest_folder, external=True)


def dplate_collector_int(viewlist_path, dest_folder):
    collect_dplates(viewlist_path, dest_folder, external=False)


def collect_dplates(viewlist_path, dest_folder, *, external):
    rows = read_viewlist(viewlist_path)
    job = project_for_viewlist(viewlist_path)
    job_num = job.name.split("_", 1)[0]
    label = "External" if external else "Internal"
    target_root = Path(dest_folder) / f"{label}Nums"
    patterns = "*.jpg *.jpeg *.tif *.tiff" if tif else "*.jpg *.jpeg"
    iterations = 0
    for index, row in enumerate(rows, 1):
        if not running:
            return
        file_copy_window['-PROGRESS_BAR-'].update_bar(index / len(rows) * 100)
        if not row.dplate:
            continue
        source = job / DPLATE_FOLDER / row.dplate
        if not source.is_dir():
            continue
        target = target_root / row.dplate if folder else target_root
        run_copy(f'robocopy "{source}" "{target}" {patterns}')
        view = row.external if external else row.internal
        if view:
            for path in target.glob(row.dplate + "*"):
                if path.is_file():
                    basename = f"{job_num}_{view}_{row.dplate}"
                    renamed = target / f"{basename}{path.suffix}"
                    copy_number = 2
                    while renamed.exists():
                        renamed = target / f"{basename}({copy_number}){path.suffix}"
                        copy_number += 1
                    path.rename(renamed)
        iterations += 1
    if running:
        tracking.update_Gsheet_Cell('Dplate Collector/Image Renamer', iterations)
        file_copy_window.write_event_value('Complete', f"File copying completed ({label} View Numbers)")



def image_rename_int_to_ext(filepath):
    renumber_images(filepath, from_internal=True)


def image_rename_ext_to_int(filepath):
    renumber_images(filepath, from_internal=False)


def renumber_images(filepath, *, from_internal):
    root = Path(filepath).expanduser()
    if not root.is_dir():
        raise FileNotFoundError(f"Choose an existing image folder: {root}")
    internal = root / "InternalNumbering"
    external = root / "ExternalNumbering"
    images = [path for path in root.glob("*.jpg") if path.is_file()]
    viewlists = {}
    error_files = []
    iterations = 0
    for index, image in enumerate(images, 1):
        if not running:
            return
        file_copy_window.write_event_value('Progress', index / len(images) * 100)
        job_num, _, suffix = image.name.partition("_")
        number, separator, _ = suffix.partition("_")
        if not (job_num.isdecimal() and number and separator):
            error_files.append(f"{image.name} (expected a job number and view number)")
            continue
        if job_num not in viewlists:
            rows = read_viewlist(latest_viewlist(job_folder(job_num)))
            mapping = {}
            for row in rows:
                old, new = (row.internal, row.external) if from_internal else (row.external, row.internal)
                if old:
                    mapping.setdefault(old, new)
            viewlists[job_num] = mapping
        new_number = viewlists[job_num].get(number)
        if new_number:
            new_folder = external if from_internal else internal
            new_name = image.name.replace(f"_{number}_", f"_{new_number}_")
            destination = new_folder / new_name
            if destination != new_folder / image.name and destination.exists():
                raise FileExistsError(f"Rename destination already exists: {destination}")
            run_copy(f'robocopy "{root}" "{internal}" "{image.name}"')
            run_copy(f'robocopy "{root}" "{external}" "{image.name}"')
            if not (internal / image.name).is_file() or not (external / image.name).is_file():
                raise OSError(f"Both copies were not found for {image.name}; source retained.")
            if destination != new_folder / image.name:
                (new_folder / image.name).rename(destination)
            image.unlink()
        else:
            error_files.append(image.name)
        iterations += 1

    if error_files:
        style = "internal" if from_internal else "external"
        log = root / "log (only created if some files didn't copy).txt"
        log.write_text(f"Files with no matching {style} view number:\n" + "\n".join(error_files) + "\n",
                       encoding="utf-8")
    if running:
        tracking.update_Gsheet_Cell('Dplate Collector/Image Renamer', iterations)
        message = "File copying completed."
        if error_files:
            message += f" See the log for {len(error_files)} unmatched file(s)."
        file_copy_window.write_event_value('Complete', message)


# Event loop for the main window
while True:
    main_event, main_values = main_window.read()
    if main_event == ui.WINDOW_CLOSED:
        break
    elif main_event == "Dplate Collector":
        main_window.hide()  # Hide the main window

        # Define the file select layout
        file_select_layout = [
            [ui.Text("Dplate Collector - File Selection")],
            [ui.Text("Enter job number to find viewlist: "), ui.InputText(), ui.Button("Enter")],
            [ui.Text("Viewlist file (.xlsx only): "), ui.Input(key="-VIEWLIST-"), ui.FileBrowse(initial_folder="N:\\", file_types=(("Excel Files", "*.xlsx"),))],
            [ui.Text("Select destination folder: "), ui.Input(key="-DEST-"), ui.FolderBrowse(initial_folder="N:\\")],
            [ui.Text("Please make the destination folder an empty folder!", text_color='red')],
            [ui.Text("Rename Dplate files to:")],
            [ui.Checkbox("Internal View No.", default=False, key='-INT-'), ui.Checkbox("External View No.", default=False, key='-EXT-'), ui.Checkbox("Include .tif files", default=False, key='-TIF-')],
            [ui.Text("If you want a folder for each Dplate, please tick this box: "), ui.Checkbox("", default=False, key='-FOLDER-')],
            [ui.Button("Back"), ui.Button("Copy files")]
        ]

        # Create the file select window
        file_select_window = ui.Window("File Select", file_select_layout, font=('Arial', 12, 'bold'))
        tif = False
        folder = False

        # Event loop for the file select window
        while True:
            file_select_event, file_select_values = file_select_window.read()
            if file_select_event == ui.WINDOW_CLOSED or file_select_event == "Back":
                file_select_window.close()
                main_window.un_hide()  # Show the main window again
                break
            if file_select_event == 'Enter':
                try:
                    path = latest_viewlist(job_folder(file_select_values[0]))
                except (OSError, ValueError) as error:
                    file_select_window['-VIEWLIST-'].update("")
                    ui.popup(str(error))
                else:
                    file_select_window['-VIEWLIST-'].update(str(path))
                continue

            if file_select_event != 'Copy files':
                continue
            if not (file_select_values['-INT-'] or file_select_values['-EXT-']):
                ui.popup("Choose internal numbering, external numbering, or both.")
                continue
            if not (file_select_values['-VIEWLIST-'] and file_select_values['-DEST-']):
                ui.popup("Choose an Excel viewlist and destination folder before copying.")
                continue

            if file_select_values['-TIF-'] == True:
                tif = True
            else:
                tif = False

            if file_select_values['-FOLDER-'] == True:
                folder = True
            else:
                folder = False
            
            if file_select_values['-INT-'] == True:
                if file_select_values['-VIEWLIST-'] == '' or file_select_values['-DEST-'] == '':
                    continue

                viewlist_path_obj = Path(file_select_values['-VIEWLIST-']).expanduser()
                dest_folder_obj = Path(file_select_values['-DEST-']).expanduser()

                if not viewlist_path_obj.is_file() or viewlist_path_obj.suffix.lower() != ".xlsx" or not dest_folder_obj.is_dir():
                    ui.popup("Choose an existing .xlsx viewlist and destination folder.")
                    continue

                selected_file = viewlist_path_obj
                selected_folder = dest_folder_obj

                main_window.hide()  # Hide the main window

                # Define the file copy layout
                file_copy_layout = [
                    [ui.Text("Copying files...")],
                    [ui.ProgressBar(100, orientation='h', size=(20, 20), key='-PROGRESS_BAR-')],
                    [ui.Cancel()]
                ]

                # Create the file copy window
                file_copy_window = ui.Window("File Copy", file_copy_layout, font=('Arial', 12, 'bold'))
                running = True

                # Start the file copy thread for Internal View No.
                copy_thread = threading.Thread(target=report_worker_error, args=(file_copy_window, lambda: running, dplate_collector_int, selected_file, selected_folder,))
                copy_thread.start()

                # Event loop for the file copy window
                while True:
                    file_copy_event, file_copy_values = file_copy_window.read(timeout=100)
                    if file_copy_event == ui.WIN_CLOSED:
                        running = False
                        copy_thread.join()
                        break
                    elif file_copy_event == 'Error':
                        running = False
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Cancel':
                        running = False
                        ui.popup("File copying cancelled.")
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Complete':
                        copy_thread.join()
                        running = False
                        ui.popup(file_copy_values[file_copy_event])
                        file_copy_window.close()
                        break


            if file_select_values['-EXT-'] == True:
                if file_select_values['-VIEWLIST-'] == '' or file_select_values['-DEST-'] == '':
                    continue

                viewlist_path_obj = Path(file_select_values['-VIEWLIST-']).expanduser()
                dest_folder_obj = Path(file_select_values['-DEST-']).expanduser()

                if not viewlist_path_obj.is_file() or viewlist_path_obj.suffix.lower() != ".xlsx" or not dest_folder_obj.is_dir():
                    ui.popup("Choose an existing .xlsx viewlist and destination folder.")
                    continue

                selected_file = viewlist_path_obj
                selected_folder = dest_folder_obj

                main_window.hide()  # Hide the main window

                # Define the file copy layout
                file_copy_layout = [
                    [ui.Text("Copying files...")],
                    [ui.ProgressBar(100, orientation='h', size=(20, 20), key='-PROGRESS_BAR-')],
                    [ui.Cancel()]
                ]

                # Create the file copy window
                file_copy_window = ui.Window("File Copy", file_copy_layout, font=('Arial', 12, 'bold'))
                running = True

                # Start the file copy thread for External View No.
                copy_thread = threading.Thread(target=report_worker_error, args=(file_copy_window, lambda: running, dplate_collector_ext, selected_file, selected_folder,))
                copy_thread.start()

                # Event loop for the file copy window
                while True:
                    file_copy_event, file_copy_values = file_copy_window.read(timeout=100)
                    if file_copy_event == ui.WIN_CLOSED:
                        running = False
                        copy_thread.join()
                        break
                    elif file_copy_event == 'Error':
                        running = False
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Cancel':
                        running = False
                        ui.popup("File copying cancelled.")
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Complete':
                        copy_thread.join()
                        running = False
                        ui.popup(file_copy_values[file_copy_event])
                        file_copy_window.close()
                        break

    elif main_event == "Image Renamer":
        main_window.hide()  # Hide the main window

        # Define the file select layout
        file_select_layout = [
            [ui.Text("Image Renamer - File Selection")],
            [ui.Text("Select folder with images: "), ui.Input(key='-FOLDER-'), ui.FolderBrowse(initial_folder="N:\\")],
            [ui.Text("Rename int to ext, or ext to int?: ")],
            [ui.Button("INT to EXT"), ui.Button("EXT to INT")],
            [ui.Button("Back")]
        ]

        # Create the file select window
        file_select_window = ui.Window("File Select", file_select_layout, font=('Arial', 12, 'bold'))

        # Event loop for the file select window
        while True:
            file_select_event, file_select_values = file_select_window.read()
            if file_select_event == ui.WINDOW_CLOSED or file_select_event == "Back":
                file_select_window.close()
                main_window.un_hide()  # Show the main window again
                break

            elif file_select_event == "INT to EXT":
                if file_select_values['-FOLDER-'] == '':
                    continue

                folder_path_obj = Path(file_select_values['-FOLDER-']).expanduser()

                if not folder_path_obj.is_dir():
                    ui.popup("Please enter valid file path!")
                    continue

                selected_folder = file_select_values['-FOLDER-']

                main_window.hide()  # Hide the main window

                # Define the file copy layout
                file_copy_layout = [
                    [ui.Text("Copying files...")],
                    [ui.ProgressBar(100, orientation='h', size=(20, 20), key='-PROGRESS_BAR-')],
                    [ui.Cancel()]
                ]

                # Create the file copy window
                file_copy_window = ui.Window("File Copy", file_copy_layout, font=('Arial', 12, 'bold'))
                running = True

                # Start the file copy thread for Rename INT to EXT
                copy_thread = threading.Thread(target=report_worker_error, args=(file_copy_window, lambda: running, image_rename_int_to_ext, selected_folder,))
                copy_thread.start()

                # Event loop for the file copy window
                while True:
                    file_copy_event, file_copy_values = file_copy_window.read(timeout=100)
                    if file_copy_event == ui.WIN_CLOSED:
                        running = False
                        copy_thread.join()
                        break
                    elif file_copy_event == 'Error':
                        running = False
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Cancel':
                        running = False
                        ui.popup("File copying cancelled.")
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Progress':
                        file_copy_window["-PROGRESS_BAR-"].update(file_copy_values[file_copy_event])
                    elif file_copy_event == 'Complete':
                        copy_thread.join()
                        running = False
                        ui.popup(file_copy_values[file_copy_event])
                        file_copy_window.close()
                        break

            elif file_select_event == "EXT to INT":
                if file_select_values['-FOLDER-'] == '':
                    continue

                folder_path_obj = Path(file_select_values['-FOLDER-']).expanduser()

                if not folder_path_obj.is_dir():
                    ui.popup("Please enter valid file path!")
                    continue

                selected_folder = file_select_values['-FOLDER-']

                main_window.hide()  # Hide the main window

                # Define the file copy layout
                file_copy_layout = [
                    [ui.Text("Copying files...")],
                    [ui.ProgressBar(100, orientation='h', size=(20, 20), key='-PROGRESS_BAR-')],
                    [ui.Cancel()]
                ]

                # Create the file copy window
                file_copy_window = ui.Window("File Copy", file_copy_layout, font=('Arial', 12, 'bold'))
                running = True

                # Start the file copy thread for Rename INT to EXT
                copy_thread = threading.Thread(target=report_worker_error, args=(file_copy_window, lambda: running, image_rename_ext_to_int, selected_folder,))
                copy_thread.start()

                # Event loop for the file copy window
                while True:
                    file_copy_event, file_copy_values = file_copy_window.read(timeout=100)
                    if file_copy_event == ui.WIN_CLOSED:
                        running = False
                        copy_thread.join()
                        break
                    elif file_copy_event == 'Error':
                        running = False
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Cancel':
                        running = False
                        ui.popup("File copying cancelled.")
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Progress':
                        file_copy_window["-PROGRESS_BAR-"].update(file_copy_values[file_copy_event])
                    elif file_copy_event == 'Complete':
                        copy_thread.join()
                        running = False
                        ui.popup(file_copy_values[file_copy_event])
                        file_copy_window.close()
                        break
                

# Close the main window
main_window.close()

