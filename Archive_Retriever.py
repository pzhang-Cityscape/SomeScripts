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
import time
import typing

from gui_change_support import (
    add_snippets_path, archive_views, job_folder, latest_viewlist, old_job_folder,
    report_worker_error, run_copy,
)

add_snippets_path()
try:
    import tracking
except ImportError as error:
    raise SystemExit(f"Could not load tracking from the Assets share: {error}") from error


def script_run(old_job_bag: Path, new_job_bag: Path, viewlist_path: Path) -> None:
    global tex_map
    global xref

    global ren_mas
    global dp
    global ccm
    global com
    global ren_pas
    global view

    global avr3
    global avr1

    new_job_views = archive_views(viewlist_path) if any((ren_mas, dp, ccm, com, ren_pas, view)) else {}
    Internal_Review_folders = Path(new_job_bag / "Management" / "Internal_Review").glob("*")
    folder_numbers = (folder.name.partition("_")[0] for folder in Internal_Review_folders if folder.is_dir())
    log_folder_num = str(max((int(number) for number in folder_numbers if number.isdecimal()), default=0) + 1).zfill(3)
    log_folder_name = log_folder_num + "_Archive_Retrieval_Log_{}".format(time.strftime("%d%m%y"))

    log_file = Path(new_job_bag / "Management" / "Internal_Review" / log_folder_name / "##_Archive_Retrieval_Log_{}.txt".format(time.strftime("%d%m%y")))
    log_file.parent.mkdir(parents=True)
    with log_file.open('w', encoding='utf-8') as f:
        f.write("******Archive Retrieval - {}******\n".format(time.strftime("%d/%m/%y")))
        f.write(f"New Job - {new_job_name}\n")
        f.write(f"Old Job - {old_job_name}\n")

        if avr3:
            f.write(f"AVR3s\n")
    
        if avr1:
            f.write(f"AVR1s\n")

        f.write("\n")

        if tex_map or xref:
            f.write("****************************************\n")
            f.write("PROJECT RETRIEVALS\n")
            f.write("****************************************\n")

            if tex_map:
                texture_maps(old_job_bag, new_job_bag, f)

            if xref:
                xrefs(old_job_bag, new_job_bag, f)

        f.write("\n")

    

        iterations = 0
        if ren_mas or dp or ccm or com or ren_pas or view:
            f.write("****************************************\n")
            f.write("VIEW SPECIFIC RETRIEVALS\n")
            f.write("****************************************\n")

            for dplate, (internal, external, render_or_wireline) in new_job_views.items():

                if (render_or_wireline == "render" and avr3 == True) or (render_or_wireline == "wireline" and avr1 == True):
                    f.write(f"*****Int-{internal}, Ext-{external}, Dplate-{dplate} - {render_or_wireline.capitalize()}*****\n")

                    if ren_mas:
                        render_masks(old_job_bag, new_job_bag, dplate, f)

                    if dp:
                        dplates(old_job_bag, new_job_bag, dplate, f)

                    if ccm:
                        ccm_files(old_job_bag, new_job_bag, dplate, f)

                    if com:
                        comp_files(old_job_bag, new_job_bag, dplate, f)

                    if ren_pas:
                        render_passes(old_job_bag, new_job_bag, dplate, f)

                    if view:
                        views(old_job_bag, new_job_bag, dplate, f)

                    f.write("****************************************\n\n")

                    iterations += 1


    tracking.update_Gsheet_Cell('Archive Retriever', iterations)

    file_copy_window.write_event_value('Complete', "Archive retrieval complete.")
       


def texture_maps(old_job_bag: Path, new_job_bag: Path, log_file: typing.TextIO) -> None:
    global running

    texture_map_filepath_old = old_job_bag / "Data" / "Images" / "Textures" / "Maps"
    texture_map_filepath_new = new_job_bag / "Data" / "Images" / "Textures"

    # Check if cancel button is clicked
    if not running:
        sys.exit(0)

    if texture_map_filepath_old.exists():
    
        copy_command = f"xcopy \"{texture_map_filepath_old}\" \"{texture_map_filepath_new}\\Maps\" /E /I"

        try:
            run_copy(copy_command)

            log_file.write("SUCCESS - Textures Maps Folder\n")
            
            # progress = 1 / 1 * 100
            # file_copy_window.write_event_value('Progress', progress)
            # file_copy_window.write_event_value('Complete', "Folder copying completed.")
            
        except Exception as error:
            log_file.write(f"DETAIL - {error}\n")
            log_file.write("FAIL - Textures Maps Folder\n")

            # file_copy_window.write_event_value('Error', "Error when trying to copy folder.")
    
    else:
        log_file.write("FAIL - No Textures Maps Folder found\n")


