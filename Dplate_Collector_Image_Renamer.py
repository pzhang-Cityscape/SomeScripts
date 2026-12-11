import glob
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
import openpyxl
import threading
from pathlib import Path
from importlib import reload

sys.path.append('L:/16_Scripting/Python/## WIP Scripts (In House)/Rishi_Python_WIP/cs_filesystem')
sys.path.append('L:/16_Scripting/Python/## WIP Scripts (In House)/Anthony_Python_WIP/Snippets')
try:
    import cs_filesystem
    import tracking
except Exception as error:
    print(error)
    sys.exit(1)

cs_filesystem = reload(cs_filesystem)

# Define the main layout
main_layout = [
    [ui.Button("Dplate Collector"), ui.Button("Image Renamer")]
]

# Create the main window
main_window = ui.Window("Dplate Collector/Image Renamer Tool", main_layout, font=('Arial', 12, 'bold'))


def dplate_collector_ext(viewlist_path, dest_folder):
    global running
    global tif
    global folder

    columns = cs_filesystem.find_dplate_int_ext_columns(viewlist_path)

    wb = openpyxl.load_workbook(viewlist_path)

    sh = wb.active

    last_row = cs_filesystem.viewlist_last_row(viewlist_path)

    # Reads job number from the job bag name
    viewlist_path_obj = Path(viewlist_path)
    path_parts = list(viewlist_path_obj.parts)
    job_name = path_parts[1]
    job_name_separated = job_name.split("_")
    job_num = job_name_separated[0]

    for item in glob.glob("N:\\" + str(job_num).strip() + "_*"):
        filepath1 = item

    filepath_full = filepath1 + "/Data/Images/Photography/Dplates"

    dplate_column = columns["Dplate"]
    
    iterations = 0

    # Copies dplate folders to new folder and renames them to external view numbers
    for i in range(9, last_row+1):
        progress = (i) / (last_row) * 100
        file_copy_window['-PROGRESS_BAR-'].update_bar(progress)

        # Check if cancel button is clicked
        if not running:
            break

        # File copying completed
        if i == last_row:
            file_copy_window.write_event_value('Complete', "File copying completed (External View Numbers)")
            break

        dplate_cell = sh.cell(row=i, column=dplate_column)
        
        if dplate_cell.value is None:
            continue

        dplate_filepath = filepath_full + "/" + str(dplate_cell.value).strip()
        dplate_filepath_obj = Path(dplate_filepath)
        dest_folder_obj = Path(dest_folder)
        ext_num_folder_obj = dest_folder_obj / "ExternalNums"

        if dplate_filepath_obj.exists():
            if folder == False:
                try:
                    # copy_command = f"robocopy \"{dplate_filepath}\" \"{dest_folder}\" *.jpg *.tif /E/I"       # Copies everything in dplate folders
                    if tif:
                        copy_command = f"robocopy \"{dplate_filepath_obj}\" \"{ext_num_folder_obj}\" *.jpg *.jpeg *.tif *.tiff"              # Copies just the jpg and tif files
                    else:
                        copy_command = f"robocopy \"{dplate_filepath_obj}\" \"{ext_num_folder_obj}\" *.jpg *.jpeg"              # Copies just the jpg files
                    os.system(copy_command)
                except:
                    file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                    break
                
                ext_num_column = columns["EXTERNAL View No."]
                ext_num_cell = sh.cell(row=i, column=ext_num_column)

                if ext_num_cell.value is not None:               
                    try:
                        for item in ext_num_folder_obj.glob(str(dplate_cell.value).strip()+"*"):
                            extension = item.suffix
                            new_filename = str(job_num).strip() + "_" + str(ext_num_cell.value).strip() + "_" + str(dplate_cell.value).strip() + extension
                            renamed_file_obj = ext_num_folder_obj / new_filename
                            copyNum = 1
                            while True:
                                if renamed_file_obj.exists():
                                    copyNum += 1
                                    new_filename = str(job_num).strip() + "_" + str(ext_num_cell.value).strip() + "_" + str(dplate_cell.value).strip() + f"({copyNum})" + extension
                                    renamed_file_obj = ext_num_folder_obj / new_filename
                                else:
                                    break
                            os.rename(item, renamed_file_obj)
                    except:
                        file_copy_window.write_event_value('Error', f"Error when trying to rename file")
                        break

            else:
                try:
                    # copy_command = f"robocopy \"{dplate_filepath}\" \"{dest_folder}\" *.jpg *.tif /E/I"       # Copies everything in dplate folders
                    if tif:
                        copy_command = f"robocopy \"{dplate_filepath_obj}\" \"{ext_num_folder_obj / dplate_filepath_obj.name}\" *.jpg *.jpeg *.tif *.tiff"              # Copies just the jpg and tif files
                    else:
                        copy_command = f"robocopy \"{dplate_filepath_obj}\" \"{ext_num_folder_obj / dplate_filepath_obj.name}\" *.jpg *.jpeg"              # Copies just the jpg files
                    os.system(copy_command)
                except:
                    file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                    break
                
                ext_num_column = columns["EXTERNAL View No."]
                ext_num_cell = sh.cell(row=i, column=ext_num_column)

                if ext_num_cell.value is not None:               
                    try:
                        ext_num_folder_obj = ext_num_folder_obj / dplate_filepath_obj.name
                        for item in ext_num_folder_obj.glob(str(dplate_cell.value).strip()+"*"):
                            extension = item.suffix
                            new_filename = str(job_num).strip() + "_" + str(ext_num_cell.value).strip() + "_" + str(dplate_cell.value).strip() + extension
                            renamed_file_obj = ext_num_folder_obj / new_filename
                            copyNum = 1
                            while True:
                                if renamed_file_obj.exists():
                                    copyNum += 1
                                    new_filename = str(job_num).strip() + "_" + str(ext_num_cell.value).strip() + "_" + str(dplate_cell.value).strip() + f"({copyNum})" + extension
                                    renamed_file_obj = ext_num_folder_obj / new_filename
                                else:
                                    break
                            os.rename(item, renamed_file_obj)
                    except:
                        file_copy_window.write_event_value('Error', f"Error when trying to rename file")
                        break

        else:
            continue

        iterations += 1

    tracking.update_Gsheet_Cell('Dplate Collector/Image Renamer', iterations)


