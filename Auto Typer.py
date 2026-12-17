import json
import logging
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

import pyautogui
from PIL import Image, ImageTk

from typing_engine import typing_steps


def watch_stop_key(hotkey):
    """Return a stop check and a cleanup function for one typing session."""
    if sys.platform == "win32":
        import keyboard

        stopped = threading.Event()
        if "+" in hotkey:
            remove = keyboard.add_hotkey(hotkey, stopped.set)
        else:
            # A single stop key must work even with a modifier held down.
            remove = keyboard.on_press_key(hotkey, lambda event: stopped.set())
        return stopped.is_set, remove

    # The keyboard package requires elevated privileges on Linux and macOS.
    # Use the native key code from PyAutoGUI in the current desktop session.
    code = pyautogui.platformModule.keyboardMapping.get(hotkey)
    if code is None:
        raise ValueError("Choose a single key, such as esc or f1.")
    if sys.platform == "darwin":
        import Quartz

        def pressed():
            return Quartz.CGEventSourceKeyState(Quartz.kCGEventSourceStateCombinedSessionState, code)

        return pressed, lambda: None

    from Xlib import display

    if not code:
        raise ValueError("That key is unavailable on this keyboard.")
    connection = display.Display()

    def pressed():
        return bool(connection.query_keymap()[code // 8] & (1 << (code % 8)))

    return pressed, connection.close


def send_key(char):
    # Tk schedules the pacing, including the delay between each keystroke.
    if char == "<" and sys.platform.startswith("linux"):
        # On US X11 layouts the separate "less" key plus Shift produces ">".
        pyautogui.hotkey("shift", ",", _pause=False)
    else:
        key = {"\n": "enter", "\t": "tab", "\b": "backspace"}.get(char, char)
        pyautogui.press(key, _pause=False)


class AutoTyperApp:
    DEFAULT_SHORTCUTS = {'save': '<Control-s>', 'open': '<Control-o>', 'new': '<Control-n>'}
    WINDOW_SIZES = ("800x900", "1024x768", "1280x720")

    def __init__(self, root):
        self.root = root
        self.progress_win = None
        self.dark_mode = False
        self._preview_after = None
        self.preview_win = None
        self.preview_console = None
        self.config_file = 'autotyper_config.json'
        self._typing_after = None
        self.hotkey = 'esc'
        self.shortcuts = self.DEFAULT_SHORTCUTS.copy()
        self._shortcut_ids = {}
        self._loading_config = True
        self.setup_ui()
        self.load_config()

    def setup_ui(self):
        self.root.title("Auto Typer")
        self.root.minsize(700, 640)
        self._fit_window(self.WINDOW_SIZES[0])
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        try:
            logo_path = os.path.join(os.path.dirname(__file__), "logo.ico")
            if os.path.exists(logo_path):
                with Image.open(logo_path) as logo_img:
                    self.root.iconphoto(True, ImageTk.PhotoImage(logo_img))
        except Exception as e:
            logging.error(f"Failed to load logo: {e}")

        self.setup_style()
        
        self.main_container = ttk.Frame(self.root, style="MainFrame.TFrame")
        self.main_container.pack(expand=True, fill="both", padx=20, pady=12)
        
        self.header_frame = ttk.Frame(self.main_container, style="Header.TFrame")
        self.header_frame.pack(fill="x", pady=(0, 12))
        
        header_label = ttk.Label(self.header_frame, text="Auto Typer", style="HeaderText.TLabel")
        header_label.pack(side="left", padx=15)
        
        self.notebook = ttk.Notebook(self.main_container, style="TNotebook")
        self.main_frame = ttk.Frame(self.notebook, style="Tab.TFrame")
        self.options_frame = ttk.Frame(self.notebook, style="Tab.TFrame")
        self.info_frame = ttk.Frame(self.notebook, style="Tab.TFrame")
        
        self.notebook.add(self.main_frame, text="Main")
        self.notebook.add(self.options_frame, text="Options")
        self.notebook.add(self.info_frame, text="Info")
        self.notebook.pack(expand=True, fill="both")
        
        self.setup_main_tab()
        self.setup_options_tab()
        self.setup_info_tab()
        
        self.footer_frame = ttk.Frame(self.main_container, style="Footer.TFrame")
        self.footer_frame.pack(fill="x", before=self.notebook, side="bottom", pady=(8, 0))
        
        version_label = ttk.Label(self.footer_frame, text="v2.0.0 - Jfreaky", style="FooterText.TLabel")
        version_label.pack(side="right", padx=15)

        # Keyboard shortcuts
        self.update_shortcuts()

    def add_tooltip(self, widget, text):
        def show_tooltip(event):
            x, y = widget.winfo_pointerxy()
            tooltip = tk.Toplevel(widget)
            tooltip.wm_overrideredirect(True)
            tooltip.wm_geometry(f"+{x+10}+{y+10}")
            label = tk.Label(tooltip, text=text, background="#FFFFE0", relief="solid", borderwidth=1,
                           font=("Helvetica", 10), padx=5, pady=2)
            label.pack()
            widget.tooltip = tooltip
        
        def hide_tooltip(event):
            if hasattr(widget, 'tooltip'):
                widget.tooltip.destroy()
        
        widget.bind("<Enter>", show_tooltip)
        widget.bind("<Leave>", hide_tooltip)

    def setup_style(self):
        self.light_colors = {
            "primary": "#4285F4",
            "primary_dark": "#3367D6",
            "accent": "#EA4335",
            "text": "#202124",
            "light_gray": "#F1F3F4",
            "white": "#FFFFFF",
            "gray_text": "#5F6368",
            "border": "#DADCE0"
        }
        
        self.dark_colors = {
            "primary": "#8AB4F8",
            "primary_dark": "#669DF6",
            "accent": "#F28B82",
            "text": "#E8EAED",
            "light_gray": "#3C4043",
            "white": "#202124",
            "gray_text": "#BDC1C6",
            "border": "#5F6368"
        }
        
        self.update_colors(self.light_colors)

    def update_colors(self, colors):
        self.primary_color = colors["primary"]
        self.primary_dark = colors["primary_dark"]
        self.accent_color = colors["accent"]
        self.text_color = colors["text"]
        self.light_gray = colors["light_gray"]
        self.white = colors["white"]
        self.gray_text = colors["gray_text"]
        self.border_color = colors["border"]
        
        self.root.configure(bg=self.white)
        
        style = ttk.Style()
        style.theme_use('clam')
        
        style.configure("TFrame", background=self.white)
        style.configure("Section.TLabel", foreground=self.primary_color)
        style.configure("Description.TLabel", foreground=self.gray_text)
        style.configure("MainFrame.TFrame", background=self.white)
        style.configure("Header.TFrame", background=self.white)
        style.configure("Footer.TFrame", background=self.white)
        style.configure("Tab.TFrame", background=self.white)
        
        style.configure("HeaderText.TLabel",
                        background=self.white,
                        foreground=self.primary_color,
                        font=("Helvetica", 26, "bold"))
        
        style.configure("FooterText.TLabel",
                        background=self.white,
                        foreground=self.gray_text,
                        font=("Helvetica", 10))
                        
        style.configure("TLabel",
                        background=self.white,
                        foreground=self.text_color,
                        font=("Helvetica", 12))
        
        style.configure("TEntry",
                        font=("Helvetica", 12),
                        foreground=self.text_color,
                        insertcolor=self.text_color,
                        fieldbackground=self.white)
        
        style.configure("TButton",
                        background=self.primary_color,
                        foreground=self.white,
                        font=("Helvetica", 12, "bold"),
                        padding=8,
                        bordercolor=self.border_color,
                        borderwidth=2,
                        relief="flat")
        
        style.map("TButton",
                  background=[('active', self.primary_dark)],
                  foreground=[('active', self.white)])
        
        style.configure("Secondary.TButton",
                        background=self.light_gray,
                        foreground=self.text_color,
                        font=("Helvetica", 12),
                        padding=8,
                        bordercolor=self.border_color,
                        borderwidth=2,
                        relief="flat")
        
        style.map("Secondary.TButton",
                  background=[('active', "#E8EAED" if not self.dark_mode else "#4A4E51")],
                  foreground=[('active', self.text_color)])
                  
        style.configure("Accent.TButton",
                        background=self.accent_color,
                        foreground=self.white,
                        font=("Helvetica", 12, "bold"),
                        padding=8,
                        bordercolor=self.border_color,
                        borderwidth=2,
                        relief="flat")
        
        style.map("Accent.TButton",
                  background=[('active', "#D32F2F" if not self.dark_mode else "#D9776F")],
                  foreground=[('active', self.white)])
                  
        style.configure("TNotebook", background=self.white)
        style.configure("TNotebook.Tab", 
                        background=self.light_gray,
                        foreground=self.text_color,
                        font=("Helvetica", 12),
                        padding=[20, 8],
                        borderwidth=0)
        
        style.map("TNotebook.Tab",
                  background=[("selected", self.white)],
                  foreground=[("selected", self.primary_color)],
                  expand=[("selected", [1, 1, 1, 0])])
        
        if hasattr(self, 'editor'):
            self.editor.configure(
                background=self.white,
                foreground=self.text_color,
                insertbackground=self.text_color,
                relief="flat",
                borderwidth=1,
                highlightthickness=1,
                highlightbackground=self.border_color,
                highlightcolor=self.border_color
            )
        
        if self.preview_win and self.preview_console and self.preview_win.winfo_exists():
            try:
                self.preview_win.configure(bg=self.white)
                self.preview_console.configure(
                    background=self.light_gray,
                    foreground=self.text_color,
                    insertbackground=self.text_color,
                    highlightbackground=self.border_color,
                    highlightcolor=self.border_color
                )
                self.preview_win.children['!frame'].configure(style="Tab.TFrame")
            except tk.TclError:
                pass

    def toggle_dark_mode(self):
        self.dark_mode = not self.dark_mode
        self.dark_mode_btn.configure(text="☀ Light Mode" if self.dark_mode else "🌙 Dark Mode")
        self.update_colors(self.dark_colors if self.dark_mode else self.light_colors)
        self.main_container.configure(style="MainFrame.TFrame")
        self.header_frame.configure(style="Header.TFrame")
        self.footer_frame.configure(style="Footer.TFrame")
        self.main_frame.configure(style="Tab.TFrame")
        self.options_frame.configure(style="Tab.TFrame")
        self.info_frame.configure(style="Tab.TFrame")
        self.notebook.configure(style="TNotebook")
        self.save_config()

    def setup_main_tab(self):
        top_frame = ttk.Frame(self.main_frame, style="Tab.TFrame")
        top_frame.pack(fill="x", pady=(20, 15))
        
        file_label = ttk.Label(top_frame, text="Text File:", font=("Helvetica", 12))
        file_label.pack(side="left", padx=(15, 5))
        
        self.file_entry = ttk.Entry(top_frame, width=20, font=("Helvetica", 12))
        self.file_entry.pack(side="left", padx=5, fill="x", expand=True)
        
        browse_btn = ttk.Button(top_frame, text="Browse", 
                               command=self.browse_file, 
                               style="Secondary.TButton", 
                               width=12)
        browse_btn.pack(side="left", padx=10)
        self.add_tooltip(browse_btn, "Open a text file to load content")
        
        editor_frame = ttk.Frame(self.main_frame, style="Tab.TFrame")
        editor_frame.pack(fill="both", expand=True, padx=15, pady=15)
        
        editor_header = ttk.Label(editor_frame, text="Edit Content", style="TLabel")
        editor_header.pack(anchor="w", padx=10, pady=(0, 8))
        
        self.editor = scrolledtext.ScrolledText(
            editor_frame, 
            wrap=tk.WORD, 
            font=("Helvetica", 12),
            background=self.white,
            foreground=self.text_color,
            borderwidth=1,
            relief="flat",
            highlightthickness=1,
            highlightbackground=self.border_color,
            highlightcolor=self.border_color,
            padx=12,
            pady=12,
            height=8
        )
        self.editor.pack(fill="both", expand=True, padx=5, pady=5)
        self.editor.bind("<Tab>", self.focus_next_widget)
        
        action_frame = ttk.Frame(self.main_frame, style="Tab.TFrame")
        action_frame.pack(fill="x", pady=20, padx=15)
        
        save_btn = ttk.Button(action_frame, text="Save File", 
                             command=self.save_file_content, 
                             style="Secondary.TButton",
                             width=15)
        save_btn.pack(side="left", padx=10)
        self.add_tooltip(save_btn, "Save the editor content to a file")
        
        start_btn = ttk.Button(action_frame, text="▶ Start Typing", 
                              command=self.start_typing, 
                              style="Accent.TButton",
                              width=20)
        start_btn.pack(side="right", padx=10)
        self.add_tooltip(start_btn, "Start typing the content into another application")
        
        preview_btn = ttk.Button(action_frame, text="👁 Preview Typing", 
                                command=self.preview_typing, 
                                style="Secondary.TButton",
                                width=20)
        preview_btn.pack(side="right", padx=10)
        self.add_tooltip(preview_btn, "Preview the typing simulation")

    def setup_options_tab(self):
        self.options_content = ttk.Frame(self.options_frame, style="Tab.TFrame")
        self.options_content.pack(fill="both", expand=True, padx=12, pady=12)
        
        self.options_notebook = ttk.Notebook(self.options_content)
        self.typing_frame = ttk.Frame(self.options_notebook, style="Tab.TFrame")
        self.general_frame = ttk.Frame(self.options_notebook, style="Tab.TFrame")
        
        self.options_notebook.add(self.typing_frame, text="Typing Behavior")
        self.options_notebook.add(self.general_frame, text="General")
        self.options_notebook.pack(fill="both", expand=True)
        
        self.setup_typing_options()
        self.setup_general_options()

    def setup_typing_options(self):
        card_frame = ttk.Frame(self.typing_frame, style="Tab.TFrame")
        card_frame.pack(fill="both", padx=15, pady=8)
        
        title_label = ttk.Label(card_frame, text="Typing Behavior Settings", 
                               font=("Helvetica", 16, "bold"), 
                               style="Section.TLabel")
        title_label.grid(row=0, column=0, columnspan=3, sticky="w", padx=15, pady=(8, 12))
        
        card_frame.columnconfigure(1, weight=1)
        self.setup_slider_option(card_frame, 1, "Delay between words (seconds):", 
                                0.0, 2.0, 0.0, "delay_var")
        self.setup_slider_option(card_frame, 2, "Typo Chance:", 
                                0.0, 0.2, 0.0, "typo_var")
        self.setup_slider_option(card_frame, 3, "Delete Chance:", 
                                0.0, 0.3, 0.0, "delete_var")
        self.setup_slider_option(card_frame, 4, "Pause Chance:", 
                                0.0, 0.3, 0.0, "pause_var")
        
        hotkey_frame = ttk.Frame(card_frame)
        hotkey_frame.grid(row=5, column=0, columnspan=3, pady=8)
        ttk.Label(hotkey_frame, text="Stop Hotkey:", font=("Helvetica", 12)).pack(side="left", padx=15)
        self.hotkey_entry = ttk.Entry(hotkey_frame, width=10, font=("Helvetica", 12))
        self.hotkey_entry.insert(0, self.hotkey)
        self.hotkey_entry.pack(side="left", padx=5)
        self.add_tooltip(self.hotkey_entry, "Key to stop typing (e.g., 'esc', 'f1')")
        
        preset_frame = ttk.Frame(card_frame)
        preset_frame.grid(row=6, column=0, columnspan=3, pady=8)
        ttk.Label(preset_frame, text="Preset:", font=("Helvetica", 12)).pack(side="left", padx=15)
        self.preset_var = tk.StringVar(value="Custom")
        preset_menu = ttk.OptionMenu(preset_frame, self.preset_var, "Custom", 
                                   "Fast Typist", "Beginner", "Professional", 
                                   command=self.load_preset)
        preset_menu.pack(side="left", padx=5)
        self.add_tooltip(preset_menu, "Select a typing behavior preset")
        
        desc_frame = ttk.Frame(self.typing_frame, style="Tab.TFrame")
        desc_frame.pack(fill="x", padx=15, pady=8)
        desc_text = """Delay sets the time between words. A chance of 0.10 means 10%.
Typos add a wrong letter and correct it. Delete retypes ten recent words.
Pauses last 2 to 5 seconds. Use the stop key to cancel at any time."""

        desc_label = ttk.Label(desc_frame, text=desc_text, 
                              wraplength=650, 
                              justify="left",
                              style="Description.TLabel",
                              font=("Helvetica", 11))
        desc_label.pack(anchor="w", padx=15)

    def setup_general_options(self):
        card_frame = ttk.Frame(self.general_frame, style="Tab.TFrame")
        card_frame.pack(fill="both", padx=15, pady=8)
        
        title_label = ttk.Label(card_frame, text="General Settings", 
                               font=("Helvetica", 16, "bold"), 
                               style="Section.TLabel")
        title_label.grid(row=0, column=0, columnspan=2, sticky="w", padx=15, pady=(8, 12))
        
        # Window size
        size_frame = ttk.Frame(card_frame)
        size_frame.grid(row=1, column=0, columnspan=2, pady=12, sticky="w")
        ttk.Label(size_frame, text="Window Size:", font=("Helvetica", 12)).pack(side="left", padx=15)
        self.size_var = tk.StringVar(value="800x900")
        size_menu = ttk.OptionMenu(size_frame, self.size_var, "800x900", 
                                 *self.WINDOW_SIZES,
                                 command=self.change_window_size)
        size_menu.pack(side="left", padx=5)
        self.add_tooltip(size_menu, "Change the application window size")
        
        # Shortcuts
        shortcut_frame = ttk.Frame(card_frame)
        shortcut_frame.grid(row=2, column=0, columnspan=2, pady=12, sticky="w")
        self.shortcut_entries = {}
        for row, (action, label) in enumerate([("save", "Save File"), ("open", "Open File"),
                                               ("new", "Clear Editor")]):
            ttk.Label(shortcut_frame, text=label).grid(row=row, column=0, sticky="w", padx=15)
            entry = ttk.Entry(shortcut_frame, width=20, font=("Helvetica", 12))
            entry.insert(0, self.shortcuts[action])
            entry.grid(row=row, column=1, padx=5, pady=5)
            self.shortcut_entries[action] = entry

        apply_shortcuts = ttk.Button(shortcut_frame, text="Apply Shortcuts",
                                     command=self.update_shortcuts, style="Secondary.TButton")
        apply_shortcuts.grid(row=2, column=2, padx=10)
        self.add_tooltip(apply_shortcuts, "Apply new shortcut settings")
        
        # Buttons
        reset_frame = ttk.Frame(self.general_frame, style="Tab.TFrame")
        reset_frame.pack(fill="x", padx=15, pady=(15, 10))
        
        self.dark_mode_btn = ttk.Button(reset_frame, text="🌙 Dark Mode", 
                                       command=self.toggle_dark_mode, 
                                       style="Secondary.TButton", 
                                       width=15)
        self.dark_mode_btn.pack(side="right", padx=15)
        self.add_tooltip(self.dark_mode_btn, "Toggle between light and dark themes")
        
        reset_btn = ttk.Button(reset_frame, text="Reset to Defaults", 
                              command=self.reset_options, 
                              style="Secondary.TButton", 
                              width=20)
        reset_btn.pack(side="right", padx=15)
        self.add_tooltip(reset_btn, "Reset all settings to default values")

    def setup_slider_option(self, parent, row, label_text, min_val, max_val, default, var_name):
        label = ttk.Label(parent, text=label_text, font=("Helvetica", 12))
        label.grid(row=row, column=0, sticky="w", padx=15, pady=8)
        
        var = tk.DoubleVar(value=default)
        setattr(self, var_name, var)
        
        slider = ttk.Scale(parent, from_=min_val, to=max_val, 
                          variable=var, 
                          orient="horizontal",
                          length=180)
        slider.grid(row=row, column=1, padx=10, pady=8, sticky="ew")
        
        value_frame = ttk.Frame(parent)
        value_frame.grid(row=row, column=2, padx=15, pady=8)
        
        value_label = ttk.Label(value_frame, text=f"{default:.2f}", width=5, font=("Helvetica", 12))
        value_label.pack(side="left")
        
        def update_label(*args):
            try:
                value = round(var.get(), 2)
                if min_val <= value <= max_val:
                    value_label.config(text=f"{value:.2f}")
                    self.save_config()
                else:
                    var.set(default)
                    value_label.config(text=f"{default:.2f}")
                    logging.warning(f"Invalid slider value for {var_name}: {value}")
            except Exception as e:
                logging.error(f"Error updating slider {var_name}: {e}")
        
        var.trace_add("write", update_label)

    def _fit_window(self, size):
        width, height = map(int, size.split("x"))
        width = min(width, self.root.winfo_screenwidth() - 20)
        height = min(height, self.root.winfo_screenheight() - 80)
        self.root.geometry(f"{width}x{height}")

    def change_window_size(self, size):
        self._fit_window(size)
        self.save_config()
        logging.info(f"Window size changed to {size}")

    def update_shortcuts(self):
        proposed = {
            action: entry.get().strip() or self.DEFAULT_SHORTCUTS[action]
            for action, entry in self.shortcut_entries.items()
        }
        # Tk normalizes equivalent shortcuts (e.g. <Control-s> and <Control-Key-s>).
        # Validate all three before removing any working bindings.
        check = "<<AutoTyperShortcutCheck>>"
        try:
            self.root.event_add(check, *proposed.values())
            keys = self.root.event_info(check)
            if len(keys) != len(proposed):
                raise ValueError("Choose a different key for each action.")
            if any(
                not key.startswith("<") or not key.endswith(">") or
                key.count("<") != 1 or "Key-" not in key
                for key in keys
            ):
                raise ValueError("Use one key combination per shortcut, such as <Control-s>.")
        except (tk.TclError, ValueError) as error:
            if self._loading_config:
                logging.warning("Ignoring invalid saved shortcuts: %s", error)
            else:
                messagebox.showerror("Invalid shortcuts", str(error))
        else:
            for action, binding_id in self._shortcut_ids.items():
                self.root.unbind(self.shortcuts[action], binding_id)
            self.shortcuts = proposed
            self._shortcut_ids = {
                'save': self.root.bind(proposed['save'], lambda e: self.save_file_content()),
                'open': self.root.bind(proposed['open'], lambda e: self.browse_file()),
                'new': self.root.bind(proposed['new'], lambda e: self.clear_editor()),
            }
            self.save_config()
        finally:
            self.root.event_delete(check)
            for action, entry in self.shortcut_entries.items():
                entry.delete(0, tk.END)
                entry.insert(0, self.shortcuts[action])

    def setup_info_tab(self):
        info_frame = ttk.Frame(self.info_frame, style="Tab.TFrame")
        info_frame.pack(fill="both", expand=True, padx=16, pady=12)
        
        title_label = ttk.Label(info_frame, text="How to Use Auto Typer", 
                               font=("Helvetica", 18, "bold"), 
                               style="Section.TLabel")
        title_label.pack(anchor="w", padx=15, pady=(0, 8))

        self.create_info_section(info_frame, "Getting Started",
            "1. Open a text file or type in the editor.\n"
            "2. Adjust the options and try Preview Typing.\n"
            "3. Select Start Typing and confirm. You have three seconds to focus the destination.")
        self.create_info_section(info_frame, "Before You Start",
            "Use a plain text editor first. Tabs may move focus and Enter may send a message. "
            "Keep the cursor in the destination until typing ends.")
        self.create_info_section(info_frame, "Keyboard Shortcuts",
            "Press Esc or your chosen stop key to cancel. You can also click Stop.\n"
            "Change the save, open and clear shortcuts in Options > General.")
        self.create_info_section(info_frame, "Statistics",
            "The summary shows words per minute, characters and elapsed time. "
            "The three-second countdown is excluded.")

    def create_info_section(self, parent, title, content):
        section_frame = ttk.Frame(parent, style="Tab.TFrame")
        section_frame.pack(fill="x", padx=15, pady=8)
        
        color_bar = tk.Frame(section_frame, background=self.primary_color, width=4)
        color_bar.pack(side="left", fill="y", padx=(0, 12))
        
        content_frame = ttk.Frame(section_frame, style="Tab.TFrame")
        content_frame.pack(side="left", fill="both", expand=True)
        
        title_label = ttk.Label(content_frame, text=title, 
                               font=("Helvetica", 14, "bold"))
        title_label.pack(anchor="w", pady=(0, 6))
        
        content_label = ttk.Label(content_frame, text=content, 
                                 justify="left",
                                 wraplength=570,
                                 style="Description.TLabel",
                                 font=("Helvetica", 11))
        content_label.pack(anchor="w")

    def browse_file(self):
        file_path = filedialog.askopenfilename(filetypes=[("Text Files", "*.txt"), ("Markdown Files", "*.md"), ("All Files", "*.*")])
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8-sig') as file:
                    content = file.read()
                self.file_entry.delete(0, tk.END)
                self.file_entry.insert(0, file_path)
                self.editor.delete("1.0", tk.END)
                self.editor.insert(tk.END, content)
                logging.info(f"Loaded file: {file_path}")
            except Exception as e:
                messagebox.showerror("Error", f"Could not read file: {e}")
                logging.error(f"Failed to load file {file_path}: {e}")

    def save_file_content(self):
        path = self.file_entry.get()
        if not path:
            path = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("Text Files", "*.txt"), ("Markdown Files", "*.md")]
            )
            if not path:
                return
            self.file_entry.delete(0, tk.END)
            self.file_entry.insert(0, path)
            
        try:
            with open(path, 'w', encoding='utf-8') as file:
                file.write(self.editor.get("1.0", "end-1c"))
            messagebox.showinfo("Success", "File saved successfully!")
            logging.info(f"Saved file: {path}")
        except Exception as e:
            messagebox.showerror("Error", f"Could not save file: {e}")
            logging.error(f"Failed to save file {path}: {e}")

    def clear_editor(self):
        self.editor.delete("1.0", tk.END)
        self.file_entry.delete(0, tk.END)
        logging.info("Editor cleared")

    def reset_options(self):
        self.delay_var.set(0.0)
        self.typo_var.set(0.0)
        self.delete_var.set(0.0)
        self.pause_var.set(0.0)
        self.hotkey_entry.delete(0, tk.END)
        self.hotkey = 'esc'
        self.hotkey_entry.insert(0, self.hotkey)
        self.preset_var.set("Custom")
        self.size_var.set("800x900")
        for action, entry in self.shortcut_entries.items():
            entry.delete(0, tk.END)
            entry.insert(0, self.DEFAULT_SHORTCUTS[action])
        self.update_shortcuts()
        self.change_window_size("800x900")
        if self.dark_mode:
            self.toggle_dark_mode()
        self.save_config()
        logging.info("Options reset to defaults")

    def load_preset(self, preset):
        presets = {
            "Fast Typist": {"delay": 0.1, "typo": 0.01, "delete": 0.05, "pause": 0.05},
            "Beginner": {"delay": 0.5, "typo": 0.1, "delete": 0.2, "pause": 0.2},
            "Professional": {"delay": 0.2, "typo": 0.02, "delete": 0.1, "pause": 0.1}
        }
        if preset in presets:
            settings = presets[preset]
            self.delay_var.set(settings["delay"])
            self.typo_var.set(settings["typo"])
            self.delete_var.set(settings["delete"])
            self.pause_var.set(settings["pause"])
            logging.info(f"Loaded preset: {preset}")
        self.save_config()

    def save_config(self):
        # Widget callbacks also run while the form is being built and populated.
        if self._loading_config:
            return
        config = {
            "dark_mode": self.dark_mode,
            "delay": self.delay_var.get(),
            "typo": self.typo_var.get(),
            "delete": self.delete_var.get(),
            "pause": self.pause_var.get(),
            "hotkey": self.hotkey_entry.get(),
            "window_size": self.size_var.get(),
            "shortcuts": self.shortcuts
        }
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(config, f)
            logging.info("Configuration saved")
        except Exception as e:
            logging.error(f"Failed to save config: {e}")

    def load_config(self):
        self._loading_config = True
        try:
            with open(self.config_file, encoding='utf-8') as f:
                config = json.load(f)
            if not isinstance(config, dict):
                raise ValueError("Expected a JSON object")

            if (config.get("dark_mode") is True) != self.dark_mode:
                self.toggle_dark_mode()
            for name, var, maximum in (
                ("delay", self.delay_var, 2.0), ("typo", self.typo_var, 0.2),
                ("delete", self.delete_var, 0.3), ("pause", self.pause_var, 0.3),
            ):
                value = config.get(name)
                if type(value) in (int, float) and 0 <= value <= maximum:
                    var.set(value)

            hotkey = config.get("hotkey")
            if isinstance(hotkey, str) and hotkey.strip():
                self.hotkey = hotkey.strip()
                self.hotkey_entry.delete(0, tk.END)
                self.hotkey_entry.insert(0, self.hotkey)
            size = config.get("window_size")
            if size in self.WINDOW_SIZES:
                self.size_var.set(size)
                self.change_window_size(size)
            shortcuts = config.get("shortcuts")
            if isinstance(shortcuts, dict):
                for action, entry in self.shortcut_entries.items():
                    binding = shortcuts.get(action)
                    if isinstance(binding, str):
                        entry.delete(0, tk.END)
                        entry.insert(0, binding)
                self.update_shortcuts()
        except FileNotFoundError:
            pass  # First launch
        except (OSError, ValueError, tk.TclError) as error:
            logging.warning("Could not load settings: %s", error)
        finally:
            self._loading_config = False

    def _steps(self, content):
        return typing_steps(content, self.delay_var.get(), self.typo_var.get(),
                            self.delete_var.get(), self.pause_var.get())

    def start_typing(self):
        if self.progress_win is not None:
            return
        content = self.editor.get("1.0", "end-1c")
        if not content.strip():
            messagebox.showerror("Error", "No content to type.")
            return

        # PyAutoGUI silently skips unknown characters. A later correction
        # would then backspace over text that we did not type.
        for char in set(content):
            if char not in "\n\t" and (not char.isprintable() or not pyautogui.isValidKey(char)):
                messagebox.showerror("Unsupported character",
                                     f"Cannot type {char!r} on this keyboard. "
                                     "Edit the text before starting.")
                return

        self.hotkey = self.hotkey_entry.get().strip().lower() or "esc"
        if not messagebox.askokcancel(
            "Start Typing",
            "Click OK, then focus the destination within 3 seconds.\n"
            "Line breaks and tabs send Enter and Tab to that application.\n\n"
            f"Press {self.hotkey.upper()} or click Stop to cancel."
        ):
            return

        try:
            self.stop_pressed, self.remove_stop_key = watch_stop_key(self.hotkey)
        except Exception as error:
            messagebox.showerror("Stop key unavailable",
                                 f"Cannot use {self.hotkey!r} to stop typing.\n{error}")
            return

        self.close_preview()
        self.steps = self._steps(content)
        self.content = content
        self.position = 0
        self.started_at = None
        self.root.withdraw()
        self.progress_win = tk.Toplevel(self.root)
        self.progress_win.title("Typing Progress")
        self.progress_win.protocol("WM_DELETE_WINDOW", self.stop_typing)
        self.progress_label = ttk.Label(self.progress_win, text="Focus your document…")
        self.progress_label.pack(padx=24, pady=12)
        self.progress_bar = ttk.Progressbar(self.progress_win, length=260, maximum=len(content))
        self.progress_bar.pack(padx=20)
        ttk.Button(self.progress_win, text="Stop", command=self.stop_typing,
                   style="Accent.TButton").pack(pady=12)
        self.next_key_at = time.monotonic() + 3
        self._typing_after = self.root.after(10, self._type_next)

    def _type_next(self):
        self._typing_after = None
        try:
            if self.stop_pressed():
                self.stop_typing()
                return

            now = time.monotonic()
            if now < self.next_key_at:
                # Keep the stop key responsive during countdowns and long pauses.
                self._typing_after = self.root.after(15, self._type_next)
                return

            step = next(self.steps, None)
            if step is None:
                self._finish_typing()
                return
            if self.root.focus_displayof() is not None:
                if self.started_at is None:
                    raise RuntimeError("Select another application during the countdown.")
                self.stop_typing()
                return
            if self.started_at is None:
                self.started_at = now
                self.progress_label.config(text=f"Typing…  {self.hotkey.upper()} to stop")

            if step.key:
                send_key(step.key)
                self.position += -1 if step.key == "\b" else 1
                self.progress_bar.config(value=self.position)
            self.next_key_at = now + step.delay
            self._typing_after = self.root.after(10, self._type_next)
        except Exception as error:
            logging.exception("Typing failed")
            self._finish_typing(error=error)

    def stop_typing(self):
        self._finish_typing(stopped=True)

    def _finish_typing(self, stopped=False, error=None, closing=False):
        if self.progress_win is None:
            return
        if self._typing_after is not None:
            self.root.after_cancel(self._typing_after)
            self._typing_after = None
        try:
            self.remove_stop_key()
        except Exception:
            logging.exception("Could not release stop key")
        self.progress_win.destroy()
        self.progress_win = None
        self.steps = None
        if closing:
            return
        self.root.deiconify()
        if error is not None:
            messagebox.showerror("Typing failed", str(error))
            return

        duration = time.monotonic() - self.started_at if self.started_at is not None else 0
        words = len(self.content[:self.position].split())
        wpm = words * 60 / duration if duration else 0
        stats = f"WPM: {wpm:.1f}\nChars: {self.position}\nDuration: {duration:.1f}s"
        if stopped:
            messagebox.showinfo("Stopped", "Typing stopped.\n\n" + stats)
        else:
            messagebox.showinfo("Complete", "Typing completed successfully!\n\n" + stats)

    def preview_typing(self):
        if self.preview_win and self.preview_win.winfo_exists():
            messagebox.showwarning("Warning", "A preview is already active.")
            return

        content = self.editor.get("1.0", "end-1c")
        if not content.strip():
            messagebox.showerror("Error", "No content to preview.")
            return

        self.preview_win = tk.Toplevel(self.root)
        self.preview_win.title("Typing Preview")
        self.preview_win.geometry("600x400")
        self.preview_win.configure(bg=self.white)
        self.preview_win.protocol("WM_DELETE_WINDOW", self.close_preview)
        
        console_frame = ttk.Frame(self.preview_win, style="Tab.TFrame")
        console_frame.pack(expand=True, fill="both", padx=15, pady=15)
        
        self.preview_console = scrolledtext.ScrolledText(
            console_frame,
            wrap=tk.WORD,
            font=("Courier New", 12),
            state="disabled",
            background=self.light_gray,
            foreground=self.text_color,
            insertbackground=self.text_color,
            relief="flat",
            borderwidth=1,
            highlightthickness=1,
            highlightbackground=self.border_color,
            highlightcolor=self.border_color
        )
        self.preview_console.pack(expand=True, fill="both", padx=5, pady=5)

        steps = self._steps(content)

        def preview_next():
            self._preview_after = None
            step = next(steps, None)
            if step is None:
                return
            if step.key:
                self.preview_console.config(state="normal")
                if step.key == "\b":
                    self.preview_console.delete("end-2c", "end-1c")
                else:
                    self.preview_console.insert(tk.END, step.key)
                self.preview_console.see(tk.END)
                self.preview_console.config(state="disabled")
            self._preview_after = self.root.after(max(10, round(step.delay * 1000)), preview_next)

        preview_next()

    def close_preview(self):
        if self._preview_after is not None:
            self.root.after_cancel(self._preview_after)
            self._preview_after = None
        if self.preview_win is not None:
            self.preview_win.destroy()
            self.preview_win = None
            self.preview_console = None

    def focus_next_widget(self, event):
        event.widget.tk_focusNext().focus_set()
        return "break"

    def on_closing(self):
        self.save_config()
        self.close_preview()
        self._finish_typing(closing=True)
        self.root.destroy()
        logging.info("Application closed")


if __name__ == "__main__":
    try:
        logging.basicConfig(filename="autotyper.log", level=logging.INFO,
                            format="%(asctime)s - %(levelname)s - %(message)s")
    except OSError:
        logging.basicConfig(level=logging.WARNING)
    try:
        root = tk.Tk()
        app = AutoTyperApp(root)
        root.mainloop()
    except Exception as e:
        logging.critical(f"Application failed to start: {e}")
        raise
