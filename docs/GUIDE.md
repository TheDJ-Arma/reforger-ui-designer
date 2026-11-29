# Reforger UI Designer: Widget & Scripting Guide

Press F1 in the designer to open this guide at the selected widget. For UI that changes while it is open, see Script-driven UI. The Script box in the Properties panel shows ready-to-paste code for the selected widget, using its real name.

## How it all links together

A working menu is six pieces joined by **names**. The designer gives you two of them (the .layout file and the widget helper script); you write the other four once per menu, or let File > Export Menu Scripts write them for you. After that every new widget is just a name plus an event hookup.

1. **The layout** (`MyMenu.layout`, from File > Export .layout). Holds every widget and its **Name**.
2. **A menu ID**: one line that adds your menu to the `ChimeraMenuPreset` enum.
3. **A config entry** in your mod's copy of `chimeraMenus.conf`. It ties the menu ID to the layout file and to your menu class.
4. **Your menu class** (extends `ChimeraMenuBase`). The game runs its `OnMenuOpen()` when the menu appears.
5. **The widget helper** (File > Export Enforce Script helper). Its `Init()` finds every widget by Name, plus each styled widget's script component.
6. **Events**: you insert your own function into a component's event (`m_OnClicked`, `m_OnChanged`, ...). The game calls your function when the player clicks or changes something.

```text
OpenMenu(TAG_MyMenu)
   -> chimeraMenus.conf entry (Name = TAG_MyMenu)
        -> Layout: MyMenu.layout  (widgets and their Names)
        -> Class:  TAG_MyMenuUI   (OnMenuOpen() runs)
             -> Widget helper Init()  (FindAnyWidget("Name"))
                  -> Component events  (m_OnClicked.Insert(OnApply))
                       -> on click: your function OnApply() runs
```

| This name... | ...must match | If it doesn't |
| --- | --- | --- |
| Widget **Name** in the designer | The string in `FindAnyWidget("Name")` (the helper writes this for you) | The variable is null and nothing happens |
| Enum constant, e.g. `TAG_MyMenu` | The entry name in `chimeraMenus.conf` | The game can't find the menu and `OpenMenu` does nothing |
| **Class** field in the config entry | Your menu class name, e.g. `TAG_MyMenuUI` | The menu opens but none of your code runs |
| **Layout** field in the config entry | Your exported `.layout` file | Empty or wrong screen |

**Three kinds of screen.** A **display** (HUD) only shows information and doesn't take the mouse or keyboard. A **menu** takes input and pauses character control (inventory, settings). A **dialog** is a popup that takes input and sits on top of any open menu (OK/Cancel, name entry). Menus and dialogs both use the six pieces above; HUD displays use a slightly different hookup, covered in the Basic widgets section.

TAG = your own short mod prefix (e.g. DMN_). Bohemia's convention: prefix every class, enum value and file so two mods never clash.

## Ways to build UI: layout vs script

There are two basic ways to build Reforger UI. Most real UI mixes them.

### The core idea: the look vs the behaviour

Every Reforger UI is a tree of widgets: frames containing layouts containing buttons and text. The question is only *who builds that tree*:

- **A layout file builds it.** You design it visually and save it as a `.layout`. At runtime the game reads the file and creates the whole tree in one call.
- **Script builds it.** Your code creates each widget one by one, sets its position, size and colour, and attaches it to a parent.

Either way you end up with the same widgets in memory. After that, script works with them identically: finding them by name, setting text, reacting to clicks. The difference is only in how they got created.

### Way 1: layout file + script (the normal way)

This is how almost all vanilla UI works, and what the designer's main exports produce.

**What happens at runtime:**

1. Something calls `OpenMenu(...)` (for a menu) or the HUD system starts your info display.
2. The game reads your `.layout` and creates every widget in it.
3. Your class runs (`OnMenuOpen()` or `OnStartDraw()`). The helper's `Init()` finds the widgets by name.
4. Your code hooks up events and sets values.

The layout handles **structure and look**: what exists, where it sits, colours, fonts. The script handles **behaviour and data**: what happens on click, what number to show.

**Why it's the default:**

- You can see and tweak it visually, in the designer or in Workbench's Layout Editor, without touching code.
- Positioning, anchors and multi-resolution scaling are set once and just work.
- The styled Reforger widgets are layout prefabs, so they fit in naturally.
- Code stays short, because it only deals with what changes.

**Designer exports:** Export .layout, plus Export Menu Scripts or Export HUD Scripts.

### Way 2: fully code-built

Script creates everything with `CreateWidget(...)`, then positions each widget with slot calls (`FrameSlot.SetAnchorMin`, `SetOffsets`, `LayoutSlot.SetPadding`, ...). There's no `.layout` file at all.

**What happens at runtime:**

1. Your code calls `ui.Build(parent)`.
2. Each widget is created, named, positioned and styled line by line.
3. From there it behaves exactly like Way 1.

**When it makes sense:**

- The *structure itself* is decided at runtime: how many panels, what types, where they go.
- You're generating small elements on the fly, like markers placed at computed positions.
- You want a self-contained script mod with no layout assets.

**Downsides:**

- You can't see it without running the game.
- Every visual tweak is a code change, and the code gets long fast.
- Positioning by numbers is easy to get wrong.

**Designer export:** Export Code-built UI. The designer still lets you design it visually and then writes all those lines for you.

### The middle ground: layout + dynamic parts

This is where "constantly updating" UI usually lives. The structure is a layout, and script changes it while it's open in three ways:

| What changes | Technique | Designer feature |
| --- | --- | --- |
| **Values** (ammo, health, timer) | Same widgets, new text or bar value on a timer or event | Live value: `Refresh()` |
| **How many items** (players, kill feed, inventory) | A small row layout, created once per item into a container | Dynamic list: row layout + `Add...Row()` / `Clear...Rows()` |
| **Freeform drawing** (radar, graph, lines) | A Canvas widget redrawn from a list of draw commands | Canvas: `Draw...()` |

A scoreboard is the typical example. The frame, title and footer come from a layout. Each player row is a small row layout created by script. The score text in each row is updated live. Nothing is built from scratch, yet everything stays current.

### Convert a .layout menu to script

You can turn any existing menu layout (yours, the example, or a copy of a vanilla one) into a fully code-built UI:

1. **Tools > Convert .layout Menu to Script...** (or do it in two steps: **File > Import .layout**, then **File > Export Code-built UI**).
2. Pick the `.layout`, then a class name and a folder. You get `<name>Built.c` with a `Build(parent)` function that recreates every widget with `CreateWidget` / `CreateWidgets`, sets the same anchors, offsets, slots, texts and colours, and fills `m_w<Name>` variables for you.
3. Use it inside a menu or HUD: `m_UI = new DMN_SettingsBuilt(); m_UI.Build(GetRootWidget());`

What carries over and what doesn't:

- **Carries over:** widget tree, names, positions and anchors, layout slots (padding, align, fill), visibility, opacity, colours, texts and font sizes, textures, size overrides, and Reforger prefab widgets (buttons, checkboxes, sliders... are created from their prefab, so they keep their look and component).
- **Prefab instances** the designer doesn't know are still created from their own prefab path.
- **Not converted:** settings that only exist in the layout editor (e.g. Clipping, SizeToContent, fonts on raw text, prefab overrides of inner parts). Each one is listed in a `// Not converted` comment at that widget so you can redo it by hand or keep using the layout.
- **Script components** attached in the layout are noted with a suggested `AddHandler(new YourComponent());` line. Component settings filled in Workbench aren't copied, so set them in code.