def xrefs(old_job_bag: Path, new_job_bag: Path, log_file: typing.TextIO) -> None:
    global running

    xref_filepath_old = old_job_bag / "Data" / "Scenes" / "Lighting"
    xref_filepath_new = new_job_bag / "Data" / "Scenes" / "Lighting"

    xref_folder = next(reversed(sorted(path for path in xref_filepath_old.glob("X*") if path.is_dir())), None)
    if xref_folder is None:
        log_file.write("FAIL - XREFS folder not found\n")
        raise FileNotFoundError(f"Xrefs folder not found under {xref_filepath_old}.")
    max_files_readable = list(xref_folder.glob("*.max"))

    current_datetime = time.strftime("%d%m%y")
    ss_inner_folder_name = "01_" + current_datetime + "_from-old-job"
    ss_folder = xref_filepath_new / xref_folder.name / "SS" / ss_inner_folder_name

    if ss_folder.exists():
        log_file.write("FAIL - 3DSMax Xrefs SS folder in new job bag already exists\n")
    else:

        try:
            file_copy_window['-CURRENT-'].update(f"Creating SS folder")
            ss_folder.mkdir(parents=True, exist_ok=True)
            log_file.write("SUCCESS - 3DSMax Xrefs SS folder in new job bag created\n")
        except Exception as error:
            log_file.write(f"DETAIL - {error}\n")
            log_file.write("FAIL - 3DSMax Xrefs SS folder in new job bag couldn't be created\n")
            
            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
            # file_copy_window.write_event_value('Error', "Error when trying to create folder.")            
                
            sys.exit(0)

    # iterations = 0
    
    if len(max_files_readable) != 0:
        for i in range(0, len(max_files_readable)):
            # Check if cancel button is clicked
            if not running:
                sys.exit(0)

            max_file = max_files_readable[i]

            new_job_num = new_job_bag.name.split("_", 1)[0]
            
            max_file_name_separated = max_file.name.split("_")

            rest_of_file_name = ""
            for j in range(1, len(max_file_name_separated)):
                rest_of_file_name = rest_of_file_name + "_" + max_file_name_separated[j]

            new_file_name = str(new_job_num + rest_of_file_name)
            new_file = xref_filepath_new / xref_folder.name / new_file_name

            if new_file.exists():
                log_file.write(f"FAIL - {new_file.name} already exists in {xref_folder.name} folder\n")
                continue
            
            copy_command_old = f"copy \"{max_file}\" \"{ss_folder}\""

            try:
                file_copy_window['-CURRENT-'].update(f"Copying {max_file.name} to SS folder")
                run_copy(copy_command_old)
                log_file.write(f"SUCCESS - {max_file.name} copied to SS folder\n")
            except Exception as error:
                log_file.write(f"DETAIL - {error}\n")
                log_file.write(f"FAIL - {max_file.name} not copied to SS folder\n")

                # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                # file_copy_window.write_event_value('Error', "Error when trying to copy file.")            
                    
                sys.exit(0)

            copy_command_new = f"copy \"{max_file}\" \"{xref_filepath_new / xref_folder.name}\""

            try:
                file_copy_window['-CURRENT-'].update(f"Copying {max_file.name} to XREFS folder")
                run_copy(copy_command_new)
            except Exception as error:
                log_file.write(f"DETAIL - {error}\n")
                log_file.write(f"FAIL - {max_file.name} not copied to XREFS folder\n")

                # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                # file_copy_window.write_event_value('Error', "Error when trying to copy file.")            

                sys.exit(0)

            original_name = xref_filepath_new / xref_folder.name / max_file.name

            try:
                os.rename(original_name, new_file)
            except Exception as error:
                log_file.write(f"DETAIL - {error}\n")
                log_file.write(f"FAIL - {max_file.name} could not be renamed to {new_file.name}\n")

                # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                # file_copy_window.write_event_value('Error', "Error when trying to rename file.")            

                sys.exit(0)
            
            log_file.write(f"SUCCESS - {max_file.name} copied to XREFS folder and renamed to {new_file.name}\n")
            
            # iterations += 1

    else:
        log_file.write(f"FAIL - No max files found\n")

    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)