def dplate_collector_int(viewlist_path, dest_folder):
    global running
    global tif
    global folder

    columns = cs_filesystem.find_dplate_int_ext_columns(viewlist_path)
    
    wb = openpyxl.load_workbook(viewlist_path)

    sh = wb.active

    last_row = cs_filesystem.viewlist_last_row(viewlist_path)

    # Reads job number from the viewlist filename
    viewlist_path_obj = Path(viewlist_path)
    path_parts = list(viewlist_path_obj.parts)
    job_name = path_parts[1]
    job_name_separated = job_name.split("_")
    job_num = job_name_separated[0]

    for item in glob.glob("N:\\" + str(job_num).strip() + "_*"):
        filepath1 = item

    filepath_full = filepath1 + "/Data/Images/Photography/Dplates"

    dplate_column = columns["Dplate"]

    iterations = 0

    # Copies dplate folders to new folder and renames them to external view numbers
    for i in range(9, last_row+1):
        progress = (i) / (last_row) * 100
        file_copy_window['-PROGRESS_BAR-'].update_bar(progress)

        # Check if cancel button is clicked
        if not running:
            break

        # File copying completed
        if i == last_row:
            file_copy_window.write_event_value('Complete', "File copying completed (Internal View Numbers)")
            break

        dplate_cell = sh.cell(row=i, column=dplate_column)
        
        if dplate_cell.value is None:
            continue

        dplate_filepath = filepath_full + "/" + str(dplate_cell.value).strip()
        dplate_filepath_obj = Path(dplate_filepath)
        dest_folder_obj = Path(dest_folder)
        int_num_folder_obj = dest_folder_obj / "InternalNums"

        if dplate_filepath_obj.exists():
            if folder == False:
                try:
                    # copy_command = f"robocopy \"{dplate_filepath}\" \"{dest_folder}\" *.jpg *.tif /E/I"       # Copies everything in dplate folders
                    if tif:
                        copy_command = f"robocopy \"{dplate_filepath_obj}\" \"{int_num_folder_obj}\" *.jpg *.jpeg *.tif *.tiff"              # Copies just the jpg and tif files
                    else:
                        copy_command = f"robocopy \"{dplate_filepath_obj}\" \"{int_num_folder_obj}\" *.jpg *.jpeg"              # Copies just the jpg files
                    os.system(copy_command)
                except:
                    file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                    break
                
                int_num_column = columns["INTERNAL View No."]
                int_num_cell = sh.cell(row=i, column=int_num_column)

                if int_num_cell.value is not None:
                    try:
                        for item in int_num_folder_obj.glob(str(dplate_cell.value).strip()+"*"):
                            extension = item.suffix
                            new_filename = str(job_num).strip() + "_" + str(int_num_cell.value).strip() + "_" + str(dplate_cell.value).strip() + extension
                            renamed_file_obj = int_num_folder_obj / new_filename
                            copyNum = 1
                            while True:
                                if renamed_file_obj.exists():
                                    copyNum += 1
                                    new_filename = str(job_num).strip() + "_" + str(int_num_cell.value).strip() + "_" + str(dplate_cell.value).strip() + f"({copyNum})" + extension
                                    renamed_file_obj = int_num_folder_obj / new_filename
                                else:
                                    break
                            os.rename(item, renamed_file_obj)
                    except:
                        file_copy_window.write_event_value('Error', f"Error when trying to rename file")
                        break

            else:
                try:
                    # copy_command = f"robocopy \"{dplate_filepath}\" \"{dest_folder}\" *.jpg *.tif /E/I"       # Copies everything in dplate folders
                    if tif:
                        copy_command = f"robocopy \"{dplate_filepath_obj}\" \"{int_num_folder_obj / dplate_filepath_obj.name}\" *.jpg *.jpeg *.tif *.tiff"              # Copies just the jpg and tif files
                    else:
                        copy_command = f"robocopy \"{dplate_filepath_obj}\" \"{int_num_folder_obj / dplate_filepath_obj.name}\" *.jpg *.jpeg"              # Copies just the jpg files
                    os.system(copy_command)
                except:
                    file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                    break
                
                int_num_column = columns["INTERNAL View No."]
                int_num_cell = sh.cell(row=i, column=int_num_column)

                if int_num_cell.value is not None:
                    try:
                        int_num_folder_obj = int_num_folder_obj / dplate_filepath_obj.name
                        for item in int_num_folder_obj.glob(str(dplate_cell.value).strip()+"*"):
                            extension = item.suffix
                            new_filename = str(job_num).strip() + "_" + str(int_num_cell.value).strip() + "_" + str(dplate_cell.value).strip() + extension
                            renamed_file_obj = int_num_folder_obj / new_filename
                            copyNum = 1
                            while True:
                                if renamed_file_obj.exists():
                                    copyNum += 1
                                    new_filename = str(job_num).strip() + "_" + str(int_num_cell.value).strip() + "_" + str(dplate_cell.value).strip() + f"({copyNum})" + extension
                                    renamed_file_obj = int_num_folder_obj / new_filename
                                else:
                                    break
                            os.rename(item, renamed_file_obj)
                    except:
                        file_copy_window.write_event_value('Error', f"Error when trying to rename file")
                        break

        else:
            continue

        iterations += 1

    tracking.update_Gsheet_Cell('Dplate Collector/Image Renamer', iterations)


