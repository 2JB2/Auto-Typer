# Auto Typer V2

Auto Typer enters text from its editor into the application you select. You can preview the text, set a delay between words, and simulate pauses and corrections.

![Auto Typer](https://github.com/user-attachments/assets/f8782c00-bde1-45ab-9537-5adcdc684fc4)

## Run from source

Download the entire V2 branch and extract it. Keep `Auto Typer.py`, `typing_engine.py`, and `logo.ico` together. Open a terminal in the extracted folder and run these commands with Python 3 and Tkinter installed.

```sh
python -m pip install -r requirements.txt
python "Auto Typer.py"
```

Use `python3` if that is how you launch Python. On Linux, use an X11 desktop with Tkinter installed (the `python3-tk` package on Debian and Ubuntu). On macOS, keyboard control may need Accessibility and Input Monitoring access.

## Type into a document

1. Open a blank document in a plain text editor.
2. In Auto Typer, enter text or use **Browse** to load a UTF-8 file.
3. Choose **Preview Typing** to try your settings inside the app. Each run makes its own random choices.
4. Choose **Start Typing** and confirm. You have three seconds to click in the destination document.
5. Keep the destination focused. Press **Esc** or your configured stop key to cancel, including during the countdown. You can also click **Stop** or close the progress window.

Line breaks and tabs send Enter and Tab. In a form or chat these keys can submit the text or move focus. Try a short sample first. Automatic indentation or formatting in the destination can affect corrections.

The editor and preview support Unicode. Live typing depends on PyAutoGUI and the active keyboard layout. If a character has no key mapping, Auto Typer asks you to edit it before sending any keystrokes.

## Options

In **Typing Behavior**, choose a preset or adjust the sliders. A chance of `0.10` means 10%. Set the three chances to zero to avoid simulated corrections and pauses.

| Setting | Behavior |
| --- | --- |
| Delay between words | Wait 0 to 2 seconds between words. |
| Typo Chance | Type a wrong letter and correct it with Backspace. |
| Delete Chance | Erase and retype the last ten words without crossing tabs or line breaks. |
| Pause Chance | Wait an extra 2 to 5 seconds between words. |
| Stop Hotkey | Choose a key such as `esc` or `f5`. |

In **General**, change the theme, window size or editor shortcuts. By default, Ctrl+S saves, Ctrl+O opens a file and Ctrl+N clears the editor. Enter shortcuts in Tk format, such as `<Control-s>`, and click **Apply Shortcuts**.

Auto Typer saves preferences in `autotyper_config.json` in the folder you launch it from. Run it from the same writable folder to keep your preferences between sessions.

## Tests

```sh
python -m unittest discover -s tests -v
```

The tests use simulated keyboard input. GUI tests skip when Tk has no display.

## License
This software is provided "as is" without warranty of any kind.

## Credits
Developed by Jfreaky