def render_masks(old_job_bag: Path, new_job_bag: Path, dplate: str, log_file: typing.TextIO) -> None:
    global running
    
    render_mask_filepath_old = old_job_bag / "Data" / "Images" / "Textures" / "Render_Masks"
    render_mask_filepath_new = new_job_bag / "Data" / "Images" / "Textures" / "Render_Masks"

    new_job_num = new_job_bag.name.split("_", 1)[0]
    
    old_files = render_mask_filepath_old.glob(f"*{dplate}*")
    old_files_readable = [i for i in old_files]

    # iterations = 0
    
    if not render_mask_filepath_new.exists():

        try:
            render_mask_filepath_new.mkdir(parents=True, exist_ok=True)
        except Exception as error:
            log_file.write(f"DETAIL - {error}\n")
            log_file.write(f"FAIL - Render Mask folder could not be created\n")
            
            sys.exit(0)
    
    if len(old_files_readable) != 0:
        for i in range(0, len(old_files_readable)):
            # Check if cancel button is clicked
            if not running:
                sys.exit(0)

            old_file = old_files_readable[i]

            old_file_name = old_file.stem
            old_file_name_separated = old_file_name.split("_")
            
            if len(old_file_name_separated) > 2:
                if old_file_name_separated[2] == dplate:
                    new_file_name = str(new_job_num + "_" + old_file_name_separated[1] + "_" + old_file_name_separated[2] + "_" + "Mask" + old_file.suffix)
                    new_file = render_mask_filepath_new / new_file_name

                    if new_file.exists():
                        log_file.write(f"FAIL - {new_file.name} already exists in {render_mask_filepath_new.name} folder\n")
                        break

                    copy_command = f"copy \"{old_file}\" \"{render_mask_filepath_new}\""

                    try:
                        file_copy_window['-CURRENT-'].update(f"Copying {old_file.name}")
                        run_copy(copy_command)
                    except Exception as error:
                        log_file.write(f"DETAIL - {error}\n")
                        log_file.write(f"FAIL - Render Mask {old_file.name} could not be copied\n")

                        # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                        # file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                        
                        sys.exit(0)

                    original_name = render_mask_filepath_new / old_file.name
                    
                    try:
                        os.rename(original_name, new_file)
                    except Exception as error:
                        log_file.write(f"DETAIL - {error}\n")
                        log_file.write(f"FAIL - Render Mask {old_file.name} could not be renamed to {new_file.name}\n")

                        # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                        # file_copy_window.write_event_value('Error', "Error when trying to rename file.")
                        
                        sys.exit(0)
                    
                    log_file.write(f"SUCCESS - Render Mask {old_file.name} copied and renamed to {new_file.name}\n")
                    
            # iterations += 1

    else:
        log_file.write(f"FAIL - No Render Mask found\n")

    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
    

def dplates(old_job_bag: Path, new_job_bag: Path, dplate: str, log_file: typing.TextIO) -> None:
    global running

    dplates_filepath_old = old_job_bag / "Data" / "Images" / "Photography" / "Dplates"
    dplates_filepath_new = new_job_bag / "Data" / "Images" / "Photography" / "Dplates"

    new_job_num = new_job_bag.name.split("_", 1)[0]

    old_dplates = dplates_filepath_old.glob(f"*{dplate}*")
    old_dplates_readable = [i for i in old_dplates]

    # iterations = 0

    if not dplates_filepath_new.exists():

        try:
            dplates_filepath_new.mkdir(parents=True, exist_ok=True)
        except Exception as error:
            log_file.write(f"DETAIL - {error}\n")
            log_file.write(f"FAIL - Dplates folder could not be created\n")
            
            sys.exit(0)
    
    if len(old_dplates_readable) != 0:
        for i in range(0, len(old_dplates_readable)):
            # Check if cancel button is clicked
            if not running:
                sys.exit(0)

            old_dplate = old_dplates_readable[i]

            if old_dplate.name == dplate:
            
                old_dplate_cp = next(reversed(sorted(path for path in old_dplate.glob("*CP") if path.is_dir())), None)

                if Path(dplates_filepath_new / old_dplate.name).exists():
                    log_file.write(f"FAIL - {old_dplate.name} folder already exists in Dplates folder\n")
                    break
                
                copy_command_dplate = f"robocopy \"{old_dplate}\" \"{dplates_filepath_new / old_dplate.name}\""  # robocopy is non-recursive by default
                if old_dplate_cp is not None:
                    copy_command_cp = f"robocopy \"{old_dplate_cp}\" \"{dplates_filepath_new / old_dplate.name / old_dplate_cp.name}\""

                
                try:
                    file_copy_window['-CURRENT-'].update(f"Copying {old_dplate.name} folder")
                    run_copy(copy_command_dplate)
                    log_file.write(f"SUCCESS - Dplate {old_dplate.name} folder copied\n")
                except Exception as error:
                    log_file.write(f"DETAIL - {error}\n")
                    log_file.write(f"FAIL - Dplate {old_dplate.name} could not be copied\n")
                        
                    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                    # file_copy_window.write_event_value('Error', "Error when trying to copy file.")

                    sys.exit(0)

                if old_dplate_cp is None:
                    log_file.write(f"FAIL - No CP folder found under {old_dplate.name}\n")
                    continue

                try:
                    file_copy_window['-CURRENT-'].update(f"Copying {old_dplate_cp.name} folder into {old_dplate.name} folder")
                    run_copy(copy_command_cp)
                    log_file.write(f"SUCCESS - Dplate {old_dplate_cp.name} folder copied into {old_dplate.name} folder\n")
                except Exception as error:
                    log_file.write(f"DETAIL - {error}\n")
                    log_file.write(f"FAIL - Dplate {old_dplate_cp.name} could not be copied\n")
                    
                    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                    # file_copy_window.write_event_value('Error', "Error when trying to copy file.")

                    sys.exit(0)
                
            # iterations += 1
    
    else:
        log_file.write(f"FAIL - No Dplate found\n")

    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)