def image_rename_int_to_ext(filepath):
    global running

    filepath_obj = Path(filepath)
    filepath_int_obj = filepath_obj / "InternalNumbering"
    filepath_ext_obj = filepath_obj / "ExternalNumbering"
    
    files_list = filepath_obj.glob("*.jpg")
    files_list_readable = [i for i in files_list]

    error_files = []

    iterations = 0
    
    for i in range(0, len(files_list_readable)+1):
        progress = (i) / (len(files_list_readable)) * 100
        file_copy_window.write_event_value('Progress', progress)

        # Check if cancel button is clicked
        if not running:
            break

        # File copying completed
        if i == len(files_list_readable):
            file_copy_window.write_event_value('Complete', "File copying completed.")
            break

        filename_separated = str(files_list_readable[i].name).split("_")
        job_num = filename_separated[0]
        int_num = filename_separated[1]
        dplate_ext_num = cs_filesystem.search_int_give_dplate_ext(int(job_num), int_num)

        if dplate_ext_num is not None:
            ext_num = dplate_ext_num[1]

            try:
                copy_command_int = f"robocopy \"{filepath_obj}\" \"{filepath_int_obj}\" {files_list_readable[i].name}"
                copy_command_ext = f"robocopy \"{filepath_obj}\" \"{filepath_ext_obj}\" {files_list_readable[i].name}"
                os.system(copy_command_int)
                os.system(copy_command_ext)
            except:
                file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                break
            
            try:
                new_filepath_obj = filepath_ext_obj

                original_file = new_filepath_obj / files_list_readable[i].name
                renamed_file = new_filepath_obj / files_list_readable[i].name.replace(f"_{int_num}_", f"_{ext_num}_")
                os.rename(original_file, renamed_file)
            except:
                file_copy_window.write_event_value('Error', "Error when trying to rename file.")
                break

            try:
                file = filepath_obj / files_list_readable[i].name
                os.remove(file)
            except:
                file_copy_window.write_event_value('Error', "Error when trying to delete original file.")
                break
        
        else:
            error_files.append(files_list_readable[i].name)

        iterations += 1

    if len(error_files) > 0:
        with open(filepath_obj / "log (only created if some files didn't copy).txt", 'w') as f:
            f.write("Some files couldn't be copied and renamed due to not having matching internal numbers in the viewlist: \n")
            for error in error_files:
                f.write(error + "\n")


    tracking.update_Gsheet_Cell('Dplate Collector/Image Renamer', iterations)
            