When should you? Usually you shouldn't convert a whole static menu: a layout is easier to tweak and is what the game's own menus use. Convert when the UI has to be built at runtime (a variable number of panels, generated per player or per item, a mod that can't ship a layout), or to learn which calls rebuild a given layout. A common middle ground is to keep the menu as a layout and convert only one repeated part into code (or export it as a reusable widget).

### Convert a script to a .layout

The other direction works too: a script that builds its UI with `CreateWidget` / `CreateWidgets` can be turned back into widgets on the canvas, and from there into a `.layout`.

1. **Tools > Convert Script to .layout...** (or **File > Import Code-built Script (.c)**, check the canvas, then **File > Export .layout**).
2. Pick the `.c` file. The designer reads it statement by statement and rebuilds every widget it creates.

What it understands:

- `CreateWidget(WidgetType.XWidgetTypeID, flags, colour, sort, parent)` and `CreateWidgets("prefab.layout", parent)`, with or without `XWidget.Cast(...)` around them, on `ws`, `workspace` or `GetGame().GetWorkspace()`. The parent argument decides where each widget goes.
- `SetName`, `SetText`, `SetExactFontSize`, `SetColor` (`Color.FromSRGBA`, `Color.FromRGBA` (linear), `Color.FromInt(Color.WHITE)`, `0xAARRGGBB`), `SetVisible`, `SetOpacity`, `LoadImageTexture`, `LoadImageFromSet`, size overrides.
- `FrameSlot.SetAnchorMin/Max`, `SetOffsets`, `SetPos`, `SetSize`, `SetAlignment`; `LayoutSlot` / `AlignableSlot` align, padding, size mode, fill weight; `UniformGridSlot.SetRow/SetColumn`.
- Component setup on styled widgets: `SetLabel`, `SetAction`, `GetTextWidget().SetText`, `SetSliderSettings`, `SetValue`.
- Constants (`const string ICON = "..."`, `const int W = 320`), simple arithmetic (`PANEL_W - 32`), `FindAnyWidget("Name")` and aliases like `m_wTitle = TextWidget.Cast(w);`.

What it can't do, because the script isn't run:

- **Loops**: when the file has a class, the designer runs it (see the next section), so loops really repeat; loops over game data use sample items. Read line by line (no class), a loop's widget is created once. Either way, if a loop fills a list, tick **Dynamic list** on the container afterwards so the row becomes a template.
- **Values worked out at runtime** (`"Player " + name`, sizes from variables set elsewhere, `if` branches) are skipped and listed in the notes, so you can fill them in.
- **Prefabs it doesn't know** are kept as prefab references. If the script never casts them to a widget type, they are written as Frames; fix the class in Workbench if needed.
- Event hooks and logic stay in your script. The `.layout` only holds the look; keep finding widgets with `FindAnyWidget` (the names come from `SetName`, or the variable name without `m_w`).

Every script this designer exports with **Export Code-built UI** converts back exactly. For scripts that draw with their own helper methods and loops, see **Script-built menus: run the script** below. To try it on a hand-written script, see `ExampleHandWrittenHud.c` (an ammo HUD with a stretched health bar and a kill-feed loop).

### Script-built menus: run the script

Many mods (and some vanilla screens) don't use a layout for their content at all: a menu clears a container and redraws everything in code, using its own helper methods such as `Panel(x, y, w, h, colour)`, `Text(...)`, `Button(...)`, loops over the roster, and `if` checks for each state. Reading the file line by line can't rebuild that, so the designer **runs** it instead.

**File > Import Code-built Script** (or **Tools > Convert Script to .layout**) on a file with a class opens **Run script-built UI**:

- **Class / Start at method**: picked for you. Menus start at `OnMenuOpen`, HUDs at `OnStartDraw`, widget components at `HandlerAttached`, and scripts from **Export Code-built UI** at `Build`.
- **Items per data list**: the real game data (players, sections, slots) isn't available, so every list from game data gets this many sample items.
- **Set values**: draw another tab or state, e.g. `m_iView=2, m_bAdmin=true`. It works for the class's own fields and for data fields with that name.
- **Mod folder**: found from `addon.gproj` above the script. The designer uses it to load the `.layout` files the script creates with `CreateWidgets` (your text and button prefabs), and the menu's own layout from `chimeraMenus.conf`, so the content lands in the right container (`Content`, for example).

While it runs, the designer follows your helper methods, loops, `switch`, maths and colour helpers, and records every `CreateWidget` / `CreateWidgets`, `FrameSlot` and `Set...` call.

- **Sample data:** anything that comes from game data shows as `{name}` (for example `{sec.name}` or `{PlayerName}`) and is marked **Live**. The sample states vary, so you see open, taken, closed and ready slots side by side.
- **Grouping:** widgets are put in a group frame named after the `Draw...` method that made them (DrawHeader, DrawRoles, DrawCard2...), so a 400-widget screen stays easy to browse.
- **Small prefabs:** wrapper layouts like a text or button prefab are placed as normal widgets, keeping their fonts and settings.
- **Names:** widgets get readable names from their text or from the helper that made them. Generated names like `"Nav" + count` are ignored.
- **Safety:** the run stops by itself if a loop never ends, and any method it can't follow is listed in the notes.

What you get is a **static snapshot** of one state of the screen. Turning it into a layout-plus-script menu is then up to you. Keep the frame, header and panels as layout, make the repeated parts (section rows, cards) dynamic lists or reusable widgets, and let the script fill them in.

### Menus, dialogs and HUDs

These are a separate choice from how you build. Any of the approaches above works for any of them:

- **Menu:** takes mouse and keyboard and pauses character control. Registered in `chimeraMenus.conf`, opened with `OpenMenu`.
- **Dialog:** a popup on top of menus. Same registration, opened with `OpenDialog`.
- **HUD (info display):** always on screen, no input. Attached to the player character prefab, updated every frame.

### Which to use

- **Fixed screen with buttons** (settings, shop, confirmation): layout + menu script.
- **On-screen info that changes** (ammo, objective, compass): layout + HUD script with Live values.
- **Lists that grow and shrink:** layout + Dynamic list.
- **Drawn graphics:** layout containing a Canvas.
- **Structure only known at runtime**, or a no-assets script mod: code-built.

Start with a layout and add the dynamic pieces. Go fully code-built only when the layout itself can't be known in advance.

## Setting up a menu (do this once per menu)

Four small files turn an exported layout into a menu you can open. Replace TAG with your prefix and MyMenu with your menu's name. **File > Export Menu Scripts** writes steps 2 and 4 for you, plus the helper and a setup note with your exact names.

**Step 1: Export from the designer.** Save `MyMenu.layout` into your mod's `UI/layouts/` folder. Then export the script helper as `TAG_MyMenuWidgets.c` into `Scripts/Game/UI/`. In Workbench, right-click the layout in the Resource Browser and copy its resource name (it looks like `{1A2B...}UI/layouts/MyMenu.layout`).

**Step 2: Add a menu ID.** New file `Scripts/Game/UI/TAG_MenuPresets.c`:

```c
modded enum ChimeraMenuPreset
{
	TAG_MyMenu
}
```

**Step 3: Register it.** In the Resource Browser find `Configs/System/chimeraMenus.conf`, right-click > Override in your mod, and open your copy. Click **+** to add an entry and fill in:

- **Name**: `TAG_MyMenu` (exactly the enum value)
- **Layout**: your `MyMenu.layout`
- **Class**: `TAG_MyMenuUI` (the class in step 4)
- Leave Action Context, Menu Items, Preload Count and Persistent at their defaults

**Step 4: Write the menu class.** New file `Scripts/Game/UI/TAG_MyMenuUI.c`:

```c
class TAG_MyMenuUI : ChimeraMenuBase
{
	protected ref TAG_MyMenuWidgets m_Widgets;

	//------------------------------------------------------------------------------------------------
	override void OnMenuOpen()
	{
		super.OnMenuOpen();

		m_Widgets = new TAG_MyMenuWidgets();
		m_Widgets.Init(GetRootWidget());

		// Hook up events here (see each widget below), e.g. a Back button:
		if (m_Widgets.m_Back)
			m_Widgets.m_Back.m_OnActivated.Insert(Close);
	}

	//------------------------------------------------------------------------------------------------
	override void OnMenuClose()
	{
		super.OnMenuClose();
		// save settings, stop timers, etc.
	}
}
```

`GetRootWidget()` is the top of your layout (the designer's Root frame). `Close()` closes this menu. `ChimeraMenuBase` is the usual base; `MenuBase` and `MenuRootBase` also work if you need fewer or different features.

**Step 5: Open it.** From any script:

```c
GetGame().GetMenuManager().OpenMenu(ChimeraMenuPreset.TAG_MyMenu);

// Need to pass data in? Keep the returned menu:
TAG_MyMenuUI menu = TAG_MyMenuUI.Cast(GetGame().GetMenuManager().OpenMenu(ChimeraMenuPreset.TAG_MyMenu));

// As a popup dialog on top of other menus instead:
GetGame().GetMenuManager().OpenDialog(ChimeraMenuPreset.TAG_MyMenu, DialogPriority.INFORMATIVE, 0, true);
```

A common way to trigger it is an action the player uses on an object (a laptop, a flag). Add this action to the object's `ActionsManagerComponent`:

```c
class TAG_OpenMyMenuAction : ScriptedUserAction
{
	override void PerformAction(IEntity pOwnerEntity, IEntity pUserEntity)
	{
		GetGame().GetMenuManager().OpenMenu(ChimeraMenuPreset.TAG_MyMenu);
	}

	// UI is local: run only on the machine of the player who used the action
	override bool CanBroadcastScript()
	{
		return false;
	}
}
```

To close menus from outside the menu class: `GetGame().GetMenuManager().CloseAllMenus();`

## Reforger styled widgets (buttons and controls)

Every styled widget works the same way: the widget carries a **script component**, the helper finds that component for you (`m_<Name>`), and you `Insert` a function into one of its **events**. The game then calls your function with the arguments shown below.

| Widget | What it does | Component (helper variable `m_<Name>`) | Event | Your function looks like |
| --- | --- | --- | --- | --- |
| Button | Standard clickable text button | `SCR_ButtonTextComponent` | `m_OnClicked` | `void OnX(SCR_ButtonBaseComponent button)` or `void OnX()` |
| Navigation Button (+ small) | Footer button showing a key hint (Esc Back). Fires on click **or** key press | `SCR_InputButtonComponent` | `m_OnActivated` | `void OnX()` |
| Checkbox | On/off toggle | `SCR_CheckboxComponent` | `m_OnChanged` | `void OnX(SCR_CheckboxComponent checkbox, bool state)` |
| Slider | Pick a number in a range | `SCR_SliderComponent` | `GetOnChangedFinal()` (on release) or `m_OnChanged` (while dragging) | `void OnX(SCR_SliderComponent slider, float value)` |
| Spin Box | Option picker with arrows | `SCR_SpinBoxComponent` | `m_OnChanged` | `void OnX(SCR_SpinBoxComponent spinbox, int index)` |
| Edit Box | Text input | `SCR_EditBoxComponent` | `m_OnChanged` (each change), `m_OnConfirm` (Enter) | `void OnX(SCR_EditBoxComponent edit, string value)` |
| Progress Bar | Shows 0 to 1 as a filled bar | `SCR_WLibProgressBarComponent` | none, you set it | |
| Separator, Blur, Text styles | Visual only | none | none | |

All of these are hooked up inside your menu's `OnMenuOpen()`, after `m_Widgets.Init(GetRootWidget());`. Always check the variable isn't null first: if a Name doesn't match, it will be.

### Button

**What it does:** the normal Reforger button with hover highlight, click sound and gamepad focus built in. Use it for any action: Apply, Buy, Spawn, Open map.

**Designer settings:** *Label* is the button text (use `#StringKey` for localised text).

```c
// in OnMenuOpen()
if (m_Widgets.m_Apply)
	m_Widgets.m_Apply.m_OnClicked.Insert(OnApplyClicked);

// in your menu class
protected void OnApplyClicked(SCR_ButtonBaseComponent button)
{
	Print("Apply pressed");
}
```

**Useful calls:** `SetEnabled(false)` greys it out and blocks clicks. `SetVisible(false)` hides it. `GetText()` reads the label; `GetTextWidget().SetText("New label")` changes it. Make it a toggle with `SetToggleable(true)`, then listen to `m_OnToggled` and read `IsToggled()`.

### Navigation Button (and small)

**What it does:** the footer buttons at the bottom of vanilla menus. It shows the right key or gamepad icon for its **Input action** and fires when the player clicks it **or** presses that input. Use `MenuBack` for Back/Close, `MenuSelect` for Confirm.

**Designer settings:** *Label* (text next to the key), *Input action* (action name, e.g. `MenuBack`).

```c
if (m_Widgets.m_Back)
	m_Widgets.m_Back.m_OnActivated.Insert(Close);      // Esc / B closes the menu

if (m_Widgets.m_Confirm)
	m_Widgets.m_Confirm.m_OnActivated.Insert(OnConfirm);

protected void OnConfirm()
{
	// save, then close
	Close();
}
```

**Useful calls:** `SetLabel("Done")`, `SetAction("MenuSelect")`, `SetEnabled(false)`.

### Checkbox

**What it does:** an on/off option (Show markers, Enable music).

**Designer settings:** *Show label* and *Label*.

```c
if (m_Widgets.m_ShowMarkers)
{
	m_Widgets.m_ShowMarkers.SetChecked(true, false, false);   // value, animate, playSound
	m_Widgets.m_ShowMarkers.m_OnChanged.Insert(OnShowMarkersChanged);
}

protected void OnShowMarkersChanged(SCR_CheckboxComponent checkbox, bool state)
{
	Print("Markers: " + state);
}
```

**Useful calls:** `IsChecked()`, `SetChecked(bool value, bool animate = true, bool playSound = true)`.

### Slider

**What it does:** picks a number between Min and Max (volume, view distance, AI count).

**Designer settings:** *Show label*, *Label*, *Min*, *Max*, *Step*, *Start value*, *Value format* (e.g. `%1%` shows 50%), *Round value*, *Decimals*.

```c
if (m_Widgets.m_Volume)
{
	m_Widgets.m_Volume.SetSliderSettings(0, 100, 5, "%1%");  // min, max, step, format
	m_Widgets.m_Volume.SetValue(80);
	m_Widgets.m_Volume.GetOnChangedFinal().Insert(OnVolumeChanged);
}

protected void OnVolumeChanged(SCR_SliderComponent slider, float value)
{
	Print("Volume set to " + value);
}
```

Use `GetOnChangedFinal()` for anything expensive or networked: it fires once when the player lets go. `m_OnChanged` fires on every step while dragging, which suits live previews. `SetValue()` from script does not fire the final event.

**Useful calls:** `GetValue()`, `SetValue()`, `SetMin()`, `SetMax()`, `SetStep()`, `SetFormatText()`.

### Spin Box

**What it does:** steps through a list of options with arrows (Difficulty: Easy / Normal / Hard). The options are added from script.

**Designer settings:** *Label*.

```c
if (m_Widgets.m_Difficulty)
{
	m_Widgets.m_Difficulty.AddItem("Easy");
	m_Widgets.m_Difficulty.AddItem("Normal");
	m_Widgets.m_Difficulty.AddItem("Hard");
	m_Widgets.m_Difficulty.SetCurrentItem(1);
	m_Widgets.m_Difficulty.m_OnChanged.Insert(OnDifficultyChanged);
}

protected void OnDifficultyChanged(SCR_SpinBoxComponent spinbox, int index)
{
	Print("Picked " + spinbox.GetItemName(index));
}
```

**Useful calls:** `AddItem(string, last = false, Managed data = null)` (attach any object as data), `GetCurrentIndex()`, `GetCurrentItem()`, `GetCurrentItemData()`, `ClearAll()`, `SetCycleMode(true)` (wrap from last to first).

### Edit Box

**What it does:** a labelled text field (player name, search, message).

**Designer settings:** *Label*, *Show pencil icon*.

```c
if (m_Widgets.m_PlayerName)
{
	m_Widgets.m_PlayerName.SetValue("Soldier");
	m_Widgets.m_PlayerName.m_OnChanged.Insert(OnNameChanged);   // every keystroke
	m_Widgets.m_PlayerName.m_OnConfirm.Insert(OnNameConfirmed); // Enter pressed
}

protected void OnNameChanged(SCR_EditBoxComponent edit, string value)
{
	Print("Typing: " + value);
}

protected void OnNameConfirmed()
{
	Print("Final name: " + m_Widgets.m_PlayerName.GetValue());
}
```

**Useful calls:** `GetValue()`, `SetValue(string)`, `GetPlaceHolderText()`.

### Progress Bar

**What it does:** shows progress or a level as a filled bar (health, fuel, loading, timer). Display only.

**Designer settings:** *Value (0-1)*, *Bar colour*, *Background colour*.

```c
if (m_Widgets.m_Health)
	m_Widgets.m_Health.SetValue(currentHealth / maxHealth);   // 0.0 to 1.0
```

### Separator, Blur Background, Text styles

**What they do:** visual only, no events. **Separator** is a thin divider line. **Blur Background** frosts whatever is behind it; give it the anchor *Stretch: Fill Parent* and place it first so it sits behind everything. **Heading 2 / Heading 4 / Body / Body Small / Rich Text Body** give you the game's own text styles. Change their text from script like any text widget: `m_Widgets.m_wTitle.SetText("Settings");`.

## Containers (how widgets sit inside each other)

Containers don't do anything when clicked. They decide **where their children go**. In the designer you set this with the child's Slot settings; in script you mostly fill containers with rows and show or hide them.

| Container | What it does with its children | Child settings that matter | Typical use |
| --- | --- | --- | --- |
| Frame | Nothing automatic: you place each child by X/Y and anchor | X, Y, Width, Height, Anchor | Grouping a whole panel; HUD corners |
| Panel | Same as Frame, plus a solid colour background | as Frame | A menu's background box |
| Vertical Layout | Stacks children top to bottom, in hierarchy order | Padding, Horizontal align, Size mode, Fill weight | Menu lists, settings rows, forms |
| Horizontal Layout | Lines children up left to right | Padding, Vertical align, Size mode, Fill weight | Footer buttons, label + value rows |
| Scroll Layout | Clips its child and adds a scrollbar when the content is taller | Padding, alignment (give the child Vertical align = Left/Top) | Long lists: players, items, options |
| Overlay | Stacks children on top of each other, each aligned in the same box | Padding, Horizontal/Vertical align | Text over a bar, icon over a background |
| Size Layout | Forces its child to an exact width and/or height | (its own Width/Height override) | Fixed-size icons inside a layout |
| Scale | Scales its child to fit, keeping its shape | alignment | Icons and images that must not stretch |
| Uniform Grid | Equal-sized cells; each child goes in a Row and Column | Row, Column, Padding | Inventory slots, loadout tiles |
| Wrap Layout | Flows children left to right, wrapping to the next line | Padding | Tags, chips, small badges |

**Size mode, explained.** Inside a Vertical or Horizontal Layout, *Auto* children take the size they need. *Fill* children share whatever space is left, split by *Fill weight* (weights 1 and 2 give one third and two thirds). The classic menu layout is a Vertical Layout holding Title (Auto), Scroll Layout (Fill), and Footer (Auto), so the list grows and the footer stays at the bottom.

**Order matters.** In layouts, hierarchy order is screen order (first child = top or left). In Frames and Overlays, later children draw on top.

### Filling a list from script (the most common container job)

Make the row once as its own small layout in the designer (e.g. `PlayerRow.layout` with a Text named `PlayerName` and a Button named `Kick`). Then create one copy per entry inside the list's Vertical Layout.

The designer always exports a full-screen Root frame. For a row template, open the row layout in Workbench, right-click the Root in the hierarchy, and use **Convert into... > Horizontal Layout**, so each row takes only the height it needs.

```c
protected ResourceName m_sRowLayout = "{GUID}UI/layouts/PlayerRow.layout";   // copy the real resource name

protected void AddPlayerRow(string playerName, int playerId)
{
	// create the row INSIDE the list (second argument = parent)
	Widget row = GetGame().GetWorkspace().CreateWidgets(m_sRowLayout, m_Widgets.m_wList);
	if (!row)
		return;

	TextWidget nameText = TextWidget.Cast(row.FindAnyWidget("PlayerName"));
	if (nameText)
		nameText.SetText(playerName);

	Widget kickWidget = row.FindAnyWidget("Kick");
	if (!kickWidget)
		return;

	SCR_ButtonTextComponent kick = SCR_ButtonTextComponent.Cast(kickWidget.FindHandler(SCR_ButtonTextComponent));
	if (kick)
	{
		kick.SetData(new TAG_PlayerRowData(playerId));   // remember which player this row is
		kick.m_OnClicked.Insert(OnKickClicked);
	}
}

protected void OnKickClicked(SCR_ButtonBaseComponent button)
{
	TAG_PlayerRowData data = TAG_PlayerRowData.Cast(button.GetData());
	if (data)
		Print("Kick player " + data.m_iPlayerId);
}

protected void ClearRows()
{
	Widget child = m_Widgets.m_wList.GetChildren();
	while (child)
	{
		Widget next = child.GetSibling();
		child.RemoveFromHierarchy();
		child = next;
	}
}

// small data holder, any class works
class TAG_PlayerRowData : Managed
{
	int m_iPlayerId;
	void TAG_PlayerRowData(int id) { m_iPlayerId = id; }
}
```

### Other container calls

- **Scroll back to the top:** `m_Widgets.m_wScroll.SetSliderPos(0, 0);` (0 = top or left, 1 = fully scrolled). `ScrollToView(x, y, w, h)` brings an area into view.
- **Change a Size Layout:** `m_Widgets.m_wSized.EnableWidthOverride(true); m_Widgets.m_wSized.SetWidthOverride(200);`
- **Move a widget inside a Frame:** `FrameSlot.SetPos(widget, x, y);` and `FrameSlot.SetSize(widget, w, h);`
- **Change spacing inside a layout:** `LayoutSlot.SetPadding(widget, left, top, right, bottom);`
- **Show or hide a whole section** (with everything inside it): `m_Widgets.m_wAdvancedSection.SetVisible(false);`

## Basic widgets, engine controls and HUD displays

Basic widgets have no script component: you talk to the widget itself through the helper's `m_w<Name>` variable.

### Calls every widget has

| Call | Does |
| --- | --- |
| `SetVisible(bool)` / `IsVisible()` | Show or hide it, with all its children |
| `SetEnabled(bool)` | Disable input on it and its children |
| `SetOpacity(float)` | 0 = invisible, 1 = solid |
| `SetColor(Color)` | Tint, e.g. `Color.FromInt(Color.WHITE)`, `Color.FromSRGBA(194, 100, 20, 255)` (colour as picked) |
| `FindAnyWidget("Name")` | Find a child anywhere below it by Name |
| `GetChildren()` / `GetSibling()` | Walk through children one by one |
| `RemoveFromHierarchy()` | Delete it from the screen |

### Basic widgets

| Widget | What it does | Script |
| --- | --- | --- |
| Image | A coloured box, or a texture (icon, picture) | `m_wIcon.LoadImageTexture(0, "{GUID}UI/Textures/.../icon.edds"); m_wIcon.SetImage(0);` and `SetColor(...)` to tint |
| Text | One line of text, your own styling | `m_wTitle.SetText("Hello");` or `m_wInfo.SetTextFormat("Ammo: %1 / %2", ammo, max);` |
| Rich Text | Text with markup: `<b>bold</b>`, `<color rgba='255,0,0,255'>red</color>`, `<br/>` | `m_wNotes.SetText("<b>Warning:</b> low fuel");` |
| Button (raw) | Unstyled clickable area with a Text label inside | Needs your own event handler (below) |
| Blur (raw) | Frosted-glass effect behind it | Visual only |
| Canvas | Draw lines, shapes and text from script (map overlays, custom gauges) | `SetDrawCommands(...)` with `LineDrawCommand`, `PolygonDrawCommand`, `TextDrawCommand` |

**Raw button clicks.** A raw Button has no component, so you attach a handler class that the engine calls on clicks:

```c
class TAG_RawButtonHandler : ScriptedWidgetEventHandler
{
	override bool OnClick(Widget w, int x, int y, int button)
	{
		Print("Clicked " + w.GetName());
		return true;   // true = handled, don't pass the click on
	}
}

// in your menu class
protected ref TAG_RawButtonHandler m_RawHandler;   // keep a ref so it isn't deleted

// in OnMenuOpen()
m_RawHandler = new TAG_RawButtonHandler();
if (m_Widgets.m_wRawBtn)
	m_Widgets.m_wRawBtn.AddHandler(m_RawHandler);
```

The styled Button does all this for you and adds sounds, hover and gamepad support, so prefer it unless you need something custom.

### Engine controls (unstyled)

These are the bare engine versions the styled widgets are built from. They work, but look plain and need a `ScriptedWidgetEventHandler` (like the raw button) to react to input. Check the exact callback names in the Enfusion Script API.

| Widget | What it does | Main calls |
| --- | --- | --- |
| Edit Box (raw) | Single-line text input | `GetText()`, `SetText()` |
| Multiline Edit Box | Multi-line text input | `GetText()`, `SetText()` |
| Check Box (raw) | Plain checkbox | `IsChecked()`, `SetChecked()` |
| Combo Box (raw) | Plain dropdown | add items from script |
| Slider (raw) | Plain slider | `GetCurrent()`, `SetCurrent()` |
| Progress Bar (raw) | Plain bar | `SetMin()`, `SetMax()`, `SetCurrent()` |
| Text Listbox | Selectable list of text rows | add rows from script |
| Video | Plays a video file | load and play from script |
| Render Target | Shows a camera or world render (picture in picture) | set up from script |
| Item Preview | 3D preview of an item, as in the inventory | driven by the game's item preview manager |
| Map | The game map | driven by `SCR_MapEntity`; copy a vanilla map layout instead of building one |

### HUD displays (no mouse, always on screen)

A HUD element (ammo counter, objective text, compass) is not a menu. It doesn't use `chimeraMenus.conf`; it's an **info display** attached to the player character.

1. Build and export the layout as normal (e.g. `MyHud.layout`). Use anchors so it stays in its corner at every resolution.
2. Write a class that extends `SCR_InfoDisplay`:

```c
class TAG_MyHud : SCR_InfoDisplay
{
	protected ref TAG_MyHudWidgets m_Widgets;

	override void OnStartDraw(IEntity owner)
	{
		super.OnStartDraw(owner);
		if (!m_wRoot)
			return;

		m_Widgets = new TAG_MyHudWidgets();
		m_Widgets.Init(m_wRoot);   // m_wRoot = your layout, created by the game
	}

	// runs every frame while the HUD is shown; keep it cheap
	private override event void UpdateValues(IEntity owner, float timeSlice)
	{
		if (m_Widgets && m_Widgets.m_wStatus)
			m_Widgets.m_wStatus.SetText("Online");
	}
}
```

3. Register it: open your player character prefab, find `SCR_BaseHUDComponent` > **InfoDisplays**, click **+**, choose `TAG_MyHud`, and set its **Layout Path** (`m_LayoutPath`) to your layout.

## Script-driven UI (live values, lists, canvas, code-built)

Most "live" UI in Reforger still starts from a .layout: the layout sets the look and script keeps it up to date. The designer supports the four common patterns.

| Pattern | Use it for | In the designer | What gets generated |
| --- | --- | --- | --- |
| Live values | Ammo, health, timers, scores | Tick **Live value** on the widget | A `Refresh()` function with one update line per live widget, run every *Live refresh (ms)* |
| Dynamic lists | Player lists, kill feeds, inventory, markers | Tick **Dynamic list** on a Vertical/Horizontal Layout, Uniform Grid or Wrap Layout, then design ONE row inside it | A row `.layout`, a row helper class, and `Add<Name>Row()` / `Clear<Name>Rows()` in your menu or HUD class |
| Canvas drawing | Radar, graphs, lines, custom gauges | Add a **Canvas** (tick Live value to redraw it on the timer) | A `Draw<Name>()` method using `LineDrawCommand`, `PolygonDrawCommand`, `TextDrawCommand` |
| Code-built UI | UI generated entirely at runtime | File > **Export Code-built UI** | A `<Name>Built` class whose `Build(parent)` creates every widget with `CreateWidget` |

### Live values

Set the interval with *Live refresh (ms)* in the Properties panel when nothing is selected (default 250 ms). Exports:

- **Menu** (File > Export Menu Scripts): `Refresh()` runs on a timer started in `OnMenuOpen()` with `GetGame().GetCallqueue().CallLater(Refresh, REFRESH_MS, true)` and stopped in `OnMenuClose()` with `GetGame().GetCallqueue().Remove(Refresh)`.
- **HUD** (File > Export HUD Scripts): an `SCR_InfoDisplay` class whose `UpdateValues()` (every frame) calls `Refresh()` every `REFRESH_SECONDS`.

Replace each `TODO` line with your real value, e.g.:

```c
protected void Refresh()
{
	if (!m_Widgets)
		return;

	if (m_Widgets.m_wAmmo)
		m_Widgets.m_wAmmo.SetTextFormat("%1 / %2", ammo, maxAmmo);

	if (m_Widgets.m_Health)
		m_Widgets.m_Health.SetValue(health / maxHealth);   // 0.0 to 1.0
}
```

Only refresh what changes, and prefer events (e.g. a component's invoker) over a fast timer when you can. A timer of 100 to 500 ms is plenty for text and bars.

### Dynamic lists (row templates)

1. Add a Vertical Layout (or Horizontal Layout / Uniform Grid / Wrap Layout) and tick **Dynamic list**. It gets a blue dashed border.
2. Put the parts of ONE row inside it (e.g. a Text `PlayerName` and a Button `Kick`). The canvas shows that row plus ghost outlines for the rows script will add.
3. **Export .layout** writes the main layout without the row, plus `<layout>_<List>Row.layout` with the row (wrapped in a layout named `<List>Row`).
4. **Export Menu Scripts / HUD Scripts** adds a row helper class `<Name><List>Row` to the Widgets file and these methods to your class:

```c
// one row per item
DMN_ScorePlayerListRow row = AddPlayerListRow();
if (row && row.m_wPlayerName)
	row.m_wPlayerName.SetText(playerName);
if (row && row.m_Kick)
{
	row.m_Kick.SetData(new TAG_PlayerRowData(playerId));   // remember which player
	row.m_Kick.m_OnClicked.Insert(OnKickClicked);
}

// empty the list (e.g. before rebuilding it)
ClearPlayerListRows();
```

Open the generated class and paste the row layout's full resource name into `m_s<List>RowLayout` (right-click the row layout in Workbench > Copy Resource Name).

### Canvas drawing

A Canvas draws whatever commands you give it. The generated `Draw<Name>()` fills a member array and passes it to `SetDrawCommands()`. The array must stay alive, which is why it is a member and not a local.

- `LineDrawCommand`: `m_Vertices` = x0, y0, x1, y1, ...; `m_fWidth`; `m_iColor` (ARGB, e.g. `0xFFC26414`).
- `PolygonDrawCommand`: filled shape from `m_Vertices`; `m_iColor`.
- `TextDrawCommand`: `m_sText`, `m_Position` (`Vector(x, y, 0)`), `m_fSize`, `m_iColor`.

Call `Draw<Name>()` whenever the data changes, or tick Live value to redraw it on the refresh timer.

### Code-built UI

File > Export Code-built UI writes one class that builds the whole design in script, with no .layout file:

```c
DMN_ScoreBuilt ui = new DMN_ScoreBuilt();
ui.Build(GetRootWidget());   // in a menu; m_wRoot in a HUD; null = straight on the screen
ui.m_wTitle.SetText("Players");
// ... later
ui.Destroy();
```

- Basic widgets are created with `GetGame().GetWorkspace().CreateWidget(WidgetType.<Type>WidgetTypeID, WidgetFlags.VISIBLE, color, 0, parent)` (the same call the game's HUD manager uses), then positioned with `FrameSlot.SetAnchorMin/SetAnchorMax/SetOffsets/SetAlignment` or `LayoutSlot`/`AlignableSlot`/`UniformGridSlot`.
- Styled Reforger widgets are still created from their Widget Library prefabs with `CreateWidgets(prefab, parent)`, so they keep their look and behaviour.
- Dynamic lists get a `Build<List>Row(parent)` method instead of a row layout.
- Wrap Layout has no WidgetType ID, so code-built export uses a Frame in its place.

Use code-built UI when the structure itself is generated (counts, positions, types decided at runtime). When only the content changes, a .layout plus live values and dynamic lists is easier to edit and to see in Workbench.

## Worked example: a settings menu

This builds a complete menu with a checkbox, slider, spin box, text field, Back and Apply. Every name in the code below matches a widget Name set in the designer.

### 1. Build it in the designer

Add the widgets in this order (indented = inside the one above), then set the Names exactly:

- **Blur Background**, Name `Background`, anchor *Stretch: Fill Parent*
- **Panel**, Name `Panel`, 800 x 700, anchor *Center*
    - **Vertical Layout**, Name `Content`, anchor *Stretch: Fill Parent*, X/Y 24 (and 24 smaller on each side)
        - **Text: Heading 2**, Name `Title`, Text `Settings`
        - **Separator line**, Name `Sep`
        - **Scroll Layout**, Name `Scroll`, Size mode **Fill**
            - **Vertical Layout**, Name `List`, Vertical align *Left/Top*
                - **Checkbox**, Name `ShowMarkers`, Label `Show map markers`, Padding `0 4 0 4`
                - **Slider**, Name `Volume`, Label `Volume`, Min 0, Max 100, Step 5
                - **Spin Box**, Name `Difficulty`, Label `Difficulty`
                - **Edit Box**, Name `PlayerName`, Label `Callsign`
        - **Horizontal Layout**, Name `Footer`
            - **Navigation Button**, Name `Back`, Label `Back`, Input action `MenuBack`
            - **Button**, Name `Apply`, Label `Apply`

Export `TAG_SettingsMenu.layout` to `UI/layouts/`, then File > Export Menu Scripts with the name `TAG_SettingsMenu`. Add the config entry from the setup section: Name `TAG_SettingsMenu`, Layout = this file, Class = `TAG_SettingsMenuUI`.

### 2. The menu ID

```c
modded enum ChimeraMenuPreset
{
	TAG_SettingsMenu
}
```

### 3. The menu class

```c
class TAG_SettingsMenuUI : ChimeraMenuBase
{
	protected ref TAG_SettingsMenuWidgets m_Widgets;

	// current choices
	protected bool m_bShowMarkers = true;
	protected float m_fVolume = 80;
	protected int m_iDifficulty = 1;
	protected string m_sCallsign = "Soldier";

	//------------------------------------------------------------------------------------------------
	override void OnMenuOpen()
	{
		super.OnMenuOpen();

		m_Widgets = new TAG_SettingsMenuWidgets();
		m_Widgets.Init(GetRootWidget());

		if (m_Widgets.m_ShowMarkers)
		{
			m_Widgets.m_ShowMarkers.SetChecked(m_bShowMarkers, false, false);
			m_Widgets.m_ShowMarkers.m_OnChanged.Insert(OnShowMarkersChanged);
		}

		if (m_Widgets.m_Volume)
		{
			m_Widgets.m_Volume.SetValue(m_fVolume);
			m_Widgets.m_Volume.GetOnChangedFinal().Insert(OnVolumeChanged);
		}

		if (m_Widgets.m_Difficulty)
		{
			m_Widgets.m_Difficulty.AddItem("Easy");
			m_Widgets.m_Difficulty.AddItem("Normal");
			m_Widgets.m_Difficulty.AddItem("Hard");
			m_Widgets.m_Difficulty.SetCurrentItem(m_iDifficulty);
			m_Widgets.m_Difficulty.m_OnChanged.Insert(OnDifficultyChanged);
		}

		if (m_Widgets.m_PlayerName)
		{
			m_Widgets.m_PlayerName.SetValue(m_sCallsign);
			m_Widgets.m_PlayerName.m_OnChanged.Insert(OnCallsignChanged);
		}

		if (m_Widgets.m_Back)
			m_Widgets.m_Back.m_OnActivated.Insert(Close);

		if (m_Widgets.m_Apply)
			m_Widgets.m_Apply.m_OnClicked.Insert(OnApplyClicked);
	}

	//------------------------------------------------------------------------------------------------
	protected void OnShowMarkersChanged(SCR_CheckboxComponent checkbox, bool state)
	{
		m_bShowMarkers = state;
	}

	protected void OnVolumeChanged(SCR_SliderComponent slider, float value)
	{
		m_fVolume = value;
	}

	protected void OnDifficultyChanged(SCR_SpinBoxComponent spinbox, int index)
	{
		m_iDifficulty = index;
	}

	protected void OnCallsignChanged(SCR_EditBoxComponent edit, string value)
	{
		m_sCallsign = value;
	}

	//------------------------------------------------------------------------------------------------
	protected void OnApplyClicked(SCR_ButtonBaseComponent button)
	{
		Print(string.Format("Markers=%1 Volume=%2 Difficulty=%3 Callsign=%4",
			m_bShowMarkers, m_fVolume, m_iDifficulty, m_sCallsign));
		// apply / save your settings here
		Close();
	}
}
```

### 4. Open it

From an action on an object (see the setup section), or temporarily from any script while testing:

```c
GetGame().GetMenuManager().OpenMenu(ChimeraMenuPreset.TAG_SettingsMenu);
```

**What happens at runtime:** OpenMenu looks up `TAG_SettingsMenu` in `chimeraMenus.conf`, creates the layout, creates `TAG_SettingsMenuUI` and calls `OnMenuOpen()`. Init finds every widget by Name, your Inserts subscribe to events, and from then on each click or change calls the matching `On...` function. Esc (MenuBack) or Apply calls `Close()`.

## Seeing it like the game: preview, zoom and the start screen

### The canvas shows the real thing

With Pillow installed (the Windows .exe includes it), the canvas draws your screen the way the game will:

- **Real fonts:** Roboto and Roboto Condensed, the family Reforger's UI uses, built into the program. Texts use their font, size, alignment and wrapping.
- **True transparency:** see-through panels, opacity on containers passed down to their children, and colours shown as the game shows them.
- **Blur widgets** really blur what's behind them, and **preview images** are tinted by the widget's colour.
- **Dynamic lists** are filled: rows from your sample data are drawn in full. Without data, faint copies of the row show where the rest will go.
- **Styled widgets** (buttons, navigation buttons, checkboxes, sliders, spin boxes, edit boxes, progress bars) are drawn in a Reforger-like style.

Things to know about the rendering:

- **Behind the UI:** your screen sits on a dark "scene" so translucent panels read correctly. Change it in **View > Preview Background** (Dark scene, Checker, Flat), or trace over a screenshot with **View > Backdrop Image**.
- **Sharpness:** **View > Sharp Rendering** draws at double resolution for crisp small text. While you drag it renders quickly, then sharpens a moment after you stop.
- **Without Pillow:** the designer falls back to the simple renderer (flat colours, system font). Everything else works the same.

### Editing marks

In **Edit** mode the canvas adds editing aids on top of the picture:

- **Outlines:** thin dashed outlines for frames and layouts (**View > Show Container Outlines**) and a label for dynamic lists.
- **Hover:** a blue outline with the widget's name, type and tags (live, states, master...).
- **Selection:** the selected widget gets eight handles. Drag an edge or corner to resize from that side, and the opposite side stays put.
- **Optional:** **View > Show Badges** puts the LIVE / STATES / MASTER / ANIM tags on the canvas permanently. **Show Names** labels frames and images.

### Zoom and pan

- **Zoom:** Ctrl + mouse wheel zooms around the cursor. Ctrl + / Ctrl − also zoom, Ctrl+0 fits the screen and Ctrl+1 shows 100% (one design pixel per screen pixel). The buttons at the bottom right do the same.
- **Pan:** drag with the middle mouse button, or hold Space and drag.

### Interactive Preview (F5)

Press **F5** (or **▶ Preview** above the canvas) to try your screen as a player would. The editing marks disappear and:

- **Buttons** light up when you hover over them.
- **Tab buttons** switch pages. If a tab has **Active** / **Inactive** states, the clicked tab turns Active and the others Inactive, as your script would do it.
- **Checkboxes** toggle, **sliders** follow the mouse, and **spin boxes** step left or right.
- **Widgets with states** (a role card, say) cycle through their looks on each click.

Nothing you do in Preview is kept: press **F5** or **Esc** to return to Edit with everything as it was. It's the quickest way to check a menu without starting Workbench, and a good way to show someone your design.

### Start screen

When nothing is open, the canvas shows a start screen:

- **Showcase:** a finished deployment menu with three pages, states, named colours, text styles, a master panel with instances, and lists filled from sample data. Open it and press F5.
- **Settings menu:** a small example built from Reforger's styled widgets.
- **Other options:** a blank screen, open a project, or import a .layout.

**File > Start Screen** brings it back. **Help > Load Showcase** opens the showcase at any time.

## Polish and tools (import, preview, localisation, animations, dialogs...)

These features cover the work that comes after the basic layout: checking it, translating it, adding motion and sound, and hooking it into the game. Most of them are in the **Tools** menu, the **File** menu, or the **Project settings** panel (click empty canvas to see it).

### Import an existing .layout

**File > Import .layout...** reads a `.layout` file (yours, or a vanilla one you copied out of the game data) and rebuilds it on the canvas.

- Widgets the designer knows become normal, editable widgets. Reforger prefab instances (buttons, checkboxes, sliders...) are recognised by their prefab GUID.
- Anything it doesn't edit (unknown properties, components, prefab overrides, unknown widget classes) is **kept as raw text** and written back unchanged when you export. So you can import, move things around, and export without losing settings.
- If the file's root is a full-screen Frame, its children become your top-level widgets. If the root is something else (a single button prefab, a vertical layout...), it is kept as the file's root and exported that way again.
- Anchors that don't match a preset come in as **Custom** anchors (min/max numbers you can edit).

Save it as a project afterwards (Ctrl+S) so you keep the designer's extra info (live values, animations, tooltips...).

To try it, use **Help > Save Example .layout File** and import that file, or **Help > Load Example Layout** to open the same settings menu directly.

### Preview other screen shapes

**View > Preview Screen Shape** redraws the canvas as it would look on 16:10, 21:9, 32:9, 4:3 or 5:4 screens. Reforger's UI keeps 1080 units of height and scales with the screen height, so a wider screen simply gives you more width.

This is where anchors pay off. A widget at the right edge that is anchored **Top Left** stays where it was and leaves a gap on an ultrawide; anchored **Top Right** it follows the edge. Stretch anchors (e.g. **Stretch Top**) grow with the screen. Editing is switched off while previewing; switch back to 16:9 to move things.

**View > Long Text Preview** makes every text about 1.5 times longer, roughly what German, Polish or Russian translations do. Use it to find labels that will overflow.

### Check Layout

**Tools > Check Layout** (F7) lists problems before you take the layout into Workbench. Double-click a row to select the widget. It looks for:

- duplicate or invalid names (FindAnyWidget only returns the first match)
- texts that aren't localised, and #keys missing from the project's table
- widgets off the screen, or near the right/bottom but anchored Top Left
- text that probably won't fit its box
- Scroll Layouts / Overlays with the wrong number of children, empty dynamic lists
- textures that aren't full resource names (`{GUID}path`)
- tooltips and slide animations on widgets that can't use them
- menus with no button to close them

### Localisation (string tables)

Reforger shows a translated string when a text starts with `#`: `#AR-Button_Confirm-UC` is a vanilla key, and your own keys work the same way once they are in a string table.

1. **Tools > Localise Texts...** asks for a prefix (your mod tag, e.g. `DMN_SETTINGS`). Every text, label and placeholder that isn't already a `#key` becomes `#DMN_SETTINGS_WidgetName` (plus `_Label` / `_Placeholder` where needed). The English text is stored in the project.
2. The canvas still shows the English text, so you can keep designing.
3. **File > Export String Table (CSV)** writes `id,english` rows.
4. In Workbench, open the **Localization Editor** and create a string table (`.st`) for your mod, or open the one you have. Add the IDs and English texts from the CSV (use its import if your Workbench version offers one; otherwise copy them in). Then register the table in your project's localisation settings so the game loads it. The CSV is a hand-off list, not a file the game reads.

In script, `SetText("#DMN_SETTINGS_Title")` is translated the same way. For text built from values, use `WidgetManager.Translate("#KEY", value)` with `%1`, `%2` in the string.

Vanilla keys you type yourself (starting with `#AR-`) are left alone; the checker notes them only as "not in this project's list".

### Open and close animations

Pick **Open animation** in a widget's Appearance section: Fade in, or Slide in from left/right/top/bottom. The ANIM badge shows which widgets have one. The menu and HUD exports then add `PlayOpenAnimations()`, called from `OnMenuOpen` / `OnStartDraw`:

```c
// fade: start invisible, animate opacity to 1
m_Widgets.m_wPanel.SetOpacity(0);
AnimateWidget.Opacity(m_Widgets.m_wPanel, 1, ANIM_SPEED);

// slide: start offset, animate the position back
FrameSlot.SetPos(m_Widgets.m_wPanel, x - 300, y);
AnimateWidget.Position(m_Widgets.m_wPanel, {x, y}, ANIM_SPEED);
```

`ANIM_SPEED` comes from **Project settings > Open anim speed** (about 1 / seconds, so 4 = a quarter second). Slides need a freely placed widget with a point anchor; otherwise it fades.

With **Fade menu out on close** ticked, the menu export's close button calls `CloseAnimated()`: it fades the root out, then calls `Close()` after `CLOSE_DELAY_MS` with `CallLater`.

### Tooltips, button colours and sounds

**Tooltip**: type text in a widget's Tooltip field (TIP badge). For styled **Buttons**, the menu export creates a small text widget and shows it under the button from `GetOnMouseEnter()` / `GetOnMouseLeave()`. For other widgets, Reforger's own tooltips are set up in Workbench on the widget (Behavior > Tooltip, with an `SCR_ScriptedWidgetTooltip` preset); the checker reminds you which ones.

**Button colours**: an unstyled **Button (raw)** can tick **Reforger button behaviour**. That adds `SCR_ButtonComponent` with background colours for default / hovered / clicked, sounds, and the same `m_OnClicked` event as styled buttons.

**Sounds**: styled controls and raw buttons with behaviour have **Hover sound** and **Click sound**. Use the game's UI sound event names (constants in `SCR_SoundEvent`), e.g. `SOUND_FE_BUTTON_HOVER`, `SOUND_FE_BUTTON_CONFIRM`, `SOUND_FE_BUTTON_CANCEL`, `SOUND_FE_ITEM_CHANGE`, `SOUND_FE_ERROR`. Empty keeps the prefab's default. From script: `SCR_UISoundEntity.SoundEvent(SCR_SoundEvent.CLICK);` (CLICK is `SOUND_FE_BUTTON_CONFIRM`).

### Configurable dialogs

For "Are you sure?" popups you don't need a layout at all. Reforger's `SCR_ConfigurableDialogUi` builds a styled dialog from a preset in a `.conf` file.

1. **File > Configurable Dialogs (popups)...**: add one entry per popup with a tag, title, message and button labels.
2. **Export .conf + script** writes `<name>_Dialogs.conf` (a `SCR_ConfigurableDialogUiPresets` list) and `<name>Dialogs.c` with a `Show<Tag>()` function per dialog.
3. Put the .conf in `Configs/UI/Dialogs/`, copy its resource name into `PRESETS`, then:

```c
SCR_ConfigurableDialogUi dialog = DMN_SettingsDialogs.ShowConfirm1();
if (dialog)
{
	dialog.m_OnConfirm.Insert(OnResetConfirmed);
	dialog.m_OnCancel.Insert(OnResetCancelled);
}
```

### A key to open the menu

Set **Project settings > Open-menu key** (e.g. `KC_F6`, `KC_U`) and optionally a **Gamepad input** (e.g. `gamepad0:pad_down`). The menu export then also writes:

- `<name>_INPUT.txt`: an `Action` and an `ActionContext` to paste into **your override** of `Configs/System/chimeraInputCommon.conf` (Resource Browser > right-click > Override in your mod).
- `<name>Hotkey.c`: a component for your player character prefab. Every frame it activates the context (actions only fire while their context is active) and listens for the action with `AddActionListener`, then calls `OpenMenu(ChimeraMenuPreset.<name>)`.

Players can rebind the key later if you add the action to the controls settings, but that's optional.

### HUD layer

HUD displays sit on a layer. **Project settings > HUD layer** sets `m_eLayer` in the HUD export's setup note: leave it default for normal HUD, `OVERLAY` for the standard overlay layer, or `ALWAYS_TOP` to draw above other HUD elements. The note shows the full `InfoDisplays` entry for `SCR_BaseHUDComponent` on your player prefab.

### Colours (sRGB in the designer, linear in the game)

Enfusion keeps widget colours in **linear** space. The script API shows it: `Color.FromSRGBA(r, g, b, a)` "creates a new color instance in linear color space" from normal 0-255 values, while `Color.FromRGBA` takes linear values as they are. If you type normal colour values straight into a layout, dark panels come out washed-out grey and amber goes pale.

The designer handles this for you:

- Colours you pick in the designer are normal (sRGB) colours, the same as in a paint program or a web page, and the canvas shows them that way.
- **Export .layout** converts them to linear. A panel of `#0B0D0E` is written as `Color 0.0034 0.004 0.0044 0.9`.
- **Import .layout** converts back, so imported colours look on the canvas as they do in the game.
- Scripts use `Color.FromSRGBA(...)` with the values you picked. When a script you import uses `FromRGBA`, `FromInt` or `new Color(...)`, those are read as linear.
- Alpha (opacity) is never converted.

Projects saved before this change stored the raw layout numbers, so their colours now look lighter on the canvas. That lighter look is what the game was already showing. Re-pick them if they were meant to be darker.

### Textures and imagesets

Image widgets show a texture (`.edds`) or one image from an **imageset** (an atlas of icons). In the designer:

- **Texture**: the full resource name, `{GUID}UI/Textures/.../file.edds` or `.imageset`. Copy it from the Resource Browser (right-click > Copy Resource Name).
- **Imageset image name**: when Texture is an `.imageset`, the name of the icon inside it.
- **Preview image**: a PNG on your computer shown on the canvas only, so you can see the real art while designing. It is never exported. (PNG/GIF work out of the box; install Pillow for scaling any size cleanly.)

From script: `image.LoadImageTexture(0, texture); image.SetImage(0);` or `image.LoadImageFromSet(0, imageset, "icon_name");`

### Copy, paste and placing layout files

**Copy / Cut / Paste** (Ctrl+C / Ctrl+X / Ctrl+V, also in the Edit menu and the right-click menu) work on the selected widget and everything inside it.

- Paste goes **into the selected container**, or next to the selected widget if it isn't a container. With nothing selected it goes on the screen.
- Pasting into a different kind of parent (from a frame into a vertical list, say) resets the layout settings to suit the new parent. Pasting into a frame keeps the widget's size.
- Names get a number added when they'd clash. Repeated pastes step 20 px down and right so copies don't stack on top of each other.
- The copy also goes on the system clipboard, so you can paste between two designer windows (for example from the example project into your own).

A good way to build a screen like the role picker: build one panel (background, edge lines, corner brackets, title), then copy it into each place you need it and change the anchors.

**File > Insert .layout into Selected...** places a `.layout` file inside the selected container without replacing your work. Use it for your own small layouts (a styled button, a text style, a reusable widget you exported) or a copy of a vanilla one. You choose how:

- **Editable copy:** the file's widgets are added to your project and you can change anything. A full-screen layout comes in as a frame named after the file.
- **Linked prefab:** one widget that points at the file, the same as dragging a layout into another in Workbench. Change the file and every place that uses it updates. The designer shows it as a dashed box labelled with the file name and a PREFAB badge, because the file's widgets live in the file. The link needs the file's resource name with its `{GUID}`. It's read from the `.meta` file next to the layout. If there isn't one yet (Workbench writes it the first time it sees the file), paste it from Workbench: right-click the file in the Resource Browser > **Copy Resource Name**.

**Fonts:** besides Roboto Regular, Roboto Bold and Roboto Condensed, the Font list has **Roboto Condensed Bold** (headings and labels in many mods) and **Noto Sans**, the game's default text font with Japanese, Korean and Chinese characters. The canvas draws all text in one font, so the font only shows in Workbench and in game.

### Reusable widgets (prefab layouts)

Something you use many times (a player card, a stat row, a custom button) can be its own layout with its own script.

1. Select the container that holds it and choose **File > Export Selected as Reusable Widget...**
2. You get `<name>.layout` with the widget as its root and a script component attached, and `<name>Component.c`, a class extending `SCR_ScriptedWidgetComponent` that finds its parts in `HandlerAttached` and has a place for your public functions (`SetTitle`, `SetValue`...).
3. Use it from script with `CreateWidgets(layout, parent)` and get the component with `FindHandler`, or drag the .layout into another layout in Workbench to place it as a prefab.
4. Or place it in another designer project with **File > Insert .layout into Selected...**, either as an editable copy or as a linked prefab.

## Building big screens (pages, styles, states, data, arranging)

These tools are for screens with many parts, like a role picker with tabs, dozens of panels, and cards that change look. They all save in the project file. None of the editor-only ones (backdrop, lock, hide, guides) end up in the exported layout.

### Pages: one screen per tab

Use pages when a menu has tabs that share a header, footer and background.

1. Build the shared parts (background, header with the tab buttons, footer) as normal.
2. Click **+ Page** in the bar above the canvas. The page is a full-size frame inside the selected frame (or on the screen). Add one page per tab: Roles, Comms, Overview...
3. Pick the page you're working on in the **Page** box. Only that page is drawn and clickable, while the shared parts show on every page.
4. Select a page frame and set its **Tab button** in Properties.

When you export:

- **The layout** has every page. The first page of each group is visible and the others start hidden (`"Is Visible" 0`).
- **Export Menu Scripts** also writes `<name>Pages.c`. It finds the pages and tab buttons, shows a page when its tab is clicked (`AddHandler` + `OnClick`), and gives you `ShowPage(i)`, `NextPage()` and `GetPage()`.
- **The menu class** creates it and calls `ShowPage(0)` in `OnMenuOpen`. Put tab highlighting in `OnPageShown`.

### Named colours and text styles

**Tools > Colours & Text Styles** keeps the project's colours and text looks in one place.

- **Named colours:** add them by hand, from the selected widget, or with **Collect all colours used in the layout**, which names every distinct colour at once (then rename them Amber, Muted, Panel...). Pick one for a widget with **Named colour** in Properties. Changing a named colour changes every widget using it.
- **Text styles:** font, size, colour (a named colour, or keep the widget's own) and alignment. Pick one for a text with **Text style**. Saving a style updates every text using it.
- **Several at once:** select several widgets and use **Set named colour** to colour them all.
- **Check Layout** notes colours that aren't named, so stray values stand out.
- **Export Menu / HUD Scripts** writes `<name>Colors.c` with one function per colour (`DMN_MenuColors.Amber()`), so the script uses exactly the same colours as the layout.

### States: one widget, several looks

A role card can be open, taken, yours, closed or ready. Instead of five cards, save five looks of one card.

1. Select the card (any container). Design its first look and click **Save look as state...** (name it `Open`).
2. Change colours, hide or show parts (the READY tag), edit texts, change opacity. Save again as `Taken`, and so on.
3. **Show state** puts any saved look back on the canvas so you can check or tweak it. Saving under the same name updates that state.

What gets saved:

- **What a state holds:** the colour, shown/hidden, opacity and text of the widget and everything inside it.
- **The default:** the first state is what the exported layout shows, whichever state is on the canvas when you export.
- **The script:** Export Menu / HUD Scripts writes `<name>States.c` with an enum per widget and a `Set<Card>(widget, state)` function. It only changes what actually differs between the states: `DMN_MenuStates.SetCard(row.m_wRoot, DMN_Menu_CardState.TAKEN);`

States work on row templates too, so each row your script creates can be switched with one call.

### Sample data in dynamic lists

A dynamic list can preview real data, and write the code that fills it.

1. Select the list and, under **Sample data**, pick a JSON file (for example your mod's roster or config file).
2. **List path:** where the list is inside the file, e.g. `sections`. Leave it empty if the file itself is a list. **Items found** confirms it worked.
3. **Data class:** your script class for one item, e.g. `TAG_Section`.
4. Bind each text in the row to a field (`Name ← name`, `Tag ← tag`). Number and list fields work too: lists show their count.

The row on the canvas shows the first item, and the extra preview rows show the next items. The menu class gets `Fill<List>(items)`, which clears the list, adds one row per item and sets each bound text: `SetRowText(row.m_wRoot, "Name", item.name);`.

### Selecting several widgets, aligning and spacing

- **Selecting:** **Shift+click** on the canvas, or **Ctrl+click** in the hierarchy, adds or removes widgets. The last one clicked has the solid outline.
- **Moving and deleting:** dragging any of them moves them all, the arrow keys nudge them all, and **Del** deletes them all.
- **Arrange menu** (or the buttons in Properties):
  - Align left, centre or right edges; align top, middle or bottom
  - **Space Evenly Across / Down** (three or more)
  - **Same Width / Height / Size** as the last one clicked

Aligning and spacing work on freely placed widgets. Widgets inside layouts are positioned by their parent.

### Smart snapping and distances

While you drag a widget, its edges and centre snap to its siblings' edges and centres and to its parent's edges and centre. Pink lines show what it snapped to, and red arrows with numbers show the gap to the nearest neighbour on each side, so equal spacing is easy to see. Hold **Alt** while dragging to skip snapping, or turn it off in **View > Smart Snapping and Distances**.

### Lock and hide in the editor

- **Lock** (Ctrl+L, or the check box in Properties) makes a widget unclickable on the canvas, so clicks go to what's on top. Lock big backgrounds and panels. You can still select it in the hierarchy.
- **Hide in editor** (Ctrl+H) stops drawing a widget and everything inside it, to get it out of the way. It is still exported normally. This isn't the same as **Visible**, which is a real layout setting.
- **Edit > Unlock and Show All** clears both. The hierarchy marks locked and hidden widgets.

### Backdrop: trace a design

**View > Backdrop Image** puts a picture (a screenshot of your mock-up or prototype) behind the canvas, stretched to the screen. **Widgets as Outlines** turns on with it, so you can see the picture through your widgets and line them up. Set the picture's strength with **Backdrop Opacity** (this needs the Pillow package; without it the picture shows at full strength). **Remove Backdrop** clears it. It is saved with the project but never exported.

### One-click panel border

Select a frame and use **Tools > Add Border to Selected Frame**. It adds a frame with four edge lines and eight corner brackets, each anchored to follow the panel when it stretches. Choose the colours (named colours are offered first), line width, bracket length and thickness.

### Masters and instances

For a panel or card you use many times in one screen:

1. Select it and use **Edit > Make Master**.
2. Click **New instance** (in Properties or the Edit menu) for each copy, then move and resize the copies wherever you need them (cut and paste moves them into other containers).
3. Edit the master. Every instance updates straight away, keeping its own name, position, size, anchor and layout settings.

How copies behave:

- **Resizing:** parts inside an instance move and stretch with it according to their anchors, so a panel border fits a taller or wider instance.
- **Names:** parts inside an instance get the instance's name in front (`RailBg`, `DetailsBg`), so names stay unique.
- **Editing a copy:** changes made directly to an instance's parts are replaced on the next update. To change one copy on its own, **Detach** it.
- **Exported layout:** it holds normal widgets, with no link back. For a link Workbench keeps, use a reusable widget file and **Insert .layout > Linked prefab**.

### Example plan: a tabbed role picker

1. Load a screenshot of the prototype as a backdrop.
2. Collect or add the named colours (Amber, Muted, Panel, Line, Green...) and text styles (Heading, Label, Body).
3. Build the shared background, header, tab buttons and footer.
4. Build one panel frame, add the border with one click, make it a master, and add instances for the section list, section header and details panel.
5. Add pages Roles, Comms, Overview and Admin, and set each page's tab button.
6. On Roles, make the section list and card grid dynamic lists. Bind them to your roster JSON, and give the card template its states (Open, Taken, Yours, Closed, Ready).
7. Line things up with multi-select, Arrange and the snapping guides, and lock the backgrounds as you go.
8. Check Layout (F7), preview at 21:9, then export the layout and the menu scripts.

## Common patterns and troubleshooting

### Patterns

- **Show a section only when needed:** put it in its own Vertical Layout and call `SetVisible(true/false)` on that. A hidden widget takes no space in a layout, so the rest closes up.
- **Grey out an option:** styled widgets: `m_Widgets.m_Apply.SetEnabled(false);`. Basic widgets: `m_wSomething.SetEnabled(false);` and maybe `SetOpacity(0.5)`.
- **Translated text:** type `#TAG_MyKey` instead of plain text in any label, then add the key to your mod's string table.
- **Values like "Ammo 12/30":** `SetTextFormat("Ammo %1/%2", ammo, max)` on a Text widget.
- **Remember which list row was clicked:** `SetData(object)` on the row's button component, then `GetData()` in the handler (see Containers).
- **Stop listening:** `m_OnClicked.Remove(OnApplyClicked);` if you hooked something outside the menu that outlives it.
- **Networking:** UI runs on the player's own machine. To change something for everyone (spawn, buy, kick), call an RPC or a server-side component from your handler; don't change server state from the menu directly.

### Troubleshooting

| Problem | Likely cause | Fix |
| --- | --- | --- |
| `OpenMenu` does nothing | Config entry Name doesn't match the enum value, or the entry is in the vanilla config instead of your override | Check spelling; make sure your mod has its own overridden `chimeraMenus.conf` |
| Menu opens but buttons do nothing | Class field in the config is empty or misspelled, so your `OnMenuOpen()` never runs | Set Class to your exact class name |
| A helper variable is null | The widget's Name in the layout differs from the one in the helper | Re-export the helper after renaming widgets |
| Component variable (`m_Apply`) is null but `m_wApply` isn't | The widget isn't a styled prefab (e.g. you used the raw Button) | Use the styled widget, or attach a handler (Basic widgets section) |
| Handler never fires | Inserted into the wrong event, or the function signature doesn't match the table in the styled widgets section | Copy the signature exactly |
| Slider handler fires constantly | Using `m_OnChanged` | Use `GetOnChangedFinal()` |
| Rows in a list are 0 px tall or fill the whole screen | The row layout's root is a full-screen Frame | Convert the row's Root into a Horizontal Layout in Workbench |
| Script errors about `TAG_...Widgets` | Helper file not in `Scripts/Game/...`, or class name differs from the file you expect | Put helper and menu class in `Scripts/Game/UI/`; class name = helper's file name |
| Layout looks different in game than in the designer | The designer's layout preview is an approximation | Open the layout in Workbench's Layout Editor (Live Preview) and adjust there |

### Sources

- [Layout Creation (Bohemia wiki)](https://community.bistudio.com/wiki/Arma_Reforger:Layout_Creation): menu ID, config entry, menu base classes, OpenMenu / OpenDialog
- [Resource Manager: Layout Editor (Bohemia wiki)](https://community.bistudio.com/wiki/Arma_Reforger:Resource_Manager:_Layout_Editor): Convert into, Live Preview
- [Basic infos on GUI creation (Bohemia forums)](https://forums.bohemia.net/forums/topic/239152-info-basic-infos-on-gui-creation): keeping the menu returned by OpenMenu
- [Arma Reforger Script API](https://community.bistudio.com/wikidata/external-data/arma-reforger/ArmaReforgerScriptAPIPublic/index.html) and [Enfusion Script API](https://community.bistudio.com/wikidata/external-data/arma-reforger/EnfusionScriptAPIPublic/index.html): component and widget methods
- [Overthrow for Arma Reforger (GitHub)](https://github.com/ArmaOverthrow/Overthrow.Arma4): working examples of the event signatures, list building, HUD info displays