def ccm_files(old_job_bag: Path, new_job_bag: Path, dplate: str, log_file: typing.TextIO) -> None:
    global running

    ccm_filepath_old = old_job_bag / "Data" / "Scenes" / "Technical" / "CCM" / "01_Non_Curvature_Corrected"
    ccm_filepath_new = new_job_bag / "Data" / "Scenes" / "Technical" / "CCM" / "01_Non_Curvature_Corrected"

    new_job_num = new_job_bag.name.split("_", 1)[0]
    
    old_ccms = ccm_filepath_old.glob(f"*{dplate}*.max")
    old_ccms_readable = [i for i in old_ccms]

    ccm_filepath_old_alt = old_job_bag / "Data" / "Scenes" / "Technical" / "CCM" / "02_Curvature_Corrected"
    ccm_filepath_new_alt = new_job_bag / "Data" / "Scenes" / "Technical" / "CCM" / "02_Curvature_Corrected"

    old_ccms_alt = ccm_filepath_old_alt.glob(f"*{dplate}*.max")
    old_ccms_readable_alt = [i for i in old_ccms_alt]

    # iterations = 0

    if not ccm_filepath_new.exists():

        try:
            ccm_filepath_new.mkdir(parents=True, exist_ok=True)
        except Exception as error:
            log_file.write(f"DETAIL - {error}\n")
            log_file.write(f"FAIL - {ccm_filepath_new.name} folder could not be created\n")
            
            sys.exit(0)

    if not ccm_filepath_new_alt.exists():

        try:
            ccm_filepath_new_alt.mkdir(parents=True, exist_ok=True)
        except Exception as error:
            log_file.write(f"DETAIL - {error}\n")
            log_file.write(f"FAIL - {ccm_filepath_new_alt.name} folder could not be created\n")
            
            sys.exit(0)

    if len(old_ccms_readable) != 0:
        for i in range(0, len(old_ccms_readable)):
            # Check if cancel button is clicked
            if not running:
                sys.exit(0)

            old_ccm = old_ccms_readable[i]
            old_ccm_name = old_ccm.stem
            old_ccm_name_separated = old_ccm_name.split("_")

            if len(old_ccm_name_separated) > 1:
                if old_ccm_name_separated[1] == dplate:

                    if Path(ccm_filepath_new / old_ccm.name).exists():
                        log_file.write(f"FAIL - {old_ccm.name} folder already exists in {ccm_filepath_new.name} folder\n")
                        break
                    
                    copy_command = f"copy \"{old_ccm}\" \"{ccm_filepath_new}\""

                    try:
                        file_copy_window['-CURRENT-'].update(f"Copying {old_ccm.name}")
                        run_copy(copy_command)
                        log_file.write(f"SUCCESS - CCM {old_ccm.name} copied\n")
                    except Exception as error:
                        log_file.write(f"DETAIL - {error}\n")
                        log_file.write(f"FAIL - CCM {old_ccm.name} could not be copied\n")

                        # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                        # file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                        
                        sys.exit(0)
                    
            # iterations += 1
        
        # tracking.update_Gsheet_Cell('Archive Retriever', iterations)

    elif len(old_ccms_readable_alt) != 0:

        for i in range(0, len(old_ccms_readable_alt)):
            # Check if cancel button is clicked
            if not running:
                sys.exit(0)

            old_ccm_alt = old_ccms_readable_alt[i]
            old_ccm_alt_name = old_ccm_alt.stem
            old_ccm_alt_name_separated = old_ccm_alt_name.split("_")

            if len(old_ccm_alt_name_separated) > 1:
                if old_ccm_alt_name_separated[1] == dplate:

                    if Path(ccm_filepath_new_alt / old_ccm_alt.name).exists():
                        log_file.write(f"FAIL - {old_ccm_alt.name} folder already exists in {ccm_filepath_new_alt.name} folder\n")
                        break
                    
                    copy_command_alt = f"copy \"{old_ccm_alt}\" \"{ccm_filepath_new_alt}\""

                    try:
                        run_copy(copy_command_alt)
                        log_file.write(f"SUCCESS - CCM {old_ccm_alt.name} copied\n")
                    except Exception as error:
                        log_file.write(f"DETAIL - {error}\n")
                        log_file.write(f"FAIL - CCM {old_ccm_alt.name} could not be copied\n")
                        
                        # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                        # file_copy_window.write_event_value('Error', "Error when trying to copy file.")

                        sys.exit(0)
                    
            # iterations += 1

        # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
    
    else:
        log_file.write(f"FAIL - No CCM found\n")