def image_rename_ext_to_int(filepath):
    global running

    filepath_obj = Path(filepath)
    filepath_int_obj = filepath_obj / "InternalNumbering"
    filepath_ext_obj = filepath_obj / "ExternalNumbering"

    files_list = filepath_obj.glob("*.jpg")
    files_list_readable = [i for i in files_list]

    error_files = []

    iterations = 0
    
    for i in range(0, len(files_list_readable)+1):
        progress = (i) / (len(files_list_readable)) * 100
        file_copy_window.write_event_value('Progress', progress)

        # Check if cancel button is clicked
        if not running:
            break

        # File copying completed
        if i == len(files_list_readable):
            file_copy_window.write_event_value('Complete', "File copying completed.")
            break


        filename_separated = str(files_list_readable[i].name).split("_")
        job_num = filename_separated[0]
        ext_num = filename_separated[1]
        dplate_int_num = cs_filesystem.search_ext_give_dplate_int(int(job_num), ext_num)
        
        if dplate_int_num is not None:
            int_num = dplate_int_num[1]
            
            try:
                copy_command_int = f"robocopy \"{filepath_obj}\" \"{filepath_int_obj}\" {files_list_readable[i].name}"
                copy_command_ext = f"robocopy \"{filepath_obj}\" \"{filepath_ext_obj}\" {files_list_readable[i].name}"
                os.system(copy_command_int)
                os.system(copy_command_ext)
            except:
                file_copy_window.write_event_value('Error', "Error when trying to copy file.")
                break
            
            try:
                new_filepath_obj = filepath_int_obj

                original_file = new_filepath_obj / files_list_readable[i].name
                renamed_file = new_filepath_obj / files_list_readable[i].name.replace(f"_{ext_num}_", f"_{int_num}_")
                os.rename(original_file, renamed_file)
            except FileExistsError:
                file_copy_window.write_event_value('Error', "Error when trying to rename file.")
                break

            try:
                file = filepath_obj / files_list_readable[i].name
                os.remove(file)
            except:
                file_copy_window.write_event_value('Error', "Error when trying to delete original file.")
                break
        
        else:
            error_files.append(files_list_readable[i].name)

        iterations += 1

    if len(error_files) > 0:
        with open(filepath_obj / "log (only created if some files didn't copy).txt", 'w') as f:
            f.write("Some files couldn't be copied and renamed due to not having matching external numbers in the viewlist: \n")
            for error in error_files:
                f.write(error + "\n")

    tracking.update_Gsheet_Cell('Dplate Collector/Image Renamer', iterations)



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
                job_num = file_select_values[0]
                live_jobs = cs_filesystem.list_of_live_jobs()
                if job_num in live_jobs:
                    viewlist_path = cs_filesystem.latest_viewlist(int(job_num))
                    file_select_window['-VIEWLIST-'].update(str(viewlist_path))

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

                viewlist_path_obj = Path(file_select_values['-VIEWLIST-'])
                dest_folder_obj = Path(file_select_values['-DEST-'])

                if not viewlist_path_obj.exists() or not dest_folder_obj.exists():
                    ui.popup("Please enter valid file paths!")
                    continue

                selected_file = file_select_values['-VIEWLIST-']
                selected_folder = file_select_values['-DEST-']

                main_window.hide()  # Hide the main window

                # Define the file copy layout
                file_copy_layout = [
                    [ui.Text("Copying files...")],
                    [ui.ProgressBar(100, orientation='h', size=(20, 20), key='-PROGRESS_BAR-')],
                    [ui.Cancel()]
                ]

                # Create the file copy window
                file_copy_window = ui.Window("File Copy", file_copy_layout, font=('Arial', 12, 'bold'))
                running, ending = True, False

                # Start the file copy thread for Internal View No.
                copy_thread = threading.Thread(target=dplate_collector_int, args=(selected_file, selected_folder,))
                copy_thread.start()

                # Event loop for the file copy window
                while True:
                    file_copy_event, file_copy_values = file_copy_window.read(timeout=100)
                    if file_copy_event == ui.WIN_CLOSED:
                        if running:
                            running = False
                            ending = True
                        else:
                            break
                    elif file_copy_event == 'Error':
                        running = False
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        if ending:
                            break
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Cancel':
                        running = False
                        ui.popup("File copying cancelled.")
                        if ending:
                            break
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Complete':
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        file_copy_window.close()


            if file_select_values['-EXT-'] == True:
                if file_select_values['-VIEWLIST-'] == '' or file_select_values['-DEST-'] == '':
                    continue

                viewlist_path_obj = Path(file_select_values['-VIEWLIST-'])
                dest_folder_obj = Path(file_select_values['-DEST-'])

                if not viewlist_path_obj.exists() or not dest_folder_obj.exists():
                    ui.popup("Please enter valid file paths!")
                    continue

                selected_file = file_select_values['-VIEWLIST-']
                selected_folder = file_select_values['-DEST-']

                main_window.hide()  # Hide the main window

                # Define the file copy layout
                file_copy_layout = [
                    [ui.Text("Copying files...")],
                    [ui.ProgressBar(100, orientation='h', size=(20, 20), key='-PROGRESS_BAR-')],
                    [ui.Cancel()]
                ]

                # Create the file copy window
                file_copy_window = ui.Window("File Copy", file_copy_layout, font=('Arial', 12, 'bold'))
                running, ending = True, False

                # Start the file copy thread for External View No.
                copy_thread = threading.Thread(target=dplate_collector_ext, args=(selected_file, selected_folder,))
                copy_thread.start()

                # Event loop for the file copy window
                while True:
                    file_copy_event, file_copy_values = file_copy_window.read(timeout=100)
                    if file_copy_event == ui.WIN_CLOSED:
                        if running:
                            running = False
                            ending = True
                        else:
                            break
                    elif file_copy_event == 'Error':
                        running = False
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        if ending:
                            break
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Cancel':
                        running = False
                        ui.popup("File copying cancelled.")
                        if ending:
                            break
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Complete':
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        file_copy_window.close()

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

                folder_path_obj = Path(file_select_values['-FOLDER-'])

                if not folder_path_obj.exists():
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
                running, ending = True, False

                # Start the file copy thread for Rename INT to EXT
                copy_thread = threading.Thread(target=image_rename_int_to_ext, args=(selected_folder,))
                copy_thread.start()

                # Event loop for the file copy window
                while True:
                    file_copy_event, file_copy_values = file_copy_window.read(timeout=100)
                    if file_copy_event == ui.WIN_CLOSED:
                        if running:
                            running = False
                            ending = True
                        else:
                            break
                    elif file_copy_event == 'Error':
                        running = False
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        if ending:
                            break
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Cancel':
                        running = False
                        ui.popup("File copying cancelled.")
                        if ending:
                            break
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Progress':
                        file_copy_window["-PROGRESS_BAR-"].update(file_copy_values[file_copy_event])
                    elif file_copy_event == 'Complete':
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        file_copy_window.close()

            elif file_select_event == "EXT to INT":
                if file_select_values['-FOLDER-'] == '':
                    continue

                folder_path_obj = Path(file_select_values['-FOLDER-'])

                if not folder_path_obj.exists():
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
                running, ending = True, False

                # Start the file copy thread for Rename INT to EXT
                copy_thread = threading.Thread(target=image_rename_ext_to_int, args=(selected_folder,))
                copy_thread.start()

                # Event loop for the file copy window
                while True:
                    file_copy_event, file_copy_values = file_copy_window.read(timeout=100)
                    if file_copy_event == ui.WIN_CLOSED:
                        if running:
                            running = False
                            ending = True
                        else:
                            break
                    elif file_copy_event == 'Error':
                        running = False
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        if ending:
                            break
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Cancel':
                        running = False
                        ui.popup("File copying cancelled.")
                        if ending:
                            break
                        copy_thread.join()  # Wait for the copy thread to finish
                        file_copy_window.close()
                        break
                    elif file_copy_event == 'Progress':
                        file_copy_window["-PROGRESS_BAR-"].update(file_copy_values[file_copy_event])
                    elif file_copy_event == 'Complete':
                        message = file_copy_values[file_copy_event]
                        ui.popup(message)
                        file_copy_window.close()
                

# Close the main window
main_window.close()

