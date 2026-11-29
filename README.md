# Reforger UI Designer

A visual designer for **Arma Reforger** user interfaces. Build menus and HUDs on a canvas that shows them the way the game will, try them interactively, then export real `.layout` files for Workbench plus the Enforce Script that goes with them.

![The built-in showcase, a deployment menu, in the interactive preview](docs/screenshot-preview.png)

*The built-in showcase in the interactive preview: real fonts and transparency, lists filled from sample data, clickable tabs and cards.*

![The editor](docs/screenshot-main.png)

> Community tool. Not made or endorsed by Bohemia Interactive. Arma Reforger and Enfusion are trademarks of Bohemia Interactive a.s.

## Download

**Windows:** download `ReforgerUIDesigner.exe` from the [latest release](https://github.com/TheDJ-Arma/reforger-ui-designer/releases/latest) and double-click it. There's nothing to install.

> Windows may show *"Windows protected your PC"* the first time, because the program isn't signed with a paid certificate. Click **More info → Run anyway**. The full source is in this repository if you'd rather check it or run it yourself.

**Any system with Python:** download `reforger_ui_designer.py` and run it:

```
python reforger_ui_designer.py
```

It needs Python 3.11 or newer with Tkinter (included in the python.org installer for Windows and macOS; on Linux install `python3-tk`).

Also run `pip install pillow`. It's what gives the realistic canvas (fonts, transparency, blur). Without it the designer still works, with a simpler flat preview. The .exe already includes it.

## What it does

**See it like the game**
- **A realistic canvas:**
  - Reforger's Roboto / Roboto Condensed fonts built in
  - True transparency and real blur
  - Tinted images
  - Dynamic lists filled with your sample rows
- **Interactive Preview (F5):**
  - Hover buttons, click tabs to switch pages, toggle checkboxes, drag sliders
  - Click cards to cycle their states
  - Nothing is kept: Esc puts everything back
- **Zoom and pan** (Ctrl + wheel, middle-drag), and resize handles on every edge and corner.
- **A start screen** with a finished showcase menu to explore.

**Design**
- **41 widgets:** Reforger's styled Widget Library prefabs (buttons, checkboxes, sliders, spin boxes, edit boxes, text styles...), containers (frames, vertical / horizontal / grid / wrap / scroll layouts, overlays, size layouts) and the basic engine widgets.
- **Real anchors and layout slots**, with a live preview of how layouts arrange their children. You can preview on 16:10, 21:9, 32:9, 4:3 and 5:4 screens, and with longer translated text.
- **Comfortable editing:**
  - Copy / paste and undo / redo
  - Multi-select with align, space evenly and same size
  - Smart snapping with distance readouts
  - Lock and hide while editing
  - A backdrop image to trace your mock-up
- **Built for big screens:**
  - Pages for tabbed menus
  - Named colours and text styles
  - States (several looks for one widget, such as a slot card that's open, taken or ready)
  - Masters and instances
  - One-click panel borders
  - Dynamic lists that preview your own JSON data

**Export**
- **`.layout` files** ready for Workbench. Colours are converted to the engine's linear colour space, so they look in game as they do in the designer.
- **Enforce Script:**
  - Widget finder classes
  - A menu class with its menu preset and setup notes, or a HUD info display
  - Page switching, state functions, colour functions and list fill methods
  - Tooltips, open/close animations, an open-menu hotkey and confirm dialogs
- **Code-built UI** (no `.layout` at all), reusable widgets, and a string table for localisation.

**Import**
- **Existing `.layout` files**, yours or copies of vanilla ones. Settings the designer doesn't edit are kept and written back.
- **Code-built UI scripts.** Menus drawn entirely in script with their own helper methods and loops can be *run* with sample data, so they come out as editable widgets.

**Help**
- A full **Widget & Scripting Guide** inside the program (F1). It explains every widget, how menus are wired up, and what script you need. You can also [read it here](docs/GUIDE.md).
- **Check Layout** (F7) finds duplicate names, widgets off screen, text that won't fit, missing translations and more.
- Two examples under **Help** to try things on.

![The Loadout page of the showcase: styled sliders, checkboxes and spin boxes you can use in the preview](docs/screenshot-loadout.png)

![Previewing the layout on an ultrawide screen](docs/screenshot-ultrawide.png)

## Quick start

1. On the start screen, open the **Showcase** and press **F5** to see what a finished menu looks like. Or pick **Blank screen**.
2. Double-click a widget on the left to add it, or select a container first to add it inside.
3. Move and resize it on the canvas, and set its name, anchor and look in **Properties**.
4. **File > Export .layout** and put the file in your mod's `UI/layouts/` folder.
5. **File > Export Menu Scripts** for the menu class. Follow the generated `_SETUP.txt` to register the menu in `chimeraMenus.conf`.
6. Open the layout in Workbench's Layout Editor to check it, then open the menu in game.

Save your work as a project (**File > Save Project**, `.rui.json`) to keep everything the designer knows, such as live values, states, pages and named colours.

![The start screen](docs/screenshot-start.png)

![The built-in guide](docs/screenshot-guide.png)

## Building the .exe yourself

On Windows with Python installed, double-click `build_exe.bat`. It installs PyInstaller and writes `dist\ReforgerUIDesigner.exe`.

Releases are built automatically: creating a release with a tag like `v1.0.1` runs the workflow in `.github/workflows/release.yml`, which builds the `.exe` on Windows and attaches it to the release.

## Feedback and bugs

Please [open an issue](https://github.com/TheDJ-Arma/reforger-ui-designer/issues). Include what you did, what you expected, and the `.rui.json` project or `.layout` file if you can.

Things to keep in mind:
- The designer previews layouts approximately. Workbench and the game are the final word.
- Generated scripts are starting points that compile against the public Reforger API. Check them in Workbench before shipping a mod.

## Licence

[MIT](LICENSE): free to use, change and share, including in commercial projects.

The canvas preview uses the Roboto and Roboto Condensed fonts (Copyright 2011 The Roboto Project Authors), embedded under the [SIL Open Font License 1.1](LICENSE-FONTS.txt).