def comp_files(old_job_bag: Path, new_job_bag: Path, dplate: str, log_file: typing.TextIO) -> None:
    global running
    global avr1

    comp_filepath_old = old_job_bag / "Data" / "Compositing" / "Comps" / "02_Main_Views"
    comp_filepath_new = new_job_bag / "Data" / "Compositing" / "Comps" / "02_Main_Views"

    new_job_num = new_job_bag.name.split("_", 1)[0]

    outer_comp_folders = comp_filepath_old.glob(f"*{dplate}*")
    outer_comp_folders_readable = [i for i in outer_comp_folders]

    # iterations = 0
    
    if len(outer_comp_folders_readable) != 0:
        for i in range(0, len(outer_comp_folders_readable)):
            # Check if cancel button is clicked
            if not running:
                sys.exit(0)

            comp_folder = outer_comp_folders_readable[i]
            comp_folder_name = comp_folder.stem
            comp_folder_name_separated = comp_folder_name.split("_")

            if len(comp_folder_name_separated) > 1:
                if comp_folder_name_separated[1] == dplate:

                    new_folder_ss = comp_filepath_new / comp_folder.name / "SS"
                    new_folder_wip = comp_filepath_new / comp_folder.name / "WIP"

                    if new_folder_ss.exists() and new_folder_wip.exists():
                        log_file.write("FAIL - PSD Comp SS and WIP folders already exist\n")
                    else:

                        try:
                            new_folder_ss.mkdir(parents=True, exist_ok=True)
                            new_folder_wip.mkdir(parents=True, exist_ok=True)
                            log_file.write("SUCCESS - PSD Comp SS and WIP folders created\n")
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write("FAIL - PSD Comp SS and WIP folders could not be created\n")

                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to make folders.")                

                            sys.exit(0)

                    psd_files = comp_folder.glob("*.psd")

                    psd_files_readable = [i for i in psd_files]

                    if not avr1:
                        for file in psd_files_readable[:]:
                            if "tech" in file.name.lower():
                                psd_files_readable.remove(file)

                    if len(psd_files_readable) != 0:
                        newest_num = 0
                        latest_file = None
                        for i in range(0, len(psd_files_readable)):
                            filename_separated = str(psd_files_readable[i].stem).split("_")
                            psd_file_num = filename_separated[3]
                            if psd_file_num == "TECH":
                                psd_file_num = filename_separated[4]
                            if int(psd_file_num) > newest_num:
                                newest_num = int(psd_file_num)
                                latest_file = psd_files_readable[i]

                        psd_file_name_separated = latest_file.stem.split("_")

                        new_file_name = str(new_job_num + "_" + psd_file_name_separated[1]  + "_" + psd_file_name_separated[2] + "_" + "01" + latest_file.suffix)
                        if avr1 and "tech" in [x.lower() for x in psd_file_name_separated]:
                            new_file_name = str(new_job_num + "_" + psd_file_name_separated[1]  + "_" + psd_file_name_separated[2] + "_" + "TECH" + "_" + "01" + latest_file.suffix)
                        new_file = comp_filepath_new / comp_folder.name / new_file_name

                        if new_file.exists():
                            log_file.write(f"FAIL - {new_file.name} already exists in {comp_folder.name} folder\n")
                            break

                        copy_command_old_file = f"copy \"{latest_file}\" \"{new_folder_ss}\""
                        try:
                            file_copy_window['-CURRENT-'].update(f"Copying {latest_file.name} to {new_folder_ss.name}")
                            run_copy(copy_command_old_file)
                            log_file.write(f"SUCCESS - PSD Comp {latest_file.name} copied to {new_folder_ss.name}\n")
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write(f"FAIL - PSD Comp {latest_file.name} could not be copied to {new_folder_ss.name}\n")

                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to copy file.")                

                            sys.exit(0)

                        copy_command_new_file = f"copy \"{new_folder_ss / latest_file.name}\" \"{comp_filepath_new / comp_folder.name}\""
                        try:
                            file_copy_window['-CURRENT-'].update(f"Copying {latest_file.name} to {comp_folder.name}")
                            run_copy(copy_command_new_file)
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write(f"FAIL - PSD Comp {latest_file.name} could not be copied to {comp_folder.name}\n")

                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                            
                            sys.exit(0)

                        original_name = comp_filepath_new / comp_folder.name / latest_file.name

                        try:
                            os.rename(original_name, new_file)
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write(f"FAIL - PSD Comp {latest_file.name} could not be renamed to {new_file.name}\n")
                                
                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to rename file.")                

                            sys.exit(0)
                        
                        log_file.write(f"SUCCESS - PSD Comp {latest_file.name} copied to {comp_folder.name} and renamed to {new_file.name}\n")

                        if "tech" in latest_file.name.lower():
                            for file in psd_files_readable[:]:
                                if "tech" in file.name.lower():
                                    psd_files_readable.remove(file)

                            if len(psd_files_readable) != 0:
                                newest_num = 0
                                latest_file = None
                                for i in range(0, len(psd_files_readable)):
                                    filename_separated = str(psd_files_readable[i].stem).split("_")
                                    psd_file_num = filename_separated[3]
                                    if int(psd_file_num) > newest_num:
                                        newest_num = int(psd_file_num)
                                        latest_file = psd_files_readable[i]

                                psd_file_name_separated = latest_file.stem.split("_")

                                new_file_name = str(new_job_num + "_" + psd_file_name_separated[1]  + "_" + psd_file_name_separated[2] + "_" + "01" + latest_file.suffix)
                                new_file = comp_filepath_new / comp_folder.name / new_file_name

                                if new_file.exists():
                                    log_file.write(f"FAIL - {new_file.name} already exists in {comp_folder.name} folder\n")
                                    break

                                copy_command_old_file = f"copy \"{latest_file}\" \"{new_folder_ss}\""
                                try:
                                    file_copy_window['-CURRENT-'].update(f"Copying {latest_file.name} to {new_folder_ss.name}")
                                    run_copy(copy_command_old_file)
                                    log_file.write(f"SUCCESS - PSD Comp {latest_file.name} copied to {new_folder_ss.name}\n")
                                except Exception as error:
                                    log_file.write(f"DETAIL - {error}\n")
                                    log_file.write(f"FAIL - PSD Comp {latest_file.name} could not be copied to {new_folder_ss.name}\n")

                                    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                                    # file_copy_window.write_event_value('Error', "Error when trying to copy file.")                

                                    sys.exit(0)

                                copy_command_new_file = f"copy \"{new_folder_ss / latest_file.name}\" \"{comp_filepath_new / comp_folder.name}\""
                                try:
                                    file_copy_window['-CURRENT-'].update(f"Copying {latest_file.name} to {comp_folder.name}")
                                    run_copy(copy_command_new_file)
                                except Exception as error:
                                    log_file.write(f"DETAIL - {error}\n")
                                    log_file.write(f"FAIL - PSD Comp {latest_file.name} could not be copied to {comp_folder.name}\n")

                                    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                                    # file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                                    
                                    sys.exit(0)

                                original_name = comp_filepath_new / comp_folder.name / latest_file.name

                                try:
                                    os.rename(original_name, new_file)
                                except Exception as error:
                                    log_file.write(f"DETAIL - {error}\n")
                                    log_file.write(f"FAIL - PSD Comp {latest_file.name} could not be renamed to {new_file.name}\n")
                                        
                                    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                                    # file_copy_window.write_event_value('Error', "Error when trying to rename file.")                

                                    sys.exit(0)
                                
                                log_file.write(f"SUCCESS - PSD Comp {latest_file.name} copied to {comp_folder.name} and renamed to {new_file.name}\n")
                                
                            else:
                                log_file.write("FAIL - No non-TECH PSD file found\n")
                        
                    else:
                        log_file.write("FAIL - No PSD file found\n")
                    
            # iterations += 1

    else:
        log_file.write("FAIL - No PSD Comp folder found\n")

    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
    

