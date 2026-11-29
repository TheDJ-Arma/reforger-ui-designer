# Changelog

## 1.0.0 (first public release)

**See it like the game**
- Realistic canvas (with Pillow): embedded Roboto / Roboto Condensed fonts, true transparency, blur, tinted images, dynamic lists filled with sample rows, 2× sharp rendering
- Interactive Preview (F5): hover, tabs switch pages, checkboxes, sliders, spin boxes, states cycle; changes are undone on exit
- Zoom and pan, eight resize handles, hover labels, dark interface theme, start screen with a showcase menu

**Design**
- Canvas with 41 widgets: Reforger styled widgets (Widget Library prefabs), containers, basic and engine widgets
- Anchors (point, stretch, custom), layout slots, live preview of vertical / horizontal / overlay / grid / wrap / scroll layouts
- Copy / cut / paste, duplicate, undo / redo, multi-select with align, space evenly and same size
- Smart snapping with distance readouts, lock and hide in the editor, backdrop image to trace a design
- Pages for tabbed menus, named colours and text styles, states (several looks per widget), masters and instances
- One-click panel borders, dynamic lists with sample data from JSON
- Screen-shape preview (16:10, 21:9, 32:9, 4:3, 5:4) and long-text preview

**Export**
- `.layout` files (colours converted to the engine's linear colour space), row layouts for dynamic lists
- Enforce Script: widget finder classes, menu class + menu preset + setup notes, HUD info display, pages, states, colours,
  fill methods for lists, tooltips, open / close animations, open-menu hotkey, configurable dialogs, reusable widgets
- Code-built UI (no `.layout`), CSV string table for localisation

**Import**
- Existing `.layout` files (unknown settings are kept and written back), as a whole or inserted into a project
- Code-built scripts: plain `CreateWidget` code, or script-built menus run with sample data

**Help**
- Built-in Widget & Scripting Guide (F1), Check Layout (F7), examples under Help