def render_passes(old_job_bag: Path, new_job_bag: Path, dplate: str, log_file: typing.TextIO) -> None:
    global running

    render_pass_filepath_old = old_job_bag / "Data" / "Compositing" / "Renders" / "02_Main_Views"
    render_pass_filepath_new = new_job_bag / "Data" / "Compositing" / "Renders" / "02_Main_Views"

    new_job_num = new_job_bag.name.split("_", 1)[0]

    old_render_passes = render_pass_filepath_old.glob(f"*{dplate}*")
    old_render_passes_readable = [i for i in old_render_passes]

    # iterations = 0
    
    if len(old_render_passes_readable) != 0:
        for i in range(0, len(old_render_passes_readable)):
            # Check if cancel button is clicked
            if not running:
                sys.exit(0)

            render_pass = old_render_passes_readable[i]
            render_pass_name = render_pass.stem
            render_pass_name_separated = render_pass_name.split("_")

            if len(render_pass_name_separated) > 1:
                if render_pass_name_separated[1] == dplate:

                    new_folder_latest = render_pass_filepath_new / render_pass.name / "Latest"

                    if new_folder_latest.exists():
                        log_file.write(f"FAIL - Render Pass \'Latest\' folder already exists in {render_pass.name} folder\n")
                        break
                    else:

                        try:
                            new_folder_latest.mkdir(parents=True, exist_ok=True)
                            log_file.write(f"SUCCESS - Render Pass \'Latest\' folder created\n")
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write(f"FAIL - Render Pass \'Latest\' folder could not be created\n")

                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to make folder.")                

                            sys.exit(0)

                    latest_folder = None
                    for item in render_pass.glob("Latest"):
                        latest_folder = item

                    if latest_folder is None:
                        log_file.write(f"FAIL - Render Pass \'Latest\' folder doesn't exist in old {render_pass.name} folder\n")
                        break

                    copy_command = f"xcopy \"{latest_folder}\" \"{render_pass_filepath_new / render_pass.name / latest_folder.name}\" /E /I"

                    try:
                        file_copy_window['-CURRENT-'].update(f"Copying {latest_folder.name} folder for {render_pass.name}")
                        run_copy(copy_command)
                    except Exception as error:
                        log_file.write(f"DETAIL - {error}\n")
                        log_file.write(f"FAIL - Render Pass \'Latest\' folder could not be copied\n")

                        # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                        # file_copy_window.write_event_value('Error', "Error when trying to copy file.")                

                        sys.exit(0)
                    
                    new_render_pass = render_pass_filepath_new / render_pass.name / latest_folder.name

                    for item in new_render_pass.glob("*"):
                        filename_separated = item.name.split("_")

                        new_file_name = str(new_job_num + "_" + filename_separated[1] + "".join(["_" + str(filename_separated[i]) for i in range(2, len(filename_separated))]))
                        new_file = render_pass_filepath_new / render_pass.name / latest_folder.name / new_file_name

                        try:
                            os.rename(item, new_file)
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write(f"FAIL - Render Pass {item.name} could not be renamed to {new_file.name}\n")

                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to rename file.")                    
                            
                            sys.exit(0)
                        
                    log_file.write(f"SUCCESS - Render Pass \'Latest\' copied and renamed\n")
                        
            # iterations += 1

    else:
        log_file.write(f"FAIL - No render pass folder found\n")

    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)


def views(old_job_bag: Path, new_job_bag: Path, dplate: str, log_file: typing.TextIO) -> None:
    global running

    view_filepath_old = old_job_bag / "Data" / "Scenes" / "Lighting"
    view_filepath_new = new_job_bag / "Data" / "Scenes" / "Lighting"

    new_job_num = new_job_bag.name.split("_", 1)[0]

    old_view_folders = view_filepath_old.glob(f"*{dplate}*")
    old_view_folders_readable = [i for i in old_view_folders]

    # iterations = 0
    
    if len(old_view_folders_readable) != 0:
        for i in range(0, len(old_view_folders_readable)):
            # Check if cancel button is clicked
            if not running:
                sys.exit(0)

            view_folder = old_view_folders_readable[i]
            view_folder_name = view_folder.stem
            view_folder_name_separated = view_folder_name.split("_")

            if len(view_folder_name_separated) > 1:
                if view_folder_name_separated[1] == dplate:

                    new_folder_ss = view_filepath_new / view_folder.name / "SS"
                    new_folder_wip = view_filepath_new / view_folder.name / "WIP"

                    if new_folder_ss.exists() and new_folder_wip.exists():
                        log_file.write("FAIL - 3DSMax View SS and WIP folders already exist\n")
                    else:

                        try:
                            new_folder_ss.mkdir(parents=True, exist_ok=True)
                            new_folder_wip.mkdir(parents=True, exist_ok=True)
                            log_file.write(f"SUCCESS - 3DSMax View SS and WIP folders created\n")
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write(f"FAIL - 3DSMax View SS and WIP folders could not be created\n")

                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to make folders.")                

                            sys.exit(0)

                    max_files = view_folder.glob("*.max")

                    max_files_readable = [i for i in max_files]

                    if len(max_files_readable) != 0:
                        newest_num = 0
                        latest_file = None
                        for i in range(0, len(max_files_readable)):
                            filename_separated = str(max_files_readable[i].stem).split("_")
                            max_file_num = filename_separated[3]
                            if int(max_file_num) > newest_num:
                                newest_num = int(max_file_num)
                                latest_file = max_files_readable[i]

                        max_file_name_separated = latest_file.stem.split("_")

                        new_file_name = str(new_job_num + "_" + max_file_name_separated[1]  + "_" + max_file_name_separated[2] + "_" + "01" + latest_file.suffix)
                        new_file = view_filepath_new / view_folder.name / new_file_name

                        if Path(new_folder_ss / latest_file.name).exists():
                            log_file.write(f"FAIL - {latest_file.name} already exists in {new_folder_ss.name} folder\n")
                            break

                        copy_command_old_file = f"copy \"{latest_file}\" \"{new_folder_ss}\""
                        try:
                            file_copy_window['-CURRENT-'].update(f"Copying {latest_file.name} to {new_folder_ss.name}")
                            run_copy(copy_command_old_file)
                            log_file.write(f"SUCCESS - 3DSMax View {latest_file.name} copied to {new_folder_ss.name}\n")
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write(f"FAIL - 3DSMax View {latest_file.name} could not be copied to {new_folder_ss.name}\n")

                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to copy file.")                

                            sys.exit(0)

                        if Path(view_filepath_new / view_folder.name / latest_file.name).exists():
                            log_file.write(f"FAIL - {latest_file.name} already exists in {view_folder.name} folder\n")
                            break
                        
                        copy_command_new_file = f"copy \"{latest_file}\" \"{view_filepath_new / view_folder.name}\""
                        try:
                            file_copy_window['-CURRENT-'].update(f"Copying {latest_file.name} to {view_folder.name}")
                            run_copy(copy_command_new_file)
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write(f"FAIL - 3DSMax View {latest_file.name} could not be copied to {view_folder.name}\n")

                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to copy file.")                

                            sys.exit(0)

                        original_name = view_filepath_new / view_folder.name / latest_file.name

                        try:
                            os.rename(original_name, new_file)
                        except Exception as error:
                            log_file.write(f"DETAIL - {error}\n")
                            log_file.write(f"FAIL - 3DSMax View {latest_file.name} could not be renamed to {new_file.name}\n")

                            # tracking.update_Gsheet_Cell('Archive Retriever', iterations)
                            # file_copy_window.write_event_value('Error', "Error when trying to rename file.")                
                            
                            sys.exit(0)
                        
                        log_file.write(f"SUCCESS - 3DSMax View {latest_file.name} copied and renamed to {new_file.name}\n")
                        
                    else:
                        log_file.write(f"FAIL - 3DSMax View not found\n")
                    
            # iterations += 1

    else:
        log_file.write(f"FAIL - 3DSMax View folder not found\n")

    # tracking.update_Gsheet_Cell('Archive Retriever', iterations)



# Define the main layout
main_layout = [
    [ui.Text("Archive Retriever")],
    [ui.Text("Enter new job number: "), ui.InputText(), ui.Button("Find new job bag")],
    [ui.Text("New job bag location: "), ui.Input(key='-NEW-', readonly=True)],
    [ui.Text("New job bag latest viewlist: "), ui.Input(key='-VIEWLIST-', readonly=True)],
    [ui.Text("Enter old job number: "), ui.InputText(), ui.Button("Find old job bag")],
    [ui.Text("Old job bag location: "), ui.Input(key='-OLD-', readonly=True)],
    [ui.Checkbox("Texture Maps", default=True, key='-MAP-'), ui.Checkbox("Xrefs (*.max)", default=True, key='-XREF-')],
    [ui.Checkbox("Render Masks", default=True, key='-MAS-'), ui.Checkbox("Dplates", default=True, key='-DP-'), ui.Checkbox("CCM Files", default=True, key='-CCM-')],
    [ui.Checkbox("Comp Files", default=True, key='-COM-'), ui.Checkbox("Render Passes", default=True, key='-PAS-'), ui.Checkbox("Views (*.max)", default=True, key='-VIEW-')],
    [ui.Text("Copy AVR3s, AVR1s, or both? (At least one needs to be ticked)")],
    [ui.Checkbox("AVR3s", default=True, key='-AVR3-'), ui.Checkbox("AVR1s", default=True, key='-AVR1-')],
    [ui.Button("Copy")]
]

# Create the main window
main_window = ui.Window("Archive Retriever Tool", main_layout, font=('Arial', 12, 'bold'))
tex_map = False
xref = False

ren_mas = False
dp = False
ccm = False
com = False
ren_pas = False
view = False

avr3 = False
avr1 = False

# Event loop for the main window
while True:
    main_event, main_values = main_window.read()
    if main_event == ui.WINDOW_CLOSED:
        break
    if main_event == 'Find old job bag':
        try:
            filepath = old_job_folder(main_values[1])
        except (OSError, ValueError) as error:
            main_window['-OLD-'].update("")
            ui.popup(str(error))
        else:
            main_window['-OLD-'].update(str(filepath))

    if main_event == 'Find new job bag':
        try:
            filepath = job_folder(main_values[0])
            viewlist_path = latest_viewlist(filepath)
        except (OSError, ValueError) as error:
            main_window['-NEW-'].update("")
            main_window['-VIEWLIST-'].update("")
            ui.popup(str(error))
        else:
            main_window['-NEW-'].update(str(filepath))
            main_window['-VIEWLIST-'].update(viewlist_path.name)

    if main_values['-MAP-'] == True:
        tex_map = True
    else:
        tex_map = False

    if main_values['-XREF-'] == True:
        xref = True
    else:
        xref = False

    if main_values['-MAS-'] == True:
        ren_mas = True
    else:
        ren_mas = False

    if main_values['-DP-'] == True:
        dp = True
    else:
        dp = False

    if main_values['-CCM-'] == True:
        ccm = True
    else:
        ccm = False

    if main_values['-COM-'] == True:
        com = True
    else:
        com = False

    if main_values['-PAS-'] == True:
        ren_pas = True
    else:
        ren_pas = False

    if main_values['-VIEW-'] == True:
        view = True
    else:
        view = False

    if main_values['-AVR3-'] == True:
        avr3 = True
    else:
        avr3 = False

    if main_values['-AVR1-'] == True:
        avr1 = True
    else:
        avr1 = False
    

    if main_event == 'Copy':
        if not (main_values['-OLD-'] and main_values['-NEW-'] and main_values['-VIEWLIST-']):
            ui.popup("Find both job folders and the new job's Excel viewlist first.")
            continue
        if not (avr3 or avr1):
            ui.popup("Select AVR3, AVR1, or both.")
            continue
        new_job_bag_obj = Path(main_values['-NEW-'])
        old_job_bag_obj = Path(main_values['-OLD-'])
        try:
            if old_job_bag_obj.samefile(new_job_bag_obj):
                raise ValueError("Choose different old and new job folders.")
            if not viewlist_path.is_file():
                raise FileNotFoundError(f"Viewlist is no longer accessible: {viewlist_path}")
        except (OSError, ValueError) as error:
            ui.popup(str(error))
            continue
        new_job_name = new_job_bag_obj.name
        old_job_name = old_job_bag_obj.name

        # Define the file copy layout
        file_copy_layout = [
            [ui.Text("Copying files...")],
            [ui.ProgressBar(100, orientation='h', size=(20, 20), key='-PROGRESS_BAR-')],
            [ui.Text(key='-CURRENT-', font=('Arial', 12))],
            [ui.Cancel()]
        ]

        # Create the file copy window
        file_copy_window = ui.Window("File Copy", file_copy_layout, font=('Arial', 12, 'bold'))
        running = True

        # Start the file copy thread for Internal View No.
        copy_thread = threading.Thread(target=report_worker_error, args=(file_copy_window, lambda: running, script_run, old_job_bag_obj, new_job_bag_obj, viewlist_path, ))
        copy_thread.start()

        state = 0
        # Event loop for the file copy window
        while True:
            file_copy_event, file_copy_values = file_copy_window.read(timeout=100)
            state = (state + 5) % 100
            file_copy_window['-PROGRESS_BAR-'].update(state)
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

