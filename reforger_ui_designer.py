#!/usr/bin/env python3
"""
Reforger UI Designer
====================
A visual designer for Arma Reforger / Enfusion user interfaces (community tool,
not made or endorsed by Bohemia Interactive).

Build menus and HUDs on a canvas, then export real .layout files and the Enforce
Script that goes with them: widget finder classes, menu and HUD classes, dynamic
list rows, pages with tab switching, states, named colours and more. It can also
import existing .layout files and code-built UI scripts.

Press F1 in the program for the full Widget & Scripting Guide.

Standard library only (Tkinter ships with Python on Windows). Pillow is optional
(smoother image previews and backdrop opacity).
Run:  python reforger_ui_designer.py
"""

import json
import math
import os
import random
import webbrowser
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser, simpledialog
import re
import webbrowser

APP_NAME = "Reforger UI Designer"
APP_VERSION = "1.0.0"
PROJECT_URL = "https://github.com/TheDJ-Arma/reforger-ui-designer"          # set when the repository is created
ISSUES_URL = PROJECT_URL + "/issues"

REF_W, REF_H = 1920, 1080
GRID = 10
ACCENT = "#c26414"
UNDO_LIMIT = 100


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def new_guid():
    return "{%016X}" % random.getrandbits(64)


def srgb_to_lin(v):
    v = float(v)
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def lin_to_srgb(v):
    v = max(0.0, float(v))
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def col_to_engine(c):
    """Designer colours are sRGB (what you see on the canvas). Enfusion stores widget colours
    in linear space (see Color.FromSRGBA in the API), so convert RGB on export; alpha is unchanged."""
    return [srgb_to_lin(x) for x in c[:3]] + [float(c[3]) if len(c) > 3 else 1.0]


def col_from_engine(c):
    return [lin_to_srgb(x) for x in c[:3]] + [float(c[3]) if len(c) > 3 else 1.0]


def fmt(v):
    v = float(v)
    if abs(v - round(v)) < 1e-6:
        return str(int(round(v)))
    return f"{v:.4f}".rstrip("0").rstrip(".")


def rgba_hex(c):
    r, g, b = (max(0, min(255, int(round(float(x) * 255)))) for x in c[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def clean_str(s):
    return str(s).replace('"', "'").replace("\n", " ")


def script_str(s):
    """Text for a "..." literal in Enforce Script."""
    return clean_str(s).replace("\\", "\\\\")


def ident(name):
    s = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in name)
    if s.startswith("m_w"):
        s = s[3:]
    elif s.startswith("m_"):
        s = s[2:]
    if not s or s[0].isdigit():
        s = "W" + s
    return s


FONTS = {
    "": None,
    "Roboto Regular": "{E2CBA6F76AAA42AF}UI/Fonts/Roboto/Roboto_Regular.fnt",
    "Roboto Bold": "{CD2634D279AB011A}UI/Fonts/Roboto/Roboto_Bold.fnt",
    "Roboto Condensed": "{3E7733BAC8C831F6}UI/Fonts/RobotoCondensed/RobotoCondensed_Regular.fnt",
    "Roboto Condensed Bold": "{EABA4FE9D014CCEF}UI/Fonts/RobotoCondensed/RobotoCondensed_Bold.fnt",
    "Noto Sans (game text, all languages)": "{D3E75BCBECEB273E}UI/Fonts/NotoSans/NotoSans-Enhanced-Regular-JP-KOR-SC-LAT.fnt",
}

ALIGN_NAMES = ["Left/Top", "Center", "Right/Bottom", "Stretch"]   # slot alignment 0..3

ANCHORS = {
    "Top Left": (0, 0, 0, 0), "Top Center": (0.5, 0, 0.5, 0), "Top Right": (1, 0, 1, 0),
    "Middle Left": (0, 0.5, 0, 0.5), "Center": (0.5, 0.5, 0.5, 0.5), "Middle Right": (1, 0.5, 1, 0.5),
    "Bottom Left": (0, 1, 0, 1), "Bottom Center": (0.5, 1, 0.5, 1), "Bottom Right": (1, 1, 1, 1),
    "Stretch: Fill Parent": (0, 0, 1, 1),
    "Stretch: Top Edge": (0, 0, 1, 0), "Stretch: Bottom Edge": (0, 1, 1, 1),
    "Stretch: Left Edge": (0, 0, 0, 1), "Stretch: Right Edge": (1, 0, 1, 1),
    "Stretch: Horizontal Middle": (0, 0.5, 1, 0.5), "Stretch: Vertical Middle": (0.5, 0, 0.5, 1),
}

# which slot type a container gives its children (taken from vanilla layouts)
CHILD_SLOT = {
    "free": "FrameWidgetSlot", "vertical": "LayoutSlot", "horizontal": "LayoutSlot",
    "overlay": "OverlayWidgetSlot", "scroll": "OverlayWidgetSlot", "align": "AlignableSlot",
    "button": "ButtonWidgetSlot", "grid": "UniformGridWidgetSlot", "wrap": "WrapLayoutWidgetSlot",
}


# ----------------------------------------------------------------------------
# widget catalog
# ----------------------------------------------------------------------------
class P:
    """A widget property. key = name written in the .layout file."""
    def __init__(self, key, label, kind, default=None, choices=None, always=False, comp=False, tip=""):
        self.key, self.label, self.kind, self.default = key, label, kind, default
        self.choices, self.always, self.comp, self.tip = choices, always, comp, tip


class Spec:
    def __init__(self, key, display, cls, cat, size, desc, color=(1, 1, 1, 1), container=None,
                 prefab=None, comp=None, props=(), preview="box", pfont=20):
        self.key, self.display, self.cls, self.cat = key, display, cls, cat
        self.size, self.desc, self.color, self.container = size, desc, color, container
        self.prefab, self.comp, self.props, self.preview, self.pfont = prefab, comp, list(props), preview, pfont

    @property
    def script_type(self):
        return self.cls[:-5] if self.cls.endswith("Class") else self.cls


def text_props(prefab=False):
    ps = [
        P("Text", "Text", "str", "Text", always=True, tip="Use #StringTableKey for localised text"),
        P("Font Size", "Font size", "int", None if prefab else 24, always=not prefab),
        P("Min Font Size", "Min font size", "int", None, tip="Text may shrink down to this size to fit"),
        P("Horizontal Alignment", "Horizontal align", "choice", "", ["", "Left", "Center", "Right"]),
        P("Vertical Alignment", "Vertical align", "choice", "", ["", "Top", "Center", "Bottom"]),
        P("Wrap", "Wrap text", "bool", False),
    ]
    if not prefab:
        ps.append(P("Font", "Font", "font", "", list(FONTS)))
    return ps


CATS = ["Reforger Styled", "Containers", "Basic", "Engine Controls"]
WL = "UI/layouts/WidgetLibrary/"
SPEC_LIST = [
    # ---------------- Reforger styled (WLib prefab instances) ----------------
    Spec("WLibButton", "Button", "ButtonWidgetClass", CATS[0], (300, 48),
         "The standard Reforger text button (WLib_ButtonText). Hover/click animations and sounds are built in. "
         "In script: component.m_OnClicked.Insert(MyFunc).",
         color=None, prefab="{75C912A1C89BE6C2}" + WL + "Buttons/WLib_ButtonText.layout",
         comp=("SCR_ButtonTextComponent", "{5548F0143AE99095}"),
         props=[P("m_sText", "Label", "str", "Button", always=True, comp=True)], preview="wbutton"),
    Spec("WLibNavButton", "Navigation Button", "ButtonWidgetClass", CATS[0], (180, 40),
         "Footer-style button that shows the key/gamepad hint for an input action (e.g. MenuBack, MenuSelect). "
         "Fires on click OR when that input is pressed. In script: m_OnActivated.Insert(MyFunc).",
         color=None, prefab="{08CF3B69CB1ACBC4}" + WL + "Buttons/WLib_NavigationButton.layout",
         comp=("SCR_InputButtonComponent", "{5D346C3DD81D95CD}"),
         props=[P("m_sLabel", "Label", "str", "Back", always=True, comp=True),
                P("m_sActionName", "Input action", "str", "MenuBack", always=True, comp=True,
                  tip="Action name from chimeraInputCommon.conf, e.g. MenuBack, MenuSelect")],
         preview="navbtn"),
    Spec("WLibNavButtonSmall", "Navigation Button (small)", "ButtonWidgetClass", CATS[0], (150, 32),
         "Smaller variant of the navigation button.",
         color=None, prefab="{CB8563509DEF3E0E}" + WL + "Buttons/WLib_NavigationButtonSmall.layout",
         comp=("SCR_InputButtonComponent", "{5D346C3DD81D95CD}"),
         props=[P("m_sLabel", "Label", "str", "Select", always=True, comp=True),
                P("m_sActionName", "Input action", "str", "MenuSelect", always=True, comp=True)],
         preview="navbtn"),
    Spec("WLibCheckbox", "Checkbox", "ButtonWidgetClass", CATS[0], (300, 40),
         "Reforger toggle (WLib_Checkbox). Script: IsChecked(), SetChecked(), m_OnChanged.",
         color=None, prefab="{5D5055E10FD00549}" + WL + "ToolBoxes/WLib_Checkbox.layout",
         comp=("SCR_CheckboxComponent", "{546A9B7B0A8AD927}"),
         props=[P("m_bUseLabel", "Show label", "bool", True, always=True, comp=True),
                P("m_sLabel", "Label", "str", "Option", always=True, comp=True)],
         preview="checkbox"),
    Spec("WLibSlider", "Slider", "ButtonWidgetClass", CATS[0], (450, 48),
         "Reforger slider with optional label and value text (WLib_Slider). Script: GetValue(), SetValue(), m_OnChanged.",
         color=None, prefab="{4A41296C0E9A889F}" + WL + "WLib_Slider.layout",
         comp=("SCR_SliderComponent", "{548294960C7399D9}"),
         props=[P("m_bUseLabel", "Show label", "bool", True, always=True, comp=True),
                P("m_sLabel", "Label", "str", "Volume", always=True, comp=True),
                P("m_fMinValue", "Min", "float", 0, comp=True, always=True),
                P("m_fMaxValue", "Max", "float", 100, comp=True, always=True),
                P("m_fStep", "Step", "float", 1, comp=True, always=True),
                P("m_fValue", "Start value", "float", 50, comp=True, always=True),
                P("m_sFormatText", "Value format", "str", "", comp=True, tip="e.g. %1% shows 50%"),
                P("m_bRoundValue", "Round value", "bool", False, comp=True),
                P("m_iDecimalPrecision", "Decimals", "int", None, comp=True)],
         preview="slider"),
    Spec("WLibSpinBox", "Spin Box (selector)", "ButtonWidgetClass", CATS[0], (450, 48),
         "Left/right arrow selector (WLib_SpinBox). Add options from script with AddItem(\"...\"). "
         "Script: GetCurrentIndex(), SetCurrentItem(), m_OnChanged.",
         color=None, prefab="{C9DF0E6590F6C388}" + WL + "SpinBox/WLib_SpinBox.layout",
         comp=("SCR_SpinBoxComponent", "{5472C6CBC0640458}"),
         props=[P("m_sLabel", "Label", "str", "Difficulty", always=True, comp=True)], preview="spin"),
    Spec("WLibEditBox", "Edit Box (text input)", "ButtonWidgetClass", CATS[0], (450, 48),
         "Reforger text field with label (WLib_EditBox). Script: GetValue(), SetValue(), m_OnChanged / m_OnConfirm.",
         color=None, prefab="{0022F0B45ADBC5AC}" + WL + "EditBox/WLib_EditBox.layout",
         comp=("SCR_EditBoxComponent", "{547290FFBD5B33E9}"),
         props=[P("m_sLabel", "Label", "str", "Name", always=True, comp=True),
                P("m_bShowWriteIcon", "Show pencil icon", "bool", True, comp=True)],
         preview="edit"),
    Spec("WLibProgressBar", "Progress Bar", "SizeLayoutWidgetClass", CATS[0], (300, 16),
         "Reforger progress bar (WLib_ProgressBar). Script: SetValue(0..1).",
         color=None, prefab="{8C63C2E7AE0092B7}" + WL + "WLib_ProgressBar.layout",
         comp=("SCR_WLibProgressBarComponent", "{5570DACE374D2D4B}"),
         props=[P("m_fValue", "Value (0-1)", "float", 0.6, comp=True, always=True),
                P("m_SliderColor", "Bar colour", "color", None, comp=True),
                P("m_BackgroundColor", "Background colour", "color", None, comp=True)],
         preview="progress"),
    Spec("WLibSeparator", "Separator line", "ImageWidgetClass", CATS[0], (400, 2),
         "Thin divider line (WLib_Separator).", color=None,
         prefab="{199E5807E8619522}" + WL + "WLib_Separator.layout", preview="separator"),
    Spec("WLibBlur", "Blur Background", "BlurWidgetClass", CATS[0], (800, 600),
         "Blurs whatever is behind it, the frosted look behind vanilla menus (WLib_Blur). "
         "Usually set to anchor 'Stretch: Fill Parent'.",
         color=None, prefab="{352322057FD78AE1}" + WL + "BaseElements/WLib_Blur.layout",
         props=[P("Intensity", "Intensity", "float", None)], preview="blur"),
    Spec("TextHeading2", "Text: Heading 2", "TextWidgetClass", CATS[0], (500, 50),
         "Vanilla large heading text style.", color=None,
         prefab="{9D643D214767D616}" + WL + "TextWidgets/Text_Heading2.layout",
         props=text_props(True), preview="text", pfont=34),
    Spec("TextHeading4", "Text: Heading 4", "TextWidgetClass", CATS[0], (400, 36),
         "Vanilla smaller heading text style.", color=None,
         prefab="{0D7FF083FDE39877}" + WL + "TextWidgets/Text_Heading4.layout",
         props=text_props(True), preview="text", pfont=24),
    Spec("TextBody", "Text: Body", "TextWidgetClass", CATS[0], (400, 30),
         "Vanilla body text style.", color=None,
         prefab="{3132F64DB8B4CB44}" + WL + "TextWidgets/Text_Body.layout",
         props=text_props(True), preview="text", pfont=20),
    Spec("TextBodySmall", "Text: Body Small", "TextWidgetClass", CATS[0], (400, 24),
         "Vanilla small body text style.", color=None,
         prefab="{B537936D5B7E2BA1}" + WL + "TextWidgets/Text_BodySmall.layout",
         props=text_props(True), preview="text", pfont=16),
    Spec("RichTextBody", "Rich Text: Body", "RichTextWidgetClass", CATS[0], (500, 120),
         "Vanilla rich text body style (supports <b>, <color> etc.).", color=None,
         prefab="{E256BCCAE8821432}" + WL + "RichTextWidgets/RichText_Body.layout",
         props=text_props(True), preview="text", pfont=20),

    # ---------------- containers ----------------
    Spec("Frame", "Frame", "FrameWidgetClass", CATS[1], (500, 400),
         "Invisible container. Children are positioned freely with anchors, relative to the frame.",
         color=(1, 1, 1, 1), container="free", preview="container"),
    Spec("Panel", "Panel", "PanelWidgetClass", CATS[1], (500, 400),
         "Like a Frame but draws a solid colour background. Children are positioned freely.",
         color=(0.1, 0.1, 0.1, 0.8), container="free", preview="fill"),
    Spec("Overlay", "Overlay", "OverlayWidgetClass", CATS[1], (300, 200),
         "Stacks children on top of each other, each aligned inside it (e.g. icon over background, text over bar).",
         container="overlay", preview="container"),
    Spec("VerticalLayout", "Vertical Layout", "VerticalLayoutWidgetClass", CATS[1], (400, 500),
         "Stacks children top to bottom automatically. Use child Padding for spacing and Size Mode 'Fill' to share space.",
         container="vertical", preview="container"),
    Spec("HorizontalLayout", "Horizontal Layout", "HorizontalLayoutWidgetClass", CATS[1], (700, 60),
         "Lines children up left to right automatically.",
         container="horizontal", preview="container"),
    Spec("ScrollLayout", "Scroll Layout", "ScrollLayoutWidgetClass", CATS[1], (450, 400),
         "Scrollable area. Put ONE child in it (usually a Vertical Layout) and fill that with content; "
         "a scrollbar appears in-game when content is taller than the area.",
         container="scroll", preview="container"),
    Spec("SizeLayout", "Size Layout", "SizeLayoutWidgetClass", CATS[1], (300, 200),
         "Forces its child to a fixed width/height. Handy inside layouts to get exact sizes.",
         container="align", preview="container",
         props=[P("WidthOverride", "Width override", "override", None),
                P("HeightOverride", "Height override", "override", None)]),
    Spec("Scale", "Scale", "ScaleWidgetClass", CATS[1], (200, 200),
         "Scales its child up/down to fit while keeping its aspect.",
         container="align", preview="container"),
    Spec("UniformGrid", "Uniform Grid", "UniformGridLayoutWidgetClass", CATS[1], (600, 400),
         "Grid of equal-sized cells. Set each child's Row and Column (inventory slots, tiles).",
         container="grid", preview="container"),
    Spec("WrapLayout", "Wrap Layout", "WrapLayoutWidgetClass", CATS[1], (600, 200),
         "Flows children left to right and wraps onto new lines when full (tags, chips).",
         container="wrap", preview="container"),

    # ---------------- basic ----------------
    Spec("Image", "Image", "ImageWidgetClass", CATS[2], (300, 200),
         "Coloured rectangle or texture. Paste a texture path from the Resource Browser into Texture.",
         color=(0.1, 0.1, 0.1, 0.8), preview="fill",
         props=[P("Texture", "Texture (.edds)", "str", "", tip="{GUID}UI/Textures/.../file.edds"),
                P("Tiling", "Tiling", "choice", "", ["", "Wrap"])]),
    Spec("Text", "Text", "TextWidgetClass", CATS[2], (300, 40),
         "Plain text, fully custom styling.", props=text_props(False), preview="text"),
    Spec("RichText", "Rich Text", "RichTextWidgetClass", CATS[2], (400, 120),
         "Text supporting markup such as <b>bold</b>, <color rgba='255,0,0,255'>red</color>, <br/>.",
         props=text_props(False) + [P("Line Spacing", "Line spacing", "int", None)], preview="text"),
    Spec("Button", "Button (raw)", "ButtonWidgetClass", CATS[2], (250, 50),
         "Unstyled clickable widget. Children use ButtonWidgetSlot. A Text label is added inside automatically. "
         "Needs your own ScriptedWidgetEventHandler for clicks; the styled Button is usually easier.",
         color=(0.25, 0.3, 0.2, 1), container="button", preview="fill"),
    Spec("Blur", "Blur (raw)", "BlurWidgetClass", CATS[2], (600, 400),
         "Raw blur widget.", color=(0.127, 0.127, 0.127, 1), preview="blur",
         props=[P("Intensity", "Intensity", "float", 0.8, always=True)]),
    Spec("Canvas", "Canvas", "CanvasWidgetClass", CATS[2], (400, 400),
         "Draw lines/polygons/text from script (CanvasWidget.SetDrawCommands). Used by map layers and custom HUDs.",
         preview="media"),

    # ---------------- engine controls (unstyled) ----------------
    Spec("EditBox", "Edit Box (raw)", "EditBoxWidgetClass", CATS[3], (400, 40),
         "Bare engine text input. Vanilla wraps this in the styled Edit Box.", preview="edit",
         props=[P("Placeholder text", "Placeholder", "str", "")]),
    Spec("MultilineEditBox", "Multiline Edit Box", "MultilineEditBoxWidgetClass", CATS[3], (400, 160),
         "Multi-line text input (notes, messages).", preview="edit"),
    Spec("CheckBox", "Check Box (raw)", "CheckBoxWidgetClass", CATS[3], (240, 32),
         "Bare engine checkbox.", preview="checkbox"),
    Spec("ComboBox", "Combo Box (raw)", "ComboBoxWidgetClass", CATS[3], (300, 40),
         "Bare engine dropdown.", preview="combo"),
    Spec("Slider", "Slider (raw)", "SliderWidgetClass", CATS[3], (300, 32),
         "Bare engine slider.", preview="slider",
         props=[P("current", "Current value", "float", None), P("flipped", "Flipped", "bool", False)]),
    Spec("ProgressBar", "Progress Bar (raw)", "ProgressBarWidgetClass", CATS[3], (300, 20),
         "Bare engine progress bar (SetCurrent from script).", color=(0.761, 0.392, 0.08, 1), preview="progress"),
    Spec("TextListbox", "Text Listbox", "TextListboxWidgetClass", CATS[3], (300, 250),
         "Simple selectable list of text rows (AddItem from script).", preview="list"),
    Spec("Video", "Video", "VideoWidgetClass", CATS[3], (640, 360),
         "Plays a video resource (Load / Play from script).", preview="media"),
    Spec("RenderTarget", "Render Target", "RenderTargetWidgetClass", CATS[3], (400, 300),
         "Displays a camera/world render (e.g. picture-in-picture).", preview="media"),
    Spec("ItemPreview", "Item Preview", "ItemPreviewWidgetClass", CATS[3], (300, 300),
         "3D preview of an item/entity, as used in the inventory and arsenal.", preview="media"),
    Spec("Map", "Map", "MapWidgetClass", CATS[3], (600, 600),
         "Map widget used by the game map. Normally driven by SCR_MapEntity, so prefer vanilla map layouts.",
         preview="media"),
]
SPECS = {s.key: s for s in SPEC_LIST}

# button colours + sounds on the styled widgets (fields of SCR_ButtonBaseComponent / SCR_WLibComponentBase)
_SOUND_TIP = "Sound event name, e.g. SOUND_FE_BUTTON_CANCEL (blank = the widget's default)"
for _k in ("WLibButton", "WLibNavButton", "WLibNavButtonSmall"):
    SPECS[_k].props += [
        P("m_BackgroundDefault", "Background colour", "color", None, comp=True),
        P("m_BackgroundHovered", "Hover colour", "color", None, comp=True),
        P("m_BackgroundClicked", "Click colour", "color", None, comp=True),
        P("m_bShowBorderOnHover", "Border on hover", "bool", None, comp=True)]
for _k in ("WLibButton", "WLibNavButton", "WLibNavButtonSmall", "WLibCheckbox", "WLibSlider",
           "WLibSpinBox", "WLibEditBox"):
    SPECS[_k].props += [P("m_sSoundHovered", "Hover sound", "str", "", comp=True, tip=_SOUND_TIP),
                        P("m_sSoundClicked", "Click sound", "str", "", comp=True, tip=_SOUND_TIP)]
# raw button: optional SCR_ButtonComponent (hover colours, sounds, m_OnClicked) - written as its own component
SPECS["Button"].props += [
    P("rb_on", "Reforger button behaviour", "bool", False, comp="raw",
      tip="Adds SCR_ButtonComponent: hover/click colours, sounds and m_OnClicked like the styled button."),
    P("rb:m_BackgroundDefault", "Background colour", "color", None, comp="raw"),
    P("rb:m_BackgroundHovered", "Hover colour", "color", None, comp="raw"),
    P("rb:m_BackgroundClicked", "Click colour", "color", None, comp="raw"),
    P("rb:m_sSoundHovered", "Hover sound", "str", "", comp="raw", tip=_SOUND_TIP),
    P("rb:m_sSoundClicked", "Click sound", "str", "", comp="raw", tip=_SOUND_TIP)]
SPECS["Image"].props.insert(1, P("Image", "Imageset image name", "str", "",
                                 tip="When Texture is an .imageset: the name of the image inside it"))


def ensure_spec(key):
    """Specs for widget classes the catalog doesn't know (created when importing a .layout)."""
    if key not in SPECS and key.startswith("Raw_"):
        cls = key[4:]
        SPECS[key] = Spec(key, cls.replace("WidgetClass", "") + " (imported)", cls, "Imported", (300, 200),
                          f"{cls} imported from a .layout. Its settings are kept as they were and written back "
                          "unchanged on export.", preview="media")
    return SPECS[key]


def elem_comp(e):
    """The script component a widget carries (styled prefab or raw button with behaviour)."""
    if e.spec.comp:
        return e.spec.comp[0]
    if e.key == "Button" and e.props.get("rb_on"):
        return "SCR_ButtonComponent"
    return None


# ----------------------------------------------------------------------------
# data model
# ----------------------------------------------------------------------------
class El:
    def __init__(self, key, name):
        s = ensure_spec(key)
        self.key, self.name = key, name
        self.x, self.y = 0, 0
        self.w, self.h = s.size
        self.color = list(s.color) if s.color else None
        self.visible, self.opacity = True, 1.0
        self.anchor = "Top Left"
        self.slot = {"padding": [0, 0, 0, 0], "h_align": 3, "v_align": 3,
                     "size_mode": "Auto", "fill_weight": 1.0, "row": 0, "col": 0}
        self.props = {p.key: p.default for p in s.props}
        self.children, self.parent = [], None
        self.guid, self.slot_guid = new_guid(), new_guid()
        self.live = False            # value refreshed from script on a timer
        self.list_template = False   # container: children are a row template created at runtime
        self.anchor_custom = None    # [ax0, ay0, ax1, ay1] when anchor == "Custom"
        self.prefab_ref = None       # prefab path for imported prefab instances not in the catalog
        self.extra_lines = []        # raw .layout lines kept from import (unknown properties/blocks)
        self.slot_extra = []         # raw slot lines kept from import
        self.comp_extra = []         # raw component blocks kept from import
        self.child_raw = []          # raw child blocks (prefab-instance overrides) kept from import
        self.anim_open = ""          # open animation
        self.tooltip = ""            # tooltip text shown on hover
        self.preview_img = ""        # local image file used only for the canvas preview
        self.rb_guid = new_guid()    # component id for the raw button behaviour

    @property
    def spec(self):
        return ensure_spec(self.key)

    def to_dict(self):
        d = {k: v for k, v in self.__dict__.items() if k not in ("children", "parent")}
        d["children"] = [c.to_dict() for c in self.children]
        return d

    @staticmethod
    def from_dict(d, parent=None, fresh_ids=False):
        e = El(d["key"], d["name"])
        for k, v in d.items():
            if k in ("children", "parent"):
                continue
            if k == "slot":
                e.slot.update(v)
            elif k == "props":
                e.props.update(v)
            else:
                setattr(e, k, v)
        if fresh_ids:
            e.guid, e.slot_guid = new_guid(), new_guid()
        e.parent = parent
        e.children = [El.from_dict(c, e, fresh_ids) for c in d.get("children", [])]
        return e


def walk(roots):
    for e in roots:
        yield e
        yield from walk(e.children)


LIST_KINDS = ("vertical", "horizontal", "grid", "wrap")


def is_list(e):
    return bool(getattr(e, "list_template", False)) and e.spec.container in LIST_KINDS


def walk_main(roots):
    """Like walk(), but does not go into the row templates of dynamic lists."""
    for e in roots:
        yield e
        if not is_list(e):
            yield from walk_main(e.children)


def list_containers(roots):
    return [e for e in walk_main(roots) if is_list(e)]


def in_template(e):
    p = e.parent
    while p is not None:
        if is_list(p):
            return p
        p = p.parent
    return None


def anchor_of(e):
    if e.anchor == "Custom" and e.anchor_custom:
        return tuple(e.anchor_custom)
    return ANCHORS.get(e.anchor, (0, 0, 0, 0))


def parent_kind(e):
    return e.parent.spec.container if e.parent else "free"


# ----------------------------------------------------------------------------
# layout preview engine (approximation of Enfusion's layout rules)
# ----------------------------------------------------------------------------
def desired(e):
    k = e.spec.container
    w, h = e.w, e.h
    if k and k != "free" and e.children:
        items = []
        for c in e.children:
            dw, dh = desired(c)
            p = c.slot["padding"]
            items.append((dw + p[0] + p[2], dh + p[1] + p[3]))
        if k == "vertical":
            w, h = max(i[0] for i in items), sum(i[1] for i in items)
        elif k == "horizontal":
            w, h = sum(i[0] for i in items), max(i[1] for i in items)
        elif k in ("overlay", "align", "button", "scroll"):
            w, h = max(i[0] for i in items), max(i[1] for i in items)
        elif k == "grid":
            cols = max(c.slot["col"] for c in e.children) + 1
            rows = max(c.slot["row"] for c in e.children) + 1
            w, h = cols * max(i[0] for i in items), rows * max(i[1] for i in items)
    if e.key == "SizeLayout":
        if e.props.get("WidthOverride") is not None:
            w = e.props["WidthOverride"]
        if e.props.get("HeightOverride") is not None:
            h = e.props["HeightOverride"]
    return w, h


def _align(pos, avail, want, a):
    if a == 3:
        return pos, avail
    if a == 1:
        return pos + (avail - want) / 2, want
    if a == 2:
        return pos + avail - want, want
    return pos, want


def compute_layout(roots, scroll_offsets=None, screen_w=None):
    rects, info = {}, {}
    offs = scroll_offsets if scroll_offsets is not None else {}
    screen_w = screen_w or REF_W

    def free_rect(c, px, py, pw, ph, dw_design, dh_design):
        """Place a free (FrameWidgetSlot) child; anchors stretch/shift it when the parent's real size
        differs from its design size (e.g. a wider screen)."""
        ax0, ay0, ax1, ay1 = anchor_of(c)
        dx, dy = pw - dw_design, ph - dh_design
        return (px + c.x + ax0 * dx, py + c.y + ay0 * dy,
                max(1, c.w + (ax1 - ax0) * dx), max(1, c.h + (ay1 - ay0) * dy))

    def place(e, r):
        rects[id(e)] = r
        k = e.spec.container
        if k and e.children:
            lay(e, r, k)

    def in_box(c, x, y, w, h):
        dw, dh = desired(c)
        cx, cw = _align(x, w, dw, c.slot["h_align"])
        cy, ch = _align(y, h, dh, c.slot["v_align"])
        return cx, cy, cw, ch

    def lay(par, r, k, kids=None):
        x, y, w, h = r
        if kids is None and is_list(par) and par.children:
            # preview the row template exactly as the exported row lays it out
            kids = par.children
            ds = [(desired(c), c.slot["padding"]) for c in kids]
            if k != "horizontal":
                rh = max(d[1] + pd[1] + pd[3] for d, pd in ds)
                rw = w if k == "vertical" else min(w, sum(d[0] + pd[0] + pd[2] for d, pd in ds))
                rr, rk = (x, y, rw, rh), "horizontal"
            else:
                rw = max(d[0] + pd[0] + pd[2] for d, pd in ds)
                rr, rk = (x, y, rw, h), "vertical"
            info[id(par)] = ("list", rr)
            lay(par, rr, rk, kids)
            return
        kids = par.children if kids is None else kids
        if k == "free":
            for c in kids:
                place(c, free_rect(c, x, y, w, h, par.w, par.h))
        elif k in ("overlay", "align", "button"):
            for c in kids:
                p = c.slot["padding"]
                place(c, in_box(c, x + p[0], y + p[1], w - p[0] - p[2], h - p[1] - p[3]))
        elif k == "scroll":
            content = max([desired(c)[1] + c.slot["padding"][1] + c.slot["padding"][3] for c in kids] + [0])
            off = max(0, min(offs.get(par.guid, 0), content - h))
            if par.guid in offs:
                offs[par.guid] = off
            for c in kids:
                p = c.slot["padding"]
                dh = desired(c)[1]
                avail = max(h - p[1] - p[3], dh)
                place(c, in_box(c, x + p[0], y + p[1] - off, w - p[0] - p[2], avail))
            info[id(par)] = (content, off)
        elif k in ("vertical", "horizontal"):
            vert = k == "vertical"
            main = h if vert else w
            fixed, weights = 0.0, 0.0
            for c in kids:
                p = c.slot["padding"]
                mp = (p[1] + p[3]) if vert else (p[0] + p[2])
                if c.slot["size_mode"] == "Fill":
                    weights += max(0.0001, float(c.slot["fill_weight"]))
                    fixed += mp
                else:
                    d = desired(c)
                    fixed += (d[1] if vert else d[0]) + mp
            spare = max(0.0, main - fixed)
            pos = y if vert else x
            for c in kids:
                p = c.slot["padding"]
                d = desired(c)
                if c.slot["size_mode"] == "Fill":
                    m = spare * max(0.0001, float(c.slot["fill_weight"])) / weights if weights else 0
                else:
                    m = d[1] if vert else d[0]
                if vert:
                    cx, cw = _align(x + p[0], w - p[0] - p[2], d[0], c.slot["h_align"])
                    place(c, (cx, pos + p[1], cw, m))
                    pos += m + p[1] + p[3]
                else:
                    cy, ch = _align(y + p[1], h - p[1] - p[3], d[1], c.slot["v_align"])
                    place(c, (pos + p[0], cy, m, ch))
                    pos += m + p[0] + p[2]
        elif k == "grid":
            cols = max(c.slot["col"] for c in kids) + 1
            rows = max(c.slot["row"] for c in kids) + 1
            cw, chh = w / cols, h / rows
            for c in kids:
                p = c.slot["padding"]
                place(c, in_box(c, x + c.slot["col"] * cw + p[0], y + c.slot["row"] * chh + p[1],
                                cw - p[0] - p[2], chh - p[1] - p[3]))
        elif k == "wrap":
            cx, cy, line = x, y, 0
            for c in kids:
                p = c.slot["padding"]
                dw, dh = desired(c)
                bw, bh = dw + p[0] + p[2], dh + p[1] + p[3]
                if cx + bw > x + w and cx > x:
                    cx, cy, line = x, cy + line, 0
                place(c, (cx + p[0], cy + p[1], dw, dh))
                cx += bw
                line = max(line, bh)

    for e in roots:
        place(e, free_rect(e, 0, 0, screen_w, REF_H, REF_W, REF_H))
    return rects, info


# ----------------------------------------------------------------------------
# exporters
# ----------------------------------------------------------------------------
def _val(p, v):
    if p.kind == "str":
        return f'"{clean_str(v)}"'
    if p.kind == "bool":
        return "1" if v else "0"
    if p.kind == "int":
        return str(int(v))
    if p.kind == "float":
        return fmt(v)
    if p.kind == "color":
        return " ".join(fmt(x) for x in col_to_engine(v))
    return str(v)          # choice -> bare word


def _keyname(k):
    return f'"{k}"' if " " in k else k


def _prop_lines(e, ind, comp):
    out = []
    for p in e.spec.props:
        if p.comp != comp:
            continue
        v = e.props.get(p.key, p.default)
        if p.kind == "font":
            if v and FONTS.get(v):
                out.append(f'{ind}FontProperties FontProperties "{new_guid()}" {{')
                out.append(f'{ind} Font "{FONTS[v]}"')
                out.append(f"{ind}}}")
            continue
        if p.kind == "override":
            if v is not None:
                out.append(f"{ind}Allow{p.key} 1")
                out.append(f"{ind}{p.key} {int(v)}")
            continue
        if v is None or (v == "" and p.kind != "str"):
            continue
        if p.kind == "str" and v == "" and not p.always:
            continue
        if not p.always and v == p.default:
            continue
        out.append(f"{ind}{_keyname(p.key)} {_val(p, v)}")
    return out


def _frame_axis(pos, size, a0, a1, parent):
    if a0 == a1:                       # point anchor: Position is offset from anchor
        p = pos + a0 * size - a0 * parent
        return p, p, size, -(p + size), a0
    left = pos - a0 * parent           # stretched: offsets are insets from the anchor lines
    right = a1 * parent - (pos + size)
    return left, left, size, right, 0.0


def _slot_lines(e, pkind, prect, ind):
    st = CHILD_SLOT[pkind]
    L = [f'{ind}Slot {st} "{e.slot_guid}" {{']
    i2 = ind + " "
    s = e.slot
    if pkind == "free":
        ax0, ay0, ax1, ay1 = anchor_of(e)
        px, ol, sx, orr, alx = _frame_axis(e.x, e.w, ax0, ax1, prect[2])
        py, ot, sy, ob, aly = _frame_axis(e.y, e.h, ay0, ay1, prect[3])
        if (ax0, ay0, ax1, ay1) != (0, 0, 0, 0):
            L.append(f"{i2}Anchor {fmt(ax0)} {fmt(ay0)} {fmt(ax1)} {fmt(ay1)}")
        L += [f"{i2}PositionX {fmt(px)}", f"{i2}OffsetLeft {fmt(ol)}",
              f"{i2}PositionY {fmt(py)}", f"{i2}OffsetTop {fmt(ot)}",
              f"{i2}SizeX {fmt(sx)}", f"{i2}OffsetRight {fmt(orr)}",
              f"{i2}SizeY {fmt(sy)}", f"{i2}OffsetBottom {fmt(ob)}"]
        if alx or aly:
            L.append(f"{i2}Alignment {fmt(alx)} {fmt(aly)}")
    elif pkind == "grid":
        L += [f"{i2}Column {int(s['col'])}", f"{i2}Row {int(s['row'])}"]
    else:
        if pkind != "wrap":
            L += [f"{i2}HorizontalAlign {int(s['h_align'])}", f"{i2}VerticalAlign {int(s['v_align'])}"]
        pad = s["padding"]
        if any(pad):
            L.append(f"{i2}Padding {' '.join(fmt(v) for v in pad)}")
        if pkind in ("vertical", "horizontal") and s["size_mode"] == "Fill":
            L.append(f"{i2}SizeMode Fill")
            if float(s["fill_weight"]) != 1:
                L.append(f"{i2}FillWeight {fmt(s['fill_weight'])}")
    L += [ind + " " + x for x in getattr(e, "slot_extra", [])]
    L.append(f"{ind}}}")
    return L


def _element_lines(e, pkind, prect, rects, ind, root=False, with_template=False):
    s = e.spec
    head = f'{ind}{s.cls}' if root else f'{ind}{s.cls} "{e.guid}"'
    prefab = s.prefab or getattr(e, "prefab_ref", None)
    if prefab:
        head += f' : "{prefab}"'
    L = [head + " {", f'{ind} Name "{clean_str(e.name)}"']
    L += _slot_lines(e, pkind, prect, ind + " ")
    comps = []
    if s.comp:
        body = _prop_lines(e, ind + "   ", comp=True)
        if body:
            comps += [f'{ind}  {s.comp[0]} "{s.comp[1]}" {{'] + body + [f"{ind}  }}"]
    if e.key == "Button" and e.props.get("rb_on"):
        comps.append(f'{ind}  SCR_ButtonComponent "{e.rb_guid}" {{')
        comps.append(f"{ind}   m_bMouseOverToFocus 1")
        for p in s.props:
            if p.key.startswith("rb:") and e.props.get(p.key) not in (None, ""):
                comps.append(f"{ind}   {p.key[3:]} {_val(p, e.props[p.key])}")
        comps.append(f"{ind}  }}")
    for blk in getattr(e, "comp_extra", []) + getattr(e, "_extra_comp_blocks", []):
        comps += [ind + "  " + x for x in blk]
    if comps:
        L += [f"{ind} components {{"] + comps + [f"{ind} }}"]
    if not e.visible:
        L.append(f'{ind} "Is Visible" 0')
    if float(e.opacity) != 1:
        L.append(f"{ind} Opacity {fmt(e.opacity)}")
    if e.color is not None and (s.color is None or tuple(e.color) != (1, 1, 1, 1)):
        L.append(f"{ind} Color {' '.join(fmt(c) for c in col_to_engine(e.color))}")
    L += _prop_lines(e, ind + " ", comp=False)
    L += [ind + " " + x for x in getattr(e, "extra_lines", [])]
    if getattr(e, "child_raw", None):
        L.append(f"{ind} {{")
        for blk in e.child_raw:
            L += [ind + "  " + x for x in blk]
        L.append(f"{ind} }}")
        L.append(f"{ind}}}")
        return L
    kids = e.children if (with_template or not is_list(e)) else []
    if kids:
        L.append(f"{ind} {{")
        # free children are stored relative to the parent's DESIGN size (anchors scale from there)
        myrect = (0, 0, e.w, e.h) if s.container == "free" else rects[id(e)]
        for c in kids:
            L += _element_lines(c, s.container, myrect, rects, ind + "  ", with_template=with_template)
        L.append(f"{ind} }}")
    L.append(f"{ind}}}")
    return L


def row_root(container):
    """The row template of a dynamic list, wrapped in a layout so FindAnyWidget finds every named child."""
    kind = "VerticalLayout" if container.spec.container == "horizontal" else "HorizontalLayout"
    w = El(kind, ident(container.name) + "Row")
    w.children = list(container.children)          # parents untouched: the wrapper is export-only
    w.slot.update(h_align=3, v_align=0 if container.spec.container == "vertical" else 3)
    return w


def row_layout_name(stem, container):
    return f"{stem}_{ident(container.name)}Row.layout"


def export_row_layout(container):
    w = row_root(container)
    rects, _ = compute_layout([w])
    pr = rects[id(w)]
    return "\n".join(_element_lines(w, container.spec.container, pr, rects, "", root=True,
                                    with_template=True)) + "\n"


SLOT_KIND = {v: k for k, v in CHILD_SLOT.items() if k not in ("scroll", "horizontal")}


def export_layout(roots, root_name="Root", single_root_slot=None):
    rects, _ = compute_layout(roots)
    if single_root_slot and len(roots) == 1:
        kind = SLOT_KIND.get(single_root_slot, "free")
        return "\n".join(_element_lines(roots[0], kind, (0, 0, REF_W, REF_H), rects, "", root=True)) + "\n"
    L = ["FrameWidgetClass {", f' Name "{clean_str(root_name)}"', f' Slot FrameWidgetSlot "{new_guid()}" {{',
         "  Anchor 0 0 1 1", "  PositionX 0", "  OffsetLeft 0", "  PositionY 0", "  OffsetTop 0",
         "  SizeX 0", "  OffsetRight 0", "  SizeY 0", "  OffsetBottom 0", " }"]
    if roots:
        L.append(" {")
        for e in roots:
            L += _element_lines(e, "free", (0, 0, REF_W, REF_H), rects, "  ")
        L.append(" }")
    L.append("}")
    return "\n".join(L) + "\n"


EVENT_HINTS = {
    "SCR_ButtonTextComponent": ("m_OnClicked", "SCR_ButtonBaseComponent button"),
    "SCR_ButtonComponent": ("m_OnClicked", "SCR_ButtonBaseComponent button"),
    "SCR_InputButtonComponent": ("m_OnActivated", ""),
    "SCR_CheckboxComponent": ("m_OnChanged", None),
    "SCR_SliderComponent": ("m_OnChanged", None),
    "SCR_SpinBoxComponent": ("m_OnChanged", None),
    "SCR_EditBoxComponent": ("m_OnChanged", None),
}


def export_script(roots, class_name="MyMenuWidgets", layout_path="UI/layouts/MyMenu.layout",
                  row_class=False):
    seen, rows = set(), []
    for e in (walk(roots) if row_class else walk_main(roots)):
        i = ident(e.name)
        if i in seen:
            continue
        seen.add(i)
        rows.append((e, i))
    S = ["// Auto-generated by Reforger UI Designer",
         f"// Layout: {layout_path}",
         f"class {class_name}",
         "{",
         "\t// Replace with the layout's full resource name (right-click it in the Resource Browser > Copy Resource Name)",
         f'\tstatic const ResourceName LAYOUT = "{layout_path}";',
         ""]
    if row_class:
        S.append("\tWidget m_wRoot;   // the row itself (RemoveFromHierarchy() to delete it)")
    for e, i in rows:
        S.append(f"\t{e.spec.script_type} m_w{i};")
        if elem_comp(e):
            S.append(f"\t{elem_comp(e)} m_{i};")
    S += ["", "\t//------------------------------------------------------------------------------------------------",
          "\tbool Init(notnull Widget root)", "\t{"]
    if row_class:
        S.append("\t\tm_wRoot = root;")
    for e, i in rows:
        S.append(f'\t\tm_w{i} = {e.spec.script_type}.Cast(root.FindAnyWidget("{clean_str(e.name)}"));')
        if elem_comp(e):
            c = elem_comp(e)
            S.append(f"\t\tif (m_w{i})")
            S.append(f"\t\t\tm_{i} = {c}.Cast(m_w{i}.FindHandler({c}));")
    S += ["", "\t\treturn true;", "\t}", "}", ""]

    hooks = [(e, i) for e, i in rows if elem_comp(e) and elem_comp(e) in EVENT_HINTS]
    if hooks and not row_class:
        S += ["/*", "Example: hook up events in your menu (e.g. in OnMenuOpen):", "",
              f"\tm_Widgets = new {class_name}();",
              "\tm_Widgets.Init(GetRootWidget());"]
        for e, i in hooks:
            ev, sig = EVENT_HINTS[elem_comp(e)]
            S.append(f"\tif (m_Widgets.m_{i}) m_Widgets.m_{i}.{ev}.Insert(On{i});")
        S.append("")
        for e, i in hooks:
            ev, sig = EVENT_HINTS[elem_comp(e)]
            if sig is None:
                S.append(f"\tvoid On{i}(...)  // see {elem_comp(e)} in the Script API for the exact parameters")
            else:
                S.append(f"\tvoid On{i}({sig}) {{ }}")
        S.append("*/")
    return "\n".join(S) + "\n"


# ----------------------------------------------------------------------------
# script-driven UI: live values, dynamic lists, canvas drawing, HUD, code-built
# ----------------------------------------------------------------------------
def live_stub(e):
    """One statement that refreshes a 'live' widget, or None."""
    i = ident(e.name)
    c, w = f"m_Widgets.m_{i}", f"m_Widgets.m_w{i}"
    k, s = e.key, e.spec
    if k == "Canvas":
        return w, f"Draw{i}();"
    if s.cls in ("TextWidgetClass", "RichTextWidgetClass"):
        return w, f'{w}.SetTextFormat("%1", 0);   // TODO: your live value'
    if k == "WLibProgressBar":
        return c, f"{c}.SetValue(0.5);   // TODO: 0.0 to 1.0"
    if k == "ProgressBar":
        return w, f"{w}.SetCurrent(50);   // TODO: between its min and max"
    if k == "WLibSlider":
        return c, f"{c}.SetValue(0);   // TODO"
    if k == "WLibCheckbox":
        return c, f"{c}.SetChecked(false, false, false);   // TODO"
    if k in ("Image", "Panel", "WLibSeparator"):
        return w, f"{w}.SetColor(Color.FromSRGBA(255, 255, 255, 255));   // TODO: e.g. red when low"
    return w, f"{w}.SetVisible(true);   // TODO"


def canvas_method(e, ind="\t"):
    i = ident(e.name)
    w = f"m_Widgets.m_w{i}"
    body = [
        f"protected ref array<ref CanvasWidgetCommand> m_a{i}Commands = {{}};",
        "",
        f"// Rebuilds everything drawn on the '{e.name}' canvas. Coordinates are in canvas units.",
        f"protected void Draw{i}()",
        "{",
        f"\tif (!{w})",
        "\t\treturn;",
        "",
        f"\tm_a{i}Commands.Clear();",
        "",
        "\tLineDrawCommand line = new LineDrawCommand();",
        "\tline.m_iColor = 0xFFC26414;   // ARGB",
        "\tline.m_fWidth = 3;",
        "\tarray<float> lineVerts = {20, 20, 200, 120, 380, 40};   // x0, y0, x1, y1, ...",
        "\tline.m_Vertices = lineVerts;",
        f"\tm_a{i}Commands.Insert(line);",
        "",
        "\tPolygonDrawCommand box = new PolygonDrawCommand();",
        "\tbox.m_iColor = 0x80000000;",
        "\tarray<float> boxVerts = {20, 150, 200, 150, 200, 250, 20, 250};",
        "\tbox.m_Vertices = boxVerts;",
        f"\tm_a{i}Commands.Insert(box);",
        "",
        "\tTextDrawCommand label = new TextDrawCommand();",
        "\tlabel.m_iColor = 0xFFFFFFFF;",
        '\tlabel.m_sText = "Canvas";',
        "\tlabel.m_Position = Vector(30, 160, 0);",
        "\tlabel.m_fSize = 24;",
        f"\tm_a{i}Commands.Insert(label);",
        "",
        f"\t{w}.SetDrawCommands(m_a{i}Commands);   // the array must stay alive: it is a member",
        "}",
    ]
    return [ind + x if x else "" for x in body]


def list_methods(container, base, stem, ind="\t"):
    i = ident(container.name)
    rc = f"{base}{i}Row"
    row = row_root(container)
    hooks = []
    for e in walk(row.children):
        d = widget_script_parts(e)
        if d["kind"] == "event" and d["guard"].startswith("m_Widgets.m_"):
            stmt = d["stmts"][-1].replace("m_Widgets.", "row.")
            g = d["guard"].replace("m_Widgets.", "row.")
            hooks.append(f"//\tif ({g}) {stmt}")
    body = [
        f"// ---- dynamic list '{container.name}': one row per item",
        f'protected ResourceName m_s{i}RowLayout = "UI/layouts/{row_layout_name(stem, container)}";   // TODO: paste the full resource name ({{GUID}}UI/layouts/...)',
        f"protected ref array<ref {rc}> m_a{i}Rows = {{}};",
        "",
        f"// Creates one row inside '{container.name}' and returns it so you can fill it in.",
        f"protected {rc} Add{i}Row()",
        "{",
        f"\tif (!m_Widgets.m_w{i})",
        "\t\treturn null;",
        "",
        f"\tWidget w = GetGame().GetWorkspace().CreateWidgets(m_s{i}RowLayout, m_Widgets.m_w{i});",
        "\tif (!w)",
        "\t\treturn null;",
        "",
        f"\t{rc} row = new {rc}();",
        "\trow.Init(w);",
        f"\tm_a{i}Rows.Insert(row);",
    ]
    if hooks:
        body.append("\t// hook the row's buttons here; use SetData() on a button to remember which item it is:")
        body += ["\t" + h for h in hooks]
    body += [
        "\treturn row;",
        "}",
        "",
        f"// Removes every row from '{container.name}'.",
        f"protected void Clear{i}Rows()",
        "{",
        f"\tforeach ({rc} row : m_a{i}Rows)",
        "\t{",
        "\t\tif (row.m_wRoot)",
        "\t\t\trow.m_wRoot.RemoveFromHierarchy();",
        "\t}",
        f"\tm_a{i}Rows.Clear();",
        "}",
    ]
    return [ind + x if x else "" for x in body]


def _class_extras(roots, base, stem):
    """Shared pieces for menu and HUD classes: (refresh lines, member+method lines, open lines)."""
    refresh, extra, on_open = [], [], []
    for e in walk_main(roots):
        if getattr(e, "live", False) and not e.spec.container:
            g, stmt = live_stub(e)
            refresh += [f"\t\t// {e.name}"] + _if_block(g, [stmt], "\t\t") if not stmt.startswith("Draw") else [f"\t\tDraw{ident(e.name)}();"]
        if e.key == "Canvas":
            extra += ["", "\t//------------------------------------------------------------------------------------------------"] + canvas_method(e)
            on_open.append(f"\t\tDraw{ident(e.name)}();")
    any_fill = False
    for c in list_containers(roots):
        extra += ["", "\t//------------------------------------------------------------------------------------------------"] + list_methods(c, base, stem)
        fm = fill_method(c, base)
        if fm:
            extra += fm
            any_fill = True
            on_open.append(f"\t\t// Fill{ident(c.name)}(yourItems);   // one row per item, texts from the bound fields")
        else:
            on_open.append(f"\t\t// Add{ident(c.name)}Row();   // call once per item; Clear{ident(c.name)}Rows() to empty the list")
    if any_fill:
        extra += SET_ROW_TEXT
    return refresh, extra, on_open


def export_row_classes(roots, base, stem):
    out = []
    for c in list_containers(roots):
        out.append(export_script([row_root(c)], f"{base}{ident(c.name)}Row",
                                 "UI/layouts/" + row_layout_name(stem, c), row_class=True))
    return "\n".join(out)


# ----------------------------------------------------------------------------
# animations, tooltips, hotkey, HUD layer, dialogs, reusable widgets, strings, checks
# ----------------------------------------------------------------------------
ANIMS = ["", "Fade in", "Slide in from left", "Slide in from right", "Slide in from top", "Slide in from bottom"]
SLIDE = {"Slide in from left": (-300, 0), "Slide in from right": (300, 0),
         "Slide in from top": (0, -200), "Slide in from bottom": (0, 200)}
SCREEN_PRESETS = [   # name, virtual width (UI keeps 1080 units of height and scales with the screen height)
    ("16:9  (1920x1080, 2560x1440, 4K)", 1920),
    ("16:10 (1920x1200, Steam Deck 1280x800)", 1728),
    ("21:9  ultrawide (2560x1080, 3440x1440)", 2560),
    ("32:9  super ultrawide (5120x1440)", 3840),
    ("4:3   (1024x768, 1600x1200)", 1440),
    ("5:4   (1280x1024)", 1350),
]
TEXT_PROP_KEYS = ("Text", "m_sText", "m_sLabel", "Placeholder text")


def anim_method(roots, opts):
    """PlayOpenAnimations() for widgets with an open animation (or None)."""
    items = [e for e in walk_main(roots) if getattr(e, "anim_open", "")]
    if not items:
        return None
    L = ["\t//------------------------------------------------------------------------------------------------",
         "\t// Open animations (AnimateWidget; speed = 1 / seconds).",
         "\tprotected void PlayOpenAnimations()", "\t{", "\t\tif (!m_Widgets)", "\t\t\treturn;"]
    for e in items:
        i = ident(e.name)
        w = f"m_Widgets.m_w{i}"
        L += ["", f"\t\t// {e.name}: {e.anim_open}", f"\t\tif ({w})", "\t\t{"]
        slide = SLIDE.get(e.anim_open)
        ax0, ay0, ax1, ay1 = anchor_of(e)
        if slide and parent_kind(e) == "free" and ax0 == ax1 and ay0 == ay1:
            dx, dy = slide
            L += [f"\t\t\tvector pos{i} = FrameSlot.GetPos({w});",
                  f"\t\t\tFrameSlot.SetPos({w}, pos{i}[0] + ({dx}), pos{i}[1] + ({dy}));",
                  f"\t\t\tfloat target{i}[2] = {{pos{i}[0], pos{i}[1]}};",
                  f"\t\t\tAnimateWidget.Position({w}, target{i}, ANIM_SPEED);"]
        elif slide:
            L.append("\t\t\t// slide needs a widget placed freely with a point anchor: fading instead")
        L += [f"\t\t\t{w}.SetOpacity(0);", f"\t\t\tAnimateWidget.Opacity({w}, 1, ANIM_SPEED);", "\t\t}"]
    L.append("\t}")
    return L


def tooltip_parts(roots):
    """(open lines, method lines, widgets needing Workbench tooltips) for hover tooltips on styled buttons."""
    open_l, meth, manual = [], [], []
    tips = [e for e in walk_main(roots) if getattr(e, "tooltip", "")]
    if not tips:
        return open_l, meth, manual
    hover = [e for e in tips if e.key == "WLibButton"]
    manual = [e for e in tips if e.key != "WLibButton"]
    if hover:
        open_l = ["\t\t// hover tooltips",
                  "\t\tm_wTooltip = TextWidget.Cast(GetGame().GetWorkspace().CreateWidget(WidgetType.TextWidgetTypeID, "
                  "WidgetFlags.VISIBLE, Color.FromInt(Color.WHITE), 100, GetRootWidget()));",
                  "\t\tif (m_wTooltip)", "\t\t{", "\t\t\tFrameSlot.SetSize(m_wTooltip, 500, 32);",
                  "\t\t\tm_wTooltip.SetExactFontSize(18);", "\t\t\tm_wTooltip.SetVisible(false);", "\t\t}"]
        meth = ["\t//------------------------------------------------------------------------------------------------",
                "\t// Tooltips: a text shown under the hovered button.",
                "\tprotected void ShowTooltip(Widget anchor, string text)", "\t{",
                "\t\tif (!m_wTooltip || !anchor)", "\t\t\treturn;", "",
                "\t\tfloat x, y, w, h;", "\t\tanchor.GetScreenPos(x, y);", "\t\tanchor.GetScreenSize(w, h);",
                "\t\tWorkspaceWidget ws = GetGame().GetWorkspace();",
                "\t\tFrameSlot.SetPos(m_wTooltip, ws.DPIUnscale(x), ws.DPIUnscale(y + h) + 4);",
                "\t\tm_wTooltip.SetText(text);", "\t\tm_wTooltip.SetVisible(true);", "\t}", "",
                "\tprotected void HideTooltip()", "\t{", "\t\tif (m_wTooltip)", "\t\t\tm_wTooltip.SetVisible(false);", "\t}"]
        for e in hover:
            i = ident(e.name)
            c = f"m_Widgets.m_{i}"
            open_l += [f"\t\tif ({c})", "\t\t{", f"\t\t\t{c}.GetOnMouseEnter().Insert(On{i}TooltipShow);",
                       f"\t\t\t{c}.GetOnMouseLeave().Insert(HideTooltip);", "\t\t}"]
            meth += ["", f"\tprotected void On{i}TooltipShow()", "\t{",
                     f'\t\tShowTooltip(m_Widgets.m_w{i}, "{clean_str(e.tooltip)}");', "\t}"]
    return open_l, meth, manual


def hotkey_files(base, key, pad=""):
    act, ctx = f"{base}Open", f"{base}HotkeyContext"
    src = [f'     InputSourceValue "{new_guid()}" {{', f'      Input "keyboard:{key}"',
           f'      Filter InputFilterClick "{new_guid()}" {{', "      }", "     }"]
    if pad:
        src += [f'     InputSourceValue "{new_guid()}" {{', f'      Input "{pad}"',
                f'      Filter InputFilterClick "{new_guid()}" {{', "      }", "     }"]
    conf = "\n".join([
        f"// Add to YOUR overridden Configs/System/chimeraInputCommon.conf (Resource Browser > right-click > Override in your mod)",
        "// 1) inside  ActionManager { Actions { ... } }",
        f"  Action {act} {{", "   Type Digital", f'   InputSource InputSourceSum "{new_guid()}" {{', "    Sources {"]
        + src + ["    }", "   }", "  }", "",
                 "// 2) inside  Contexts { ... }",
                 f"  ActionContext {ctx} {{", "   Priority 10", "   Flags 2", "   ActionRefs {", f'    "{act}"', "   }", "  }", ""])
    comp = "\n".join([
        "// Auto-generated by Reforger UI Designer",
        f"// Opens {base} with a key. Add this component to your player character prefab",
        f"// and add the action/context from {base}_INPUT.txt to your chimeraInputCommon.conf.",
        f'[ComponentEditorProps(category: "{base}/UI", description: "Opens {base} with a key")]',
        f"class {base}HotkeyComponentClass : ScriptComponentClass", "{", "}", "",
        f"class {base}HotkeyComponent : ScriptComponent", "{",
        f'\tprotected const string ACTION = "{act}";', f'\tprotected const string CONTEXT = "{ctx}";',
        "\tprotected bool m_bListening;", "",
        "\t//------------------------------------------------------------------------------------------------",
        "\toverride void OnPostInit(IEntity owner)", "\t{", "\t\tsuper.OnPostInit(owner);",
        "\t\tif (SCR_Global.IsEditMode())", "\t\t\treturn;", "", "\t\tSetEventMask(owner, EntityEvent.FRAME);", "\t}", "",
        "\t//------------------------------------------------------------------------------------------------",
        "\t// The context must be activated every frame for its actions to fire.",
        "\toverride void EOnFrame(IEntity owner, float timeSlice)", "\t{",
        "\t\tInputManager input = GetGame().GetInputManager();", "\t\tif (!input)", "\t\t\treturn;", "",
        "\t\tif (SCR_PlayerController.GetLocalControlledEntity() != owner)", "\t\t{", "\t\t\tStopListening();",
        "\t\t\treturn;", "\t\t}", "", "\t\tinput.ActivateContext(CONTEXT);", "\t\tif (!m_bListening)", "\t\t{",
        "\t\t\tinput.AddActionListener(ACTION, EActionTrigger.DOWN, OnOpenPressed);", "\t\t\tm_bListening = true;",
        "\t\t}", "\t}", "",
        "\t//------------------------------------------------------------------------------------------------",
        "\tprotected void OnOpenPressed(float value = 1, EActionTrigger reason = EActionTrigger.DOWN)", "\t{",
        f"\t\tGetGame().GetMenuManager().OpenMenu(ChimeraMenuPreset.{base});", "\t}", "",
        "\tprotected void StopListening()", "\t{", "\t\tif (!m_bListening)", "\t\t\treturn;", "",
        "\t\tInputManager input = GetGame().GetInputManager();", "\t\tif (input)",
        "\t\t\tinput.RemoveActionListener(ACTION, EActionTrigger.DOWN, OnOpenPressed);",
        "\t\tm_bListening = false;", "\t}", "",
        "\toverride void OnDelete(IEntity owner)", "\t{", "\t\tStopListening();", "\t\tsuper.OnDelete(owner);", "\t}",
        "}", ""])
    return conf, comp


def hud_setup_note(base, layout_name, layer=""):
    lines = [f"Setup for {base}Hud", "=" * (14 + len(base)), "",
             f"1. Put {layout_name} in UI/layouts/ and {base}Widgets.c + {base}Hud.c in Scripts/Game/UI/.",
             "2. Open your player character prefab, find SCR_BaseHUDComponent > InfoDisplays, click +,",
             f"   choose {base}Hud and set Layout Path to {layout_name}" + (f" and Layer (m_eLayer) to {layer}." if layer else "."),
             "", "In text form the entry looks like this:", "", "   InfoDisplays {",
             f'    {base}Hud "{new_guid()}" {{', f'     m_LayoutPath "{{GUID}}UI/layouts/{layout_name}"']
    if layer:
        lines.append(f"     m_eLayer {layer}")
    lines += ["    }", "   }", "",
              "Layers: OVERLAY = normal HUD layer, ALWAYS_TOP = stays above other HUD elements.",
              "See Help > Widget & Scripting Guide for the HUD section."]
    return "\n".join(lines) + "\n"


def dialogs_files(base, dialogs):
    conf = ["SCR_ConfigurableDialogUiPresets {", " m_aPresets {"]
    for d in dialogs:
        conf += ["  SCR_ConfigurableDialogUiPreset {", f'   m_sTag "{clean_str(d["tag"])}"']
        if d.get("title"):
            conf.append(f'   m_sTitle "{clean_str(d["title"])}"')
        if d.get("message"):
            conf.append(f'   m_sMessage "{clean_str(d["message"])}"')
        conf += ["   m_aButtons {", "    SCR_ConfigurableDialogUiButtonPreset {",
                 f'     m_sLabel "{clean_str(d.get("confirm") or "#AR-Button_Confirm-UC")}"',
                 '     m_sTag "confirm"', '     m_sActionName "DialogConfirm"', "    }"]
        if d.get("cancel", True):
            conf += ["    SCR_ConfigurableDialogUiButtonPreset {",
                     f'     m_sLabel "{clean_str(d.get("cancel_label") or "#AR-Workshop_ButtonCancel")}"',
                     '     m_sTag "cancel"', '     m_sActionName "MenuBack"', '     m_sSoundClicked "SOUND_FE_BUTTON_CANCEL"',
                     "    }"]
        conf += ["   }", "  }"]
    conf += [" }", "}"]
    c = ["// Auto-generated by Reforger UI Designer", f"// Popups defined in {base}_Dialogs.conf (Configurable Dialogs).",
         f"class {base}Dialogs", "{",
         "\t// TODO: paste the .conf's full resource name ({GUID}Configs/UI/Dialogs/...)",
         f'\tstatic const ResourceName PRESETS = "Configs/UI/Dialogs/{base}_Dialogs.conf";', ""]
    for d in dialogs:
        nm = ident(d["tag"].title().replace("_", ""))
        c += ["\t//------------------------------------------------------------------------------------------------",
              f"\t// {d.get('title') or d['tag']}", f"\tstatic SCR_ConfigurableDialogUi Show{nm}()", "\t{",
              f'\t\treturn SCR_ConfigurableDialogUi.CreateFromPreset(PRESETS, "{clean_str(d["tag"])}");', "\t}", ""]
    c += ["}", "", "/*", "Usage (from a menu, a HUD or any script):", ""]
    for d in dialogs[:2]:
        nm = ident(d["tag"].title().replace("_", ""))
        c += [f"\tSCR_ConfigurableDialogUi dialog = {base}Dialogs.Show{nm}();", "\tif (dialog)", "\t{",
              f"\t\tdialog.m_OnConfirm.Insert(On{nm}Confirmed);", f"\t\tdialog.m_OnCancel.Insert(On{nm}Cancelled);", "\t}",
              "", f"\tprotected void On{nm}Confirmed() {{ }}", f"\tprotected void On{nm}Cancelled() {{ }}", ""]
    c.append("*/")
    return "\n".join(conf) + "\n", "\n".join(c) + "\n"


def reusable_widget_files(e, name):
    """A layout whose root is the widget, with a script component attached to it."""
    cname = f"{name}Component"
    blk = [f'{cname} "{new_guid()}" {{', "}"]
    e._extra_comp_blocks = [blk]
    rects, _ = compute_layout([e]) if e.parent is None else (None, None)
    try:
        rr = [e]
        rects, _ = compute_layout(rr)
        lay = "\n".join(_element_lines(e, parent_kind(e) if e.parent else "free", (0, 0, REF_W, REF_H), rects, "",
                                       root=True)) + "\n"
    finally:
        e._extra_comp_blocks = []
    rows = []
    seen = set()
    for x in walk(e.children):
        i = ident(x.name)
        if i not in seen:
            seen.add(i)
            rows.append((x, i))
    L = ["// Auto-generated by Reforger UI Designer",
         f"// Script component on the root of {name}.layout. Create the widget with:",
         f"//   Widget w = GetGame().GetWorkspace().CreateWidgets(\"{{GUID}}UI/layouts/{name}.layout\", parent);",
         f"//   {cname} comp = {cname}.Cast(w.FindHandler({cname}));",
         f"class {cname} : SCR_ScriptedWidgetComponent", "{"]
    for x, i in rows:
        L.append(f"\t{x.spec.script_type} m_w{i};")
        if elem_comp(x):
            L.append(f"\t{elem_comp(x)} m_{i};")
    L += ["", "\t//------------------------------------------------------------------------------------------------",
          "\toverride void HandlerAttached(Widget w)", "\t{", "\t\tsuper.HandlerAttached(w);", ""]
    hooks, handlers = [], []
    for x, i in rows:
        L.append(f'\t\tm_w{i} = {x.spec.script_type}.Cast(w.FindAnyWidget("{clean_str(x.name)}"));')
        if elem_comp(x):
            L += [f"\t\tif (m_w{i})", f"\t\t\tm_{i} = {elem_comp(x)}.Cast(m_w{i}.FindHandler({elem_comp(x)}));"]
        d = widget_script_parts(x)
        if d["kind"] == "event" and d["handler"]:
            hooks += [ln.replace("m_Widgets.", "") for ln in _if_block(d["guard"], d["stmts"], "\t\t")]
            handlers.append(d["handler"])
    if hooks:
        L += [""] + hooks
    L += ["\t}", "", "\t//------------------------------------------------------------------------------------------------",
          "\t// Public API: add functions other scripts call, e.g.", "\t// void SetTitle(string text)",
          "\t// {", "\t// \tif (m_wTitle) m_wTitle.SetText(text);", "\t// }"]
    for h in handlers:
        L += [""] + ["\t" + ln for ln in h]
    L.append("}")
    return lay, "\n".join(L) + "\n"


def string_table_csv(strings):
    out = ["id,english"]
    for k, v in strings.items():
        out.append(f'{k.lstrip("#")},"{str(v).replace(chr(34), chr(34) * 2)}"')
    return "\n".join(out) + "\n"


def check_layout(roots, strings=None, colors=None):
    """List of (level, element or None, message)."""
    strings = strings or {}
    issues = []
    if colors:
        for e in walk(roots):
            if e.color and not color_name_for(colors, e.color):
                issues.append(("Info", e, "Colour isn't one of the named colours (Tools > Colours & Text Styles)."))
    mids = {getattr(m, "mid", None) for m in walk(roots) if getattr(m, "is_master", False)}
    for e in walk(roots):
        if getattr(e, "inst_of", None) and e.inst_of not in mids:
            issues.append(("Warning", e, "Instance of a master that no longer exists. Detach it (Edit > Detach Instance)."))
    rects, _ = compute_layout(roots)
    # names must be unique within each exported layout: the main one, and each dynamic list's row layout
    scopes = [list(walk_main(roots))] + [list(walk(c.children)) for c in list_containers(roots)]
    for scope in scopes:
        names = {}
        for e in scope:
            names.setdefault(e.name, []).append(e)
        for n, es in names.items():
            if len(es) > 1:
                for e in es:
                    issues.append(("Error", e, f"Name '{n}' is used {len(es)} times: FindAnyWidget only finds the first."))
    for e in walk(roots):
        s = e.spec
        if not e.name.strip():
            issues.append(("Error", e, "Widget has no name."))
        elif ident(e.name) != e.name.replace(" ", "_") or " " in e.name:
            issues.append(("Warning", e, "Name has spaces or symbols; script variable becomes "
                                         f"m_w{ident(e.name)}. Use letters, digits and _."))
        for k in TEXT_PROP_KEYS:
            v = e.props.get(k)
            if isinstance(v, str) and v.strip() and not v.startswith("#"):
                issues.append(("Info", e, f"{k} '{v[:30]}' is not localised (Tools > Localise Texts)."))
            elif isinstance(v, str) and v.startswith("#") and strings and v not in strings:
                issues.append(("Info", e, f"{k} key {v} is not in this project's string list (fine if it's a vanilla key)."))
        x, y, w, h = rects.get(id(e), (0, 0, 0, 0))
        if in_template(e) is None and (x + w < 1 or y + h < 1 or x > REF_W - 1 or y > REF_H - 1):
            issues.append(("Warning", e, "Widget is completely off the screen."))
        elif in_template(e) is None and parent_kind(e) == "free" and (x < -1 or y < -1 or x + w > REF_W + 1 or y + h > REF_H + 1):
            issues.append(("Info", e, "Widget is partly off the screen."))
        if parent_kind(e) == "free" and e.parent is None and e.anchor == "Top Left":
            if x > REF_W * 0.6 or y > REF_H * 0.6:
                issues.append(("Warning", e, "Placed on the right/bottom but anchored Top Left: it will drift on wide "
                                             "screens. Pick a matching anchor (View > Preview screen to check)."))
        txt = e.props.get("Text") if s.cls in ("TextWidgetClass", "RichTextWidgetClass") else None
        if isinstance(txt, str) and txt and not e.props.get("Wrap") and not s.cls.startswith("Rich"):
            shown = strings.get(txt, txt) if txt.startswith("#") else txt
            fs = e.props.get("Font Size") or s.pfont
            if len(shown) * fs * 0.55 > w + 1:
                issues.append(("Warning", e, f"Text may not fit ({len(shown)} chars at size {fs} in {int(w)} px). "
                                             "Widen it, tick Wrap, or set a Min font size."))
        if s.container == "scroll" and len(e.children) != 1:
            issues.append(("Warning", e, f"Scroll Layout should hold exactly one child (usually a Vertical Layout); "
                                         f"it has {len(e.children)}."))
        if s.container == "align" and len(e.children) > 1:
            issues.append(("Warning", e, f"{s.display} shows only one child; it has {len(e.children)}."))
        if is_list(e) and not e.children:
            issues.append(("Warning", e, "Dynamic list has no row template: put the parts of one row inside it."))
        if e.key == "Image" and e.props.get("Texture") and not str(e.props["Texture"]).startswith("{"):
            issues.append(("Warning", e, "Texture should be a full resource name starting with {GUID} "
                                         "(copy it from the Resource Browser)."))
        if getattr(e, "tooltip", "") and e.key != "WLibButton":
            issues.append(("Info", e, "Tooltip is only generated for styled Buttons; for this widget set it up in "
                                      "Workbench (Behavior > Tooltip > SCR_ScriptedWidgetTooltip)."))
        if getattr(e, "anim_open", "") in SLIDE and (parent_kind(e) != "free" or anchor_of(e)[0] != anchor_of(e)[2]):
            issues.append(("Info", e, "Slide animation needs a freely placed widget with a point anchor; it will fade instead."))
        if e.prefab_ref or e.key.startswith("Raw_"):
            issues.append(("Info", e, "Imported widget kept as-is: only name, position and slot are editable here."))
    if not any(elem_comp(e) or e.key == "Button" for e in walk(roots)):
        issues.append(("Info", None, "No buttons or controls: fine for a HUD, but a menu needs a way to close "
                                     "(e.g. a Navigation Button with MenuBack)."))
    order = {"Error": 0, "Warning": 1, "Info": 2}
    issues.sort(key=lambda t: order[t[0]])
    return issues


# ----------------------------------------------------------------------------
# per-widget script snippets + menu class export
# ----------------------------------------------------------------------------
GUIDE_SECTION = {
    "WLibButton": "Button", "WLibNavButton": "Navigation Button (and small)",
    "WLibNavButtonSmall": "Navigation Button (and small)", "WLibCheckbox": "Checkbox",
    "WLibSlider": "Slider", "WLibSpinBox": "Spin Box", "WLibEditBox": "Edit Box",
    "WLibProgressBar": "Progress Bar",
    "WLibSeparator": "Separator, Blur Background, Text styles",
    "WLibBlur": "Separator, Blur Background, Text styles",
    "TextHeading2": "Separator, Blur Background, Text styles",
    "TextHeading4": "Separator, Blur Background, Text styles",
    "TextBody": "Separator, Blur Background, Text styles",
    "TextBodySmall": "Separator, Blur Background, Text styles",
    "RichTextBody": "Separator, Blur Background, Text styles",
    "VerticalLayout": "Filling a list from script (the most common container job)",
    "HorizontalLayout": "Filling a list from script (the most common container job)",
    "ScrollLayout": "Filling a list from script (the most common container job)",
    "UniformGrid": "Filling a list from script (the most common container job)",
    "WrapLayout": "Filling a list from script (the most common container job)",
    "Button": "Basic widgets",
}
for _k, _s in SPECS.items():
    if _k not in GUIDE_SECTION:
        GUIDE_SECTION[_k] = {CATS[1]: "Containers (how widgets sit inside each other)",
                             CATS[2]: "Basic widgets", CATS[3]: "Engine controls (unstyled)"}.get(_s.cat, "Reforger styled widgets (buttons and controls)")


def widget_script_parts(e):
    """What script goes with a widget.
    kind: 'event' (hooked in the menu class), 'raw' (raw button handler), 'set' / 'info' (snippet only)."""
    i = ident(e.name)
    c, w = f"m_Widgets.m_{i}", f"m_Widgets.m_w{i}"
    k, s = e.key, e.spec
    d = dict(kind="info", guard=w, stmts=[], handler=None, notes=[])
    say = clean_str(e.name)
    if k == "WLibButton":
        d.update(kind="event", guard=c, stmts=[f"{c}.m_OnClicked.Insert(On{i}Clicked);"],
                 handler=[f"protected void On{i}Clicked(SCR_ButtonBaseComponent button)", "{",
                          f'\tPrint("{say} clicked");', "}"],
                 notes=["SetEnabled(false) greys it out. GetTextWidget().SetText(\"...\") changes the label."])
    elif k in ("WLibNavButton", "WLibNavButtonSmall"):
        act = e.props.get("m_sActionName") or ""
        if act == "MenuBack":
            d.update(kind="event", guard=c, stmts=[f"{c}.m_OnActivated.Insert(Close);   // Back / Esc closes the menu"])
        else:
            d.update(kind="event", guard=c, stmts=[f"{c}.m_OnActivated.Insert(On{i}Activated);"],
                     handler=[f"protected void On{i}Activated()", "{", f'\tPrint("{say} activated");', "}"])
        d["notes"] = [f"Fires on click or when the '{act}' input is pressed. SetLabel(), SetAction(), SetEnabled()."]
    elif k == "WLibCheckbox":
        d.update(kind="event", guard=c, stmts=[f"{c}.m_OnChanged.Insert(On{i}Changed);"],
                 handler=[f"protected void On{i}Changed(SCR_CheckboxComponent checkbox, bool state)", "{",
                          f'\tPrint("{say}: " + state);', "}"],
                 notes=["IsChecked(). SetChecked(value, animate, playSound)."])
    elif k == "WLibSlider":
        d.update(kind="event", guard=c, stmts=[f"{c}.GetOnChangedFinal().Insert(On{i}Changed);   // fires on release"],
                 handler=[f"protected void On{i}Changed(SCR_SliderComponent slider, float value)", "{",
                          f'\tPrint("{say}: " + value);', "}"],
                 notes=["GetValue() / SetValue(). Use m_OnChanged instead to react while dragging."])
    elif k == "WLibSpinBox":
        d.update(kind="event", guard=c,
                 stmts=[f'{c}.AddItem("Option A");', f'{c}.AddItem("Option B");',
                        f"{c}.SetCurrentItem(0);", f"{c}.m_OnChanged.Insert(On{i}Changed);"],
                 handler=[f"protected void On{i}Changed(SCR_SpinBoxComponent spinbox, int index)", "{",
                          f'\tPrint("{say}: " + spinbox.GetItemName(index));', "}"],
                 notes=["Replace the AddItem lines with your real options. GetCurrentIndex(), ClearAll()."])
    elif k == "WLibEditBox":
        d.update(kind="event", guard=c, stmts=[f"{c}.m_OnChanged.Insert(On{i}Changed);"],
                 handler=[f"protected void On{i}Changed(SCR_EditBoxComponent edit, string value)", "{",
                          f'\tPrint("{say}: " + value);', "}"],
                 notes=["GetValue() / SetValue(). m_OnConfirm fires when Enter is pressed."])
    elif k == "WLibProgressBar":
        d.update(kind="set", guard=c, stmts=[f"{c}.SetValue(0.5);   // 0.0 to 1.0"])
    elif s.cls in ("TextWidgetClass", "RichTextWidgetClass"):
        txt = clean_str(e.props.get("Text") or "")
        d.update(kind="set", stmts=[f'{w}.SetText("{txt}");'],
                 notes=['SetTextFormat("Ammo %1/%2", ammo, max) for values.'])
    elif k == "Image":
        d.update(stmts=[f'{w}.LoadImageTexture(0, "{{GUID}}UI/Textures/.../icon.edds");', f"{w}.SetImage(0);"],
                 notes=["Or SetColor(Color.FromSRGBA(r, g, b, a)) to tint (FromSRGBA takes the colour as you'd pick it)."])
    elif k == "Button" and e.props.get("rb_on"):
        d.update(kind="event", guard=c, stmts=[f"{c}.m_OnClicked.Insert(On{i}Clicked);"],
                 handler=[f"protected void On{i}Clicked(SCR_ButtonBaseComponent button)", "{",
                          f'\tPrint("{say} clicked");', "}"],
                 notes=["Uses SCR_ButtonComponent (Reforger button behaviour is ticked)."])
    elif k == "Button":
        d.update(kind="raw", stmts=[f"{w}.AddHandler(m_ClickHandler);"],
                 notes=["A raw button needs a ScriptedWidgetEventHandler. The styled Button is easier."])
    elif k == "Canvas":
        d.update(kind="canvas", stmts=[f"Draw{i}();"], notes=["Tick 'Live value' to redraw it on the refresh timer."])
    elif k == "ScrollLayout":
        d.update(stmts=[f"{w}.SetSliderPos(0, 0);   // scroll back to the top"])
    elif s.container in ("vertical", "horizontal", "grid", "wrap"):
        if is_list(e):
            d.update(stmts=[f"// '{e.name}' is a dynamic list: use Add{i}Row() / Clear{i}Rows() below"])
        else:
            d.update(stmts=[f"// Widget row = GetGame().GetWorkspace().CreateWidgets(rowLayout, {w});   // add a row"],
                     notes=["Tick 'Dynamic list' to design the row here and get Add/Clear code generated."])
    elif s.cat == CATS[3]:
        d.update(stmts=[f"// {w} is an unstyled engine control: attach a ScriptedWidgetEventHandler (see guide)"])
    else:
        d.update(stmts=[f"{w}.SetVisible(true);"], notes=["Containers and visuals: SetVisible / SetOpacity / SetColor."])
    return d


def _if_block(guard, stmts, ind):
    if stmts and stmts[0].startswith("//"):
        return [ind + x for x in stmts]
    if len(stmts) == 1:
        return [f"{ind}if ({guard})", f"{ind}\t{stmts[0]}"]
    return [f"{ind}if ({guard})", f"{ind}{{"] + [f"{ind}\t{x}" for x in stmts] + [f"{ind}}}"]


RAW_HANDLER = [
    "class {base}ClickHandler : ScriptedWidgetEventHandler",
    "{",
    "\toverride bool OnClick(Widget w, int x, int y, int button)",
    "\t{",
    '\t\tPrint("Clicked " + w.GetName());',
    "\t\treturn true;   // handled",
    "\t}",
    "}",
]


def widget_snippet(e, base="TAG_MyMenu"):
    d = widget_script_parts(e)
    s = e.spec
    head = f"// {e.name}: {s.display} ({s.script_type}"
    head += f", component {s.comp[0]})" if s.comp else ")"
    var = f"m_{ident(e.name)}" if s.comp else f"m_w{ident(e.name)}"
    L = [head, f"// helper variable: m_Widgets.{var}", "",
         "// in OnMenuOpen(), after m_Widgets.Init(GetRootWidget());"]
    L += _if_block(d["guard"], d["stmts"], "")
    if d["handler"]:
        L += ["", "// in your menu class"] + d["handler"]
    if d["kind"] == "raw":
        L += ["", "// in your menu class: protected ref " + base + "ClickHandler m_ClickHandler;",
              "// in OnMenuOpen(), before the line above: m_ClickHandler = new " + base + "ClickHandler();", ""]
        L += [x.replace("{base}", base) for x in RAW_HANDLER]
    if e.key == "Canvas":
        L += ["", "// in your menu class (the draw method)"] + [x[1:] if x.startswith("\t") else x for x in canvas_method(e)]
    if getattr(e, "live", False) and not s.container and e.key != "Canvas":
        g, stmt = live_stub(e)
        L += ["", "// LIVE: runs in Refresh() every refresh interval"] + _if_block(g, [stmt], "")
    if is_list(e):
        L += ["", "// DYNAMIC LIST: its children are exported as a row layout; in your menu class:"]
        L += [x[1:] if x.startswith("\t") else x for x in list_methods(e, base, "MyMenu")]
    tpl = in_template(e)
    if tpl is not None:
        L = [f"// '{e.name}' is part of the row template of '{tpl.name}'.",
             f"// It is created once per row by Add{ident(tpl.name)}Row(); reach it through the returned row:",
             f"//   {base}{ident(tpl.name)}Row row = Add{ident(tpl.name)}Row();",
             f"//   row.{'m_' if s.comp else 'm_w'}{ident(e.name)} ..."]
    for n in d["notes"]:
        if tpl is None:
            L.append("// " + n)
    return "\n".join(L)


def export_menu_class(roots, base="TAG_MyMenu", stem=None, live_ms=250, opts=None):
    opts = opts or {}
    stem = stem or base
    anim = anim_method(roots, opts)
    tip_open, tip_meth, _ = tooltip_parts(roots)
    fade = bool(opts.get("fade_close"))
    speed = float(opts.get("anim_speed") or 4)
    seen, items = set(), []
    for e in walk_main(roots):
        i = ident(e.name)
        if i in seen:
            continue
        seen.add(i)
        d = widget_script_parts(e)
        if d["kind"] in ("event", "raw"):
            items.append((e, d))
    raw = any(d["kind"] == "raw" for _, d in items)
    refresh, extra, on_open = _class_extras(roots, base, stem)
    L = ["// Auto-generated by Reforger UI Designer",
         f"// Register in your overridden Configs/System/chimeraMenus.conf: Name = {base}, Layout = your .layout, Class = {base}UI",
         f"// Open with: GetGame().GetMenuManager().OpenMenu(ChimeraMenuPreset.{base});",
         f"class {base}UI : ChimeraMenuBase",
         "{",
         f"\tprotected ref {base}Widgets m_Widgets;"]
    if raw:
        L.append(f"\tprotected ref {base}ClickHandler m_ClickHandler;")
    if refresh:
        L.append(f"\tprotected const int REFRESH_MS = {int(live_ms)};   // how often Refresh() runs")
    if anim or fade:
        L.append(f"\tprotected const float ANIM_SPEED = {speed:g};   // 1 / seconds ({1 / speed:.2f} s)")
    if fade:
        L.append(f"\tprotected const int CLOSE_DELAY_MS = {int(1000 / speed)};")
    if tip_open:
        L.append("\tprotected TextWidget m_wTooltip;")
    if opts.get("pages"):
        L.append(f"\tprotected ref {base}Pages m_Pages;   // one page visible at a time ({base}Pages.c)")
    L += ["", "\t//------------------------------------------------------------------------------------------------",
          "\toverride void OnMenuOpen()", "\t{", "\t\tsuper.OnMenuOpen();", "",
          f"\t\tm_Widgets = new {base}Widgets();", "\t\tm_Widgets.Init(GetRootWidget());"]
    if opts.get("pages"):
        L += ["", f"\t\tm_Pages = new {base}Pages();", "\t\tm_Pages.Init(GetRootWidget());", "\t\tm_Pages.ShowPage(0);"]
    if raw:
        L.append(f"\t\tm_ClickHandler = new {base}ClickHandler();")
    for e, d in items:
        L.append("")
        stmts = [x.replace(".Insert(Close);", ".Insert(CloseAnimated);") for x in d["stmts"]] if fade else d["stmts"]
        L += _if_block(d["guard"], stmts, "\t\t")
    if on_open:
        L.append("")
        L += on_open
    if tip_open:
        L.append("")
        L += tip_open
    if anim:
        L += ["", "\t\tPlayOpenAnimations();"]
    if refresh:
        L += ["", "\t\tRefresh();", "\t\tGetGame().GetCallqueue().CallLater(Refresh, REFRESH_MS, true);"]
    L += ["\t}", "", "\t//------------------------------------------------------------------------------------------------",
          "\toverride void OnMenuClose()", "\t{"]
    if refresh:
        L.append("\t\tGetGame().GetCallqueue().Remove(Refresh);")
    L += ["\t\tsuper.OnMenuClose();", "\t}"]
    if refresh:
        L += ["", "\t//------------------------------------------------------------------------------------------------",
              "\t// Live values: update everything that changes while the menu is open.",
              "\tprotected void Refresh()", "\t{", "\t\tif (!m_Widgets)", "\t\t\treturn;", ""] + refresh + ["\t}"]
    handlers = [d["handler"] for _, d in items if d["handler"]]
    if handlers:
        L += ["", "\t//------------------------------------------------------------------------------------------------"]
        for h in handlers:
            L += ["\t" + x for x in h] + [""]
        L.pop()
    if anim:
        L += [""] + anim
    if fade:
        L += ["", "\t//------------------------------------------------------------------------------------------------",
              "\t// Fades the whole menu out, then closes it. Use instead of Close().",
              "\tprotected void CloseAnimated()", "\t{", "\t\tWidget root = GetRootWidget();", "\t\tif (root)",
              "\t\t\tAnimateWidget.Opacity(root, 0, ANIM_SPEED);",
              "\t\tGetGame().GetCallqueue().CallLater(Close, CLOSE_DELAY_MS, false);", "\t}"]
    if tip_meth:
        L += [""] + tip_meth
    if extra:
        L += extra
    L.append("}")
    if raw:
        L.append("")
        L += [x.replace("{base}", base) for x in RAW_HANDLER]
    return "\n".join(L) + "\n"


def export_hud_class(roots, base="TAG_MyHud", stem=None, live_ms=250, opts=None):
    opts = opts or {}
    stem = stem or base
    anim = anim_method(roots, opts)
    speed = float(opts.get("anim_speed") or 4)
    refresh, extra, on_open = _class_extras(roots, base, stem)
    if not refresh:
        refresh = ["\t\t// Tick 'Live value' on widgets in the designer to get update lines here, e.g.",
                   "\t\t// m_Widgets.m_wAmmo.SetTextFormat(\"%1 / %2\", ammo, maxAmmo);"]
    L = ["// Auto-generated by Reforger UI Designer",
         "// HUD display (no mouse). Register it on your player character prefab:",
         f"//   SCR_BaseHUDComponent > InfoDisplays > + > {base}Hud, Layout Path = your .layout",
         f"class {base}Hud : SCR_InfoDisplay",
         "{",
         f"\tprotected ref {base}Widgets m_Widgets;",
         "\tprotected float m_fRefreshTimer;",
         f"\tprotected const float REFRESH_SECONDS = {max(0.0, live_ms / 1000.0):g};   // how often Refresh() runs",
         ] + ([f"\tprotected const float ANIM_SPEED = {speed:g};   // 1 / seconds"] if anim else []) + [
         "", "\t//------------------------------------------------------------------------------------------------",
         "\toverride void OnStartDraw(IEntity owner)", "\t{", "\t\tsuper.OnStartDraw(owner);",
         "\t\tif (!m_wRoot)", "\t\t\treturn;", "",
         f"\t\tm_Widgets = new {base}Widgets();", "\t\tm_Widgets.Init(m_wRoot);"]
    if on_open:
        L += [""] + on_open
    if anim:
        L.append("\t\tPlayOpenAnimations();")
    L += ["\t\tRefresh();", "\t}", "", "\t//------------------------------------------------------------------------------------------------",
          "\t// Runs every frame while the HUD is shown; Refresh() only every REFRESH_SECONDS.",
          "\tprivate override event void UpdateValues(IEntity owner, float timeSlice)", "\t{",
          "\t\tm_fRefreshTimer += timeSlice;", "\t\tif (m_fRefreshTimer < REFRESH_SECONDS)", "\t\t\treturn;",
          "", "\t\tm_fRefreshTimer = 0;", "\t\tRefresh();", "\t}", "",
          "\t//------------------------------------------------------------------------------------------------",
          "\tprotected void Refresh()", "\t{", "\t\tif (!m_Widgets)", "\t\t\treturn;", ""] + refresh + ["\t}"]
    if anim:
        L += [""] + anim
    if extra:
        L += extra
    L.append("}")
    return "\n".join(L) + "\n"


# ---- code-built export (CreateWidget instead of a .layout file)
TYPE_IDS = {
    "Frame": "WidgetType.FrameWidgetTypeID", "Panel": "WidgetType.PanelWidgetTypeID",
    "Overlay": "WidgetType.OverlayWidgetTypeID", "VerticalLayout": "WidgetType.VerticalLayoutWidgetTypeID",
    "HorizontalLayout": "WidgetType.HorizontalLayoutWidgetTypeID", "ScrollLayout": "WidgetType.ScrollLayoutWidgetTypeID",
    "SizeLayout": "WidgetType.SizeLayoutWidgetTypeID", "Scale": "WidgetType.ScaleWidgetTypeID",
    "UniformGrid": "WidgetType.UniformGridLayoutWidgetTypeID", "Image": "WidgetType.ImageWidgetTypeID",
    "Text": "WidgetType.TextWidgetTypeID", "RichText": "WidgetType.RichTextWidgetTypeID",
    "Button": "WidgetType.ButtonWidgetTypeID", "Blur": "WidgetType.BlurWidgetTypeID",
    "Canvas": "WidgetType.CanvasWidgetTypeID", "EditBox": "WidgetType.EditBoxWidgetTypeID",
    "MultilineEditBox": "WidgetType.MultilineEditBoxWidgetTypeID", "CheckBox": "WidgetType.CheckBoxWidgetTypeID",
    "ComboBox": "WidgetType.ComboBoxWidgetTypeID", "Slider": "WidgetType.SliderWidgetTypeID",
    "ProgressBar": "WidgetType.ProgressBarWidgetTypeID", "TextListbox": "WidgetType.TextListboxWidgetTypeID",
    "Video": "WidgetType.VideoWidgetTypeID", "RenderTarget": "WidgetType.RenderTargetWidgetTypeID",
    "ItemPreview": "GameWidgetType.ItemPreviewWidgetTypeID", "Map": "GameWidgetType.MapWidgetTypeID",
}
H_ENUM = ["LayoutHorizontalAlign.Left", "LayoutHorizontalAlign.Center", "LayoutHorizontalAlign.Right",
          "LayoutHorizontalAlign.Stretch"]
V_ENUM = ["LayoutVerticalAlign.Top", "LayoutVerticalAlign.Center", "LayoutVerticalAlign.Bottom",
          "LayoutVerticalAlign.Stretch"]


def _color_expr(c):
    if not c:
        return "Color.FromInt(Color.WHITE)"
    r, g, b, a = (max(0, min(255, int(round(float(x) * 255)))) for x in c)
    return f"Color.FromSRGBA({r}, {g}, {b}, {a})"


class _BuildCtx:
    def __init__(self):
        self.n = 0
        self.members = {}   # ident -> (script type, component or None)

    def var(self):
        self.n += 1
        return f"w{self.n}"


def _build_lines(e, parent_var, pkind, prect, rects, ind, ctx, register=True):
    s = e.spec
    v = ctx.var()
    L = [f"{ind}// {e.name} ({s.display})"]
    prefab = s.prefab or getattr(e, "prefab_ref", None)
    if prefab:
        L.append(f'{ind}Widget {v} = ws.CreateWidgets("{prefab}", {parent_var});')
    elif e.key in TYPE_IDS:
        L.append(f"{ind}Widget {v} = ws.CreateWidget({TYPE_IDS[e.key]}, WidgetFlags.VISIBLE, "
                 f"{_color_expr(e.color)}, 0, {parent_var});")
    else:
        L.append(f"{ind}// {s.cls} has no WidgetType ID for CreateWidget: a Frame stands in for it here.")
        L.append(f"{ind}Widget {v} = ws.CreateWidget(WidgetType.FrameWidgetTypeID, WidgetFlags.VISIBLE, "
                 f"Color.FromInt(Color.WHITE), 0, {parent_var});")
    L.append(f"{ind}if ({v})")
    L.append(f"{ind}{{")
    i2 = ind + "\t"
    L.append(f'{i2}{v}.SetName("{script_str(e.name)}");')
    sl = e.slot
    if pkind == "free":
        ax0, ay0, ax1, ay1 = anchor_of(e)
        _, ol, _, orr, alx = _frame_axis(e.x, e.w, ax0, ax1, prect[2])
        _, ot, _, ob, aly = _frame_axis(e.y, e.h, ay0, ay1, prect[3])
        L.append(f"{i2}FrameSlot.SetAnchorMin({v}, {fmt(ax0)}, {fmt(ay0)});")
        L.append(f"{i2}FrameSlot.SetAnchorMax({v}, {fmt(ax1)}, {fmt(ay1)});")
        L.append(f"{i2}FrameSlot.SetOffsets({v}, {fmt(ol)}, {fmt(ot)}, {fmt(orr)}, {fmt(ob)});")
        if alx or aly:
            L.append(f"{i2}FrameSlot.SetAlignment({v}, {fmt(alx)}, {fmt(aly)});")
    elif pkind == "grid":
        L.append(f"{i2}UniformGridSlot.SetRow({v}, {int(sl['row'])});")
        L.append(f"{i2}UniformGridSlot.SetColumn({v}, {int(sl['col'])});")
    elif pkind == "wrap":
        L.append(f"{i2}// wrap layout slot: padding is set in the layout editor")
    else:
        slot_cls = "LayoutSlot" if pkind in ("vertical", "horizontal") else "AlignableSlot"
        L.append(f"{i2}{slot_cls}.SetHorizontalAlign({v}, {H_ENUM[int(sl['h_align'])]});")
        L.append(f"{i2}{slot_cls}.SetVerticalAlign({v}, {V_ENUM[int(sl['v_align'])]});")
        if any(sl["padding"]):
            L.append(f"{i2}{slot_cls}.SetPadding({v}, {', '.join(fmt(x) for x in sl['padding'])});")
        if pkind in ("vertical", "horizontal") and sl["size_mode"] == "Fill":
            L.append(f"{i2}LayoutSlot.SetSizeMode({v}, LayoutSizeMode.Fill);")
            if float(sl["fill_weight"]) != 1:
                L.append(f"{i2}LayoutSlot.SetFillWeight({v}, {fmt(sl['fill_weight'])});")
    if not e.visible:
        L.append(f"{i2}{v}.SetVisible(false);")
    if float(e.opacity) != 1:
        L.append(f"{i2}{v}.SetOpacity({fmt(e.opacity)});")
    if prefab and e.color:
        L.append(f"{i2}{v}.SetColor({_color_expr(e.color)});")
    p = e.props
    if s.cls in ("TextWidgetClass", "RichTextWidgetClass"):
        L.append(f'{i2}TextWidget.Cast({v}).SetText("{script_str(p.get("Text") or "")}");')
        if p.get("Font Size"):
            L.append(f"{i2}TextWidget.Cast({v}).SetExactFontSize({int(p['Font Size'])});")
    if e.key == "Image" and p.get("Texture"):
        L.append(f'{i2}ImageWidget.Cast({v}).LoadImageTexture(0, "{script_str(p["Texture"])}");')
        L.append(f"{i2}ImageWidget.Cast({v}).SetImage(0);")
    if e.key == "SizeLayout":
        if p.get("WidthOverride") is not None:
            L.append(f"{i2}SizeLayoutWidget.Cast({v}).EnableWidthOverride(true);")
            L.append(f"{i2}SizeLayoutWidget.Cast({v}).SetWidthOverride({int(p['WidthOverride'])});")
        if p.get("HeightOverride") is not None:
            L.append(f"{i2}SizeLayoutWidget.Cast({v}).EnableHeightOverride(true);")
            L.append(f"{i2}SizeLayoutWidget.Cast({v}).SetHeightOverride({int(p['HeightOverride'])});")
    if s.comp:
        comp = s.comp[0]
        cv = "c" + v[1:]
        setup = []
        if e.key == "WLibButton":
            setup.append(f'if ({cv}.GetTextWidget()) {cv}.GetTextWidget().SetText("{script_str(p.get("m_sText") or "")}");')
        elif e.key in ("WLibNavButton", "WLibNavButtonSmall"):
            setup += [f'{cv}.SetLabel("{script_str(p.get("m_sLabel") or "")}");',
                      f'{cv}.SetAction("{script_str(p.get("m_sActionName") or "")}");']
        elif e.key == "WLibSlider":
            setup += [f'{cv}.SetSliderSettings({fmt(p.get("m_fMinValue") or 0)}, {fmt(p.get("m_fMaxValue") or 100)}, '
                      f'{fmt(p.get("m_fStep") or 1)}, "{script_str(p.get("m_sFormatText") or "")}");',
                      f'{cv}.SetValue({fmt(p.get("m_fValue") or 0)});']
        elif e.key == "WLibProgressBar":
            setup.append(f'{cv}.SetValue({fmt(p.get("m_fValue") if p.get("m_fValue") is not None else 0)});')
        if e.key in ("WLibCheckbox", "WLibSlider", "WLibSpinBox", "WLibEditBox"):
            setup.append(f'{cv}.SetLabel("{script_str(p.get("m_sLabel") or "")}");')
        if setup:
            L.append(f"{i2}{comp} {cv} = {comp}.Cast({v}.FindHandler({comp}));")
            L += _if_block(cv, setup, i2)
    kept = []                                    # settings imported from a .layout that have no script call here
    for ln in list(getattr(e, "extra_lines", [])) + list(getattr(e, "slot_extra", [])):
        w0 = str(ln).strip().split(" ")[0].split("\n")[0]
        if w0 and w0[0].isalpha() and w0 not in kept:
            kept.append(w0)
    comps = [str(b[0]).split(" ")[0] for b in getattr(e, "comp_extra", []) if b]
    if kept:
        L.append(f"{i2}// Not converted (layout-only settings from the imported file): {', '.join(kept[:8])}"
                 + (" ..." if len(kept) > 8 else ""))
    for cn in comps:
        L.append(f"{i2}// The .layout attached component {cn} here. Attach your own handler in script, e.g.")
        L.append(f"{i2}//   {v}.AddHandler(new {cn}());   (its attribute values from the .layout are not copied)")
    if getattr(e, "child_raw", None):
        L.append(f"{i2}// The .layout also overrode parts inside this prefab; those overrides are not converted.")
    ident_ = ident(e.name)
    if register and ident_ not in ctx.members:
        ctx.members[ident_] = (s.script_type, s.comp[0] if s.comp else None)
        L.append(f"{i2}m_w{ident_} = {s.script_type}.Cast({v});")
        if s.comp:
            L.append(f"{i2}m_{ident_} = {s.comp[0]}.Cast({v}.FindHandler({s.comp[0]}));")
    if e.children and not is_list(e):
        myrect = (0, 0, e.w, e.h) if s.container == "free" else rects[id(e)]
        for c in e.children:
            L += _build_lines(c, v, s.container, myrect, rects, i2, ctx, register)
    elif is_list(e):
        L.append(f"{i2}// '{e.name}' is a dynamic list: add rows with Build{ident_}Row({v})")
    L.append(f"{ind}}}")
    return L


def export_code_built(roots, base="TAG_MyMenu", root_name="Root"):
    rects, _ = compute_layout(roots)
    ctx = _BuildCtx()
    body = []
    for e in roots:
        body += _build_lines(e, "m_wRoot", "free", (0, 0, REF_W, REF_H), rects, "\t\t", ctx)
        body.append("")
    row_methods = []
    for c in list_containers(roots):
        rr = row_root(c)
        rrects, _ = compute_layout([rr])
        rctx = _BuildCtx()
        lines = _build_lines(rr, "parent", c.spec.container, rrects[id(rr)], rrects, "\t\t", rctx, register=False)
        row_methods += ["", "\t//------------------------------------------------------------------------------------------------",
                        f"\t// One row for the dynamic list '{c.name}'. Find its parts with row.FindAnyWidget(\"Name\").",
                        f"\tWidget Build{ident(c.name)}Row(notnull Widget parent)", "\t{",
                        "\t\tWorkspaceWidget ws = GetGame().GetWorkspace();"] + lines + ["\t\treturn w1;", "\t}"]
    L = ["// Auto-generated by Reforger UI Designer",
         "// Builds the whole UI in script with CreateWidget (no .layout file needed).",
         f"//   {base}Built ui = new {base}Built();",
         "//   ui.Build(GetRootWidget());   // inside a menu; in a HUD use m_wRoot; null = straight on the screen",
         "//   ...  ui.Destroy();",
         f"class {base}Built",
         "{",
         "\tWidget m_wRoot;"]
    for i_, (t, comp) in ctx.members.items():
        L.append(f"\t{t} m_w{i_};")
        if comp:
            L.append(f"\t{comp} m_{i_};")
    L += ["", "\t//------------------------------------------------------------------------------------------------",
          "\tWidget Build(Widget parent = null)", "\t{",
          "\t\tWorkspaceWidget ws = GetGame().GetWorkspace();",
          "\t\tm_wRoot = ws.CreateWidget(WidgetType.FrameWidgetTypeID, WidgetFlags.VISIBLE, Color.FromInt(Color.WHITE), 0, parent);",
          "\t\tif (!m_wRoot)", "\t\t\treturn null;", "",
          f'\t\tm_wRoot.SetName("{clean_str(root_name)}");',
          "\t\tFrameSlot.SetAnchorMin(m_wRoot, 0, 0);",
          "\t\tFrameSlot.SetAnchorMax(m_wRoot, 1, 1);",
          "\t\tFrameSlot.SetOffsets(m_wRoot, 0, 0, 0, 0);", ""]
    L += body
    L += ["\t\treturn m_wRoot;", "\t}"] + row_methods + [
          "", "\t//------------------------------------------------------------------------------------------------",
          "\tvoid Destroy()", "\t{", "\t\tif (m_wRoot)", "\t\t\tm_wRoot.RemoveFromHierarchy();", "\t\tm_wRoot = null;", "\t}",
          "}"]
    return "\n".join(L) + "\n"


def export_menu_preset(base="TAG_MyMenu"):
    return f"// Auto-generated by Reforger UI Designer\nmodded enum ChimeraMenuPreset\n{{\n\t{base}\n}}\n"


def export_setup_note(base, layout_name):
    return (f"Setup for {base}\n" + "=" * (10 + len(base)) + "\n\n"
            f"1. Put {layout_name} in your mod's UI/layouts/ folder.\n"
            f"2. Put {base}Widgets.c, {base}UI.c and {base}Preset.c in Scripts/Game/UI/.\n"
            "3. In Workbench's Resource Browser, find Configs/System/chimeraMenus.conf,\n"
            "   right-click > Override in your mod, open your copy and click + to add an entry:\n"
            f"     Name   = {base}\n"
            f"     Layout = {layout_name}\n"
            f"     Class  = {base}UI\n"
            "4. Open the menu from any script:\n"
            f"     GetGame().GetMenuManager().OpenMenu(ChimeraMenuPreset.{base});\n\n"
            "Each button / control already has an On... function in the UI class. Put your logic there.\n"
            "See Help > Widget & Scripting Guide (F1) in the designer for every widget.\n")


# ----------------------------------------------------------------------------
# .layout import
# ----------------------------------------------------------------------------
_HEAD_RE = re.compile(r'^([A-Za-z0-9_]+WidgetClass)(?:\s+"(\{[^"]*\})")?(?:\s*:\s*"([^"]+)")?\s*\{$')
_WORD_ALIGN = {"Left": 0, "Top": 0, "Center": 1, "Right": 2, "Bottom": 2, "Stretch": 3, "Fill": 3}


def _is_open(t):
    return t.endswith("{") and (t == "{" or t[-2] == " ")


def _block_end(lines, i):
    depth = 0
    for j in range(i, len(lines)):
        t = lines[j].strip()
        if _is_open(t):
            depth += 1
        elif t == "}":
            depth -= 1
            if depth == 0:
                return j
    return len(lines) - 1


def _raw_block(lines, i, j):
    """Lines i..j re-based so the first line has no indentation."""
    base = len(lines[i]) - len(lines[i].lstrip(" "))
    return [ln[base:] if len(ln) - len(ln.lstrip(" ")) >= base else ln.lstrip(" ") for ln in lines[i:j + 1]]


def _split_prop(t):
    if t.startswith('"'):
        k = t.index('"', 1)
        return t[1:k], t[k + 1:].strip()
    parts = t.split(None, 1)
    return parts[0], (parts[1] if len(parts) > 1 else "")


def _unq(v):
    v = v.strip()
    return v[1:-1] if len(v) >= 2 and v[0] == '"' and v[-1] == '"' else v


def _nums(v):
    out = []
    for x in v.split():
        try:
            out.append(float(x))
        except ValueError:
            pass
    return out


def _parse_val(p, v):
    if p.kind == "str":
        return _unq(v)
    if p.kind == "bool":
        return _unq(v) in ("1", "true", "True")
    if p.kind in ("int", "override"):
        return int(float(_unq(v)))
    if p.kind == "float":
        return float(_unq(v))
    if p.kind == "color":
        n = _nums(v)
        return col_from_engine(n[:4]) if len(n) >= 4 else None
    return _unq(v)


def _spec_for(cls, prefab):
    if prefab:
        tail = prefab.split("}")[-1].lower()
        guid = prefab.split("}")[0] + "}" if "}" in prefab else ""
        for sp in SPEC_LIST:
            if sp.prefab and sp.cls == cls and (sp.prefab.split("}")[-1].lower() == tail or
                                                (guid and sp.prefab.startswith(guid))):
                return sp.key, True
    for sp in SPEC_LIST:
        if sp.cls == cls and not sp.prefab:
            return sp.key, False
    return "Raw_" + cls, False


def _parse_widget(lines, i, parent, warn):
    m = _HEAD_RE.match(lines[i].strip())
    cls, guid, prefab = m.group(1), m.group(2), m.group(3)
    key, known_prefab = _spec_for(cls, prefab)
    e = El(key, "Widget")
    e.parent = parent
    sp = e.spec
    if guid:
        e.guid = guid
    if prefab and not known_prefab:
        e.prefab_ref = prefab
    # imported values: nothing is written unless the file had it
    e.props = {p.key: (False if p.key == "rb_on" else None) for p in sp.props}
    e.color = [1, 1, 1, 1] if sp.color is not None else None
    e._slotinfo, e._slottype = {}, None
    end = _block_end(lines, i)
    is_instance = bool(sp.prefab or e.prefab_ref)
    j = i + 1
    while j < end:
        t = lines[j].strip()
        if not t:
            j += 1
            continue
        if t.startswith("Name ") and not _is_open(t):
            e.name = _unq(t[5:])
            j += 1
        elif t.startswith("Slot ") and _is_open(t):
            k = _block_end(lines, j)
            parts = t.split()
            e._slottype = parts[1]
            if len(parts) > 2 and parts[2].startswith('"{'):
                e.slot_guid = parts[2].strip('"')
            known = ("Anchor", "PositionX", "PositionY", "OffsetLeft", "OffsetTop", "OffsetRight", "OffsetBottom",
                     "SizeX", "SizeY", "Alignment", "HorizontalAlign", "VerticalAlign", "Padding", "SizeMode",
                     "FillWeight", "Column", "Row")
            n = j + 1
            while n < k:
                st = lines[n].strip()
                if _is_open(st):
                    nb = _block_end(lines, n)
                    e.slot_extra += _raw_block(lines, n, nb)
                    n = nb + 1
                    continue
                if st:
                    sk, sv = _split_prop(st)
                    if sk in known:
                        e._slotinfo[sk] = sv
                    else:
                        e.slot_extra.append(st)
                n += 1
            j = k + 1
        elif t == "components {":
            k = _block_end(lines, j)
            n = j + 1
            while n < k:
                st = lines[n].strip()
                if _is_open(st):
                    nb = _block_end(lines, n)
                    cname = st.split()[0]
                    if sp.comp and cname == sp.comp[0]:
                        cprops = {p.key: p for p in sp.props if p.comp is True}
                        for q in range(n + 1, nb):
                            ct = lines[q].strip()
                            if not ct or _is_open(ct):
                                continue
                            ck, cv = _split_prop(ct)
                            if ck in cprops:
                                e.props[ck] = _parse_val(cprops[ck], cv)
                    else:
                        e.comp_extra.append(_raw_block(lines, n, nb))
                    n = nb + 1
                else:
                    n += 1
            j = k + 1
        elif t == "{":
            k = _block_end(lines, j)
            n = j + 1
            while n < k:
                st = lines[n].strip()
                if _HEAD_RE.match(st):
                    nb = _block_end(lines, n)
                    if is_instance or key.startswith("Raw_"):
                        e.child_raw.append(_raw_block(lines, n, nb))
                    else:
                        c, _ = _parse_widget(lines, n, e, warn)
                        e.children.append(c)
                    n = nb + 1
                else:
                    n += 1
            j = k + 1
        elif _is_open(t):
            k = _block_end(lines, j)
            handled = False
            if t.startswith("FontProperties") and any(p.kind == "font" for p in sp.props):
                for q in range(j, k):
                    ct = lines[q].strip()
                    if ct.startswith("Font "):
                        path = _unq(ct[5:])
                        name = next((n_ for n_, v in FONTS.items() if v == path), None)
                        if name:
                            e.props["Font"] = name
                            handled = True
            if not handled:
                e.extra_lines += _raw_block(lines, j, k)
            j = k + 1
        else:
            pk, pv = _split_prop(t)
            props = {p.key: p for p in sp.props if p.comp is False}
            if pk == "Is Visible":
                e.visible = _unq(pv) not in ("0", "false", "False")
            elif pk == "Opacity":
                e.opacity = float(_unq(pv))
            elif pk == "Color" and len(_nums(pv)) >= 4:
                e.color = col_from_engine(_nums(pv)[:4])
            elif pk in ("AllowWidthOverride", "AllowHeightOverride") and key == "SizeLayout":
                pass
            elif pk in props:
                try:
                    e.props[pk] = _parse_val(props[pk], pv)
                except (ValueError, TypeError):
                    e.extra_lines.append(t)
            else:
                e.extra_lines.append(t)
            j += 1
    if key.startswith("Raw_"):
        warn.append(f"'{e.name}': {cls} isn't in the widget catalog - kept as-is (children and settings preserved).")
    return e, end


def _nearest_anchor(a):
    for name, v in ANCHORS.items():
        if all(abs(x - y) < 1e-4 for x, y in zip(v, a)):
            return name
    return None


def _place_imported(e, pw, ph, pkind, warn):
    si = e._slotinfo
    num = lambda k_, d=0.0: (_nums(si[k_]) or [d])[0] if k_ in si else None
    if pkind == "free":
        a = _nums(si.get("Anchor", "0 0 0 0")) + [0, 0, 0, 0]
        a = a[:4]
        name = _nearest_anchor(a)
        if name:
            e.anchor = name
        else:
            e.anchor, e.anchor_custom = "Custom", a
        al = (_nums(si.get("Alignment", "0 0")) + [0, 0])[:2]
        for axis in (0, 1):
            a0, a1 = a[axis], a[axis + 2]
            P = pw if axis == 0 else ph
            pos = num("PositionX" if axis == 0 else "PositionY")
            size = num("SizeX" if axis == 0 else "SizeY")
            o0 = num("OffsetLeft" if axis == 0 else "OffsetTop")
            o1 = num("OffsetRight" if axis == 0 else "OffsetBottom")
            if abs(a0 - a1) < 1e-6:
                p = pos if pos is not None else (o0 or 0.0)
                sz = size if size is not None else (-(o1 or 0.0) - p if o1 is not None else
                                                    (e.w if axis == 0 else e.h))
                v = a0 * P + p - al[axis] * sz
            else:
                left = o0 if o0 is not None else (pos or 0.0)
                right = o1 if o1 is not None else 0.0
                v = a0 * P + left
                sz = a1 * P - right - v
            if axis == 0:
                e.x, e.w = round(v), max(1, round(sz))
            else:
                e.y, e.h = round(v), max(1, round(sz))
    else:
        for k_, slot_k in (("HorizontalAlign", "h_align"), ("VerticalAlign", "v_align")):
            if k_ in si:
                raw = _unq(si[k_])
                e.slot[slot_k] = _WORD_ALIGN.get(raw, int(float(raw)) if raw.lstrip("-").replace(".", "").isdigit() else 3)
        if "Padding" in si:
            pad = _nums(si["Padding"])
            e.slot["padding"] = (pad + [0, 0, 0, 0])[:4] if len(pad) != 1 else pad * 4
        if "SizeMode" in si:
            e.slot["size_mode"] = "Fill" if "Fill" in si["SizeMode"] else "Auto"
        if "FillWeight" in si:
            e.slot["fill_weight"] = num("FillWeight")
        if "Column" in si:
            e.slot["col"] = int(num("Column"))
        if "Row" in si:
            e.slot["row"] = int(num("Row"))
        if e.key == "SizeLayout":
            if e.props.get("WidthOverride") is not None:
                e.w = int(e.props["WidthOverride"])
            if e.props.get("HeightOverride") is not None:
                e.h = int(e.props["HeightOverride"])
    k = e.spec.container
    for c in e.children:
        _place_imported(c, e.w, e.h, k or "free", warn)
    for attr in ("_slotinfo", "_slottype"):
        if hasattr(e, attr):
            delattr(e, attr)


_SLOT_KEYS_RE = re.compile(r"\b(Anchor|PositionX|PositionY|OffsetLeft|OffsetTop|OffsetRight|OffsetBottom|SizeX|SizeY|"
                           r"Alignment|HorizontalAlign|VerticalAlign|Padding|SizeMode|FillWeight|Column|Row)\b")


def _expand_inline_blocks(lines):
    """Hand-written layouts may put a block on one line: Slot FrameWidgetSlot { Anchor 0 0 1 1 OffsetLeft 0 }.
    Split those into the one-property-per-line form the importer reads."""
    out = []
    for ln in lines:
        m = re.match(r'^(\s*)([^{}"]*(?:"[^"]*"[^{}"]*)*)\{\s*([^{}]*?)\s*\}\s*$', ln)
        if m and m.group(2).strip():
            ind, head, body = m.group(1), m.group(2).rstrip(), m.group(3)
            out.append(f"{ind}{head} {{")
            if body:
                parts = [x.strip() for x in _SLOT_KEYS_RE.sub(lambda mm: "\n" + mm.group(1), body).split("\n")]
                out += [f"{ind} {x}" for x in parts if x]
            out.append(f"{ind}}}")
        else:
            out.append(ln)
    return out


def import_layout(text):
    """Returns (roots, root_name, single_root_slot, warnings)."""
    lines = _expand_inline_blocks(text.replace("\t", " ").splitlines())
    start = next((i for i, ln in enumerate(lines) if _HEAD_RE.match(ln.strip())), None)
    if start is None:
        raise ValueError("No widget found - is this a .layout file?")
    warn = []
    root, _ = _parse_widget(lines, start, None, warn)
    si, st = root._slotinfo, root._slottype
    full = (root.key == "Frame" and not root.prefab_ref and
            _nums(si.get("Anchor", "0 0 0 0"))[:4] == [0, 0, 1, 1])
    if full:
        roots = root.children
        for c in roots:
            c.parent = None
            _place_imported(c, REF_W, REF_H, "free", warn)
        if root.extra_lines or root.comp_extra:
            warn.append("The root frame's own extra settings (e.g. components) are not kept; re-add them in Workbench.")
        return roots, root.name, None, warn
    _place_imported(root, REF_W, REF_H, "free", warn)
    if st and st != "FrameWidgetSlot":
        root.x, root.y = 0, 0
    warn.append(f"Root '{root.name}' is a {root.spec.cls} (not a full-screen frame): it is exported as the file's root again.")
    return [root], "Root", st or "FrameWidgetSlot", warn


# ----------------------------------------------------------------------------
# import a code-built script (CreateWidget / CreateWidgets calls) -> widgets
# ----------------------------------------------------------------------------
_TYPEID_TO_KEY = {v.split(".")[-1]: k for k, v in TYPE_IDS.items()}
_COLOR_NAMES = {"WHITE": [1, 1, 1, 1], "BLACK": [0, 0, 0, 1], "RED": [1, 0, 0, 1], "GREEN": [0, 1, 0, 1],
                "BLUE": [0, 0, 1, 1], "YELLOW": [1, 1, 0, 1], "GRAY": [0.5, 0.5, 0.5, 1], "GREY": [0.5, 0.5, 0.5, 1],
                "ORANGE": [1, 0.5, 0, 1], "GRAY_25": [0.25, 0.25, 0.25, 1], "DARK_GREEN": [0, 0.5, 0, 1]}
_ALIGN_WORD = {"Left": "Left", "Right": "Right", "Center": "Center", "Stretch": "Stretch",
               "Top": "Top", "Bottom": "Bottom"}


def _strip_comments(src):
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _split_statements(src):
    """Split on ; and braces outside strings/parentheses."""
    out, cur, depth, i, n = [], [], 0, 0, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            cur.append(src[i:j + 1])
            i = j + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth = max(0, depth - 1)
        if depth == 0 and c in ";{}":
            t = "".join(cur).strip()
            if t:
                out.append(t)
            cur = []
        else:
            cur.append(c)
        i += 1
    t = "".join(cur).strip()
    if t:
        out.append(t)
    return out


def _call_args(text, open_idx):
    """Arguments of the call whose '(' is at open_idx -> (list of arg strings, index after ')')."""
    args, cur, depth, i = [], [], 0, open_idx
    while i < len(text):
        c = text[i]
        if c == '"':
            j = i + 1
            while j < len(text) and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            cur.append(text[i:j + 1])
            i = j + 1
            continue
        if c in "({[":
            depth += 1
            if depth > 1:
                cur.append(c)
        elif c in ")}]":
            depth -= 1
            if depth == 0:
                a = "".join(cur).strip()
                if a or args:
                    args.append(a)
                return args, i + 1
            cur.append(c)
        elif c == "," and depth == 1:
            args.append("".join(cur).strip())
            cur = []
        else:
            if depth >= 1:
                cur.append(c)
        i += 1
    return args, i


def import_script(text):
    """Rebuild widgets from Enforce Script that creates UI with CreateWidget/CreateWidgets.
    Returns (roots, root_name, warnings). Logic (loops, ifs, computed values) is not run."""
    warn = []
    src = _strip_comments(text)
    consts = dict(re.findall(r'\b(\w+)\s*=\s*("(?:[^"\\]|\\.)*")\s*;', src))
    nums_c = {k: v for k, v in re.findall(r'\b(\w+)\s*=\s*(-?\d+(?:\.\d+)?)\s*;', src)}
    if re.search(r'\b(for|foreach|while)\s*\(', src):
        warn.append("The script has loops. Loops aren't run here: widgets created inside a loop appear once "
                    "(make it a Dynamic list to get a row template).")
    els = {}            # variable -> El
    comps = {}          # component variable -> El
    order = []          # all created elements in order
    tops = []
    anon = [0]
    bad_vals = set()

    def unq(a):
        a = a.strip()
        if a in consts:
            a = consts[a]
        if re.fullmatch(r'"(?:[^"\\]|\\.)*"', a):
            return a[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        if a.startswith('"') or '"' in a:
            bad_vals.add(f"text built at runtime: {a[:40]}")
        return None

    def num(a, ctx=""):
        a = a.strip().rstrip("f")
        a = re.sub(r'\b(\w+)\b', lambda m: nums_c.get(m.group(1), m.group(1)), a)
        if re.fullmatch(r'[\d\.\s\+\-\*/\(\)]+', a or "x"):
            try:
                return float(eval(a, {"__builtins__": {}}, {}))
            except Exception:
                pass
        bad_vals.add(f"{ctx}: {a}" if ctx else a)
        return None

    def color(a):
        """-> designer (sRGB) colour. FromRGBA / FromInt / new Color are linear; FromSRGBA / FromIntSRGB are sRGB."""
        a = a.strip()
        m = re.match(r'(?:Color\.)?From(S?)RGBA\((.*)\)$', a)
        if m:
            v = [num(x) for x in m.group(2).split(",")]
            if len(v) == 4 and None not in v:
                c = [x / 255 for x in v]
                return c if m.group(1) else col_from_engine(c)
        m = re.match(r'Color\.FromInt(SRGB)?\((.*)\)$', a)
        if m:
            inner = m.group(2).strip()
            if inner.startswith("Color."):
                c = list(_COLOR_NAMES.get(inner[6:], [1, 1, 1, 1]))
            else:
                try:
                    iv = int(inner, 0)
                except ValueError:
                    return None
                c = [((iv >> sh) & 255) / 255 for sh in (16, 8, 0, 24)]
            return c if m.group(1) else col_from_engine(c)
        m = re.match(r'new\s+Color\((.*)\)$', a)
        if m:
            v = [num(x) for x in m.group(1).split(",")]
            if len(v) == 4 and None not in v:
                return col_from_engine(v)
        if a.startswith("Color.") and a[6:] in _COLOR_NAMES:
            return col_from_engine(_COLOR_NAMES[a[6:]])
        return None

    def var_of(a):
        a = a.strip()
        m = re.fullmatch(r'\w+\.Cast\((.*)\)', a)
        if m:
            a = m.group(1).strip()
        a = re.sub(r'^this\.', "", a)
        return a

    def new_el(key, var, parent_arg, prefab=None):
        e = El(key, "Widget")
        sp = e.spec
        e.props = {p.key: (False if p.key == "rb_on" else None) for p in sp.props}
        e.color = [1, 1, 1, 1] if sp.color is not None else None
        e._slotinfo = {}
        if prefab:
            e.prefab_ref = prefab
        pv = var_of(parent_arg) if parent_arg else ""
        par = els.get(pv)
        e.parent = par
        (par.children if par else tops).append(e)
        name = re.sub(r'^(m_w|m_|w_?)', "", var) if var else ""
        e.name = name if name and not re.fullmatch(r'\d*', name) else f"Widget{len(order) + 1}"
        e._autoname = True
        order.append(e)
        if var:
            els[var] = e
        return e

    def slot(e):
        return e._slotinfo

    def set_text(e, val, comp=False):
        if val is None:
            return
        if comp or e.key == "WLibButton":
            k = "m_sText" if "m_sText" in e.props else ("m_sLabel" if "m_sLabel" in e.props else None)
        else:
            k = "Text" if "Text" in e.props else None
        if k:
            e.props[k] = val
        else:
            e.extra_lines.append(f'Text "{clean_str(val)}"')

    for st in _split_statements(src):
        prev = None
        while prev != st:
            prev = st
            st = re.sub(r'^\s*(?:else\s+)?if\s*\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)\s*', "", st)
            st = re.sub(r'^\s*else\b\s*', "", st)
        st = re.sub(r'^\s*return\b', "", st).strip()
        if not st:
            continue
        # ---- creation
        m = re.search(r'\.(CreateWidgets?)\s*\(', st)
        if m:
            args, _ = _call_args(st, m.end() - 1)
            lhs = st[:m.start()]
            am = re.match(r'^\s*(?:(?:auto|ref|[\w<>]+)\s+)?([\w\.]+)\s*=', lhs)
            var = re.sub(r'^this\.', "", am.group(1)) if am else ""
            if not var:
                anon[0] += 1
                var = f"__anon{anon[0]}"
            cast = re.search(r'=\s*(\w+)\.Cast\s*\(', lhs + "(")
            cls_hint = cast.group(1) if cast else None
            if m.group(1) == "CreateWidget":
                tid = args[0].split(".")[-1] if args else ""
                key = _TYPEID_TO_KEY.get(tid)
                if key is None:
                    cls = tid.replace("TypeID", "") + "Class" if tid else "FrameWidgetClass"
                    key = _spec_for(cls, None)[0]
                    if key.startswith("Raw_"):
                        warn.append(f"{var}: widget type {tid or '?'} isn't in the catalog; kept as {cls}.")
                e = new_el(key, var, args[4] if len(args) > 4 else "")
                if len(args) > 2:
                    c = color(args[2])
                    if c and e.color is not None and c != [1, 1, 1, 1]:
                        e.color = c
            else:
                path = unq(args[0]) if args else None
                parent_arg = args[1] if len(args) > 1 else ""
                key, known = None, False
                if path:
                    tail = path.split("}")[-1].lower()
                    guid = path.split("}")[0] + "}" if "}" in path else ""
                    for sp in SPEC_LIST:
                        if sp.prefab and (sp.prefab.split("}")[-1].lower() == tail or (guid and sp.prefab.startswith(guid))):
                            key, known = sp.key, True
                            break
                if key:
                    e = new_el(key, var, parent_arg)
                    e._prefab_path = path
                else:
                    e = new_el("Frame", var, parent_arg, prefab=path or "{GUID}UI/layouts/Unknown.layout")
                    e._needs_cls = True
                    if not path:
                        warn.append(f"{var}: CreateWidgets path isn't a plain string; set the prefab in Workbench.")
            if cls_hint:
                e._cls_hint = cls_hint
            continue
        # ---- component handle: c = SCR_X.Cast(v.FindHandler(SCR_X))
        m = re.match(r'^(?:[\w<>]+\s+)?([\w\.]+)\s*=\s*(\w+)\.Cast\(\s*([\w\.]+)\.FindHandler\(', st)
        if m:
            tgt = els.get(var_of(m.group(3)))
            if tgt is not None:
                comps[re.sub(r'^this\.', "", m.group(1))] = tgt
            continue
        # ---- FindAnyWidget alias: x = T.Cast(root.FindAnyWidget("Name"))
        m = re.match(r'^(?:[\w<>]+\s+)?([\w\.]+)\s*=\s*(?:\w+\.Cast\()?\s*[\w\.]+\.FindAnyWidget\(\s*("[^"]*"|\w+)', st)
        if m:
            nm = unq(m.group(2))
            tgt = next((x for x in order if x.name == nm), None)
            if tgt is not None:
                els[re.sub(r'^this\.', "", m.group(1))] = tgt
            continue
        # ---- alias: a = T.Cast(b)  /  a = b
        m = re.match(r'^(?:[\w<>]+\s+)?([\w\.]+)\s*=\s*(?:(\w+)\.Cast\(\s*([\w\.]+)\s*\)|([\w\.]+))$', st)
        if m:
            src_v = var_of(m.group(3) or m.group(4) or "")
            if src_v in els:
                e = els[src_v]
                els[re.sub(r'^this\.', "", m.group(1))] = e
                if m.group(2):
                    e._cls_hint = m.group(2)
                lhs = re.sub(r'^this\.', "", m.group(1))
                if getattr(e, "_autoname", False) and lhs.startswith("m_w"):
                    e.name = lhs[3:]
            elif src_v in comps:
                comps[re.sub(r'^this\.', "", m.group(1))] = comps[src_v]
            continue
        # normalise  T.Cast(v).Method(  ->  v.Method(
        st2 = re.sub(r'\b\w+\.Cast\(\s*([\w\.]+)\s*\)\s*\.', r'\1.', st)
        # ---- static slot calls
        m = re.match(r'^(FrameSlot|LayoutSlot|AlignableSlot|UniformGridSlot|OverlaySlot|ScrollLayoutSlot)\.(\w+)\s*\(', st2)
        if m:
            args, _ = _call_args(st2, m.end() - 1)
            e = els.get(var_of(args[0])) if args else None
            if e is None:
                continue
            fn, si, rest = m.group(2), slot(e), args[1:]
            numeric = fn not in ("SetHorizontalAlign", "SetVerticalAlign", "SetSizeMode")
            v = [num(a, f"{e.name}.{fn}") for a in rest] if numeric else []
            if fn == "SetAnchorMin" and len(v) >= 2 and None not in v[:2]:
                a = (_nums(si.get("Anchor", "0 0 0 0")) + [0] * 4)[:4]
                a[0], a[1] = v[0], v[1]
                si["Anchor"] = " ".join(fmt(x) for x in a)
            elif fn == "SetAnchorMax" and len(v) >= 2 and None not in v[:2]:
                a = (_nums(si.get("Anchor", "0 0 0 0")) + [0] * 4)[:4]
                a[2], a[3] = v[0], v[1]
                si["Anchor"] = " ".join(fmt(x) for x in a)
            elif fn == "SetOffsets" and len(v) >= 4 and None not in v[:4]:
                for k_ in ("PositionX", "PositionY", "SizeX", "SizeY"):
                    si.pop(k_, None)
                si["OffsetLeft"], si["OffsetTop"], si["OffsetRight"], si["OffsetBottom"] = (fmt(x) for x in v[:4])
            elif fn == "SetAlignment" and len(v) >= 2 and None not in v[:2]:
                si["Alignment"] = f"{fmt(v[0])} {fmt(v[1])}"
            elif fn == "SetPos" and len(v) >= 2 and None not in v[:2]:
                si["PositionX"] = si["OffsetLeft"] = fmt(v[0])
                si["PositionY"] = si["OffsetTop"] = fmt(v[1])
            elif fn == "SetSize" and len(v) >= 2 and None not in v[:2]:
                si["SizeX"], si["SizeY"] = fmt(v[0]), fmt(v[1])
                si.pop("OffsetRight", None)
                si.pop("OffsetBottom", None)
                e.w, e.h = max(1, round(v[0])), max(1, round(v[1]))
            elif fn in ("SetHorizontalAlign", "SetVerticalAlign") and rest:
                word = rest[0].split(".")[-1]
                si["HorizontalAlign" if fn == "SetHorizontalAlign" else "VerticalAlign"] = _ALIGN_WORD.get(word, word)
            elif fn == "SetPadding" and v and None not in v:
                si["Padding"] = " ".join(fmt(x) for x in (v * 4 if len(v) == 1 else v)[:4])
            elif fn == "SetSizeMode" and rest:
                si["SizeMode"] = "Fill" if "Fill" in rest[0] else "Auto"
            elif fn == "SetFillWeight" and v and v[0] is not None:
                si["FillWeight"] = fmt(v[0])
            elif fn == "SetRow" and v and v[0] is not None:
                si["Row"] = fmt(v[0])
            elif fn == "SetColumn" and v and v[0] is not None:
                si["Column"] = fmt(v[0])
            continue
        # ---- method calls on a widget or component variable
        m = re.match(r'^([\w\.]+?)\.(?:(GetTextWidget)\(\)\.)?(\w+)\s*\(', st2)
        if not m:
            continue
        vname, viatext, fn = re.sub(r'^this\.', "", m.group(1)), m.group(2), m.group(3)
        args, _ = _call_args(st2, m.end() - 1)
        is_comp = vname in comps
        e = comps.get(vname) or els.get(vname)
        if e is None:
            continue
        p = e.props
        if fn == "SetName" and args and unq(args[0]) is not None:
            e.name = unq(args[0])
            e._autoname = False
        elif fn == "SetText" and args:
            set_text(e, unq(args[0]), comp=is_comp or bool(viatext))
        elif fn == "SetLabel" and args and "m_sLabel" in p:
            p["m_sLabel"] = unq(args[0])
            if "m_bUseLabel" in p and p["m_sLabel"]:
                p["m_bUseLabel"] = True
        elif fn == "SetAction" and args and "m_sActionName" in p:
            p["m_sActionName"] = unq(args[0])
        elif fn == "SetExactFontSize" and args:
            n = num(args[0], f"{e.name}.{fn}")
            if n is not None and "Font Size" in p:
                p["Font Size"] = int(n)
        elif fn == "SetVisible" and args:
            e.visible = args[0].strip() not in ("false", "0")
        elif fn == "SetOpacity" and args:
            n = num(args[0], f"{e.name}.{fn}")
            if n is not None:
                e.opacity = max(0.0, min(1.0, n))
        elif fn == "SetColor" and args:
            c = color(args[0])
            if c:
                e.color = c
        elif fn == "LoadImageTexture" and len(args) > 1 and unq(args[1]) and "Texture" in p:
            p["Texture"] = unq(args[1])
        elif fn == "LoadImageFromSet" and len(args) > 2 and "Texture" in p:
            p["Texture"], p["Image"] = unq(args[1]), unq(args[2])
        elif fn in ("SetWidthOverride", "SetHeightOverride") and args and e.key == "SizeLayout":
            n = num(args[0], f"{e.name}.{fn}")
            if n is not None:
                p["WidthOverride" if fn == "SetWidthOverride" else "HeightOverride"] = int(n)
        elif fn == "SetSliderSettings" and len(args) >= 3 and "m_fMinValue" in p:
            for k_, a in zip(("m_fMinValue", "m_fMaxValue", "m_fStep"), args[:3]):
                n = num(a, f"{e.name}.{fn}")
                if n is not None:
                    p[k_] = n
            if len(args) > 3 and unq(args[3]) is not None:
                p["m_sFormatText"] = unq(args[3])
        elif fn == "SetValue" and args and "m_fValue" in p:
            n = num(args[0], f"{e.name}.{fn}")
            if n is not None:
                p["m_fValue"] = n

    # widget classes for unknown prefabs, from Cast hints
    for e in order:
        h = getattr(e, "_cls_hint", None)
        if h and h.endswith("Widget") and getattr(e, "_prefab_path", None) and e.spec.cls != h + "Class":
            key, known = _spec_for(h + "Class", e._prefab_path)       # e.g. a text prefab used as RichText
            if not key.startswith("Raw_"):
                old = {k_: v_ for k_, v_ in e.props.items() if v_ not in (None, False)}
                e.key = key
                e.props = {p.key: (False if p.key == "rb_on" else None) for p in e.spec.props}
                e.props.update({k_: v_ for k_, v_ in old.items() if k_ in e.props})
                if not known:
                    e.prefab_ref = e._prefab_path
        if getattr(e, "_needs_cls", False):
            if h and h.endswith("Widget"):
                key = _spec_for(h + "Class", None)[0]
                kids, par = e.children, e.parent
                e.key = key
                e.props = {p.key: (False if p.key == "rb_on" else None) for p in e.spec.props}
            else:
                warn.append(f"{e.name}: created from {e.prefab_ref}; its widget class is unknown, so it is written as a "
                            "Frame. Fix the class name in the .layout if Workbench complains.")
        for a in ("_cls_hint", "_needs_cls", "_autoname", "_prefab_path"):
            if hasattr(e, a):
                delattr(e, a)
    if bad_vals:
        warn.append("Values worked out at runtime were skipped (set them by hand): " +
                    ", ".join(sorted(bad_vals)[:8]) + (" ..." if len(bad_vals) > 8 else ""))
    if not order:
        raise ValueError("No CreateWidget / CreateWidgets calls found in this script.")
    root_name = "Root"
    if len(tops) == 1 and tops[0].key == "Frame" and not tops[0].prefab_ref:
        si = tops[0]._slotinfo
        a = _nums(si.get("Anchor", "0 0 0 0"))[:4]
        offs = [abs(float(si.get(k_, 0) or 0)) for k_ in ("OffsetLeft", "OffsetTop", "OffsetRight", "OffsetBottom")]
        if a == [0, 0, 1, 1] and max(offs) < 0.5:
            root_name = tops[0].name
            tops = tops[0].children
            for c in tops:
                c.parent = None
    for e in tops:
        _place_imported(e, REF_W, REF_H, "free", warn)
    return tops, root_name, warn


# ----------------------------------------------------------------------------
# Script UI runner: runs the UI-building part of an Enforce Script class (its own helper
# methods, loops, ifs, colours, prefab layouts) with sample data, and records every widget
# it creates. For script-built menus/HUDs that don't use a .layout for their content.
# ----------------------------------------------------------------------------
_TOK_RE = re.compile(r'''
    (?P<ws>\s+)
  | (?P<num>0[xX][0-9a-fA-F]+|\d+\.\d*(?:[eE][-+]?\d+)?f?|\.\d+f?|\d+(?:[eE][-+]?\d+)?f?)
  | (?P<str>"(?:[^"\\]|\\.)*")
  | (?P<chr>'(?:[^'\\]|\\.)*')
  | (?P<id>[A-Za-z_]\w*)
  | (?P<op>\+\+|--|\+=|-=|\*=|/=|%=|\|=|&=|==|!=|<=|>=|&&|\|\||::|<<|[-+*/%<>=!&|^~?:;,.(){}\[\]#@])
''', re.X)

_MODIFIERS = {"protected", "private", "public", "static", "const", "override", "event", "proto", "external",
              "native", "volatile", "ref", "autoptr", "notnull", "owned", "sealed", "local", "reference", "func"}
_PARAM_MODS = {"out", "inout", "notnull", "const", "ref", "autoptr", "owned"}


class _ScriptSyntax(Exception):
    pass


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Return(Exception):
    def __init__(self, v):
        self.v = v


class _Budget(Exception):
    pass


def _tokenize(src):
    out, i = [], 0
    while i < len(src):
        m = _TOK_RE.match(src, i)
        if not m:
            i += 1                      # skip unknown characters
            continue
        i = m.end()
        k = m.lastgroup
        if k == "ws":
            continue
        out.append((k, m.group(k)))
    out.append(("eof", ""))
    return out


class _P:
    """Recursive-descent parser for the Enforce Script subset used to build UI."""

    def __init__(self, toks, pos=0):
        self.t, self.i = toks, pos

    def peek(self, o=0):
        return self.t[min(self.i + o, len(self.t) - 1)]

    def at(self, v, o=0):
        k, s = self.peek(o)
        return s == v and k in ("op", "id")

    def next(self):
        tok = self.t[self.i]
        self.i = min(self.i + 1, len(self.t) - 1)
        return tok

    def expect(self, v):
        k, s = self.next()
        if s != v:
            raise _ScriptSyntax(f"expected '{v}' but found '{s}'")
        return s

    def ident(self):
        k, s = self.next()
        if k != "id":
            raise _ScriptSyntax(f"expected a name but found '{s}'")
        return s

    # ---- types
    def try_type(self):
        """Parse a type at the current position; returns the type name or None (position restored)."""
        start = self.i
        try:
            while self.peek()[0] == "id" and self.peek()[1] in _MODIFIERS | _PARAM_MODS:
                self.next()
            if self.peek()[0] != "id":
                raise _ScriptSyntax("no type")
            name = self.next()[1]
            if self.at("<"):
                depth = 0
                while True:
                    k, s = self.next()
                    if s == "<":
                        depth += 1
                    elif s == ">":
                        depth -= 1
                        if depth == 0:
                            break
                    elif s == ">>":
                        depth -= 2
                        if depth <= 0:
                            break
                    elif k == "eof" or s in (";", "(", ")", "{", "}", "=", "+", "-"):
                        raise _ScriptSyntax("bad generic")
            while self.at("[") and self.at("]", 1):
                self.next(); self.next()
            return name
        except _ScriptSyntax:
            self.i = start
            return None

    # ---- statements
    def block(self):
        self.expect("{")
        out = []
        while not self.at("}"):
            if self.peek()[0] == "eof":
                raise _ScriptSyntax("missing }")
            out.append(self.stmt())
        self.next()
        return ("block", out)

    def stmt(self):
        k, s = self.peek()
        if s == "{" and k == "op":
            return self.block()
        if s == ";" and k == "op":
            self.next()
            return ("block", [])
        if k == "id":
            if s == "if":
                self.next(); self.expect("(")
                c = self.expr(); self.expect(")")
                a = self.stmt()
                b = None
                if self.at("else"):
                    self.next()
                    b = self.stmt()
                return ("if", c, a, b)
            if s == "while":
                self.next(); self.expect("(")
                c = self.expr(); self.expect(")")
                return ("while", c, self.stmt())
            if s == "do":
                self.next()
                body = self.stmt()
                self.expect("while"); self.expect("(")
                c = self.expr(); self.expect(")"); self.expect(";")
                return ("dowhile", c, body)
            if s == "for":
                self.next(); self.expect("(")
                init = None if self.at(";") else self.simple()
                self.expect(";")
                cond = None if self.at(";") else self.expr()
                self.expect(";")
                steps = []
                while not self.at(")"):
                    steps.append(self.expr())
                    if self.at(","):
                        self.next()
                self.expect(")")
                return ("for", init, cond, steps, self.stmt())
            if s == "foreach":
                self.next(); self.expect("(")
                vars_ = []
                while True:
                    t = self.try_type()
                    nm = self.ident()
                    vars_.append((t, nm))
                    if self.at(","):
                        self.next()
                        continue
                    break
                self.expect(":")
                coll = self.expr(); self.expect(")")
                return ("foreach", vars_, coll, self.stmt())
            if s == "switch":
                self.next(); self.expect("(")
                v = self.expr(); self.expect(")"); self.expect("{")
                cases = []                     # (value expr or None for default, [stmts])
                while not self.at("}"):
                    if self.at("case"):
                        self.next()
                        ce = self.expr()
                        self.expect(":")
                        cases.append((ce, []))
                    elif self.at("default"):
                        self.next(); self.expect(":")
                        cases.append((None, []))
                    else:
                        if not cases:
                            raise _ScriptSyntax("statement before case")
                        cases[-1][1].append(self.stmt())
                self.next()
                return ("switch", v, cases)
            if s == "return":
                self.next()
                v = None if self.at(";") else self.expr()
                self.expect(";")
                return ("return", v)
            if s == "break":
                self.next(); self.expect(";")
                return ("break",)
            if s == "continue":
                self.next(); self.expect(";")
                return ("continue",)
            if s in ("delete", "thread"):
                self.next()
        st = self.simple()
        self.expect(";")
        return st

    def simple(self):
        """Declaration or expression statement (no trailing ';')."""
        start = self.i
        t = self.try_type()
        if t is not None and self.peek()[0] == "id" and (self.peek(1)[1] in ("=", ";", ",", ")", ":")
                                                          or (self.peek(1)[1] == "[" and self.peek(2)[1] == "]")):
            decls = []
            while True:
                nm = self.ident()
                if self.at("[") and self.at("]", 1):
                    self.next(); self.next()
                init = None
                if self.at("="):
                    self.next()
                    init = self.expr()
                decls.append((nm, init))
                if self.at(","):
                    self.next()
                    continue
                break
            return ("decl", t, decls)
        self.i = start
        return ("expr", self.expr())

    # ---- expressions (precedence climbing)
    _BIN = [("||",), ("&&",), ("|",), ("^",), ("&",), ("==", "!="), ("<", ">", "<=", ">="), ("<<", ">>"),
            ("+", "-"), ("*", "/", "%")]

    def expr(self):
        lhs = self.binary(0)
        if self.peek()[0] == "op" and self.peek()[1] in ("=", "+=", "-=", "*=", "/=", "%=", "|=", "&="):
            op = self.next()[1]
            rhs = self.expr()
            return ("assign", op, lhs, rhs)
        if self.at("?"):
            self.next()
            a = self.expr(); self.expect(":")
            b = self.expr()
            return ("cond", lhs, a, b)
        return lhs

    def binary(self, lvl):
        if lvl >= len(self._BIN):
            return self.unary()
        lhs = self.binary(lvl + 1)
        while self.peek()[0] == "op" and self.peek()[1] in self._BIN[lvl]:
            op = self.next()[1]
            rhs = self.binary(lvl + 1)
            lhs = ("bin", op, lhs, rhs)
        return lhs

    def unary(self):
        k, s = self.peek()
        if k == "op" and s in ("!", "-", "+", "~"):
            self.next()
            return ("un", s, self.unary())
        if k == "op" and s in ("++", "--"):
            self.next()
            return ("incdec", s, self.unary(), True)
        return self.postfix(self.primary())

    def postfix(self, e):
        while True:
            if self.at("."):
                self.next()
                e = ("member", e, self.ident())
            elif self.at("("):
                self.next()
                args = []
                while not self.at(")"):
                    args.append(self.expr())
                    if self.at(","):
                        self.next()
                self.next()
                e = ("call", e, args)
            elif self.at("["):
                self.next()
                ix = self.expr(); self.expect("]")
                e = ("index", e, ix)
            elif self.peek()[0] == "op" and self.peek()[1] in ("++", "--"):
                e = ("incdec", self.next()[1], e, False)
            else:
                return e

    def primary(self):
        k, s = self.next()
        if k == "num":
            t = s.rstrip("fF")
            if t.lower().startswith("0x"):
                return ("lit", int(t, 16))
            return ("lit", float(t) if any(c in t for c in ".eE") else int(t))
        if k == "str":
            return ("lit", bytes(s[1:-1], "utf-8").decode("unicode_escape", errors="replace")
                    if "\\" in s else s[1:-1])
        if k == "chr":
            return ("lit", s[1:-1])
        if k == "id":
            if s == "true":
                return ("lit", True)
            if s == "false":
                return ("lit", False)
            if s in ("null", "NULL"):
                return ("lit", None)
            if s == "new":
                t = self.try_type() or self.ident()
                args = []
                if self.at("("):
                    self.next()
                    while not self.at(")"):
                        args.append(self.expr())
                        if self.at(","):
                            self.next()
                    self.next()
                return ("new", t, args)
            if s == "this":
                return ("this",)
            if s == "super":
                return ("super",)
            # generic static e.g. array<string>.Cast(...) is rare; treat Name<...> as a type name
            if self.at("<"):
                save = self.i
                self.i -= 1
                t = self.try_type()
                if t is not None and (self.at("(") or self.at(".")):
                    return ("id", t)
                self.i = save
            return ("id", s)
        if k == "op" and s == "(":
            # cast like (int)x is not Enforce syntax; just a parenthesised expression
            e = self.expr(); self.expect(")")
            return e
        if k == "op" and s == "{":
            items = []
            while not self.at("}"):
                items.append(self.expr())
                if self.at(","):
                    self.next()
            self.next()
            return ("list", items)
        raise _ScriptSyntax(f"unexpected '{s}'")


def _parse_classes(src):
    """-> {class name: {"base", "fields": [(type, name, init expr)], "methods": {name: [(params, body)]}}}."""
    toks = _tokenize(_strip_comments(src))
    classes, i, n = {}, 0, len(toks)

    def skip_braces(j):
        depth = 0
        while j < n:
            s = toks[j][1]
            if toks[j][0] == "op" and s == "{":
                depth += 1
            elif toks[j][0] == "op" and s == "}":
                depth -= 1
                if depth == 0:
                    return j + 1
            j += 1
        return j

    while i < n and toks[i][0] != "eof":
        k, s = toks[i]
        if k == "id" and s == "class" and toks[i + 1][0] == "id":
            name = toks[i + 1][1]
            j = i + 2
            base = None
            if toks[j][1] in (":", "extends"):
                base = toks[j + 1][1]
                j += 2
            while j < n and toks[j][1] != "{" and toks[j][1] != ";":
                j += 1
            if toks[j][1] == ";":
                i = j + 1
                continue
            end = skip_braces(j)
            cls = classes.setdefault(name, {"base": base, "fields": [], "methods": {}, "bad": {}})
            _parse_members(toks, j + 1, end - 1, name, cls)
            i = end
        elif k == "id" and s in ("enum",):
            j = i
            while j < n and toks[j][1] != "{":
                j += 1
            i = skip_braces(j)
        else:
            i += 1
    return classes


def _parse_members(toks, a, b, cname, cls):
    i = a
    while i < b:
        if toks[i][1] in ("[",):                      # attributes like [Attribute(...)]
            depth = 0
            while i < b:
                if toks[i][1] == "[":
                    depth += 1
                elif toks[i][1] == "]":
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
            continue
        if toks[i][1] == ";":
            i += 1
            continue
        p = _P(toks, i)
        start = i
        try:
            ctor = toks[i][0] == "id" and toks[i][1] == cname and toks[i + 1][1] == "("
            if ctor:
                t, mname = "void", p.ident()
            else:
                if p.at("~") or (p.peek()[1] == "void" and p.peek(1)[1] == "~"):
                    raise _ScriptSyntax("destructor")
                t = p.try_type()
                if t is None:
                    raise _ScriptSyntax("member")
                if p.at("~"):
                    raise _ScriptSyntax("destructor")
                mname = p.ident()
            if p.at("("):
                p.next()
                params = []
                while not p.at(")"):
                    mods = set()
                    while p.peek()[0] == "id" and p.peek()[1] in _PARAM_MODS and p.peek(1)[0] == "id":
                        mods.add(p.next()[1])
                    pt = p.try_type()
                    pn = p.ident()
                    if p.at("[") and p.at("]", 1):
                        p.next(); p.next()
                    dflt = None
                    if p.at("="):
                        p.next()
                        dflt = p.expr()
                    params.append((pt, pn, dflt, "out" in mods or "inout" in mods))
                    if p.at(","):
                        p.next()
                p.next()
                if p.at(";"):
                    i = p.i + 1                     # declaration only (proto)
                    continue
                body_start = p.i
                try:
                    body = p.block()
                    cls["methods"].setdefault(mname, []).append((params, body))
                    i = p.i
                except _ScriptSyntax as ex:
                    cls["bad"][mname] = str(ex)
                    i = _skip_block(toks, body_start, b)
            else:
                while True:
                    init = None
                    if p.at("="):
                        p.next()
                        init = p.expr()
                    cls["fields"].append((t, mname, init))
                    if p.at(","):
                        p.next()
                        mname = p.ident()
                        continue
                    break
                p.expect(";")
                i = p.i
        except _ScriptSyntax:
            # skip to the end of this member
            j = start
            while j < b and toks[j][1] not in (";", "{"):
                j += 1
            i = _skip_block(toks, j, b) if j < b and toks[j][1] == "{" else j + 1


def _skip_block(toks, j, b):
    depth = 0
    while j < b + 1 and j < len(toks):
        s = toks[j][1]
        if s == "{":
            depth += 1
        elif s == "}":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return j


def _clean_seg(s_):
    s_ = s_.replace("()", "").replace("[i]", "")
    s_ = re.sub(r"^m_[a-z]?(?=[A-Z])", "", s_)
    s_ = re.sub(r"^m_", "", s_)
    s_ = re.sub(r"^Get(?=[A-Z])", "", s_)
    return s_


class _Mock:
    """A value the script gets from game data we don't have. Shown as {path} in texts.
    seed varies the sample data (e.g. which slots are taken) so the preview isn't all one state."""
    __slots__ = ("path", "seed", "kind")
    _SKIP = {"Get", "Instance", "GetInstance", "Cast", "Substring", "ToUpper", "ToLower", "Trim", "ToString"}

    def __init__(self, path, seed=None, kind="call"):
        self.path, self.seed, self.kind = path, (seed if seed is not None else len(path)), kind

    @property
    def last(self):
        return self.path.split(".")[-1].replace("()", "").replace("[i]", "")

    def __str__(self):
        segs = [x for x in self.path.split(".") if x.replace("()", "") not in self._SKIP
                and not re.match(r"^[A-Z]{1,4}_[A-Z]", x)]
        segs = [_clean_seg(x) for x in segs if _clean_seg(x)]
        return "{" + ".".join(segs[-2:]) + "}" if segs else "{data}"


class _Static:
    """An unresolved name such as WidgetType.ImageWidgetTypeID or WidgetFlags.VISIBLE."""
    __slots__ = ("name",)

    def __init__(self, name):
        self.name = name

    def __str__(self):
        return self.name


class _Col:
    __slots__ = ("r", "g", "b", "a")          # linear, like the engine

    def __init__(self, r=0.0, g=0.0, b=0.0, a=0.0):
        self.r, self.g, self.b, self.a = float(r), float(g), float(b), float(a)

    def srgb(self):
        return [round(x, 6) for x in col_from_engine([self.r, self.g, self.b, self.a])]


class _Obj:
    def __init__(self, cname, fields=None):
        self.cname, self.f = cname, (fields or {})


class _Special:
    def __init__(self, kind):
        self.kind = kind


def _num_str(v):
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        return fmt(round(v, 4))
    return str(v)


class ScriptUIRunner:
    MAX_STEPS = 3_000_000
    MAX_WIDGETS = 8000

    def __init__(self, src, class_name=None, sample=4, overrides=None, resolve=None, base_layout=None):
        self.classes = _parse_classes(src)
        if not self.classes:
            raise ValueError("No class found in this script.")
        self.cname = class_name or self.pick_class()
        if self.cname not in self.classes:
            raise ValueError(f"Class {self.cname} not found.")
        self.sample = max(1, int(sample))
        self.overrides = overrides or {}
        self.resolve = resolve or (lambda path: None)        # resource path -> .layout text or None
        self.warn, self._warned = [], set()
        self.steps = 0
        self.created = []           # elements created by the script, in order
        self.groups = []            # stack of (method name, group El or None, parent El it belongs in)
        self.calls = []             # user-method call stack (names)
        self.gcount = {}
        self.base = base_layout

    # ---------------------------------------------------------------- setup
    def pick_class(self):
        for want in ("ChimeraMenuBase", "MenuBase", "MenuRootBase", "SCR_InfoDisplay", "SCR_InfoDisplayExtended",
                     "DialogUI", "SCR_ScriptedWidgetComponent", "ScriptedWidgetComponent"):
            for n, c in self.classes.items():
                if c["base"] == want:
                    return n
        best = max(self.classes, key=lambda n: sum(len(v) for v in self.classes[n]["methods"].values()))
        return best

    def entry_candidates(self):
        ms = self.all_methods(self.cname)
        order = ["OnMenuOpen", "OnStartDraw", "HandlerAttached", "Build", "Rebuild", "Init", "Create"]
        return [m for m in order if m in ms] + sorted(m for m in ms if m not in order)

    def all_methods(self, cname):
        out, seen = {}, set()
        while cname in self.classes and cname not in seen:
            seen.add(cname)
            for k, v in self.classes[cname]["methods"].items():
                out.setdefault(k, v)
            cname = self.classes[cname]["base"]
        return out

    def find_method(self, cname, name, nargs):
        seen = set()
        while cname in self.classes and cname not in seen:
            seen.add(cname)
            cands = self.classes[cname]["methods"].get(name)
            if cands:
                for params, body in cands:
                    req = sum(1 for p in params if p[2] is None)
                    if req <= nargs <= len(params):
                        return params, body
                return cands[0]
            if name in self.classes[cname]["bad"]:
                self.note(f"Couldn't read method {name}() ({self.classes[cname]['bad'][name]}); it was skipped.")
                return None
            cname = self.classes[cname]["base"]
        return None

    def new_obj(self, cname, args):
        obj = _Obj(cname)
        chain, c, seen = [], cname, set()
        while c in self.classes and c not in seen:
            seen.add(c)
            chain.append(c)
            c = self.classes[c]["base"]
        for c in reversed(chain):
            for t, n, init in self.classes[c]["fields"]:
                obj.f[n] = self.default_for(t) if init is None else self.coerce(t, self.safe_eval(init, obj, {}))
        if cname in self.classes and self.find_method(cname, cname, len(args)):
            self.call_user(obj, cname, args, [None] * len(args))
        return obj

    def safe_eval(self, e, obj, scope):
        try:
            return self.ev(e, [scope], obj)
        except (_Break, _Continue, _Return, _Budget):
            raise
        except Exception:
            return None

    @staticmethod
    def default_for(t):
        if t in ("int", "float"):
            return 0
        if t == "bool":
            return False
        if t in ("string", "ResourceName", "LocalizedString"):
            return ""
        if t == "vector":
            return [0.0, 0.0, 0.0]
        return None

    @staticmethod
    def coerce(t, v):
        if isinstance(v, (_Mock, _Static)) or v is None:
            return v
        try:
            if t == "int" and isinstance(v, (int, float)):
                return int(v)
            if t == "float" and isinstance(v, (int, float)) and not isinstance(v, bool):
                return float(v)
            if t == "bool" and isinstance(v, (int, float)):
                return bool(v)
            if t in ("string", "ResourceName") and isinstance(v, (int, float)) and not isinstance(v, bool):
                return _num_str(v)
        except Exception:
            pass
        return v

    def note(self, msg):
        if msg not in self._warned:
            self._warned.add(msg)
            self.warn.append(msg)

    def tick(self):
        self.steps += 1
        if self.steps > self.MAX_STEPS:
            raise _Budget("The script ran too long (an endless loop over sample data?). Stopped.")

    # ---------------------------------------------------------------- run
    def run(self, entry=None):
        self.root = El("Frame", "Root")
        self.root.x, self.root.y, self.root.w, self.root.h = 0, 0, REF_W, REF_H
        self.root_name = "Root"
        if self.base:
            try:
                roots, rname, single, _ = import_layout(self.base)
                if single is None:
                    self.root_name = rname
                    for r_ in roots:
                        r_.parent = self.root
                        self.root.children.append(r_)
            except Exception as ex:
                self.note(f"Couldn't read the menu's own .layout ({ex}).")
        self.me = self.new_obj(self.cname, [])
        for k, v in self.overrides.items():
            self.me.f[k] = v
        for fld in ("m_wRoot", "m_wRootWidget", "m_wLayoutRoot"):
            if fld in self.me.f:
                self.me.f[fld] = self.root
        entry = entry or (self.entry_candidates() or [None])[0]
        if entry is None:
            raise ValueError("This class has no methods to run.")
        found = self.find_method(self.cname, entry, 0) or self.find_method(self.cname, entry, 1)
        if not found:
            raise ValueError(f"Method {entry}() not found in {self.cname}.")
        params, _ = found
        args = []
        for pt, pn, dflt, out in params:
            if pt in ("Widget", "FrameWidget") or pn in ("w", "root", "parent"):
                args.append(self.root)
            elif dflt is None:
                args.append(_Mock(pn))
        try:
            self.call_user(self.me, entry, args, [None] * len(args))
        except _Budget as ex:
            self.note(str(ex))
        self.finish()
        roots = list(self.root.children)
        for r_ in roots:
            r_.parent = None
        return roots, self.root_name

    def call_user(self, obj, name, args, arg_exprs, scopes_caller=None, obj_caller=None):
        found = self.find_method(obj.cname if isinstance(obj, _Obj) else self.cname, name, len(args))
        if not found:
            return _Mock(name + "()")
        params, body = found
        scope = {}
        for idx, (pt, pn, dflt, out) in enumerate(params):
            if idx < len(args):
                v = args[idx]
            elif dflt is not None:
                v = self.safe_eval(dflt, obj, {})
            else:
                v = self.default_for(pt)
            scope[pn] = self.coerce(pt, v)
        self.calls.append(name)
        grouped = name.startswith("Draw") and obj is self.me
        if grouped:
            self.groups.append([name, None, None])
        try:
            self.exec(body, [scope], obj)
            ret = None
        except _Return as r_:
            ret = r_.v
        except (_Budget,):
            raise
        except (_Break, _Continue):
            ret = None
        except RecursionError:
            self.note(f"{name}() calls itself too deeply; stopped there.")
            ret = None
        except Exception as ex:
            self.note(f"Stopped inside {name}(): {type(ex).__name__} {ex}".strip())
            ret = None
        finally:
            if grouped:
                self.groups.pop()
            self.calls.pop()
        # out / inout parameters back to the caller's variables
        if scopes_caller is not None:
            for idx, (pt, pn, dflt, out) in enumerate(params):
                if out and idx < len(arg_exprs) and arg_exprs[idx] is not None:
                    try:
                        self.assign(arg_exprs[idx], scope.get(pn), scopes_caller, obj_caller)
                    except Exception:
                        pass
        return ret

    # ---------------------------------------------------------------- statements
    def exec(self, st, scopes, obj):
        self.tick()
        k = st[0]
        if k == "block":
            scopes.append({})
            try:
                for s_ in st[1]:
                    self.exec(s_, scopes, obj)
            finally:
                scopes.pop()
        elif k == "expr":
            self.ev(st[1], scopes, obj)
        elif k == "decl":
            t = st[1]
            for nm, init in st[2]:
                v = self.default_for(t) if init is None else self.ev(init, scopes, obj)
                if isinstance(v, _Mock) and v.path.endswith("[i]"):
                    v = _Mock(nm, v.seed, "item")
                scopes[-1][nm] = self.coerce(t, v)
        elif k == "if":
            if self.truth(self.ev(st[1], scopes, obj)):
                self.exec(st[2], scopes, obj)
            elif st[3] is not None:
                self.exec(st[3], scopes, obj)
        elif k == "while":
            n = 0
            while self.truth(self.ev(st[1], scopes, obj), loop=True):
                n += 1
                if n > 10000:
                    break
                try:
                    self.exec(st[2], scopes, obj)
                except _Break:
                    break
                except _Continue:
                    continue
        elif k == "dowhile":
            n = 0
            while True:
                n += 1
                try:
                    self.exec(st[2], scopes, obj)
                except _Break:
                    break
                except _Continue:
                    pass
                if n > 10000 or not self.truth(self.ev(st[1], scopes, obj), loop=True):
                    break
        elif k == "for":
            scopes.append({})
            try:
                if st[1] is not None:
                    self.exec(st[1], scopes, obj)
                n = 0
                while st[2] is None or self.truth(self.ev(st[2], scopes, obj), loop=True):
                    n += 1
                    if n > 10000:
                        break
                    try:
                        self.exec(st[4], scopes, obj)
                    except _Break:
                        break
                    except _Continue:
                        pass
                    for s_ in st[3]:
                        self.ev(s_, scopes, obj)
            finally:
                scopes.pop()
        elif k == "foreach":
            coll = self.ev(st[2], scopes, obj)
            vars_ = st[1]
            for key, val in self.iterate(coll, vars_[-1][1]):
                scope = {}
                if len(vars_) == 1:
                    scope[vars_[0][1]] = val
                else:
                    scope[vars_[0][1]] = key
                    scope[vars_[1][1]] = val
                scopes.append(scope)
                try:
                    self.exec(st[3], scopes, obj)
                except _Break:
                    scopes.pop()
                    break
                except _Continue:
                    pass
                scopes.pop()
        elif k == "switch":
            v = self.ev(st[1], scopes, obj)
            hit = None
            for idx, (ce, body) in enumerate(st[2]):
                if ce is not None and not isinstance(v, _Mock) and self.ev(ce, scopes, obj) == v:
                    hit = idx
                    break
            if hit is None:
                hit = next((idx for idx, (ce, _) in enumerate(st[2]) if ce is None), None)
            if hit is not None:
                try:
                    for ce, body in st[2][hit:]:
                        for s_ in body:
                            self.exec(s_, scopes, obj)
                except _Break:
                    pass
        elif k == "return":
            raise _Return(None if st[1] is None else self.ev(st[1], scopes, obj))
        elif k == "break":
            raise _Break()
        elif k == "continue":
            raise _Continue()

    def iterate(self, coll, varname):
        if isinstance(coll, list):
            return list(enumerate(coll))
        if isinstance(coll, dict):
            return list(coll.items())
        if isinstance(coll, _Mock):
            return [(i, _Mock(varname, i * 5 + 1, "item")) for i in range(self.sample)]
        return []

    @staticmethod
    def truth(v, loop=False):
        if isinstance(v, _Mock):
            if loop:
                return False           # sample data never keeps a loop going
            nm = v.last
            if v.kind == "item":
                return True
            if v.kind == "field":
                if re.match(r"^(m_b|b[A-Z]|is|has|can|m_is|closed|locked|hidden|disabled|ready)", nm):
                    return v.seed % 4 == 0
                return True
            if re.match(r"^Is[A-Z]", nm):
                return v.seed % 3 != 0
            return True
        if isinstance(v, (_Static, _Col, _Obj, El, _Special)):
            return True
        if isinstance(v, (list, dict)):
            return True
        return bool(v)

    # ---------------------------------------------------------------- expressions
    def lookup(self, name, scopes, obj):
        for sc in reversed(scopes):
            if name in sc:
                return sc[name]
        if isinstance(obj, _Obj) and name in obj.f:
            return obj.f[name]
        if name in self.me.f:
            return self.me.f[name]
        return _Static(name)

    def assign(self, target, v, scopes, obj):
        k = target[0]
        if k == "id":
            nm = target[1]
            for sc in reversed(scopes):
                if nm in sc:
                    sc[nm] = v
                    return
            if isinstance(obj, _Obj) and nm in obj.f:
                obj.f[nm] = v
                return
            if nm in self.me.f:
                self.me.f[nm] = v
                return
            scopes[-1][nm] = v
        elif k == "member":
            base = self.ev(target[1], scopes, obj)
            if isinstance(base, _Obj):
                base.f[target[2]] = v
        elif k == "index":
            base = self.ev(target[1], scopes, obj)
            ix = self.ev(target[2], scopes, obj)
            if isinstance(base, list) and isinstance(ix, int) and 0 <= ix < len(base):
                base[ix] = v
            elif isinstance(base, dict):
                base[ix] = v

    def ev(self, e, scopes, obj):
        self.tick()
        k = e[0]
        if k == "lit":
            return e[1]
        if k == "id":
            return self.lookup(e[1], scopes, obj)
        if k == "this":
            return obj
        if k == "super":
            return _Special("super")
        if k == "list":
            return [self.ev(x, scopes, obj) for x in e[1]]
        if k == "assign":
            op, tgt, rhs = e[1], e[2], e[3]
            v = self.ev(rhs, scopes, obj)
            if op != "=":
                v = self.binop(op[0], self.ev(tgt, scopes, obj), v)
            cur = self.ev(tgt, scopes, obj) if tgt[0] == "id" else None
            if isinstance(cur, int) and not isinstance(cur, bool) and isinstance(v, float):
                v = int(v)
            if isinstance(v, _Mock) and tgt[0] == "id" and v.path.endswith("[i]"):
                v = _Mock(tgt[1], v.seed, "item")
            self.assign(tgt, v, scopes, obj)
            return v
        if k == "incdec":
            cur = self.ev(e[2], scopes, obj)
            nv = self.binop("+" if e[1] == "++" else "-", cur, 1)
            self.assign(e[2], nv, scopes, obj)
            return nv if e[3] else cur
        if k == "cond":
            return self.ev(e[2] if self.truth(self.ev(e[1], scopes, obj)) else e[3], scopes, obj)
        if k == "un":
            v = self.ev(e[2], scopes, obj)
            if e[1] == "!":
                return not self.truth(v)
            if isinstance(v, _Mock):
                return v
            if e[1] == "-":
                return -v if isinstance(v, (int, float)) else v
            if e[1] == "~":
                return ~v if isinstance(v, int) else v
            return v
        if k == "bin":
            op = e[1]
            if op == "&&":
                a = self.ev(e[2], scopes, obj)
                return self.truth(a) and self.truth(self.ev(e[3], scopes, obj))
            if op == "||":
                a = self.ev(e[2], scopes, obj)
                return self.truth(a) or self.truth(self.ev(e[3], scopes, obj))
            return self.binop(op, self.ev(e[2], scopes, obj), self.ev(e[3], scopes, obj))
        if k == "member":
            base = e[1]
            if base[0] == "id" and isinstance(self.lookup(base[1], scopes, obj), _Static):
                return _Static(base[1] + "." + e[2])
            bv = self.ev(base, scopes, obj)
            return self.get_member(bv, e[2])
        if k == "index":
            bv = self.ev(e[1], scopes, obj)
            ix = self.ev(e[2], scopes, obj)
            if isinstance(bv, list) and isinstance(ix, int) and not isinstance(ix, bool):
                return bv[ix] if -len(bv) <= ix < len(bv) else None
            if isinstance(bv, dict):
                return bv.get(ix)
            if isinstance(bv, str) and isinstance(ix, int):
                return bv[ix] if 0 <= ix < len(bv) else ""
            if isinstance(bv, _Mock):
                return _Mock(bv.path + "[i]", ix if isinstance(ix, int) else None, "item")
            return None
        if k == "new":
            t, args = e[1], [self.ev(a, scopes, obj) for a in e[2]]
            if t == "Color":
                return _Col(*(float(a) if isinstance(a, (int, float)) else 1.0 for a in (args + [0, 0, 0, 0])[:4]))
            if t in ("array", "set"):
                return []
            if t == "map":
                return {}
            if t in self.classes:
                return self.new_obj(t, args)
            return _Obj(t)
        if k == "call":
            return self.call(e, scopes, obj)
        raise _ScriptSyntax(f"can't evaluate {k}")

    def binop(self, op, a, b):
        if op in ("==", "!="):
            if isinstance(a, _Mock) or isinstance(b, _Mock):
                m_ = a if isinstance(a, _Mock) else b
                eq = m_.seed % 4 == 0
                return eq if op == "==" else not eq
            if isinstance(a, _Static) and isinstance(b, _Static):
                r_ = a.name == b.name
            else:
                r_ = a == b if not (isinstance(a, El) or isinstance(b, El)) else a is b
            return r_ if op == "==" else not r_
        if op == "+" and (isinstance(a, str) or isinstance(b, str)):
            return self.to_str(a) + self.to_str(b)
        if isinstance(a, _Mock) or isinstance(b, _Mock):
            if op in ("<", ">", "<=", ">="):
                return False
            return a if isinstance(a, _Mock) else b
        if isinstance(a, _Static) or isinstance(b, _Static):
            if op in ("|", "&", "^"):
                return _Static(f"{a}{op}{b}")
            if op in ("<", ">", "<=", ">="):
                return False
            return a if isinstance(a, _Static) else b
        if a is None:
            a = 0
        if b is None:
            b = 0
        if isinstance(a, bool):
            a = int(a)
        if isinstance(b, bool):
            b = int(b)
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            if op in ("<", ">", "<=", ">="):
                return False
            return a
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/":
            if b == 0:
                return 0
            if isinstance(a, int) and isinstance(b, int):
                q = abs(a) // abs(b)
                return q if (a >= 0) == (b >= 0) else -q
            return a / b
        if op == "%":
            return a % b if b else 0
        if op == "<":
            return a < b
        if op == ">":
            return a > b
        if op == "<=":
            return a <= b
        if op == ">=":
            return a >= b
        if op == "|":
            return int(a) | int(b)
        if op == "&":
            return int(a) & int(b)
        if op == "^":
            return int(a) ^ int(b)
        if op == "<<":
            return int(a) << int(b)
        if op == ">>":
            return int(a) >> int(b)
        return a

    @staticmethod
    def to_str(v):
        if isinstance(v, str):
            return v
        if v is None:
            return "NULL"
        if isinstance(v, (int, float)):
            return _num_str(v)
        if isinstance(v, El):
            return v.name
        return str(v)

    def get_member(self, bv, name):
        if isinstance(bv, _Obj):
            if name in bv.f:
                return bv.f[name]
            return _Mock(name)
        if isinstance(bv, _Mock):
            if name in self.overrides:
                return self.overrides[name]
            return _Mock(bv.path + "." + name, bv.seed + len(name) * 3, "field")
        if isinstance(bv, _Static):
            return _Static(bv.name + "." + name)
        return None

    # ---------------------------------------------------------------- calls
    def call(self, e, scopes, obj):
        fn, arg_exprs = e[1], e[2]
        ev = lambda a: self.ev(a, scopes, obj)
        # plain call: own method or global function
        if fn[0] == "id":
            name = fn[1]
            args = [ev(a) for a in arg_exprs]
            if isinstance(obj, _Obj) and obj.cname in self.classes and self.find_method(obj.cname, name, len(args)):
                return self.call_user(obj, name, args, arg_exprs, scopes, obj)
            if self.find_method(self.cname, name, len(args)):
                return self.call_user(self.me, name, args, arg_exprs, scopes, obj)
            return self.global_call(name, args)
        if fn[0] != "member":
            return None
        base_e, name = fn[1], fn[2]
        # static: Type.Method(...)
        if base_e[0] == "id" and isinstance(self.lookup(base_e[1], scopes, obj), _Static):
            tname = base_e[1]
            args = [ev(a) for a in arg_exprs]
            if name == "Cast" and args:
                return self.cast(args[0], tname)
            if tname in self.classes and self.find_method(tname, name, len(args)):
                return self.call_user(_Obj(tname), name, args, arg_exprs, scopes, obj)
            return self.static_call(tname, name, args)
        if base_e[0] == "super":
            return None
        base = ev(base_e)
        if name == "SetName" and isinstance(base, El) and not (arg_exprs and arg_exprs[0][0] == "lit"):
            return None                 # generated names (e.g. "Nav" + count) don't help in a layout
        args = [ev(a) for a in arg_exprs]
        # in-place string methods
        if isinstance(base, str):
            r_, newv = self.str_method(base, name, args)
            if newv is not None:
                try:
                    self.assign(base_e, newv, scopes, obj)
                except Exception:
                    pass
            return r_
        if isinstance(base, bool) or isinstance(base, (int, float)):
            if name == "ToString":
                return _num_str(base)
            return base
        if isinstance(base, El):
            return self.widget_method(base, name, args)
        if isinstance(base, _Special):
            return self.special_method(base, name, args)
        if isinstance(base, _Col):
            return {"R": base.r, "G": base.g, "B": base.b, "A": base.a}.get(name, base) \
                if name in ("R", "G", "B", "A") else self.color_method(base, name, args)
        if isinstance(base, list):
            return self.list_method(base, name, args)
        if isinstance(base, dict):
            return self.map_method(base, name, args)
        if isinstance(base, _Obj):
            if base.cname in self.classes and self.find_method(base.cname, name, len(args)):
                return self.call_user(base, name, args, arg_exprs, scopes, obj)
            return _Mock(name + "()")
        if isinstance(base, _Mock):
            if name in ("Count", "Length"):
                return self.sample
            if name in ("IsEmpty",):
                return False
            if name in ("IsIndexValid", "Contains"):
                return True
            if name == "ToString":
                return str(base)
            if name in ("Insert", "Clear", "Remove", "Set", "Invoke", "Request", "Sort", "AddActionListener",
                        "RemoveActionListener", "Print"):
                return None
            seed = sum((a if isinstance(a, int) else (a.seed or 0) if isinstance(a, _Mock) else len(str(a))) * (7 + 3 * i_)
                       for i_, a in enumerate(args)) + len(name) + (base.seed or 0)
            return _Mock(base.path + "." + name + "()", seed, "call")
        if isinstance(base, _Static):
            return self.static_call(base.name, name, args)
        return None

    def global_call(self, name, args):
        if name == "GetGame":
            return _Special("game")
        if name in ("Print", "PrintFormat", "Debug"):
            return None
        if name == "GetRootWidget":
            return self.root
        if name == "Vector" and len(args) >= 2:
            return [float(a) if isinstance(a, (int, float)) else 0.0 for a in args[:3]]
        if name in ("ARGB", "ARGBF"):
            v = [float(a) if isinstance(a, (int, float)) else 255.0 for a in args[:4]]
            if name == "ARGB":
                v = [x / 255 for x in v]
            return _Col(v[1], v[2], v[3], v[0])
        return _Mock(name + "()")

    def static_call(self, tname, name, args):
        nums = all(isinstance(a, (int, float)) for a in args)
        full = f"{tname}.{name}"
        if tname == "Color":
            if name in ("FromSRGBA", "FromRGBA") and len(args) >= 4 and nums:
                v = [float(a) / 255 for a in args[:4]]
                if name == "FromSRGBA":
                    v = col_to_engine(v)
                return _Col(*v)
            if name in ("FromInt", "FromIntSRGB") and args:
                a = args[0]
                if isinstance(a, _Static) and a.name.startswith("Color."):
                    c = list(_COLOR_NAMES.get(a.name[6:], [1, 1, 1, 1]))
                elif isinstance(a, int):
                    c = [((a >> sh) & 255) / 255 for sh in (16, 8, 0, 24)]
                else:
                    c = [1, 1, 1, 1]
                if name == "FromIntSRGB":
                    c = col_to_engine(c)
                return _Col(*c)
            return _Col(1, 1, 1, 1)
        if tname == "Math":
            if not nums:
                return next((a for a in args if isinstance(a, _Mock)), 0)
            f = {"Min": min, "Max": max, "AbsInt": abs, "AbsFloat": abs, "Floor": math.floor, "Ceil": math.ceil,
                 "Round": round, "Sqrt": lambda x: math.sqrt(max(0, x)), "Sin": math.sin, "Cos": math.cos,
                 "Pow": pow}
            if name in f:
                try:
                    return f[name](*args)
                except Exception:
                    return 0
            if name in ("Clamp", "ClampInt") and len(args) == 3:
                v = max(args[1], min(args[2], args[0]))
                return int(v) if name == "ClampInt" else v
            if name == "Lerp" and len(args) == 3:
                return args[0] + (args[1] - args[0]) * args[2]
            if name in ("RandomInt", "RandomIntInclusive") and len(args) >= 1:
                return int(args[0])
            if name == "RandomFloat01":
                return 0.5
            return 0
        if tname == "string" and name == "Format" and args:
            s_ = self.to_str(args[0])
            for i_, a in enumerate(args[1:], 1):
                s_ = s_.replace(f"%{i_}", self.to_str(a))
            return s_
        if tname == "string" and name == "ToString" and args:
            return self.to_str(args[0])
        if tname in ("FrameSlot", "LayoutSlot", "AlignableSlot", "UniformGridSlot", "OverlaySlot", "GridSlot",
                     "ScrollLayoutSlot", "WrapLayoutSlot") and args and isinstance(args[0], El):
            self.slot_call(tname, name, args[0], args[1:])
            return None
        if tname == "WidgetManager" and name == "Translate" and args:
            s_ = self.to_str(args[0])
            for i_, a in enumerate(args[1:], 1):
                s_ = s_.replace(f"%{i_}", self.to_str(a))
            return s_
        if tname in ("GetGame",):
            return _Special("game")
        return _Mock(full + "()")

    def special_method(self, sp, name, args):
        if sp.kind in ("handler", "handlertext"):
            e, p, a0 = sp.el, sp.el.props, (args[0] if args else None)
            if sp.kind == "handler" and name == "GetTextWidget":
                h = _Special("handlertext")
                h.el = e
                return h
            if name == "SetText" or (sp.kind == "handler" and name == "SetLabel"):
                key = "m_sText" if (sp.kind == "handlertext" or name == "SetText") and "m_sText" in p else "m_sLabel"
                if key in p:
                    p[key] = self.to_str(a0)
                    if key == "m_sLabel" and "m_bUseLabel" in p:
                        p["m_bUseLabel"] = True
            elif name == "SetLabel" and "m_sLabel" in p:
                p["m_sLabel"] = self.to_str(a0)
            elif name == "SetAction" and "m_sActionName" in p:
                p["m_sActionName"] = self.to_str(a0)
            elif name == "SetSliderSettings" and len(args) >= 3:
                for k_, v in zip(("m_fMinValue", "m_fMaxValue", "m_fStep"), args[:3]):
                    if k_ in p and isinstance(v, (int, float)):
                        p[k_] = v
                if len(args) > 3 and isinstance(args[3], str) and "m_sFormatText" in p:
                    p["m_sFormatText"] = args[3]
            elif name in ("SetValue", "SetCurrentItem") and isinstance(a0, (int, float)) and "m_fValue" in p:
                p["m_fValue"] = a0
            elif name == "SetChecked" and "m_bChecked" in p:
                p["m_bChecked"] = self.truth(a0)
            return None
        if sp.kind == "game":
            if name == "GetWorkspace":
                return _Special("ws")
            return _Mock("GetGame()." + name + "()")
        if sp.kind == "ws":
            if name == "CreateWidget":
                return self.create_widget(args)
            if name == "CreateWidgets":
                return self.create_widgets(args)
            if name in ("GetFocusedWidget",):
                return None
            if name in ("GetWidth", "DPIUnscale"):
                return REF_W if name == "GetWidth" else (args[0] if args else 0)
            if name == "GetHeight":
                return REF_H
            return None
        return None

    def cast(self, v, tname):
        if (isinstance(v, El) and v.spec.prefab and tname.endswith("Widget") and tname != "Widget"
                and v.spec.cls != tname + "Class"):
            key, known = _spec_for(tname + "Class", v.spec.prefab)     # e.g. a text prefab used as RichText
            if not key.startswith("Raw_"):
                old_prefab = v.spec.prefab
                old = {k_: x for k_, x in v.props.items() if x not in (None, False)}
                v.key = key
                v.props = {p.key: (False if p.key == "rb_on" else None) for p in v.spec.props}
                v.props.update({k_: x for k_, x in old.items() if k_ in v.props})
                if not known:
                    v.prefab_ref = old_prefab
            return v
        if (isinstance(v, El) and (getattr(v, "_lazy", False) or getattr(v, "_placeholder", False))
                and tname.endswith("Widget") and tname != "Widget"):
            key = _spec_for(tname + "Class", None)[0]
            if not key.startswith("Raw_"):
                v.key = key
                v.props = {p.key: (False if p.key == "rb_on" else None) for p in v.spec.props}
                if v.spec.color is not None and v.color is None:
                    v.color = [1, 1, 1, 1]
            v._lazy = False
        return v

    # ---------------------------------------------------------------- strings / lists
    def str_method(self, s_, name, args):
        """-> (return value, new value for in-place methods or None)."""
        a0 = args[0] if args else None
        if name == "Length":
            return len(s_), None
        if name == "IsEmpty":
            return len(s_) == 0, None
        if name == "ToUpper":
            return len(s_), s_.upper()
        if name == "ToLower":
            return len(s_), s_.lower()
        if name == "Trim":
            return s_.strip(), None
        if name == "TrimInPlace":
            return len(s_.strip()), s_.strip()
        if name == "Substring" and len(args) >= 2 and all(isinstance(a, int) for a in args[:2]):
            return s_[args[0]:args[0] + args[1]], None
        if name == "Contains":
            return self.to_str(a0) in s_, None
        if name == "IndexOf":
            return s_.find(self.to_str(a0)), None
        if name == "StartsWith":
            return s_.startswith(self.to_str(a0)), None
        if name == "EndsWith":
            return s_.endswith(self.to_str(a0)), None
        if name == "Replace" and len(args) >= 2:
            return 0, s_.replace(self.to_str(args[0]), self.to_str(args[1]))
        if name == "ToInt":
            try:
                return int(float(s_)), None
            except ValueError:
                return 0, None
        if name == "ToFloat":
            try:
                return float(s_), None
            except ValueError:
                return 0.0, None
        if name == "Get" and isinstance(a0, int):
            return (s_[a0] if 0 <= a0 < len(s_) else ""), None
        return s_, None

    def list_method(self, lst, name, args):
        a0 = args[0] if args else None
        if name == "Count":
            return len(lst)
        if name in ("Insert", "InsertAt"):
            lst.append(a0)
            return len(lst) - 1
        if name == "Get":
            return lst[a0] if isinstance(a0, int) and 0 <= a0 < len(lst) else None
        if name == "Set" and len(args) >= 2 and isinstance(a0, int) and 0 <= a0 < len(lst):
            lst[a0] = args[1]
        elif name == "IsIndexValid":
            return isinstance(a0, int) and not isinstance(a0, bool) and 0 <= a0 < len(lst)
        elif name == "Clear":
            lst.clear()
        elif name in ("Find",):
            return lst.index(a0) if a0 in lst else -1
        elif name == "Contains":
            return a0 in lst
        elif name in ("Remove", "RemoveOrdered") and isinstance(a0, int) and 0 <= a0 < len(lst):
            lst.pop(a0)
        elif name == "RemoveItem" and a0 in lst:
            lst.remove(a0)
        elif name == "Sort":
            try:
                lst.sort()
            except TypeError:
                pass
        elif name == "Copy" and isinstance(a0, list):
            lst[:] = a0
        elif name == "IsEmpty":
            return not lst
        return None

    def map_method(self, d, name, args):
        a0 = args[0] if args else None
        if name in ("Set", "Insert") and len(args) >= 2:
            try:
                d[a0] = args[1]
            except TypeError:
                pass
        elif name == "Get":
            try:
                return d.get(a0)
            except TypeError:
                return None
        elif name in ("Contains", "Find"):
            try:
                return a0 in d
            except TypeError:
                return False
        elif name == "Count":
            return len(d)
        elif name == "Clear":
            d.clear()
        elif name == "Remove":
            try:
                d.pop(a0, None)
            except TypeError:
                pass
        return None

    def color_method(self, c, name, args):
        if name in ("SetA", "SetR", "SetG", "SetB") and args and isinstance(args[0], (int, float)):
            setattr(c, name[-1].lower(), float(args[0]))
        elif name == "PackToInt":
            return 0
        return None

    # ---------------------------------------------------------------- widgets
    def _creator_name(self):
        """Name of the method that asked for the widget (skipping the generic helper that created it)."""
        stack = [c for c in self.calls]
        return stack[-2] if len(stack) >= 2 else (stack[-1] if stack else "Widget")

    def _attach(self, e, parent):
        if not isinstance(parent, El):
            parent = self.root
        target = parent
        if self.groups:
            top = self.groups[0]
            if top[2] is None:
                top[2] = parent
            if parent is top[2]:
                cur = parent
                for g in self.groups:
                    if g[1] is None:
                        n = self.gcount.get(g[0], 0) + 1
                        self.gcount[g[0]] = n
                        grp = El("Frame", g[0] if n == 1 else f"{g[0]}{n}")
                        grp.parent = cur
                        grp.anchor = "Stretch: Fill Parent"
                        grp.x, grp.y, grp.w, grp.h = 0, 0, cur.w, cur.h
                        grp._group_of = cur
                        grp._named = True
                        cur.children.append(grp)
                        g[1] = grp
                    if g[2] is None:
                        g[2] = parent
                    cur = g[1]
                target = cur
        e.parent = target
        target.children.append(e)

    def _new_el(self, key, parent, prefab=None):
        if len(self.created) >= self.MAX_WIDGETS:
            raise _Budget(f"More than {self.MAX_WIDGETS} widgets created; stopped.")
        e = El(key, "W")
        e.props = {p.key: (False if p.key == "rb_on" else None) for p in e.spec.props}
        e.color = [1, 1, 1, 1] if e.spec.color is not None else None
        e._rt = {"amin": [0.0, 0.0], "amax": [0.0, 0.0], "align": [0.0, 0.0], "pos": [0.0, 0.0],
                 "size": None, "offs": None}
        e._from = self._creator_name()
        if prefab:
            e.prefab_ref = prefab
        self._attach(e, parent)
        self.created.append(e)
        return e

    def create_widget(self, args):
        tid = args[0] if args else None
        tname = str(tid).split(".")[-1] if tid is not None else ""
        key = _TYPEID_TO_KEY.get(tname)
        if key is None:
            key = _spec_for(tname.replace("TypeID", "") + "Class", None)[0] if tname else "Frame"
        e = self._new_el(key, args[4] if len(args) > 4 else None)
        if len(args) > 2 and isinstance(args[2], _Col) and e.color is not None:
            e.color = args[2].srgb()
        return e

    def create_widgets(self, args):
        path = args[0] if args else None
        parent = args[1] if len(args) > 1 else None
        if isinstance(path, str):
            tail = path.split("}")[-1].lower()
            guid = path.split("}")[0] + "}" if "}" in path else ""
            for sp in SPEC_LIST:
                if sp.prefab and (sp.prefab.split("}")[-1].lower() == tail or (guid and sp.prefab.startswith(guid))):
                    e = self._new_el(sp.key, parent)          # a Reforger styled widget the designer knows
                    e._rt["size"] = [float(e.w), float(e.h)]
                    return e
        text = self.resolve(path) if isinstance(path, str) else None
        if text:
            try:
                roots, rname, single, _ = import_layout(text)
            except Exception:
                roots = None
            if roots:
                if single is None:                       # full-screen frame root: wrap the children
                    top = self._new_el("Frame", parent)
                    top.name = rname
                    for c in roots:
                        c.parent = top
                        top.children.append(c)
                    top._rt["amin"], top._rt["amax"] = [0.0, 0.0], [1.0, 1.0]
                    top._rt["offs"] = [0, 0, 0, 0]
                    return top
                root = roots[0]
                # collapse a plain frame wrapper whose only child fills it (a text or button prefab)
                harmless = all(ln.strip().startswith('"Ignore Cursor"') for ln in root.extra_lines)
                if (root.key == "Frame" and len(root.children) == 1 and root.children[0].anchor == "Stretch: Fill Parent"
                        and harmless and not root.comp_extra):
                    child = root.children[0]
                    child._alias = root.name
                    child.extra_lines = [ln for ln in child.extra_lines] + []
                    root = child
                    root.children = root.children
                root.parent = None
                if len(self.created) >= self.MAX_WIDGETS:
                    raise _Budget(f"More than {self.MAX_WIDGETS} widgets created; stopped.")
                root._rt = {"amin": [0.0, 0.0], "amax": [0.0, 0.0], "align": [0.0, 0.0], "pos": [0.0, 0.0],
                            "size": [float(root.w), float(root.h)], "offs": None}
                root._from = self._creator_name()
                root._prefab_src = str(path)
                self._attach(root, parent)
                self.created.append(root)
                return root
        if isinstance(path, str):
            self.note(f"Layout {path.split('}')[-1]} wasn't found next to the script; its widgets are placeholders.")
        e = self._new_el("Frame", parent, prefab=path if isinstance(path, str) else None)
        e._placeholder = True
        return e

    def find_any(self, e, name):
        if not isinstance(name, str):
            return None
        if e.name == name or getattr(e, "_alias", None) == name:
            if e is not self.root:
                return e
        for c in walk(e.children):
            if c.name == name or getattr(c, "_alias", None) == name:
                return c
        if getattr(e, "_placeholder", False):
            c = El("Frame", name)
            c._lazy = True
            c.parent = e
            c.anchor = "Stretch: Fill Parent"
            c.x, c.y, c.w, c.h = 0, 0, e.w, e.h
            e.children.append(c)
            return c
        if e is self.root or (e.parent is self.root and e.key == "Frame" and name in ("Content", "Root", "Main")):
            # the menu's layout wasn't found: make the named container the script expects
            c = El("Frame", name)
            c.parent = self.root
            c.anchor = "Stretch: Fill Parent"
            c.x, c.y, c.w, c.h = 0, 0, REF_W, REF_H
            self.root.children.append(c)
            self.note(f"'{name}' wasn't in a .layout, so a full-screen frame with that name was made for it.")
            return c
        return None

    def widget_method(self, e, name, args):
        a0 = args[0] if args else None
        p = e.props
        if name == "FindAnyWidget" or name == "FindWidget":
            return self.find_any(e, a0)
        if name == "FindHandler":
            h = _Special("handler")
            h.el = e
            return h
        if name == "SetText":
            txt = self.to_str(a0)
            if "Text" in p:
                p["Text"] = txt
                if isinstance(a0, _Mock) or "{" in txt:
                    e.live = True
            return None
        if name == "GetText":
            return p.get("Text") or ""
        if name == "SetExactFontSize" and isinstance(a0, (int, float)):
            if "Font Size" in p:
                p["Font Size"] = int(a0)
            return None
        if name == "SetColor" and isinstance(a0, _Col):
            e.color = a0.srgb()
            return None
        if name == "SetColorInt" and isinstance(a0, int):
            e.color = col_from_engine([((a0 >> sh) & 255) / 255 for sh in (16, 8, 0, 24)])
            return None
        if name == "SetName" and isinstance(a0, str):
            e.name = a0
            e._named = True
            return None
        if name == "GetName":
            return e.name
        if name == "SetVisible":
            e.visible = self.truth(a0)
            return None
        if name == "IsVisible":
            return e.visible
        if name == "SetOpacity" and isinstance(a0, (int, float)):
            e.opacity = max(0.0, min(1.0, float(a0)))
            return None
        if name == "GetChildren":
            return e.children[0] if e.children else None
        if name == "GetSibling":
            if e.parent and e in e.parent.children:
                i_ = e.parent.children.index(e)
                return e.parent.children[i_ + 1] if i_ + 1 < len(e.parent.children) else None
            return None
        if name == "GetParent":
            return e.parent
        if name == "RemoveFromHierarchy":
            if e.parent and e in e.parent.children:
                e.parent.children.remove(e)
            for x in list(walk([e])):
                if x in self.created:
                    self.created.remove(x)
            return None
        if name == "SetZOrder" and isinstance(a0, (int, float)) and a0 < 0 and e.parent:
            e.parent.children.remove(e)
            e.parent.children.insert(0, e)
            return None
        if name in ("LoadImageTexture",) and len(args) > 1 and "Texture" in p:
            p["Texture"] = self.to_str(args[1])
            return True
        if name == "LoadImageFromSet" and len(args) > 2 and "Texture" in p:
            p["Texture"], p["Image"] = self.to_str(args[1]), self.to_str(args[2])
            return True
        if name in ("SetWidthOverride", "SetHeightOverride") and isinstance(a0, (int, float)) and e.key == "SizeLayout":
            p["WidthOverride" if name == "SetWidthOverride" else "HeightOverride"] = int(a0)
            return None
        if name == "SetFlags":
            return None
        if name == "SetChecked" and "m_bChecked" in p:
            p["m_bChecked"] = self.truth(a0)
        if name in ("SetCurrent", "SetValue") and isinstance(a0, (int, float)):
            for k_ in ("m_fValue", "Current"):
                if k_ in p:
                    p[k_] = a0
        if name in ("GetScreenSize", "GetScreenPos"):
            return None
        return None

    def slot_call(self, tname, name, e, args):
        rt = getattr(e, "_rt", None)
        nums = [a if isinstance(a, (int, float)) and not isinstance(a, bool) else None for a in args]
        if tname == "FrameSlot" and rt is not None:
            if name == "SetPos" and len(nums) >= 2 and None not in nums[:2]:
                rt["pos"] = [float(nums[0]), float(nums[1])]
                rt["offs"] = None
            elif name == "SetPosX" and nums and nums[0] is not None:
                rt["pos"][0] = float(nums[0])
            elif name == "SetPosY" and nums and nums[0] is not None:
                rt["pos"][1] = float(nums[0])
            elif name == "SetSize" and len(nums) >= 2 and None not in nums[:2]:
                rt["size"] = [float(nums[0]), float(nums[1])]
                rt["offs"] = None
            elif name == "SetSizeX" and nums and nums[0] is not None:
                rt["size"] = [float(nums[0]), (rt["size"] or [e.w, e.h])[1]]
            elif name == "SetSizeY" and nums and nums[0] is not None:
                rt["size"] = [(rt["size"] or [e.w, e.h])[0], float(nums[0])]
            elif name == "SetAnchorMin" and len(nums) >= 2 and None not in nums[:2]:
                rt["amin"] = [float(nums[0]), float(nums[1])]
            elif name == "SetAnchorMax" and len(nums) >= 2 and None not in nums[:2]:
                rt["amax"] = [float(nums[0]), float(nums[1])]
            elif name == "SetAlignment" and len(nums) >= 2 and None not in nums[:2]:
                rt["align"] = [float(nums[0]), float(nums[1])]
            elif name == "SetOffsets" and len(nums) >= 4 and None not in nums[:4]:
                rt["offs"] = [float(x) for x in nums[:4]]
            return
        if name in ("SetHorizontalAlign", "SetVerticalAlign") and args:
            word = str(args[0]).split(".")[-1]
            e.slot["h_align" if name == "SetHorizontalAlign" else "v_align"] = _WORD_ALIGN.get(word, 3)
        elif name == "SetPadding" and nums and None not in nums:
            v = nums * 4 if len(nums) == 1 else nums
            e.slot["padding"] = [float(x) for x in v[:4]]
        elif name == "SetSizeMode" and args:
            e.slot["size_mode"] = "Fill" if "Fill" in str(args[0]) else "Auto"
        elif name == "SetFillWeight" and nums and nums[0] is not None:
            e.slot["fill_weight"] = nums[0]
        elif name == "SetRow" and nums and nums[0] is not None:
            e.slot["row"] = int(nums[0])
        elif name == "SetColumn" and nums and nums[0] is not None:
            e.slot["col"] = int(nums[0])

    # ---------------------------------------------------------------- finish: place + name
    def finish(self):
        # positions for widgets the script placed with FrameSlot
        for e in self.created:
            rt = getattr(e, "_rt", None)
            par = e.parent
            if rt is None or par is None:
                continue
            if par.spec.container not in ("free", None):
                continue
            pw, ph = (par.w, par.h)
            amin, amax, al = rt["amin"], rt["amax"], rt["align"]
            size = rt["size"] or [float(e.w), float(e.h)]
            a = [amin[0], amin[1], amax[0], amax[1]]
            nm = _nearest_anchor(a)
            if nm:
                e.anchor = nm
            else:
                e.anchor, e.anchor_custom = "Custom", a
            for axis in (0, 1):
                a0, a1 = amin[axis], amax[axis]
                P = pw if axis == 0 else ph
                if abs(a0 - a1) < 1e-6:
                    if rt["offs"] is not None:
                        p0 = rt["offs"][axis]
                        sz = -rt["offs"][axis + 2] - p0 if rt["size"] is None else size[axis]
                    else:
                        p0, sz = rt["pos"][axis], size[axis]
                    v = a0 * P + p0 - al[axis] * sz
                else:
                    offs = rt["offs"] or [0, 0, 0, 0]
                    v = a0 * P + offs[axis]
                    sz = a1 * P - offs[axis + 2] - v
                if axis == 0:
                    e.x, e.w = round(v), max(1, round(sz))
                else:
                    e.y, e.h = round(v), max(1, round(sz))
        # names
        counters = {}

        def camel(t):
            words = re.findall(r"[A-Za-z0-9]+", t)
            return "".join(w_[:1].upper() + w_[1:].lower() for w_ in words[:3])[:28]

        for e in self.created:
            if getattr(e, "_named", False):
                continue
            src = getattr(e, "_from", "Widget") or "Widget"
            txt = e.props.get("Text") if e.props else None
            if isinstance(txt, str) and txt.strip() and camel(txt):
                base = "Txt" + camel(txt)
            else:
                kind = {"Image": "Img", "Button": "Btn", "Frame": "Frame", "Panel": "Panel"}.get(e.key, e.key)
                base = f"{src}{kind}"
            counters[base] = counters.get(base, 0) + 1
            e.name = base if counters[base] == 1 else f"{base}{counters[base]}"
        # unique names inside each top-level tree: prefix repeated child names with their parent's name
        scope = [x for x in walk(self.root.children)]
        for _ in range(3):
            seen = {}
            for x in scope:
                seen.setdefault(x.name, []).append(x)
            dups = [v for v in seen.values() if len(v) > 1]
            if not dups:
                break
            for v in dups:
                for i_, x in enumerate(v):
                    if getattr(x, "_named", False):
                        continue                  # the script named it: keep the name
                    if x.parent is not None and x.parent is not self.root:
                        x.name = f"{x.parent.name}{x.name}"
                    elif i_:
                        x.name = f"{x.name}{i_ + 1}"
        for x in walk(self.root.children):
            for a in ("_rt", "_from", "_alias", "_lazy", "_placeholder", "_named", "_group_of", "_prefab_src"):
                if hasattr(x, a):
                    try:
                        delattr(x, a)
                    except AttributeError:
                        pass


def find_mod_root(path):
    """Folder with addon.gproj above a script, or None."""
    d = os.path.dirname(os.path.abspath(path))
    for _ in range(8):
        if any(f.endswith(".gproj") for f in os.listdir(d)):
            return d
        nd = os.path.dirname(d)
        if nd == d:
            break
        d = nd
    return None


def make_resolver(mod_root):
    cache = {}

    def resolve(resource):
        if not mod_root or not isinstance(resource, str):
            return None
        rel = resource.split("}")[-1].replace("\\", "/").lstrip("/")
        if rel in cache:
            return cache[rel]
        p = os.path.join(mod_root, *rel.split("/"))
        txt = None
        if os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                txt = f.read()
        cache[rel] = txt
        return txt
    return resolve


def menu_layout_for(mod_root, class_name):
    """The .layout registered for a menu class in the mod's chimeraMenus.conf, as text."""
    if not mod_root:
        return None
    for dirpath, _, files in os.walk(mod_root):
        for fn in files:
            if fn.lower().endswith(".conf") and "menu" in fn.lower():
                try:
                    txt = open(os.path.join(dirpath, fn), encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                for m in re.finditer(r'Layout\s+"([^"]+)"\s*(?:\n|\s)*Class\s+"(\w+)"', txt):
                    if m.group(2) == class_name:
                        return make_resolver(mod_root)(m.group(1))
                for m in re.finditer(r'Class\s+"(\w+)"\s*(?:\n|\s)*Layout\s+"([^"]+)"', txt):
                    if m.group(1) == class_name:
                        return make_resolver(mod_root)(m.group(2))
    return None


def run_script_ui(text, path=None, class_name=None, entry=None, sample=4, overrides=None, mod_root=None):
    """Run a script-built UI and return (roots, root_name, warnings, runner)."""
    mod_root = mod_root or (find_mod_root(path) if path else None)
    runner = ScriptUIRunner(text, class_name, sample, overrides, make_resolver(mod_root))
    runner.base = menu_layout_for(mod_root, runner.cname)
    roots, root_name = runner.run(entry)
    if not mod_root and any("wasn't found next to the script" in w_ for w_ in runner.warn):
        runner.note("No mod folder (addon.gproj) was found above the script; pick it in the dialog to load those layouts.")
    return roots, root_name, runner.warn, runner


# ----------------------------------------------------------------------------
# v6: pages, named colours & text styles, states, sample data, instances, borders
# ----------------------------------------------------------------------------
def pages_of(roots):
    return [e for e in walk(roots) if getattr(e, "page", False)]


def page_groups(roots):
    """Pages grouped by parent container (the first page of each group is the one shown at start)."""
    groups = {}
    for p in pages_of(roots):
        groups.setdefault(id(p.parent), []).append(p)
    return list(groups.values())


def pages_script(roots, base):
    """{base}Pages: shows one page at a time and switches when a tab button is clicked."""
    groups = page_groups(roots)
    if not groups:
        return None
    pages = groups[0]
    L = ["// Auto-generated by Reforger UI Designer: pages (one visible at a time) and their tab buttons.",
         f"// In your menu class: protected ref {base}Pages m_Pages;",
         f"// In OnMenuOpen():    m_Pages = new {base}Pages(); m_Pages.Init(GetRootWidget()); m_Pages.ShowPage(0);",
         f"class {base}Pages : ScriptedWidgetEventHandler",
         "{"]
    for i, p in enumerate(pages):
        L.append(f"\tstatic const int {ident(p.name).upper()} = {i};")
    L += ["",
          "\tprotected ref array<Widget> m_aPages = {};",
          "\tprotected ref array<Widget> m_aTabs = {};",
          "\tprotected int m_iCurrent = -1;",
          "",
          "\t//------------------------------------------------------------------------------------------------",
          "\tvoid Init(Widget root)",
          "\t{",
          "\t\tif (!root)",
          "\t\t\treturn;",
          ""]
    for p in pages:
        tab = getattr(p, "page_tab", "") or ""
        L.append(f'\t\tm_aPages.Insert(root.FindAnyWidget("{p.name}"));')
        L.append(f'\t\tm_aTabs.Insert(root.FindAnyWidget("{tab}"));' if tab else "\t\tm_aTabs.Insert(null);   // no tab button set")
    L += ["",
          "\t\t// clicking a tab button shows its page",
          "\t\tforeach (Widget tab : m_aTabs)",
          "\t\t{",
          "\t\t\tif (tab)",
          "\t\t\t\ttab.AddHandler(this);",
          "\t\t}",
          "\t}",
          "",
          "\t//------------------------------------------------------------------------------------------------",
          "\tvoid ShowPage(int index)",
          "\t{",
          "\t\tm_iCurrent = index;",
          "\t\tforeach (int i, Widget page : m_aPages)",
          "\t\t{",
          "\t\t\tif (page)",
          "\t\t\t\tpage.SetVisible(i == index);",
          "\t\t}",
          "\t\tOnPageShown(index);",
          "\t}",
          "",
          "\t//------------------------------------------------------------------------------------------------",
          "\tint GetPage()",
          "\t{",
          "\t\treturn m_iCurrent;",
          "\t}",
          "",
          "\t//------------------------------------------------------------------------------------------------",
          "\tvoid NextPage(int step = 1)",
          "\t{",
          "\t\tint n = m_aPages.Count();",
          "\t\tif (n > 0)",
          "\t\t\tShowPage(((m_iCurrent + step) % n + n) % n);",
          "\t}",
          "",
          "\t//------------------------------------------------------------------------------------------------",
          "\t//! Highlight the active tab here, e.g. with a state from the States file:",
          "\t//! foreach (int i, Widget tab : m_aTabs) SetTabLook(tab, i == index);",
          "\tprotected void OnPageShown(int index)",
          "\t{",
          "\t}",
          "",
          "\t//------------------------------------------------------------------------------------------------",
          "\toverride bool OnClick(Widget w, int x, int y, int button)",
          "\t{",
          "\t\tint i = m_aTabs.Find(w);",
          "\t\tif (i < 0)",
          "\t\t\treturn false;",
          "",
          "\t\tShowPage(i);",
          "\t\treturn true;",
          "\t}",
          "}"]
    return "\n".join(L) + "\n"


# ---- named colours and text styles --------------------------------------------------------------
def _srgba_args(c):
    r, g, b, a = (max(0, min(255, int(round(float(x) * 255)))) for x in (list(c) + [1])[:4])
    return f"{r}, {g}, {b}, {a}"


def colors_script(colors, base):
    if not colors:
        return None
    L = ["// Auto-generated by Reforger UI Designer: the project's named colours.",
         f"// Use: widget.SetColor({base}Colors.{ident(next(iter(colors)))}());",
         f"class {base}Colors", "{"]
    for name, c in colors.items():
        L += [f"\tstatic Color {ident(name)}()", "\t{", f"\t\treturn Color.FromSRGBA({_srgba_args(c)});", "\t}", ""]
    if L[-1] == "":
        L.pop()
    L.append("}")
    return "\n".join(L) + "\n"


def color_name_for(colors, c):
    if not c or not colors:
        return None
    for name, v in colors.items():
        if all(abs(float(a) - float(b)) < 0.004 for a, b in zip(list(v) + [1], list(c) + [1])):
            return name
    return None


def apply_text_style(e, style, colors):
    if not style:
        return
    if "Font" in e.props and style.get("font") is not None:
        e.props["Font"] = style.get("font") or ""
    if "Font Size" in e.props and style.get("size"):
        e.props["Font Size"] = int(style["size"])
    if "Horizontal Alignment" in e.props and style.get("halign"):
        e.props["Horizontal Alignment"] = style["halign"]
    cref = style.get("color")
    if cref and e.color is not None:
        if cref in colors:
            e.color = list(colors[cref])
            e.color_ref = cref
        elif isinstance(cref, list):
            e.color = list(cref)


# ---- states (looks) -----------------------------------------------------------------------------
def _state_text_key(e):
    return next((k for k in ("Text", "m_sText", "m_sLabel") if k in e.props), None)


def state_snapshot(root):
    snap = {}

    def rec(e, path):
        tk_ = _state_text_key(e)
        snap[path] = {"color": list(e.color) if e.color else None, "visible": bool(e.visible),
                      "opacity": float(e.opacity), "text": e.props.get(tk_) if tk_ else None}
        for c in e.children:
            rec(c, (path + "/" if path else "") + c.name)
    rec(root, "")
    return snap


def state_apply(root, snap):
    def rec(e, path):
        s_ = snap.get(path)
        if s_:
            if s_.get("color") is not None and e.color is not None:
                e.color = list(s_["color"])
            e.visible = s_.get("visible", e.visible)
            e.opacity = s_.get("opacity", e.opacity)
            tk_ = _state_text_key(e)
            if tk_ and s_.get("text") is not None:
                e.props[tk_] = s_["text"]
        for c in e.children:
            rec(c, (path + "/" if path else "") + c.name)
    rec(root, "")


def state_varying(states):
    """{path: [keys]} that differ between the saved states."""
    snaps = list(states.values())
    out = {}
    if len(snaps) < 2:
        return out
    paths = set().union(*[set(s_) for s_ in snaps])
    for p in sorted(paths):
        keys = []
        for k in ("color", "visible", "opacity", "text"):
            vals = [json.dumps((s_.get(p) or {}).get(k)) for s_ in snaps]
            if len(set(vals)) > 1:
                keys.append(k)
        if keys:
            out[p] = keys
    return out


def states_script(roots, base):
    owners = [e for e in walk(roots) if len(getattr(e, "states", {}) or {}) >= 2]
    if not owners:
        return None
    L = ["// Auto-generated by Reforger UI Designer: looks saved as states in the designer.",
         f"// Use: {base}States.Set{ident(owners[0].name)}(widget, {base}_{ident(owners[0].name)}State."
         f"{ident(next(iter(owners[0].states))).upper()});", ""]
    for o in owners:
        L.append(f"enum {base}_{ident(o.name)}State")
        L.append("{")
        names = list(o.states)
        L += [f"\t{ident(n).upper()}{',' if i < len(names) - 1 else ''}" for i, n in enumerate(names)]
        L += ["}", ""]
    L += [f"class {base}States", "{"]
    for o in owners:
        var = state_varying(o.states)
        en = f"{base}_{ident(o.name)}State"
        L += ["\t//------------------------------------------------------------------------------------------------",
              f"\t//! {o.name}: " + ", ".join(o.states),
              f"\tstatic void Set{ident(o.name)}(Widget root, {en} state)", "\t{", "\t\tif (!root)", "\t\t\treturn;", "",
              "\t\tswitch (state)", "\t\t{"]
        for sname, snap in o.states.items():
            L.append(f"\t\t\tcase {en}.{ident(sname).upper()}:")
            for path, keys in var.items():
                v = snap.get(path) or {}
                wname = path.split("/")[-1] if path else ""
                for k in keys:
                    val = v.get(k)
                    if k == "color" and val:
                        L.append(f'\t\t\t\tTint(root, "{wname}", Color.FromSRGBA({_srgba_args(val)}));')
                    elif k == "visible" and val is not None:
                        L.append(f'\t\t\t\tShow(root, "{wname}", {"true" if val else "false"});')
                    elif k == "opacity" and val is not None:
                        L.append(f'\t\t\t\tFade(root, "{wname}", {float(val):g});')
                    elif k == "text" and val is not None:
                        L.append(f'\t\t\t\tLabel(root, "{wname}", "{script_str(val)}");')
            L.append("\t\t\t\tbreak;")
        L += ["\t\t}", "\t}", ""]
    L += ["\t//------------------------------------------------------------------------------------------------",
          "\tprotected static Widget Find(Widget root, string name)",
          "\t{",
          "\t\tif (name.IsEmpty() || root.GetName() == name)",
          "\t\t\treturn root;",
          "\t\treturn root.FindAnyWidget(name);",
          "\t}",
          "",
          "\tprotected static void Tint(Widget root, string name, Color c)",
          "\t{",
          "\t\tWidget w = Find(root, name);",
          "\t\tif (w)",
          "\t\t\tw.SetColor(c);",
          "\t}",
          "",
          "\tprotected static void Show(Widget root, string name, bool show)",
          "\t{",
          "\t\tWidget w = Find(root, name);",
          "\t\tif (w)",
          "\t\t\tw.SetVisible(show);",
          "\t}",
          "",
          "\tprotected static void Fade(Widget root, string name, float opacity)",
          "\t{",
          "\t\tWidget w = Find(root, name);",
          "\t\tif (w)",
          "\t\t\tw.SetOpacity(opacity);",
          "\t}",
          "",
          "\tprotected static void Label(Widget root, string name, string text)",
          "\t{",
          "\t\tTextWidget t = TextWidget.Cast(Find(root, name));",
          "\t\tif (t)",
          "\t\t\tt.SetText(text);",
          "\t}",
          "}"]
    return "\n".join(L) + "\n"


# ---- sample data for dynamic lists --------------------------------------------------------------
_SAMPLE_CACHE = {}


def _dig(obj, path):
    for part in [p for p in (path or "").split(".") if p]:
        if isinstance(obj, dict):
            obj = obj.get(part)
        elif isinstance(obj, list) and part.isdigit() and int(part) < len(obj):
            obj = obj[int(part)]
        else:
            return None
    return obj


def sample_items(c):
    """Items (list of dicts) for a dynamic list from its sample JSON file, or []."""
    path = getattr(c, "data_file", "") or ""
    if not path or not os.path.isfile(path):
        return []
    try:
        mt = os.path.getmtime(path)
        key = (path, mt)
        if key not in _SAMPLE_CACHE:
            with open(path, encoding="utf-8", errors="replace") as f:
                _SAMPLE_CACHE[key] = json.load(f)
        data = _SAMPLE_CACHE[key]
    except (OSError, ValueError):
        return []
    items = _dig(data, getattr(c, "data_path", "") or "")
    if isinstance(items, dict):
        items = list(items.values())
    return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []


def sample_fields(items):
    """Field names in the first items, nested one level (a, a.b), for binding."""
    out = []
    for it in items[:5]:
        for k, v in it.items():
            if k not in out:
                out.append(k)
            if isinstance(v, dict):
                for k2 in v:
                    if f"{k}.{k2}" not in out:
                        out.append(f"{k}.{k2}")
    return out


def sample_value(item, field):
    v = _dig(item, field)
    if isinstance(v, list):
        return str(len(v))
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return fmt(v)
    return "" if v is None else str(v)


def fill_method(c, base):
    """Fill<List>(items): one row per item, texts set from the bound fields."""
    binds = {k: v for k, v in (getattr(c, "bind", {}) or {}).items() if v}
    if not binds:
        return []
    i = ident(c.name)
    rc = f"{base}{i}Row"
    cls = (getattr(c, "data_class", "") or "").strip() or "Managed"
    items = sample_items(c)
    first = items[0] if items else {}
    body = ["",
            f"// Fills '{c.name}' from your data: one row per item, texts from the fields bound in the designer.",
            f"protected void Fill{i}(notnull array<ref {cls}> items)",
            "{",
            f"\tClear{i}Rows();",
            f"\tforeach ({cls} item : items)",
            "\t{",
            f"\t\t{rc} row = Add{i}Row();",
            "\t\tif (!row)",
            "\t\t\tcontinue;",
            ""]
    for wname, field in binds.items():
        v = _dig(first, field)
        expr = "item." + field
        if isinstance(v, list):
            expr += ".Count().ToString()"
        elif isinstance(v, (bool, int, float)) and not isinstance(v, str):
            expr += ".ToString()"
        body.append(f'\t\tSetRowText(row.m_wRoot, "{wname}", {expr});')
    if cls == "Managed":
        body.insert(2, "// TODO: set 'Data class' on the list in the designer (e.g. TAG_Section) so the fields resolve.")
    body += ["\t}", "}"]
    return ["\t" + x if x else "" for x in body]


SET_ROW_TEXT = ["",
                "\t//------------------------------------------------------------------------------------------------",
                "\tprotected void SetRowText(Widget row, string name, string text)",
                "\t{",
                "\t\tif (!row)",
                "\t\t\treturn;",
                "\t\tTextWidget t = TextWidget.Cast(row.FindAnyWidget(name));",
                "\t\tif (t)",
                "\t\t\tt.SetText(text);",
                "\t}"]


# ---- instances of a master ----------------------------------------------------------------------
_INST_SKIP = {"name", "x", "y", "anchor", "anchor_custom", "slot", "guid", "slot_guid", "rb_guid", "is_master", "mid",
              "inst_of", "parent", "children", "ed_lock", "ed_hide", "page", "page_tab", "state_shown"}


def _strip_ids(d):
    d = {k: v for k, v in d.items() if k not in ("guid", "slot_guid", "rb_guid")}
    d["children"] = [_strip_ids(c) for c in d.get("children", [])]
    return d


def master_signature(m):
    d = {k: v for k, v in m.to_dict().items() if k not in _INST_SKIP}
    d["children"] = [_strip_ids(c.to_dict()) for c in m.children]
    return json.dumps(d, sort_keys=True, default=str)


def _resize_children(e, dw, dh):
    """Move/resize free children the way their anchors would when the parent grows by dw, dh."""
    if not dw and not dh:
        return
    if e.spec.container != "free":
        return
    for c in e.children:
        a0x, a0y, a1x, a1y = anchor_of(c)
        cw0, ch0 = c.w, c.h
        c.x = round(c.x + a0x * dw)
        c.y = round(c.y + a0y * dh)
        c.w = max(1, round(c.w + (a1x - a0x) * dw))
        c.h = max(1, round(c.h + (a1y - a0y) * dh))
        _resize_children(c, c.w - cw0, c.h - ch0)


def sync_instance(inst, m):
    """Make an instance match its master, keeping its own name, position, size, anchor and slot."""
    for k, v in m.to_dict().items():
        if k in _INST_SKIP or k in ("w", "h"):
            continue
        setattr(inst, k, json.loads(json.dumps(v)))
    inst.key = m.key
    inst.children = [El.from_dict(c.to_dict(), inst, fresh_ids=True) for c in m.children]
    prefix = ident(inst.name)
    for x in walk(inst.children):
        x.name = prefix + x.name
        for a in ("is_master", "mid", "inst_of"):
            if hasattr(x, a):
                delattr(x, a)
    if getattr(m, "states", None):                 # state paths use child names: rename them too
        inst.states = {sn: {("/".join(prefix + p for p in path.split("/")) if path else ""): v
                            for path, v in snap.items()} for sn, snap in m.states.items()}
    _resize_children(inst, inst.w - m.w, inst.h - m.h)


def instance_root(e):
    p = e.parent
    while p is not None:
        if getattr(p, "inst_of", None):
            return p
        p = p.parent
    return None


# ---- one-click panel border ---------------------------------------------------------------------
def make_border(frame, line_color, corner_color, line_w=1, corner_len=16, corner_t=2, name="Border"):
    """A frame inside `frame` with 4 hairlines on the edges and 8 corner brackets, all anchored to follow resizes."""
    w, h = frame.w, frame.h
    b = El("Frame", name)
    b.anchor = "Stretch: Fill Parent"
    b.x, b.y, b.w, b.h = 0, 0, w, h
    b.parent = frame

    def img(n, x, y, iw, ih, col, anchor):
        e = El("Image", f"{name}{n}")
        e.x, e.y, e.w, e.h, e.anchor = x, y, iw, ih, anchor
        e.color = list(col)
        e.parent = b
        b.children.append(e)
        return e
    if line_color:
        img("LineT", 0, 0, w, line_w, line_color, "Stretch: Top Edge")
        img("LineB", 0, h - line_w, w, line_w, line_color, "Stretch: Bottom Edge")
        img("LineL", 0, 0, line_w, h, line_color, "Stretch: Left Edge")
        img("LineR", w - line_w, 0, line_w, h, line_color, "Stretch: Right Edge")
    if corner_color and corner_len > 0:
        L_, T_ = corner_len, corner_t
        for tag, (x, y, an) in {"TL": (0, 0, "Top Left"), "TR": (w - L_, 0, "Top Right"),
                                "BL": (0, h - T_, "Bottom Left"), "BR": (w - L_, h - T_, "Bottom Right")}.items():
            img(f"Corner{tag}H", x, y, L_, T_, corner_color, an)
        for tag, (x, y, an) in {"TL": (0, 0, "Top Left"), "TR": (w - T_, 0, "Top Right"),
                                "BL": (0, h - L_, "Bottom Left"), "BR": (w - T_, h - L_, "Bottom Right")}.items():
            img(f"Corner{tag}V", x, y, T_, L_, corner_color, an)
    return b


# ----------------------------------------------------------------------------
# v7: high-quality preview renderer (Pillow), fonts, theme
# ----------------------------------------------------------------------------
try:
    from PIL import Image as _PImage, ImageDraw as _PDraw, ImageFont as _PFont, ImageFilter as _PFilter, \
        ImageTk as _PTk
    HAVE_PIL = True
except Exception:                                   # Pillow not installed: the simple canvas renderer is used
    HAVE_PIL = False

_FONT_CACHE = {}
FONT_FILES = {"": "Roboto-Regular", "Roboto Regular": "Roboto-Regular", "Roboto Bold": "Roboto-Bold",
              "Roboto Condensed": "RobotoCondensed-Regular", "Roboto Condensed Bold": "RobotoCondensed-Bold",
              "Noto Sans (game text, all languages)": "Roboto-Regular"}


def pil_font(face, px):
    """ImageFont for one of the embedded faces at a pixel size."""
    px = max(4, min(400, int(round(px))))
    key = (face, px)
    f = _FONT_CACHE.get(key)
    if f is None:
        import base64
        import io
        data = _FONT_CACHE.get(("data", face))
        if data is None:
            data = base64.b64decode("".join(_FONT_B64[face]))
            _FONT_CACHE[("data", face)] = data
        f = _PFont.truetype(io.BytesIO(data), px)
        if len(_FONT_CACHE) > 400:
            _FONT_CACHE.clear()
            _FONT_CACHE[("data", face)] = data
        _FONT_CACHE[key] = f
    return f


def _c255(c, op=1.0, default=(255, 255, 255, 1)):
    c = list(c) if c else list(default)
    c = (c + [1])[:4]
    return (int(max(0, min(1, c[0])) * 255), int(max(0, min(1, c[1])) * 255), int(max(0, min(1, c[2])) * 255),
            int(max(0, min(1, float(c[3]) * op)) * 255))


def _lighten(rgba, amt):
    r, g, b, a = rgba
    return (min(255, int(r + (255 - r) * amt)), min(255, int(g + (255 - g) * amt)), min(255, int(b + (255 - b) * amt)),
            max(a, 60))


UI_ACCENT = (226, 167, 80)           # the designer's own accent (amber)

DARK = {
    "bg": "#1b1d20", "panel": "#22252a", "panel2": "#2a2e34", "field": "#30353c", "line": "#3a3f47",
    "text": "#e4e6e8", "muted": "#9aa1a9", "accent": "#e2a750", "accent2": "#f0bd6f", "sel": "#4a3b22",
    "canvas": "#16181b",
}

KIND_ICON = {"wbutton": "▭", "navbtn": "⌨", "checkbox": "☑", "slider": "━", "spin": "‹›", "edit": "⌶",
             "progress": "▰", "separator": "─", "blur": "◌", "text": "T", "container": "▢", "fill": "■",
             "media": "▣", "combo": "▾", "list": "☰"}


def apply_dark_theme(root):
    """A dark, flat look for the whole program."""
    import tkinter.font as tkfont
    D = DARK
    fam = "Segoe UI"
    try:
        if fam not in tkfont.families(root):
            fam = next((f for f in ("Inter", "Noto Sans", "DejaVu Sans", "Helvetica") if f in tkfont.families(root)),
                       "TkDefaultFont")
    except tk.TclError:
        fam = "TkDefaultFont"
    for nm in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
        try:
            tkfont.nametofont(nm).configure(family=fam, size=10)
        except tk.TclError:
            pass
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure(".", background=D["panel"], foreground=D["text"], fieldbackground=D["field"], bordercolor=D["line"],
                 darkcolor=D["panel"], lightcolor=D["panel"], troughcolor=D["bg"], focuscolor=D["accent"],
                 selectbackground=D["sel"], selectforeground=D["text"], insertcolor=D["text"], font=(fam, 10))
    st.configure("TFrame", background=D["panel"])
    st.configure("TLabel", background=D["panel"], foreground=D["text"])
    st.configure("Muted.TLabel", foreground=D["muted"])
    st.configure("Title.TLabel", font=(fam, 11, "bold"), foreground=D["text"])
    st.configure("TButton", background=D["panel2"], foreground=D["text"], bordercolor=D["line"], padding=(8, 3),
                 relief="flat")
    st.map("TButton", background=[("pressed", D["sel"]), ("active", D["field"])],
           bordercolor=[("active", D["accent"])])
    st.configure("Accent.TButton", background=D["accent"], foreground="#1b1406", bordercolor=D["accent"])
    st.map("Accent.TButton", background=[("pressed", D["accent"]), ("active", D["accent2"])],
           foreground=[("active", "#1b1406")])
    st.configure("Tool.TButton", padding=(6, 2))
    st.configure("TCheckbutton", background=D["panel"], foreground=D["text"], indicatorbackground=D["field"],
                 indicatorforeground=D["accent"])
    st.map("TCheckbutton", background=[("active", D["panel"])], indicatorbackground=[("selected", D["field"])])
    st.configure("TRadiobutton", background=D["panel"], foreground=D["text"])
    st.configure("TEntry", fieldbackground=D["field"], foreground=D["text"], bordercolor=D["line"], padding=3)
    st.map("TEntry", bordercolor=[("focus", D["accent"])], lightcolor=[("focus", D["accent"])])
    st.configure("TCombobox", fieldbackground=D["field"], background=D["panel2"], foreground=D["text"],
                 arrowcolor=D["muted"], bordercolor=D["line"], padding=2)
    st.map("TCombobox", fieldbackground=[("readonly", D["field"])], foreground=[("readonly", D["text"])],
           selectbackground=[("readonly", D["field"])], selectforeground=[("readonly", D["text"])],
           bordercolor=[("focus", D["accent"])], arrowcolor=[("active", D["accent"])])
    st.configure("TSpinbox", fieldbackground=D["field"], foreground=D["text"], arrowcolor=D["muted"])
    st.configure("Treeview", background=D["panel"], fieldbackground=D["panel"], foreground=D["text"], rowheight=22,
                 bordercolor=D["panel"], borderwidth=0)
    st.map("Treeview", background=[("selected", D["sel"])], foreground=[("selected", D["accent2"])])
    st.configure("Treeview.Heading", background=D["panel2"], foreground=D["muted"])
    st.configure("TNotebook", background=D["panel"], bordercolor=D["line"])
    st.configure("TNotebook.Tab", background=D["panel2"], foreground=D["muted"], padding=(10, 4))
    st.map("TNotebook.Tab", background=[("selected", D["panel"])], foreground=[("selected", D["accent"])])
    st.configure("TPanedwindow", background=D["bg"])
    st.configure("Sash", sashthickness=4, gripcount=0, background=D["bg"])
    st.configure("TScrollbar", background=D["panel2"], troughcolor=D["panel"], bordercolor=D["panel"],
                 arrowcolor=D["muted"], gripcount=0)
    st.map("TScrollbar", background=[("active", D["field"])])
    st.configure("TSeparator", background=D["line"])
    st.configure("Bar.TFrame", background=D["bg"])
    st.configure("Bar.TLabel", background=D["bg"], foreground=D["muted"])
    st.configure("Seg.TButton", background=D["panel2"], padding=(10, 3))
    st.configure("SegOn.TButton", background=D["accent"], foreground="#1b1406", padding=(10, 3))
    st.map("SegOn.TButton", background=[("active", D["accent2"])], foreground=[("active", "#1b1406")])
    # classic Tk widgets (menus, listboxes, text boxes, dialogs)
    for pat, val in (("*Background", D["panel"]), ("*Foreground", D["text"]), ("*selectBackground", D["sel"]),
                     ("*selectForeground", D["accent2"]), ("*activeBackground", D["field"]),
                     ("*activeForeground", D["text"]), ("*insertBackground", D["text"]),
                     ("*highlightThickness", 0), ("*Menu.relief", "flat"), ("*Menu.borderWidth", 0),
                     ("*Menu.activeBorderWidth", 0), ("*Listbox.background", D["panel2"]),
                     ("*Text.background", D["panel2"]), ("*Entry.background", D["field"]),
                     ("*troughColor", D["bg"])):
        root.option_add(pat, val)
    root.configure(background=D["bg"])
    return fam


# ----------------------------------------------------------------------------
# Showcase project (start screen): a deployment menu that uses pages, states, named colours,
# text styles, masters/instances, borders and dynamic lists with sample data.
# ----------------------------------------------------------------------------
SHOWCASE_DATA = {
    "squads": [
        {"name": "Alpha", "type": "Rifle squad", "slots": "6 / 8", "lead": "Sgt. Miller"},
        {"name": "Bravo", "type": "Rifle squad", "slots": "7 / 8", "lead": "Sgt. Okafor"},
        {"name": "Charlie", "type": "Weapons squad", "slots": "3 / 6", "lead": "Sgt. Novak"},
        {"name": "Delta", "type": "Recon team", "slots": "2 / 4", "lead": "Cpl. Reyes"},
        {"name": "Echo", "type": "Armour crew", "slots": "1 / 3", "lead": "Open"},
        {"name": "Hotel", "type": "Rotary wing", "slots": "2 / 2", "lead": "Lt. Brandt"},
        {"name": "Mike", "type": "Medical", "slots": "1 / 3", "lead": "Open"},
    ],
    "roles": [
        {"code": "SL", "role": "Squad Leader", "status": "Sgt. Miller"},
        {"code": "TL", "role": "Team Leader", "status": "OPEN"},
        {"code": "MED", "role": "Combat Medic", "status": "Pfc. Haddad"},
        {"code": "AR", "role": "Automatic Rifle", "status": "OPEN"},
        {"code": "GR", "role": "Grenadier", "status": "Cpl. Diaz"},
        {"code": "AT", "role": "Anti-Tank", "status": "OPEN"},
        {"code": "RIF", "role": "Rifleman", "status": "Pvt. Lindqvist"},
        {"code": "MKS", "role": "Marksman", "status": "OPEN"},
    ],
    "loadout": [
        {"item": "M16A2 rifle", "detail": "5.56 mm · 6 magazines"},
        {"item": "M9 pistol", "detail": "9 mm · 2 magazines"},
        {"item": "M67 grenade", "detail": "× 2"},
        {"item": "AN/PRC-77 radio", "detail": "Squad net 41.0 MHz"},
        {"item": "Binoculars", "detail": "M22, 7× zoom"},
    ],
}

SHOWCASE_COLORS = {
    "Amber": [0.886, 0.655, 0.314, 1.0], "AmberSoft": [0.886, 0.655, 0.314, 0.16],
    "Ink": [0.09, 0.07, 0.035, 1.0], "Panel": [0.035, 0.043, 0.047, 0.86], "PanelHi": [1.0, 1.0, 1.0, 0.045],
    "Card": [0.075, 0.086, 0.094, 0.92], "Line": [1.0, 1.0, 1.0, 0.1], "Text": [0.95, 0.95, 0.93, 1.0],
    "Muted": [0.62, 0.65, 0.63, 1.0], "Green": [0.5, 0.75, 0.36, 1.0], "Grey": [0.43, 0.45, 0.47, 1.0],
    "Dim": [0.024, 0.031, 0.039, 0.58],
}
SHOWCASE_STYLES = {
    "Display": {"font": "Roboto Condensed Bold", "size": 56, "color": "Text", "halign": None},
    "Heading": {"font": "Roboto Condensed Bold", "size": 30, "color": "Text", "halign": None},
    "Label": {"font": "Roboto Condensed Bold", "size": 16, "color": "Muted", "halign": None},
    "Kicker": {"font": "Roboto Condensed Bold", "size": 16, "color": "Amber", "halign": None},
    "Body": {"font": "Roboto Regular", "size": 18, "color": "Text", "halign": None},
    "Caption": {"font": "Roboto Regular", "size": 15, "color": "Muted", "halign": None},
}


def build_showcase():
    """(roots, root name, project extras) for the showcase deployment menu."""
    import tempfile
    data_path = os.path.join(tempfile.gettempdir(), "reforger_ui_designer_showcase.json")
    try:
        with open(data_path, "w", encoding="utf-8") as f:
            json.dump(SHOWCASE_DATA, f, indent=1)
    except OSError:
        pass
    C, S = SHOWCASE_COLORS, SHOWCASE_STYLES

    def W(key, name, parent=None, x=0, y=0, w=None, h=None, anchor="Top Left", color=None, **kw):
        e = El(key, name)
        e.x, e.y, e.anchor = x, y, anchor
        if w is not None:
            e.w = w
        if h is not None:
            e.h = h
        if color is not None:
            if isinstance(color, str):
                e.color, e.color_ref = list(C[color]), color
            else:
                e.color = list(color)
        for k, v in kw.items():
            if k == "props":
                e.props.update(v)
            elif k == "slot":
                e.slot.update(v)
            else:
                setattr(e, k, v)
        if parent is not None:
            e.parent = parent
            parent.children.append(e)
        return e

    def T(name, parent, x, y, w, h, text, style="Body", ha="Left", va="Center", anchor="Top Left", **kw):
        e = W("Text", name, parent, x, y, w, h, anchor, props={"Text": text, "Horizontal Alignment": ha,
                                                                 "Vertical Alignment": va}, **kw)
        e.text_style = style
        apply_text_style(e, S[style], C)
        if ha != "Left":
            e.props["Horizontal Alignment"] = ha
        return e

    def ST(name, parent, text, style="Body", ha="Left", slot=None, **kw):
        """Text inside a layout slot."""
        e = W("Text", name, parent, props={"Text": text, "Horizontal Alignment": ha, "Vertical Alignment": "Center"},
              slot=slot or {"h_align": 3, "v_align": 3}, **kw)
        e.text_style = style
        apply_text_style(e, S[style], C)
        return e

    def IMG(name, parent, x, y, w, h, color, anchor="Top Left", **kw):
        return W("Image", name, parent, x, y, w, h, anchor, color, **kw)

    def FILL(name, parent, color):
        if parent.spec.container == "free":
            return IMG(name, parent, 0, 0, parent.w, parent.h, color, "Stretch: Fill Parent")
        return W("Image", name, parent, color=color, slot={"h_align": 3, "v_align": 3})

    def BTN(name, parent, x, y, w, h, color, label, style="Label", label_color=None, anchor="Top Left", **kw):
        b = W("Button", name, parent, x, y, w, h, anchor, color, **kw)
        lb = ST(name + "Label", b, label, style, "Center")
        if label_color:
            lb.color, lb.color_ref = list(C[label_color]), label_color
        return b

    roots = []
    roots.append(W("WLibBlur", "Blur", None, 0, 0, 1920, 1080, "Stretch: Fill Parent"))
    roots.append(IMG("Dim", None, 0, 0, 1920, 1080, "Dim", "Stretch: Fill Parent"))
    content = W("Frame", "Content", None, 0, 0, 1920, 1080, "Stretch: Fill Parent", anim_open="Fade in")
    roots.append(content)

    # ---- shared header
    IMG("TopRule", content, 64, 24, 1792, 1, "Line", "Stretch: Top Edge")
    IMG("TopRuleAccent", content, 64, 24, 140, 2, "Amber")
    T("Operation", content, 64, 34, 700, 22, "OPERATION NIGHTFALL  ·  EVERON", "Kicker")
    T("Heading", content, 64, 54, 700, 64, "DEPLOYMENT", "Display")
    T("Subtitle", content, 64, 118, 700, 26, "Choose a squad, pick a role, then deploy.", "Caption")
    tabs = W("HorizontalLayout", "Tabs", content, 760, 70, 504, 52)
    tab_btns = []
    for i, t in enumerate(["SQUADS", "LOADOUT", "MAP"]):
        box = W("SizeLayout", f"Tab{t.title()}Box", tabs, props={"WidthOverride": 164},
                slot={"padding": [0, 0, 4, 0], "h_align": 0, "v_align": 3})
        b = W("Button", f"Tab{t.title()}", box, color=[1, 1, 1, 0.0], slot={"h_align": 3, "v_align": 3})
        lb = ST(f"Tab{t.title()}Label", b, t, "Heading", "Center")
        lb.props["Font Size"] = 22
        ul = W("SizeLayout", f"Tab{t.title()}Line", b, props={"HeightOverride": 3}, slot={"h_align": 3, "v_align": 2})
        W("Image", f"Tab{t.title()}LineFill", ul, color="Amber", slot={"h_align": 3, "v_align": 3})
        tab_btns.append((b, lb, ul))
    IMG("TabsRule", content, 760, 121, 500, 1, "Line")
    for i, (b, lb, ul) in enumerate(tab_btns):
        b.color, ul.visible = list(C["AmberSoft"]), True
        lb.color = list(C["Text"])
        active = state_snapshot(b)
        b.color, ul.visible = [1, 1, 1, 0.0], False
        lb.color = list(C["Muted"])
        inactive = state_snapshot(b)
        b.states = {"Active": active, "Inactive": inactive} if i == 0 else {"Inactive": inactive, "Active": active}
        state_apply(b, b.states["Active" if i == 0 else "Inactive"])
        b.state_shown = "Active" if i == 0 else "Inactive"

    chip = W("Frame", "PlayerChip", content, 1336, 44, 520, 84, "Top Right")
    FILL("PlayerChipBg", chip, "Panel")
    IMG("PlayerChipAccent", chip, 0, 0, 3, 84, "Amber", "Stretch: Left Edge")
    T("PlayerName", chip, 24, 12, 300, 32, "SGT. J. MILLER", "Heading", live=True)
    T("PlayerSlot", chip, 24, 46, 300, 24, "ALPHA 1-1  ·  SQUAD LEADER", "Label", live=True)
    T("DeployLabel", chip, 330, 12, 170, 22, "DEPLOY IN", "Label", "Right", anchor="Top Right")
    tm = T("DeployTimer", chip, 330, 32, 170, 44, "00:45", "Heading", "Right", anchor="Top Right", live=True)
    tm.color, tm.color_ref, tm.props["Font Size"] = list(C["Amber"]), "Amber", 38

    # ---- pages
    pages = []
    for nm, tab in (("Squads", "TabSquads"), ("Loadout", "TabLoadout"), ("Map", "TabMap")):
        p = W("Frame", f"Page_{nm}", content, 0, 0, 1920, 1080, "Stretch: Fill Parent", page=True, page_tab=tab)
        pages.append(p)
    p_sq, p_lo, p_map = pages

    # master panel (instances below follow it)
    panel = W("Frame", "Panel", p_sq, 64, 160, 400, 806, "Stretch: Left Edge")
    FILL("Bg", panel, "Panel")
    IMG("Header", panel, 0, 0, 400, 52, "PanelHi", "Stretch: Top Edge")
    IMG("Rule", panel, 0, 52, 400, 1, "Line", "Stretch: Top Edge")
    IMG("Mark", panel, 18, 19, 3, 15, "Amber")
    brd = make_border(panel, C["Line"], C["Amber"], 1, 18, 2, name="Border")
    for x in brd.children:
        x.color_ref = "Line" if "Line" in x.name else "Amber"
    panel.children.append(brd)
    panel.is_master, panel.mid = True, new_guid()

    def instance(name, parent, x, y, w, h, anchor):
        inst = El("Frame", name)
        inst.x, inst.y, inst.w, inst.h, inst.anchor = x, y, w, h, anchor
        inst.inst_of = panel.mid
        inst.parent = parent
        parent.children.append(inst)
        sync_instance(inst, panel)
        return inst

    # ---- Squads page: squad list (left)
    T("SquadsTitle", p_sq, 92, 160, 200, 52, "SQUADS", "Label")
    T("SquadsCount", p_sq, 300, 160, 148, 52, "7 AVAILABLE", "Kicker", "Right")
    sq = W("VerticalLayout", "SquadList", p_sq, 72, 228, 384, 726, "Stretch: Left Edge", list_template=True,
           data_file=data_path, data_path="squads", data_class="TAG_SquadInfo",
           bind={"SquadName": "name", "SquadType": "type", "SquadSlots": "slots", "SquadLead": "lead"})
    row = W("SizeLayout", "SquadRow", sq, props={"HeightOverride": 86}, slot={"h_align": 3, "v_align": 0, "padding": [0, 0, 0, 8]})
    rb = W("Button", "SquadButton", row, color="PanelHi", slot={"h_align": 3, "v_align": 3})
    rc = W("Frame", "SquadContent", rb, 0, 0, 384, 86, slot={"h_align": 3, "v_align": 3})
    IMG("SquadAccent", rc, 0, 0, 3, 86, "Amber", "Stretch: Left Edge")
    T("SquadName", rc, 20, 8, 230, 36, "Alpha", "Heading")
    T("SquadSlots", rc, 230, 10, 136, 32, "6 / 8", "Heading", "Right", anchor="Top Right").props["Font Size"] = 24
    T("SquadType", rc, 20, 46, 200, 26, "Rifle squad", "Caption")
    T("SquadLead", rc, 180, 46, 186, 26, "Sgt. Miller", "Caption", "Right", anchor="Top Right")

    # ---- Squads page: squad header + role cards (centre)
    hdr = W("Frame", "SquadHeader", p_sq, 488, 160, 900, 120, "Stretch: Top Edge")
    FILL("SquadHeaderBg", hdr, "Panel")
    T("SquadKicker", hdr, 28, 16, 500, 22, "RIFLE SQUAD  ·  LEAD SGT. MILLER", "Kicker", live=True)
    T("SquadTitle", hdr, 28, 36, 500, 70, "ALPHA", "Display", live=True)
    for i, (lab, val, colr) in enumerate((("SLOTS", "6 / 8", "Text"), ("READY", "4", "Green"), ("SQUAD NET", "41.0 MHz", "Amber"))):
        bx = 900 - 28 - (3 - i) * 150
        T(f"Stat{i}Label", hdr, bx, 22, 140, 22, lab, "Label", anchor="Top Right")
        v = T(f"Stat{i}Value", hdr, bx, 44, 150, 50, val, "Heading", anchor="Top Right", live=True)
        v.color, v.color_ref = list(C[colr]), colr
        v.props["Font Size"] = 34
    cards = W("WrapLayout", "RoleCards", p_sq, 488, 300, 904, 666, "Stretch: Fill Parent", list_template=True,
              data_file=data_path, data_path="roles", data_class="TAG_RoleInfo",
              bind={"RoleCode": "code", "RoleName": "role", "RoleStatus": "status"})
    card = W("SizeLayout", "RoleCard", cards, props={"WidthOverride": 214, "HeightOverride": 156},
             slot={"padding": [0, 0, 12, 12]})
    cb = W("Button", "RoleButton", card, color="Card", slot={"h_align": 3, "v_align": 3})
    cc = W("Frame", "RoleContent", cb, 0, 0, 214, 156, slot={"h_align": 3, "v_align": 3})
    bar = IMG("RoleBar", cc, 0, 0, 214, 3, "Green", "Stretch: Top Edge")
    code = W("Frame", "RoleBadge", cc, 16, 18, 62, 40)
    cfill = FILL("RoleBadgeFill", code, "AmberSoft")
    ctext = T("RoleCode", code, 0, 0, 62, 40, "SL", "Heading", "Center", anchor="Stretch: Fill Parent")
    ctext.color, ctext.color_ref, ctext.props["Font Size"] = list(C["Amber"]), "Amber", 22
    T("RoleName", cc, 16, 70, 186, 32, "Squad Leader", "Heading").props["Font Size"] = 22
    IMG("RoleDivider", cc, 16, 114, 182, 1, "Line", "Stretch: Bottom Edge")
    dot = IMG("RoleDot", cc, 16, 128, 8, 8, "Green", "Bottom Left")
    stt = T("RoleStatus", cc, 32, 118, 170, 28, "OPEN", "Caption", anchor="Bottom Left")
    open_ = state_snapshot(card)
    bar.color = dot.color = list(C["Grey"])
    stt.props["Text"] = "Cpl. Diaz"
    taken = state_snapshot(card)
    bar.color = dot.color = list(C["Amber"])
    cb.color = list(C["AmberSoft"])
    stt.props["Text"] = "YOU"
    yours = state_snapshot(card)
    card.states = {"Open": open_, "Taken": taken, "Yours": yours}
    state_apply(card, open_)
    card.state_shown = "Open"

    # ---- Squads page: role details (right)
    instance("DetailsPanel", p_sq, 1412, 160, 444, 806, "Stretch: Right Edge")
    det = W("Frame", "Details", p_sq, 1412, 160, 444, 806, "Stretch: Right Edge")
    T("DetailsTitle", det, 28, 0, 300, 52, "SELECTED ROLE", "Label")
    big = W("Frame", "DetailsBadge", det, 28, 76, 96, 64)
    FILL("DetailsBadgeFill", big, "AmberSoft")
    bt = T("DetailsCode", big, 0, 0, 96, 64, "SL", "Heading", "Center", anchor="Stretch: Fill Parent", live=True)
    bt.color, bt.color_ref, bt.props["Font Size"] = list(C["Amber"]), "Amber", 32
    T("DetailsKicker", det, 140, 76, 280, 22, "COMMAND", "Kicker", live=True)
    T("DetailsRole", det, 140, 98, 290, 44, "Squad Leader", "Heading", live=True).props["Font Size"] = 34
    T("DetailsText", det, 28, 160, 388, 84, "Leads the squad, keeps contact with platoon command and decides "
      "where the fire teams move.", "Body", va="Top", live=True).props["Wrap"] = True
    IMG("LoadoutMark", det, 28, 268, 3, 15, "Amber")
    T("LoadoutTitle", det, 40, 260, 300, 30, "LOADOUT", "Label")
    lo = W("VerticalLayout", "LoadoutList", det, 28, 300, 388, 300, list_template=True, data_file=data_path,
           data_path="loadout", data_class="TAG_LoadoutItem", bind={"ItemName": "item", "ItemDetail": "detail"})
    lr = W("SizeLayout", "LoadoutRow", lo, props={"HeightOverride": 54}, slot={"h_align": 3, "v_align": 0, "padding": [0, 0, 0, 6]})
    lf = W("Frame", "LoadoutContent", lr, 0, 0, 388, 54, slot={"h_align": 3, "v_align": 3})
    IMG("LoadoutRowBg", lf, 0, 0, 388, 54, "PanelHi", "Stretch: Fill Parent")
    T("ItemName", lf, 16, 4, 360, 26, "M16A2 rifle", "Body")
    T("ItemDetail", lf, 16, 28, 360, 22, "5.56 mm · 6 magazines", "Caption")
    BTN("DeployButton", det, 28, 704, 388, 64, "Amber", "DEPLOY", "Heading", "Ink", "Bottom Left")
    BTN("SwapButton", det, 28, 632, 388, 56, "PanelHi", "SWITCH ROLE", "Label", "Text", "Bottom Left")

    # ---- Loadout page
    instance("CategoryPanel", p_lo, 64, 160, 400, 806, "Stretch: Left Edge")
    T("CategoryTitle", p_lo, 92, 160, 300, 52, "CATEGORIES", "Label")
    catl = W("VerticalLayout", "Categories", p_lo, 80, 232, 368, 400)
    for i, nm in enumerate(["Primary weapon", "Sidearm", "Explosives", "Equipment", "Uniform"]):
        b = W("WLibButton", f"Cat{i}", catl, props={"m_sText": nm.upper()}, slot={"h_align": 3, "v_align": 0, "padding": [0, 0, 0, 10]})
        b.h = 56
    weap = W("Frame", "WeaponView", p_lo, 488, 160, 900, 806, "Stretch: Fill Parent")
    FILL("WeaponViewBg", weap, "Panel")
    T("WeaponKicker", weap, 32, 24, 500, 22, "PRIMARY WEAPON", "Kicker")
    T("WeaponName", weap, 32, 46, 600, 70, "M16A2", "Display", live=True)
    T("WeaponDesc", weap, 32, 118, 600, 26, "5.56×45 mm assault rifle · semi / 3-round burst", "Caption")
    sil = W("Frame", "WeaponSilhouette", weap, 90, 200, 720, 230)
    for i, (x, y, w, h) in enumerate(((0, 90, 520, 34), (500, 96, 220, 20), (140, 124, 60, 90), (40, 124, 90, 50),
                                     (300, 60, 140, 30), (230, 124, 70, 30))):
        IMG(f"Part{i}", sil, x, y, w, h, [0.75, 0.77, 0.76, 0.18])
    opts = W("VerticalLayout", "WeaponOptions", weap, 32, 470, 836, 300, "Stretch: Bottom Edge")
    W("WLibSpinBox", "AmmoType", opts, props={"m_sLabel": "Ammunition"}, slot={"h_align": 3, "v_align": 0, "padding": [0, 0, 0, 12]}).h = 56
    W("WLibSlider", "Magazines", opts, props={"m_sLabel": "Magazines", "m_bUseLabel": True, "m_fValue": 60},
      slot={"h_align": 3, "v_align": 0, "padding": [0, 0, 0, 12]}).h = 56
    W("WLibCheckbox", "Suppressor", opts, props={"m_sLabel": "Suppressor"}, slot={"h_align": 3, "v_align": 0, "padding": [0, 0, 0, 12]}).h = 56
    W("WLibCheckbox", "Optic", opts, props={"m_sLabel": "4× optic"}, slot={"h_align": 3, "v_align": 0, "padding": [0, 0, 0, 12]}).h = 56
    instance("StatsPanel", p_lo, 1412, 160, 444, 806, "Stretch: Right Edge")
    T("StatsTitle", p_lo, 1440, 160, 300, 52, "WEIGHT", "Label")
    T("StatsWeight", p_lo, 1440, 228, 380, 60, "18.4 kg", "Display").props["Font Size"] = 48
    W("WLibProgressBar", "WeightBar", p_lo, 1440, 300, 388, 10, props={"m_fValue": 0.46})
    T("StatsNote", p_lo, 1440, 324, 388, 60, "Light load: full sprint speed.", "Caption", va="Top")

    # ---- Map page
    mp = instance("MapPanel", p_map, 64, 160, 1328, 806, "Stretch: Fill Parent")
    grid = W("Frame", "MapGrid", p_map, 84, 232, 1288, 714, "Stretch: Fill Parent")
    FILL("MapBase", grid, [0.16, 0.2, 0.16, 0.85])
    for i in range(1, 12):
        IMG(f"MapV{i}", grid, i * 107, 0, 1, 714, [1, 1, 1, 0.07], "Stretch: Left Edge")
    for i in range(1, 7):
        IMG(f"MapH{i}", grid, 0, i * 102, 1288, 1, [1, 1, 1, 0.07], "Stretch: Top Edge")
    for i, (x, y, nm) in enumerate(((330, 260, "ALPHA"), (520, 410, "BRAVO"), (760, 300, "CHARLIE"), (980, 520, "OBJ. HILL 212"))):
        IMG(f"Marker{i}", grid, x, y, 16, 16, "Amber")
        t_ = T(f"MarkerLabel{i}", grid, x + 24, y - 6, 220, 28, nm, "Label")
        t_.color, t_.color_ref = list(C["Text"]), "Text"
    T("MapTitle", p_map, 92, 160, 400, 52, "AREA OF OPERATIONS", "Label")
    instance("LegendPanel", p_map, 1412, 160, 444, 806, "Stretch: Right Edge")
    T("LegendTitle", p_map, 1440, 160, 300, 52, "OBJECTIVES", "Label")
    leg = W("VerticalLayout", "Objectives", p_map, 1440, 232, 388, 400, "Stretch: Right Edge")
    for i, (nm, st_) in enumerate((("Secure Hill 212", "PRIMARY"), ("Hold the bridge", "SECONDARY"), ("Recover intel", "OPTIONAL"))):
        rr = W("SizeLayout", f"Obj{i}", leg, props={"HeightOverride": 70}, slot={"h_align": 3, "v_align": 0, "padding": [0, 0, 0, 8]})
        ff = W("Frame", f"Obj{i}Content", rr, 0, 0, 388, 70, slot={"h_align": 3, "v_align": 3})
        IMG(f"Obj{i}Bg", ff, 0, 0, 388, 70, "PanelHi", "Stretch: Fill Parent")
        T(f"Obj{i}Kicker", ff, 16, 8, 300, 20, st_, "Kicker")
        T(f"Obj{i}Name", ff, 16, 30, 360, 30, nm, "Body")

    # ---- shared footer
    foot = W("Frame", "Footer", content, 64, 990, 1792, 60, "Stretch: Bottom Edge")
    FILL("FooterBg", foot, "Panel")
    IMG("FooterRule", foot, 0, 0, 1792, 1, "Line", "Stretch: Top Edge")
    hints = W("HorizontalLayout", "Hints", foot, 16, 10, 900, 40)
    for nm, act, lab in (("HintBack", "MenuBack", "Back"), ("HintSelect", "MenuSelect", "Select"), ("HintTabs", "Q / E", "Switch tab")):
        b = W("WLibNavButton", nm, hints, props={"m_sActionName": act, "m_sLabel": lab},
              slot={"h_align": 0, "v_align": 3, "padding": [0, 0, 24, 0]})
        b.w = 180
    T("ReadyLabel", foot, 1180, 0, 260, 60, "SQUAD READINESS", "Label", "Right", anchor="Middle Right")
    W("WLibProgressBar", "Readiness", foot, 1456, 25, 320, 10, "Middle Right", props={"m_fValue": 0.68})

    # unique names inside each exported layout (main + each list row)
    for scope in [list(walk_main(roots))] + [list(walk(c.children)) for c in list_containers(roots)]:
        for _ in range(4):
            seen = {}
            for e in scope:
                seen.setdefault(e.name, []).append(e)
            dup = [v for v in seen.values() if len(v) > 1]
            if not dup:
                break
            for v in dup:
                for e in v[1:]:
                    e.name = (e.parent.name if e.parent is not None else "") + e.name
    extra = {"strings": {}, "anim_speed": 5.0, "fade_close": True, "hud_layer": "", "hotkey": "", "hotkey_pad": "",
             "single_root_slot": None, "loc_prefix": "", "dialogs": [],
             "colors": {k: list(v) for k, v in C.items()}, "text_styles": {k: dict(v) for k, v in S.items()},
             "backdrop": {}}
    return roots, "TAG_Deployment", extra


# ----------------------------------------------------------------------------
# project files
# ----------------------------------------------------------------------------
def project_to_json(roots, root_name, live_ms=250, extra=None):
    d = {"version": 2, "root_name": root_name, "live_ms": live_ms, "elements": [e.to_dict() for e in roots]}
    if extra:
        d["extra"] = extra
    return d


def project_from_json(data):
    if data.get("version", 1) >= 2:
        return [El.from_dict(d) for d in data["elements"]], data.get("root_name", "Root")
    roots = []                                   # v1 (flat) -> v2
    v1_anchor = {"Top Left", "Top Center", "Top Right", "Middle Left", "Center", "Middle Right",
                 "Bottom Left", "Bottom Center", "Bottom Right"}
    for d in data["elements"]:
        key = d["wtype"] if d["wtype"] in SPECS else "Frame"
        e = El(key, d["name"])
        e.x, e.y, e.w, e.h = d["x"], d["y"], d["w"], d["h"]
        e.color = d.get("color", e.color)
        e.anchor = d.get("anchor", "Top Left") if d.get("anchor") in v1_anchor else "Top Left"
        if "Text" in e.props:
            e.props["Text"] = d.get("text", "Text")
            e.props["Font Size"] = d.get("font_size", 24)
        if "Texture" in e.props:
            e.props["Texture"] = d.get("texture", "")
        if key == "Button" and d.get("text"):
            t = El("Text", e.name + "_Label")
            t.props["Text"], t.parent = d["text"], e
            t.slot["h_align"] = t.slot["v_align"] = 1
            e.children.append(t)
        roots.append(e)
    return roots, "Root"


# ----------------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------------
class ScrollFrame(ttk.Frame):
    def __init__(self, master, **kw):
        super().__init__(master, **kw)
        self.cv = tk.Canvas(self, highlightthickness=0, width=320)
        sb = ttk.Scrollbar(self, orient="vertical", command=self.cv.yview)
        self.inner = ttk.Frame(self.cv)
        self.inner.bind("<Configure>", lambda e: self.cv.configure(scrollregion=self.cv.bbox("all")))
        self._win = self.cv.create_window((0, 0), window=self.inner, anchor="nw")
        self.cv.bind("<Configure>", lambda e: self.cv.itemconfigure(self._win, width=e.width))
        self.cv.configure(yscrollcommand=sb.set)
        self.cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.cv.bind("<Enter>", lambda e: self.cv.bind_all("<MouseWheel>", self._wheel))
        self.cv.bind("<Leave>", lambda e: self.cv.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        self.cv.yview_scroll(int(-e.delta / 120), "units")


class GuideWindow(tk.Toplevel):
    INLINE = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\)|\*[^*\s][^*]*\*)")

    def __init__(self, master):
        super().__init__(master)
        self.title("Widget & Scripting Guide")
        self.geometry("1150x820")
        self.marks, self._links = [], 0
        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True)
        left = ttk.Frame(pw, padding=4)
        self.toc = ttk.Treeview(left, show="tree", selectmode="browse")
        self.toc.pack(fill="both", expand=True)
        self.toc.bind("<<TreeviewSelect>>", lambda e: self._toc_go())
        pw.add(left, weight=0)
        right = ttk.Frame(pw, padding=4)
        bar = ttk.Frame(right)
        bar.pack(fill="x")
        ttk.Label(bar, text="Find:").pack(side="left")
        self.q = tk.StringVar()
        ent = ttk.Entry(bar, textvariable=self.q, width=30)
        ent.pack(side="left", padx=4)
        ent.bind("<Return>", lambda e: self.find())
        ttk.Button(bar, text="Next", command=self.find).pack(side="left")
        ttk.Button(bar, text="Copy code at cursor", command=self.copy_code).pack(side="right")
        body = ttk.Frame(right)
        body.pack(fill="both", expand=True, pady=(4, 0))
        self.t = tk.Text(body, wrap="word", padx=14, pady=10, relief="flat", font=("Segoe UI", 10),
                         cursor="arrow", spacing3=2)
        sb = ttk.Scrollbar(body, orient="vertical", command=self.t.yview)
        self.t.configure(yscrollcommand=sb.set)
        self.t.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        pw.add(right, weight=1)
        t = self.t
        t.tag_configure("h1", font=("Segoe UI", 18, "bold"), spacing3=8)
        t.tag_configure("h2", font=("Segoe UI", 15, "bold"), foreground="#e2a750", spacing1=18, spacing3=6)
        t.tag_configure("h3", font=("Segoe UI", 12, "bold"), spacing1=12, spacing3=4)
        t.tag_configure("bold", font=("Segoe UI", 10, "bold"))
        t.tag_configure("italic", font=("Segoe UI", 10, "italic"))
        t.tag_configure("code", font=("Consolas", 10), background="#30353c", foreground="#f0d9a8")
        t.tag_configure("codeblock", font=("Consolas", 10), background="#14161a", foreground="#d8dadc", lmargin1=18, lmargin2=18,
                        wrap="none")
        t.tag_configure("bullet", lmargin1=18, lmargin2=34)
        t.tag_configure("bullet2", lmargin1=40, lmargin2=56)
        t.tag_configure("rowhead", font=("Segoe UI", 10, "bold"), spacing1=6)
        t.tag_configure("rowcell", lmargin1=22, lmargin2=22)
        t.tag_configure("quiet", foreground="#9aa1a9")
        t.tag_configure("link", foreground="#7fb8ff", underline=True)
        t.tag_configure("hit", background="#6b5420")
        self.render(GUIDE_MD)
        t.configure(state="disabled")

    # ---- markdown rendering (headings, lists, tables, code, inline marks, links)
    def inline(self, text, extra=()):
        for part in self.INLINE.split(text):
            if not part:
                continue
            if part.startswith("`") and part.endswith("`") and len(part) > 1:
                self.t.insert("end", part[1:-1], ("code",) + tuple(extra))
            elif part.startswith("**") and part.endswith("**") and len(part) > 4:
                self.t.insert("end", part[2:-2], ("bold",) + tuple(extra))
            elif part.startswith("[") and "](" in part and part.endswith(")"):
                label, url = part[1:-1].split("](", 1)
                self._links += 1
                tag = f"link{self._links}"
                self.t.insert("end", label, ("link", tag) + tuple(extra))
                self.t.tag_bind(tag, "<Button-1>", lambda e, u=url: webbrowser.open(u))
            elif part.startswith("*") and part.endswith("*") and len(part) > 2:
                self.t.insert("end", part[1:-1], ("italic",) + tuple(extra))
            else:
                self.t.insert("end", part, tuple(extra))

    def render(self, md):
        lines = md.splitlines()
        i, parent = 0, ""
        while i < len(lines):
            ln = lines[i]
            if ln.startswith("```"):
                i += 1
                block = []
                while i < len(lines) and not lines[i].startswith("```"):
                    block.append(lines[i].replace("\t", "    "))
                    i += 1
                self.t.insert("end", "\n".join(block) + "\n", "codeblock")
                self.t.insert("end", "\n")
            elif ln.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    cells = [x.strip() for x in lines[i].strip().strip("|").split("|")]
                    if not all(set(x) <= set("-: ") for x in cells):
                        rows.append(cells)
                    i += 1
                i -= 1
                head = rows[0] if rows else []
                for r in rows[1:]:
                    self.inline(r[0], ("rowhead",))
                    self.t.insert("end", "\n", "rowhead")
                    for j in range(1, len(r)):
                        if not r[j]:
                            continue
                        self.t.insert("end", (head[j] if j < len(head) else "") + ": ", ("quiet", "rowcell"))
                        self.inline(r[j], ("rowcell",))
                        self.t.insert("end", "\n", "rowcell")
                self.t.insert("end", "\n")
            elif ln.startswith("#"):
                level = len(ln) - len(ln.lstrip("#"))
                text = ln[level:].strip()
                mark = f"sec{len(self.marks)}"
                self.t.mark_set(mark, "end-1c")
                self.t.mark_gravity(mark, "left")
                self.marks.append((text, mark))
                self.t.insert("end", text + "\n", f"h{min(level, 3)}")
                if level == 2:
                    self.toc.insert("", "end", iid=mark, text=text, open=False)
                    parent = mark
                elif level == 3 and parent:
                    self.toc.insert(parent, "end", iid=mark, text=text)
            elif re.match(r"^\s*[-*] ", ln):
                deep = len(ln) - len(ln.lstrip()) >= 2
                self.t.insert("end", ("◦ " if deep else "• "), "bullet2" if deep else "bullet")
                self.inline(re.sub(r"^\s*[-*] ", "", ln), ("bullet2" if deep else "bullet",))
                self.t.insert("end", "\n", "bullet2" if deep else "bullet")
            elif re.match(r"^\d+\. ", ln):
                self.inline(ln, ("bullet",))
                self.t.insert("end", "\n", "bullet")
            elif not ln.strip():
                self.t.insert("end", "\n")
            else:
                self.inline(ln)
                self.t.insert("end", "\n")
            i += 1

    # ---- navigation
    def _toc_go(self):
        s = self.toc.selection()
        if s:
            self.t.yview(s[0])

    def goto(self, heading):
        for text, mark in self.marks:
            if text == heading or text.startswith(heading):
                self.t.yview(mark)
                if self.toc.exists(mark):
                    self.toc.selection_set(mark)
                    self.toc.see(mark)
                return

    def find(self):
        q = self.q.get().strip()
        if not q:
            return
        self.t.tag_remove("hit", "1.0", "end")
        start = self.t.index("insert +1c") if self.t.tag_ranges("sel") or True else "1.0"
        pos = self.t.search(q, start, nocase=True, stopindex="end") or self.t.search(q, "1.0", nocase=True)
        if pos:
            end = f"{pos}+{len(q)}c"
            self.t.tag_add("hit", pos, end)
            self.t.mark_set("insert", end)
            self.t.see(pos)

    def copy_code(self):
        idx = self.t.index("insert")
        rng = self.t.tag_prevrange("codeblock", idx + "+1c")
        if rng and self.t.compare(rng[0], "<=", idx) and self.t.compare(idx, "<=", rng[1]):
            self.clipboard_clear()
            self.clipboard_append(self.t.get(*rng).replace("    ", "\t"))


class Designer(tk.Tk):
    HANDLE = 8

    def __init__(self):
        super().__init__()
        self.ui_font = apply_dark_theme(self)
        self.title(f"{APP_NAME} {APP_VERSION}")
        self.geometry("1680x940")
        self.hq = tk.BooleanVar(value=HAVE_PIL)
        self.mode = "edit"
        self.zoom, self.base_scale = 1.0, 1.0
        self._pv_vals, self._pv_hover, self._pv_drag_slider = {}, None, False
        self._scene_cache = {}
        self.scene_style = tk.StringVar(value="Dark scene")
        self.outlines = tk.BooleanVar(value=True)
        self.badges_on = tk.BooleanVar(value=False)
        self.sharp = tk.BooleanVar(value=True)
        self._start_dismissed = False
        self._pan, self._space = None, False
        self.roots, self.sel, self.root_name = [], None, "Root"
        self.snap = tk.BooleanVar(value=True)
        self.grid_on = tk.BooleanVar(value=True)
        self.names_on = tk.BooleanVar(value=False)
        self.undo_stack, self.redo_stack = [], []
        self.rects, self.info = {}, {}
        self.drag = None
        self.project_path = None
        self.scale, self.ox, self.oy = 0.5, 20, 20
        self.live = {}
        self.scroll_offsets = {}
        self.draw_list = []
        self._tree_lock = False
        self.guide_win = None
        self.live_ms = 250
        # project extras (saved in the project file and in undo snapshots)
        self.strings = {}            # localisation: "#KEY" -> English text
        self.anim_speed = 4.0
        self.fade_close = True
        self.hud_layer = ""
        self.hotkey = ""
        self.hotkey_pad = ""
        self.single_root_slot = None
        self.loc_prefix = ""
        self.dialogs = []
        self.colors = {}             # named colours: name -> [r, g, b, a] (sRGB)
        self.text_styles = {}        # name -> {"font", "size", "color", "halign"}
        self.backdrop = {}           # {"path", "opacity"}: picture behind the canvas (never exported)
        # v6 editor state
        self.multi = []
        self.cur_page = ""
        self._bd_cache, self._isig, self._guides = {}, {}, []
        self.smart_snap = tk.BooleanVar(value=True)
        self.wire = tk.BooleanVar(value=False)
        # view-only state
        self.screen_w = REF_W
        self.screen_var = tk.IntVar(value=REF_W)
        self.long_text = tk.BooleanVar(value=False)
        self._img_cache, self._img_refs = {}, []
        self.check_win = None
        self._build()
        self.after(80, self.fit)

    # ================================================================ build UI
    def _build(self):
        mb = tk.Menu(self)
        m = tk.Menu(mb, tearoff=0)
        m.add_command(label="New", accelerator="Ctrl+N", command=self.new_project)
        m.add_command(label="Start Screen", command=self.show_start)
        m.add_command(label="Open Project...", accelerator="Ctrl+O", command=self.open_project)
        m.add_command(label="Save Project", accelerator="Ctrl+S", command=self.save_project)
        m.add_command(label="Save Project As...", command=lambda: self.save_project(True))
        m.add_separator()
        m.add_command(label="Export .layout...", accelerator="Ctrl+E", command=self.do_export_layout)
        m.add_command(label="Export Enforce Script helper...", command=self.do_export_script)
        m.add_command(label="Export Menu Scripts (class + menu ID + helper)...", command=self.do_export_menu_scripts)
        m.add_command(label="Export HUD Scripts (info display + helper)...", command=self.do_export_hud_scripts)
        m.add_command(label="Export Code-built UI (no .layout)...", command=self.do_export_code_built)
        m.add_separator()
        m.add_command(label="Import .layout...", command=self.do_import_layout)
        m.add_command(label="Insert .layout into Selected...", command=self.do_insert_layout)
        m.add_command(label="Import Code-built Script (.c)...", command=self.do_import_script)
        m.add_command(label="Export Selected as Reusable Widget...", command=self.do_export_reusable)
        m.add_command(label="Configurable Dialogs (popups)...", command=self.open_dialogs_editor)
        m.add_command(label="Export String Table (CSV)...", command=self.do_export_strings)
        m.add_separator()
        m.add_command(label="Quit", command=self.destroy)
        mb.add_cascade(label="File", menu=m)
        m = tk.Menu(mb, tearoff=0)
        m.add_command(label="Undo", accelerator="Ctrl+Z", command=self.undo)
        m.add_command(label="Redo", accelerator="Ctrl+Y", command=self.redo)
        m.add_separator()
        m.add_command(label="Copy", accelerator="Ctrl+C", command=self.copy_sel)
        m.add_command(label="Cut", accelerator="Ctrl+X", command=self.cut_sel)
        m.add_command(label="Paste into Selected", accelerator="Ctrl+V", command=self.paste)
        m.add_command(label="Duplicate", accelerator="Ctrl+D", command=self.duplicate)
        m.add_command(label="Delete", accelerator="Del", command=self.delete_selected)
        m.add_command(label="Bring Forward (later in list)", accelerator="PgUp", command=lambda: self.reorder(1))
        m.add_command(label="Send Backward (earlier in list)", accelerator="PgDn", command=lambda: self.reorder(-1))
        m.add_command(label="Select Parent", accelerator="Esc", command=self.select_parent)
        m.add_separator()
        m.add_command(label="Lock / Unlock in Editor", accelerator="Ctrl+L", command=self.toggle_lock)
        m.add_command(label="Hide / Show in Editor", accelerator="Ctrl+H", command=self.toggle_hide)
        m.add_command(label="Unlock and Show All", command=self.show_all_hidden)
        m.add_separator()
        m.add_command(label="Make Master (instances follow it)", command=self.make_master)
        m.add_command(label="New Instance of Selected Master", command=self.new_instance)
        m.add_command(label="Detach Instance", command=self.detach_instance)
        mb.add_cascade(label="Edit", menu=m)
        m = tk.Menu(mb, tearoff=0)
        for lbl, how in (("Align Left Edges", "left"), ("Align Centres (horizontal)", "hcenter"),
                         ("Align Right Edges", "right"), ("Align Top Edges", "top"),
                         ("Align Middles (vertical)", "vcenter"), ("Align Bottom Edges", "bottom")):
            m.add_command(label=lbl, command=lambda h=how: self.arrange(h))
        m.add_separator()
        m.add_command(label="Space Evenly Across", command=lambda: self.arrange("dist_h"))
        m.add_command(label="Space Evenly Down", command=lambda: self.arrange("dist_v"))
        m.add_separator()
        m.add_command(label="Same Width as Last Clicked", command=lambda: self.arrange("same_w"))
        m.add_command(label="Same Height as Last Clicked", command=lambda: self.arrange("same_h"))
        m.add_command(label="Same Size as Last Clicked", command=lambda: self.arrange("same_size"))
        m.add_separator()
        m.add_command(label="(Shift+click on the canvas, or Ctrl+click in the hierarchy, to select several)",
                      state="disabled")
        mb.add_cascade(label="Arrange", menu=m)
        m = tk.Menu(mb, tearoff=0)
        m.add_checkbutton(label="Show Grid", variable=self.grid_on, command=self.redraw)
        m.add_checkbutton(label="Show Names", variable=self.names_on, command=self.redraw)
        m.add_checkbutton(label="Snap to Grid", variable=self.snap)
        m.add_command(label="Fit Canvas", command=self.fit)
        m.add_checkbutton(label="Smart Snapping and Distances (hold Alt to skip)", variable=self.smart_snap)
        m.add_separator()
        m.add_command(label="Interactive Preview", accelerator="F5", command=self.toggle_preview)
        m.add_checkbutton(label="High-quality Preview (real fonts, transparency, blur)" + ("" if HAVE_PIL else " - needs Pillow"),
                          variable=self.hq, command=self.redraw, state="normal" if HAVE_PIL else "disabled")
        sm4 = tk.Menu(m, tearoff=0)
        for nm in ("Dark scene", "Checker", "Flat"):
            sm4.add_radiobutton(label=nm, value=nm, variable=self.scene_style, command=self.redraw)
        m.add_cascade(label="Preview Background", menu=sm4)
        m.add_checkbutton(label="Show Container Outlines", variable=self.outlines, command=self.redraw)
        m.add_checkbutton(label="Show Badges (LIVE, STATES...)", variable=self.badges_on, command=self.redraw)
        m.add_checkbutton(label="Sharp Rendering (2× supersampling)", variable=self.sharp, command=self.redraw)
        m.add_command(label="Zoom In", accelerator="Ctrl++", command=lambda: self.zoom_by(1.25))
        m.add_command(label="Zoom Out", accelerator="Ctrl+-", command=lambda: self.zoom_by(0.8))
        m.add_command(label="Zoom to Fit", accelerator="Ctrl+0", command=self.fit)
        m.add_command(label="Actual Size (100%)", accelerator="Ctrl+1", command=self.zoom_actual)
        m.add_separator()
        m.add_command(label="Backdrop Image (trace a design)...", command=self.choose_backdrop)
        sm2 = tk.Menu(m, tearoff=0)
        for pct in (25, 50, 75, 100):
            sm2.add_command(label=f"{pct}%", command=lambda v=pct / 100: self.set_backdrop_opacity(v))
        m.add_cascade(label="Backdrop Opacity (needs Pillow)", menu=sm2)
        m.add_checkbutton(label="Widgets as Outlines", variable=self.wire, command=self.redraw)
        m.add_command(label="Remove Backdrop", command=self.remove_backdrop)
        m.add_separator()
        sm = tk.Menu(m, tearoff=0)
        for name, w in SCREEN_PRESETS:
            sm.add_radiobutton(label=name + ("   (design size)" if w == REF_W else ""), value=w,
                               variable=self.screen_var, command=self.set_screen)
        m.add_cascade(label="Preview Screen Shape", menu=sm)
        m.add_checkbutton(label="Long Text Preview (translations)", variable=self.long_text, command=self.redraw)
        mb.add_cascade(label="View", menu=m)
        m = tk.Menu(mb, tearoff=0)
        m.add_command(label="Check Layout", accelerator="F7", command=self.open_checker)
        m.add_command(label="Colours & Text Styles...", command=self.open_styles)
        m.add_command(label="Add Border to Selected Frame...", command=self.add_border)
        m.add_separator()
        m.add_command(label="Localise Texts...", command=self.do_localise)
        m.add_command(label="Convert .layout Menu to Script...", command=self.do_convert_layout)
        m.add_command(label="Convert Script to .layout...", command=self.do_convert_script)
        m.add_command(label="Project Settings (animations, hotkey, HUD layer)",
                      command=lambda: self.select(None))
        mb.add_cascade(label="Tools", menu=m)
        m = tk.Menu(mb, tearoff=0)
        m.add_command(label="Widget & Scripting Guide", accelerator="F1", command=self.open_guide)
        m.add_command(label="Guide for selected widget", command=lambda: self.open_guide(for_selection=True))
        m.add_command(label="Guide: Ways to build UI (layout vs script)",
                      command=lambda: (self.open_guide(), self.guide_win.goto("Ways to build UI")))
        m.add_command(label="Guide: Script-driven UI (live, lists, canvas, code-built)",
                      command=lambda: (self.open_guide(), self.guide_win.goto("Script-driven UI")))
        m.add_command(label="Guide: Preview, zoom and the start screen",
                      command=lambda: (self.open_guide(), self.guide_win.goto("Seeing it like the game")))
        m.add_command(label="Guide: Polish & tools (import, preview, localisation, animations...)",
                      command=lambda: (self.open_guide(), self.guide_win.goto("Polish and tools")))
        sm = tk.Menu(m, tearoff=0)
        for label, head in (("Import an existing .layout", "Import an existing .layout"),
                            ("Preview other screen shapes", "Preview other screen shapes"),
                            ("Check Layout (F7)", "Check Layout"),
                            ("Localisation (string tables)", "Localisation"),
                            ("Open and close animations", "Open and close animations"),
                            ("Tooltips, button colours and sounds", "Tooltips, button colours and sounds"),
                            ("Configurable dialogs (popups)", "Configurable dialogs"),
                            ("A key to open the menu", "A key to open the menu"),
                            ("HUD layer", "HUD layer"),
                            ("Colours (sRGB vs linear)", "Colours (sRGB in the designer"),
                            ("Textures and imagesets", "Textures and imagesets"),
                            ("Copy, paste and placing layout files", "Copy, paste and placing layout files"),
                            ("Reusable widgets", "Reusable widgets")):
            sm.add_command(label=label, command=lambda h=head: (self.open_guide(), self.guide_win.goto(h)))
        m.add_cascade(label="Polish & tools topics", menu=sm)
        m.add_command(label="Guide: Building big screens (pages, styles, states, data...)",
                      command=lambda: (self.open_guide(), self.guide_win.goto("Building big screens")))
        sm3 = tk.Menu(m, tearoff=0)
        for label, head in (("Pages: one screen per tab", "Pages: one screen per tab"),
                            ("Named colours and text styles", "Named colours and text styles"),
                            ("States: one widget, several looks", "States: one widget, several looks"),
                            ("Sample data in dynamic lists", "Sample data in dynamic lists"),
                            ("Selecting several, aligning, spacing", "Selecting several widgets"),
                            ("Smart snapping and distances", "Smart snapping and distances"),
                            ("Lock and hide in the editor", "Lock and hide in the editor"),
                            ("Backdrop: trace a design", "Backdrop: trace a design"),
                            ("One-click panel border", "One-click panel border"),
                            ("Masters and instances", "Masters and instances"),
                            ("Example plan: a tabbed role picker", "Example plan: a tabbed role picker")):
            sm3.add_command(label=label, command=lambda h=head: (self.open_guide(), self.guide_win.goto(h)))
        m.add_cascade(label="Big screens topics", menu=sm3)
        m.add_command(label="Guide: Convert a .layout menu to script",
                      command=lambda: (self.open_guide(), self.guide_win.goto("Convert a .layout menu to script")))
        m.add_command(label="Guide: Convert a script to a .layout",
                      command=lambda: (self.open_guide(), self.guide_win.goto("Convert a script to a .layout")))
        m.add_command(label="Guide: Script-built menus (run the script)",
                      command=lambda: (self.open_guide(), self.guide_win.goto("Script-built menus: run the script")))
        m.add_separator()
        m.add_command(label="Load Showcase (deployment menu)", command=self.load_showcase)
        m.add_command(label="Load Example Layout (settings menu)", command=self.load_example)
        m.add_command(label="Save Example .layout File...", command=self.save_example)
        m.add_separator()
        m.add_command(label="Quick Guide", command=self.show_help)
        m.add_separator()
        m.add_command(label="Report a Bug / Suggest a Feature...", command=lambda: self._open_url(ISSUES_URL))
        m.add_command(label="Check for Updates...", command=lambda: self._open_url(PROJECT_URL + "/releases"))
        m.add_command(label=f"About {APP_NAME}", command=self.show_about)
        mb.add_cascade(label="Help", menu=m)
        self.config(menu=mb)

        main = ttk.PanedWindow(self, orient="horizontal")
        main.pack(fill="both", expand=True)

        # ---- left: palette + hierarchy
        left = ttk.PanedWindow(main, orient="vertical")
        pal = ttk.Frame(left, padding=4)
        ttk.Label(pal, text="Widgets  (double-click to add)", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.palette = ttk.Treeview(pal, show="tree", height=18, selectmode="browse")
        psb = ttk.Scrollbar(pal, orient="vertical", command=self.palette.yview)
        self.palette.configure(yscrollcommand=psb.set)
        self.palette.pack(side="top", fill="both", expand=True)
        for cat in CATS:
            self.palette.insert("", "end", iid="cat:" + cat, text=cat, open=True)
        for s in SPEC_LIST:
            self.palette.insert("cat:" + s.cat, "end", iid="spec:" + s.key,
                                text=f"{KIND_ICON.get(s.preview, '•')}  {s.display}")
        self.palette.bind("<Double-1>", self.on_palette_add)
        self.palette.bind("<Return>", self.on_palette_add)
        self.palette.bind("<<TreeviewSelect>>", self.on_palette_select)
        self.pal_desc = ttk.Label(pal, text="", wraplength=260, foreground="#9aa1a9", justify="left")
        self.pal_desc.pack(fill="x", pady=(4, 0))
        ttk.Button(pal, text="Add selected widget", command=self.on_palette_add).pack(fill="x", pady=2)
        left.add(pal, weight=3)

        hier = ttk.Frame(left, padding=4)
        ttk.Label(hier, text="Hierarchy", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.tree = ttk.Treeview(hier, show="tree", selectmode="extended")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self.on_tree_select)
        bar = ttk.Frame(hier)
        bar.pack(fill="x")
        for txt, cmd in (("▲", lambda: self.reorder(-1)), ("▼", lambda: self.reorder(1)),
                         ("Dup", self.duplicate), ("Del", self.delete_selected)):
            ttk.Button(bar, text=txt, width=5, command=cmd).pack(side="left", padx=1)
        left.add(hier, weight=2)
        main.add(left, weight=0)

        # ---- center: canvas
        mid = ttk.Frame(main)
        self.canvas = tk.Canvas(mid, bg="#2b2b2b", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self._build_pagebar(mid)
        sbar = ttk.Frame(mid, style="Bar.TFrame")
        sbar.pack(fill="x")
        ttk.Button(sbar, text="100%", style="Tool.TButton", command=self.zoom_actual).pack(side="right", padx=1)
        ttk.Button(sbar, text="Fit", style="Tool.TButton", command=self.fit).pack(side="right", padx=1)
        ttk.Button(sbar, text="+", width=2, style="Tool.TButton", command=lambda: self.zoom_by(1.25)).pack(side="right", padx=1)
        self.zoom_lbl = ttk.Label(sbar, text="100%", width=6, anchor="center", style="Bar.TLabel")
        self.zoom_lbl.pack(side="right")
        ttk.Button(sbar, text="-", width=2, style="Tool.TButton", command=lambda: self.zoom_by(0.8)).pack(side="right", padx=1)
        self.status = ttk.Label(sbar, text="", anchor="w", style="Bar.TLabel")
        self.status.pack(side="left", fill="x", expand=True)
        main.add(mid, weight=1)

        # ---- right: properties
        right = ttk.Frame(main, padding=(4, 4))
        ttk.Label(right, text="Properties", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.propsf = ScrollFrame(right)
        self.propsf.pack(fill="both", expand=True)
        main.add(right, weight=0)

        c = self.canvas
        c.bind("<Button-1>", self.on_down)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_up)
        c.bind("<Motion>", self.on_motion)
        c.bind("<Button-3>", self.on_context)
        c.bind("<MouseWheel>", lambda ev: self.on_wheel(ev, -ev.delta / 120))
        c.bind("<Button-4>", lambda ev: self.on_wheel(ev, -1))
        c.bind("<Button-5>", lambda ev: self.on_wheel(ev, 1))
        c.bind("<Control-MouseWheel>", lambda ev: self.on_ctrl_wheel(ev, -ev.delta / 120))
        c.bind("<Control-Button-4>", lambda ev: self.on_ctrl_wheel(ev, -1))
        c.bind("<Control-Button-5>", lambda ev: self.on_ctrl_wheel(ev, 1))
        c.bind("<Button-2>", self.pan_start)
        c.bind("<B2-Motion>", self.pan_move)
        c.bind("<ButtonRelease-2>", self.pan_end)
        c.bind("<Leave>", lambda ev: c.delete("hover"))
        c.bind("<KeyPress-space>", lambda ev: setattr(self, "_space", True))
        c.bind("<KeyRelease-space>", lambda ev: setattr(self, "_space", False))
        c.bind("<Configure>", lambda e: self.fit())

        self.bind_all("<Control-z>", lambda e: self._guard(self.undo))
        self.bind_all("<Control-y>", lambda e: self._guard(self.redo))
        self.bind_all("<Control-d>", lambda e: self._guard(self.duplicate))
        self.bind_all("<Control-c>", lambda e: self._guard(self.copy_sel))
        self.bind_all("<Control-x>", lambda e: self._guard(self.cut_sel))
        self.bind_all("<Control-v>", lambda e: self._guard(self.paste))
        self.bind_all("<Control-l>", lambda e: self._guard(self.toggle_lock))
        self.bind_all("<Control-h>", lambda e: self._guard(self.toggle_hide))
        self.bind_all("<Control-s>", lambda e: self.save_project())
        self.bind_all("<Control-o>", lambda e: self.open_project())
        self.bind_all("<Control-n>", lambda e: self.new_project())
        self.bind_all("<Control-e>", lambda e: self.do_export_layout())
        self.bind_all("<F1>", lambda e: self.open_guide(for_selection=True))
        self.bind_all("<F7>", lambda e: self.open_checker())
        self.bind_all("<Delete>", lambda e: self._guard(self.delete_selected))
        self.bind_all("<Escape>", lambda e: self._guard(lambda: self.set_mode("edit") if self.mode == "preview"
                                                         else self.select_parent()))
        self.bind_all("<F5>", lambda e: self.toggle_preview())
        self.bind_all("<Control-0>", lambda e: self._guard(self.fit))
        self.bind_all("<Control-1>", lambda e: self._guard(self.zoom_actual))
        self.bind_all("<Control-equal>", lambda e: self._guard(lambda: self.zoom_by(1.25)))
        self.bind_all("<Control-plus>", lambda e: self._guard(lambda: self.zoom_by(1.25)))
        self.bind_all("<Control-minus>", lambda e: self._guard(lambda: self.zoom_by(0.8)))
        self.bind_all("<Prior>", lambda e: self._guard(lambda: self.reorder(1)))
        self.bind_all("<Next>", lambda e: self._guard(lambda: self.reorder(-1)))
        for k, (dx, dy) in {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}.items():
            self.bind_all(f"<{k}>", lambda e, dx=dx, dy=dy: self._guard(lambda: self.nudge(dx, dy), canvas_only=True)
                          if self.screen_w == REF_W else None)
            self.bind_all(f"<Shift-{k}>", lambda e, dx=dx, dy=dy: self._guard(lambda: self.nudge(dx * 10, dy * 10), canvas_only=True))

        self.ctx = tk.Menu(self, tearoff=0)
        self.ctx.add_command(label="Copy", command=self.copy_sel)
        self.ctx.add_command(label="Paste into This", command=self.paste)
        self.ctx.add_command(label="Duplicate", command=self.duplicate)
        self.ctx.add_command(label="Delete", command=self.delete_selected)
        self.ctx.add_separator()
        self.ctx.add_command(label="Bring Forward", command=lambda: self.reorder(1))
        self.ctx.add_command(label="Send Backward", command=lambda: self.reorder(-1))
        self.ctx.add_command(label="Select Parent", command=self.select_parent)
        self.build_props()

    def _guard(self, fn, canvas_only=False):
        f = self.focus_get()
        if isinstance(f, (tk.Entry, ttk.Entry, ttk.Combobox, tk.Text)):
            return
        if canvas_only and isinstance(f, ttk.Treeview):
            return
        fn()

    # ================================================================ coords
    def fit(self):
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        if cw < 50:
            return
        self.base_scale = min((cw - 40) / self.screen_w, (ch - 40) / REF_H)
        self.zoom = 1.0
        self.scale = self.base_scale
        self.ox = (cw - self.screen_w * self.scale) / 2
        self.oy = (ch - REF_H * self.scale) / 2
        self._update_zoom_label()
        self.redraw()

    def sc(self, x, y):
        return self.ox + x * self.scale, self.oy + y * self.scale

    def ref(self, sx, sy):
        return (sx - self.ox) / self.scale, (sy - self.oy) / self.scale

    def snapv(self, v):
        return round(v / GRID) * GRID if self.snap.get() else round(v)

    # ================================================================ tree ops
    def siblings(self, e):
        return e.parent.children if e.parent else self.roots

    def prect(self, e):
        return self.rects.get(id(e.parent), (0, 0, self.screen_w, REF_H)) if e.parent else (0, 0, self.screen_w, REF_H)

    def unique_name(self, base):
        base = "".join(ch for ch in base if ch.isalnum() or ch == "_") or "Widget"
        names = {e.name for e in walk(self.roots)}
        if base not in names:
            return base
        i = 1
        while f"{base}{i}" in names:
            i += 1
        return f"{base}{i}"

    def slot_defaults(self, e, kind):
        s = e.slot
        if kind == "vertical":
            s["h_align"], s["v_align"] = 3, 0
        elif kind == "horizontal":
            s["h_align"], s["v_align"] = 0, 3
        elif kind == "scroll":
            s["h_align"], s["v_align"] = 3, 0
        elif kind in ("overlay", "align", "button"):
            s["h_align"], s["v_align"] = 3, 3
        elif kind == "grid":
            n = len(e.parent.children) - 1 if e.parent else 0
            s["col"], s["row"] = n % 3, n // 3
        elif kind == "wrap":
            s["padding"] = [4, 4, 4, 4]

    def attach(self, e, parent, index=None, center=True):
        e.parent = parent
        lst = parent.children if parent else self.roots
        lst.insert(len(lst) if index is None else index, e)
        kind = parent.spec.container if parent else "free"
        self.slot_defaults(e, kind)
        if kind == "free" and center:
            pr = self.rects.get(id(parent), (0, 0, REF_W, REF_H)) if parent else (0, 0, REF_W, REF_H)
            e.x, e.y = self.snapv((pr[2] - e.w) / 2), self.snapv((pr[3] - e.h) / 2)

    def add_widget(self, key):
        self._start_dismissed = True
        if self.mode == "preview":
            self.set_mode("edit")
        self.push_undo()
        s = SPECS[key]
        parent = None
        if self.sel is not None:
            parent = self.sel if self.sel.spec.container else self.sel.parent
        e = El(key, self.unique_name(s.display.split("(")[0].replace(" ", "")))
        if parent is not None and parent.spec.container != "free":
            e.w, e.h = s.size
        self.attach(e, parent)
        if key == "Button":
            lbl = El("Text", self.unique_name(e.name + "_Label"))
            lbl.props["Text"] = "Button"
            lbl.props["Horizontal Alignment"] = "Center"
            lbl.props["Vertical Alignment"] = "Center"
            self.attach(lbl, e)
            lbl.slot["h_align"] = lbl.slot["v_align"] = 3
        self.select(e, structural=True)

    def reparent(self, e, new_parent):
        if new_parent is e or (new_parent is not None and self.is_desc(new_parent, e)):
            return
        if new_parent is not None and not new_parent.spec.container:
            return
        self.push_undo()
        r = self.rects.get(id(e), (e.x, e.y, e.w, e.h))
        self.siblings(e).remove(e)
        self.attach(e, new_parent, center=False)
        if (new_parent.spec.container if new_parent else "free") == "free":
            pr = self.rects.get(id(new_parent), (0, 0, REF_W, REF_H)) if new_parent else (0, 0, REF_W, REF_H)
            e.x, e.y = round(r[0] - pr[0]), round(r[1] - pr[1])
            e.w, e.h = max(1, round(r[2])), max(1, round(r[3]))
        self.select(e, structural=True)

    def is_desc(self, a, b):
        while a is not None:
            if a is b:
                return True
            a = a.parent
        return False

    # ---------------------------------------------------------------- copy / paste
    CLIP_TAG = "reforger_ui_designer_clip"

    def copy_sel(self):
        e = self.sel
        if e is None:
            return
        rect = self.rects.get(id(e), (e.x, e.y, e.w, e.h))
        data = {self.CLIP_TAG: 1, "kind": parent_kind(e), "w": round(rect[2]), "h": round(rect[3]),
                "widget": e.to_dict()}
        self._clip = data
        try:                                   # also on the system clipboard, so it pastes into another window
            self.clipboard_clear()
            self.clipboard_append(json.dumps(data))
        except tk.TclError:
            pass
        self.status.config(text=f"  Copied {e.name} ({sum(1 for _ in walk([e]))} widgets). "
                                "Select a container and press Ctrl+V.")

    def cut_sel(self):
        if self.sel is None:
            return
        self.copy_sel()
        self.delete_selected()

    def _clip_data(self):
        try:
            d = json.loads(self.clipboard_get())
            if isinstance(d, dict) and d.get(self.CLIP_TAG):
                return d
        except (tk.TclError, ValueError, TypeError):
            pass
        return getattr(self, "_clip", None)

    def _target_container(self):
        t_ = None
        if self.sel is not None:
            t_ = self.sel if self.sel.spec.container else self.sel.parent
        while t_ is not None and not t_.spec.container:
            t_ = t_.parent
        return t_

    def _place_in(self, e, target, src_kind=None, src_wh=None):
        kind = target.spec.container if target else "free"
        e.parent = target
        (target.children if target else self.roots).append(e)
        if kind != src_kind:
            self.slot_defaults(e, kind)
        if kind == "free":
            if src_kind not in (None, "free") and src_wh:
                e.w, e.h = max(1, int(src_wh[0] or e.w)), max(1, int(src_wh[1] or e.h))
                e.anchor = "Top Left"
            pr = self.rects.get(id(target), (0, 0, REF_W, REF_H)) if target else (0, 0, REF_W, REF_H)
            sibs = target.children if target else self.roots
            if e.anchor != "Stretch: Fill Parent" and (e.x + e.w > pr[2] or e.y + e.h > pr[3] or e.x < 0 or e.y < 0):
                e.x, e.y = self.snapv(max(0, (pr[2] - e.w) / 2)), self.snapv(max(0, (pr[3] - e.h) / 2))
            for _ in range(50):                   # step past copies already sitting there
                if not any(s is not e and s.x == e.x and s.y == e.y and s.w == e.w for s in sibs):
                    break
                e.x, e.y = e.x + 20, e.y + 20
            if e.anchor == "Stretch: Fill Parent":
                e.x, e.y, e.w, e.h = 0, 0, round(pr[2]), round(pr[3])

    def paste(self):
        d = self._clip_data()
        if not d:
            self.status.config(text="  Nothing to paste: select a widget and press Ctrl+C first.")
            return
        target = self._target_container()
        self.push_undo()
        e = El.from_dict(d["widget"], target, fresh_ids=True)
        for x in walk([e]):
            x.name = self.unique_name(x.name)
        self._place_in(e, target, d.get("kind"), (d.get("w"), d.get("h")))
        self.select(e, structural=True)
        self.status.config(text=f"  Pasted {e.name} into {target.name if target else 'the screen'}.")

    # ---------------------------------------------------------------- insert a .layout
    @staticmethod
    def _resource_name_for(path):
        """Workbench resource name ({GUID}path) from the .meta file next to a .layout, if there is one."""
        meta = path + ".meta"
        if os.path.isfile(meta):
            try:
                with open(meta, encoding="utf-8", errors="replace") as f:
                    m = re.search(r'Name\s+"(\{[0-9A-Fa-f]{16}\}[^"]+)"', f.read())
                if m:
                    return m.group(1)
            except OSError:
                pass
        return None

    def do_insert_layout(self):
        p = filedialog.askopenfilename(title="Insert .layout", filetypes=[("Enfusion layout", "*.layout"), ("All", "*.*")])
        if not p:
            return
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                roots, root_name, single, warn = import_layout(f.read())
        except Exception as ex:
            messagebox.showerror("Insert failed", str(ex))
            return
        if not roots:
            messagebox.showerror("Insert .layout", "That file has no widgets.")
            return
        stem = os.path.splitext(os.path.basename(p))[0]
        target = self._target_container()
        where = target.name if target else "the screen"
        choice = messagebox.askyesnocancel(
            "Insert .layout",
            f"Insert {stem}.layout into {where}.\n\n"
            "Yes = editable copy: its widgets are added and you can change anything.\n\n"
            "No = linked prefab: one widget that points at the file, so changes to the file show up everywhere "
            "it's used. The designer shows it as a labelled box.")
        if choice is None:
            return
        self.push_undo()
        if choice:                                     # editable copy
            if single is None:                         # full-screen file: keep its widgets together in a frame
                top = El("Frame", stem)
                top.anchor = "Stretch: Fill Parent"
                for c in roots:
                    c.parent = top
                    top.children.append(c)
            else:
                top = roots[0]
                if top.name in ("Root", "Widget"):
                    top.name = stem
        else:                                          # linked prefab instance
            res = self._resource_name_for(p)
            if not res:
                res = simpledialog.askstring(
                    "Linked prefab",
                    "Resource name of the file, with its {GUID} (in Workbench: right-click it in the Resource "
                    "Browser > Copy Resource Name):",
                    initialvalue="{0000000000000000}UI/layouts/" + os.path.basename(p), parent=self)
                if not res:
                    self.undo()
                    return
            src = roots[0] if single is not None else None
            top = El(src.key if src is not None else "Frame", stem)
            top.props = {q.key: (False if q.key == "rb_on" else None) for q in top.spec.props}
            top.color = [1, 1, 1, 1] if top.spec.color is not None else None
            top.prefab_ref = res
            if src is not None:
                top.w, top.h = src.w, src.h
            else:
                top.anchor = "Stretch: Fill Parent"
        for x in walk([top]):
            x.name = self.unique_name(x.name)
        top.x, top.y = (top.x, top.y) if top.anchor == "Stretch: Fill Parent" else (-1, -1)
        self._place_in(top, target, "free" if single is None else None)
        self.select(top, structural=True)
        n = sum(1 for _ in walk([top]))
        self.status.config(text=f"  Inserted {stem}.layout into {where} as "
                                + ("an editable copy" if choice else "a linked prefab")
                                + f" ({n} widget{'s' if n != 1 else ''}).")

    def duplicate(self):
        e = self.sel
        if not e:
            return
        self.push_undo()
        d = El.from_dict(e.to_dict(), e.parent, fresh_ids=True)
        for x in walk([d]):
            x.name = self.unique_name(x.name)
        if parent_kind(e) == "free":
            d.x, d.y = e.x + 20, e.y + 20
        lst = self.siblings(e)
        lst.insert(lst.index(e) + 1, d)
        self.select(d, structural=True)

    def delete_selected(self):
        if len(self.multi) > 1:
            self.delete_multi()
            return
        e = self.sel
        if not e:
            return
        self.push_undo()
        self.siblings(e).remove(e)
        self.select(e.parent, structural=True)

    def reorder(self, delta):
        e = self.sel
        if not e:
            return
        lst = self.siblings(e)
        i = lst.index(e)
        j = max(0, min(len(lst) - 1, i + delta))
        if i == j:
            return
        self.push_undo()
        lst.insert(j, lst.pop(i))
        self.changed(structural=True)

    def nudge(self, dx, dy):
        lst = [x for x in self._sel_list() if parent_kind(x) == "free"]
        if lst:
            self.push_undo()
            for e in lst:
                e.x += dx
                e.y += dy
            self.changed()

    def select_parent(self):
        if self.sel is not None:
            self.select(self.sel.parent)

    # ================================================================ undo
    EXTRA_KEYS = ("strings", "anim_speed", "fade_close", "hud_layer", "hotkey", "hotkey_pad", "single_root_slot", "loc_prefix",
                  "dialogs", "colors", "text_styles", "backdrop")

    def _extra(self):
        return {k: getattr(self, k) for k in self.EXTRA_KEYS}

    def _apply_extra(self, d):
        d = d or {}
        self.strings = dict(d.get("strings", {}))
        self.anim_speed = float(d.get("anim_speed", 4.0))
        self.fade_close = bool(d.get("fade_close", True))
        self.hud_layer = d.get("hud_layer", "") or ""
        self.hotkey = d.get("hotkey", "") or ""
        self.hotkey_pad = d.get("hotkey_pad", "") or ""
        self.single_root_slot = d.get("single_root_slot")
        self.loc_prefix = d.get("loc_prefix", "") or ""
        self.dialogs = [dict(x) for x in d.get("dialogs", [])]
        self.colors = {k: list(v) for k, v in (d.get("colors") or {}).items()}
        self.text_styles = {k: dict(v) for k, v in (d.get("text_styles") or {}).items()}
        self.backdrop = dict(d.get("backdrop") or {})

    def _opts(self):
        return {"anim_speed": self.anim_speed, "fade_close": self.fade_close}

    def snapshot(self):
        return json.dumps(project_to_json(self.roots, self.root_name, self.live_ms, extra=self._extra()))

    def push_undo(self):
        self.undo_stack.append(self.snapshot())
        self.undo_stack = self.undo_stack[-UNDO_LIMIT:]
        self.redo_stack.clear()

    def _restore(self, snap):
        guid = self.sel.guid if self.sel else None
        data = json.loads(snap)
        self.roots, self.root_name = project_from_json(data)
        self._apply_extra(data.get("extra"))
        self.sel = next((e for e in walk(self.roots) if e.guid == guid), None)
        self.changed(structural=True)

    def undo(self):
        if self.undo_stack:
            self.redo_stack.append(self.snapshot())
            self._restore(self.undo_stack.pop())

    def redo(self):
        if self.redo_stack:
            self.undo_stack.append(self.snapshot())
            self._restore(self.redo_stack.pop())

    # ================================================================ selection / refresh
    def select(self, e, structural=False):
        self.sel = e
        self.multi = []
        self.changed(structural=structural, rebuild_props=True)

    def changed(self, structural=False, rebuild_props=False):
        if self._sync_instances():
            structural = True
        self.refresh_pagebar()
        self.redraw()
        if structural:
            self.rebuild_tree()
        else:
            self.refresh_tree_labels()
        self.sync_tree_selection()
        if structural or rebuild_props:
            self.build_props()
        else:
            self.update_live_fields()

    def rebuild_tree(self):
        self._tree_lock = True
        self.tree.delete(*self.tree.get_children())

        def add(e, parent_iid):
            self.tree.insert(parent_iid, "end", iid=str(id(e)), text=self._tree_text(e), open=True)
            for c in e.children:
                add(c, str(id(e)))
        for e in self.roots:
            add(e, "")
        self._tree_lock = False

    def _tree_text(self, e):
        icon = "▣" if getattr(e, "page", False) else KIND_ICON.get(e.spec.preview, "•")
        t = f"{icon}  {e.name}   · {e.spec.display}"
        tags = []
        if getattr(e, "page", False):
            tags.append("PAGE")
        if getattr(e, "is_master", False):
            tags.append("MASTER")
        if getattr(e, "inst_of", None):
            tags.append("INSTANCE")
        if len(getattr(e, "states", {}) or {}) >= 1:
            tags.append(f"{len(e.states)} states")
        if getattr(e, "ed_lock", False):
            tags.append("locked")
        if getattr(e, "ed_hide", False):
            tags.append("hidden in editor")
        if not e.visible:
            tags.append("hidden")
        return t + ("  (" + ", ".join(tags) + ")" if tags else "")

    def refresh_tree_labels(self):
        for e in walk(self.roots):
            if self.tree.exists(str(id(e))):
                self.tree.item(str(id(e)), text=self._tree_text(e))

    def sync_tree_selection(self):
        self._tree_lock = True
        if len(self.multi) > 1:
            ids = [str(id(x)) for x in self.multi if self.tree.exists(str(id(x)))]
            self.tree.selection_set(ids)
        elif self.sel is not None and self.tree.exists(str(id(self.sel))):
            self.tree.selection_set(str(id(self.sel)))
            self.tree.see(str(id(self.sel)))
        else:
            self.tree.selection_remove(*self.tree.selection())
        self._tree_lock = False

    def on_tree_select(self, _):
        if self._tree_lock:
            return
        s = self.tree.selection()
        if len(s) > 1:
            by_id = {str(id(x)): x for x in walk(self.roots)}
            new = [by_id[i] for i in s if i in by_id]
            if set(map(id, new)) == set(map(id, self.multi)):
                return                     # the event from our own sync_tree_selection
            self.multi = new
            foc = self.tree.focus()
            self.sel = by_id.get(foc) if foc in s else self.multi[-1]
            self.changed(rebuild_props=True)
            return
        if s:
            e = next((x for x in walk(self.roots) if str(id(x)) == s[0]), None)
            if e is not self.sel or self.multi:
                self.select(e)

    def on_palette_select(self, _):
        s = self.palette.selection()
        if s and s[0].startswith("spec:"):
            sp = SPECS[s[0][5:]]
            extra = f"\n\nClass: {sp.cls}" + ("\nPrefab: " + sp.prefab.split("}")[1] if sp.prefab else "")
            self.pal_desc.config(text=sp.desc + extra)
        else:
            self.pal_desc.config(text="")

    def on_palette_add(self, _=None):
        s = self.palette.selection()
        if s and s[0].startswith("spec:"):
            self.add_widget(s[0][5:])
        return "break"

    # ================================================================ drawing
    def redraw(self):
        self.rects, self.info = compute_layout(self.roots, self.scroll_offsets, screen_w=self.screen_w)
        c = self.canvas
        c.delete("all")
        self._img_refs = []
        self.draw_list = []
        if not self.roots and not self._start_dismissed and not self.project_path:
            self._draw_start()
            return
        if self._hq_active():
            img = self._render_scene()
            self._scene_photo = _PTk.PhotoImage(img)
            c.create_image(0, 0, image=self._scene_photo, anchor="nw")
            x0, y0 = self.sc(0, 0)
            x1, y1 = self.sc(self.screen_w, REF_H)
            if self.mode == "edit":
                cx, cy = self.sc(self.screen_w / 2, REF_H / 2)
                c.create_line(cx, y0, cx, y1, fill="#56606a", dash=(4, 6))
                c.create_line(x0, cy, x1, cy, fill="#56606a", dash=(4, 6))
            if self.screen_w != REF_W:
                name = next((n for n, w in SCREEN_PRESETS if w == self.screen_w), "")
                c.create_text(x0 + 6, y0 + 4, anchor="nw", fill="#ffd27f", font=("Segoe UI", 10, "bold"),
                              text=f"PREVIEW {name.split('(')[0].strip()}  - editing is off (View > Preview Screen Shape > 16:9)")
            for e in self.roots:
                self._overlay_tree(e, None)
            if self.mode == "edit":
                for m in self.multi:
                    if m is not self.sel and id(m) in self.rects:
                        mx, my, mw, mh = self.rects[id(m)]
                        A, B = self.sc(mx, my), self.sc(mx + mw, my + mh)
                        c.create_rectangle(*A, *B, outline="#ffb000", width=1, dash=(4, 2))
                if self.sel is not None and id(self.sel) in self.rects:
                    self.draw_selection(self.sel)
                if self.drag:
                    self._draw_guides()
            else:
                c.create_text(x1 - 8, y0 + 8, anchor="ne", text="▶ PREVIEW  ·  F5 / Esc to edit", fill=DARK["accent"],
                              font=("Segoe UI", 9, "bold"))
            return
        x0, y0 = self.sc(0, 0)
        x1, y1 = self.sc(self.screen_w, REF_H)
        c.create_rectangle(x0, y0, x1, y1, fill="#3d4a3d", outline="#888")
        self._fills = []            # (X0, Y0, X1, Y1, rgb) of drawn fills, for alpha blending
        if self.backdrop:
            self._draw_backdrop(x0, y0, x1, y1)
        if self.grid_on.get():
            for gx in range(0, self.screen_w + 1, 50):
                sx = self.sc(gx, 0)[0]
                c.create_line(sx, y0, sx, y1, fill="#4a584a" if gx % 100 else "#566656")
            for gy in range(0, REF_H + 1, 50):
                sy = self.sc(0, gy)[1]
                c.create_line(x0, sy, x1, sy, fill="#4a584a" if gy % 100 else "#566656")
        cx, cy = self.sc(self.screen_w / 2, REF_H / 2)
        c.create_line(cx, y0, cx, y1, fill="#7a8a7a", dash=(4, 4))
        c.create_line(x0, cy, x1, cy, fill="#7a8a7a", dash=(4, 4))
        if self.screen_w != REF_W:
            name = next((n for n, w in SCREEN_PRESETS if w == self.screen_w), "")
            c.create_text(x0 + 6, y0 + 4, anchor="nw", fill="#ffd27f", font=("Segoe UI", 10, "bold"),
                          text=f"PREVIEW {name.split('(')[0].strip()}  - editing is off (View > Preview Screen Shape > 16:9)")
        self.draw_list = []
        for e in self.roots:
            self._draw_tree(e, None)
        for m in self.multi:
            if m is not self.sel and id(m) in self.rects:
                mx, my, mw, mh = self.rects[id(m)]
                A, B = self.sc(mx, my), self.sc(mx + mw, my + mh)
                c.create_rectangle(*A, *B, outline="#ffb000", width=1, dash=(4, 2))
        if self.sel is not None and id(self.sel) in self.rects:
            self.draw_selection(self.sel)
        if self.drag:
            self._draw_guides()

    def _draw_tree(self, e, clip):
        if getattr(e, "ed_hide", False) or self._page_hidden(e):
            return
        r = self.rects[id(e)]
        x, y, w, h = r
        if clip is not None:
            ix0, iy0 = max(x, clip[0]), max(y, clip[1])
            ix1, iy1 = min(x + w, clip[2]), min(y + h, clip[3])
            if ix1 <= ix0 or iy1 <= iy0:
                return                                   # scrolled out of view
            if (ix0, iy0, ix1, iy1) != (x, y, x + w, y + h):
                X0, Y0 = self.sc(ix0, iy0)
                X1, Y1 = self.sc(ix1, iy1)
                self.canvas.create_rectangle(X0, Y0, X1, Y1, outline="#888", dash=(2, 2))
                if not getattr(e, "ed_lock", False):
                    self.draw_list.append((e, (ix0, iy0, ix1 - ix0, iy1 - iy0)))
                partial = True                           # partially visible: outline only
            else:
                partial = False
        else:
            partial = False
        if not partial:
            self.draw_el(e)
            if not getattr(e, "ed_lock", False):
                self.draw_list.append((e, r))
        child_clip = clip
        if e.spec.container == "scroll":
            sc = (x, y, x + w, y + h)
            child_clip = sc if clip is None else (max(sc[0], clip[0]), max(sc[1], clip[1]),
                                                  min(sc[2], clip[2]), min(sc[3], clip[3]))
        for c in e.children:
            self._draw_tree(c, child_clip)

    def on_wheel(self, ev, steps):
        rx, ry = self.ref(ev.x, ev.y)
        target = None
        for e, (x, y, w, h) in self.draw_list:
            if e.spec.container == "scroll" and x <= rx <= x + w and y <= ry <= y + h:
                target = e
        if target is not None:
            self.scroll_offsets[target.guid] = self.scroll_offsets.get(target.guid, 0) + steps * 40
            self.redraw()

    def _font(self, px, bold=False):
        return ("Segoe UI", -max(6, int(px * self.scale)), "bold" if bold else "normal")

    def _under(self, X, Y):
        """Colour already drawn at a canvas point (last fill covering it), to blend transparent fills over."""
        for X0, Y0, X1, Y1, rgb in reversed(getattr(self, "_fills", [])):
            if X0 <= X <= X1 and Y0 <= Y <= Y1:
                return rgb
        return [0x3d / 255, 0x4a / 255, 0x3d / 255]

    @staticmethod
    def _stipple(a):
        if a > 0.8:
            return ""
        return "gray75" if a > 0.55 else ("gray50" if a > 0.3 else "gray25")

    def draw_el(self, e):
        c = self.canvas
        x, y, w, h = self.rects[id(e)]
        X0, Y0 = self.sc(x, y)
        X1, Y1 = self.sc(x + w, y + h)
        s, pv = e.spec, e.spec.preview
        if not e.visible:
            c.create_rectangle(X0, Y0, X1, Y1, outline="#777", dash=(1, 3))
            return
        a = float(e.opacity) * (float(e.color[3]) if e.color else 1)
        col = rgba_hex(e.color) if e.color else "#ffffff"
        st = self._stipple(a)
        _st = self._sample_text(e) if in_template(e) is not None else None
        lab = lambda k, d="": (_st if (_st is not None and k in TEXT_PROP_KEYS) else
                               self._disp(e.props.get(k, d)) if k in TEXT_PROP_KEYS else str(e.props.get(k, d) or ""))
        mid_y = (Y0 + Y1) / 2
        f = self._font(min(h * 0.45, 22))

        if pv == "container":
            color = {"free": "#a0b4c8", "scroll": "#d0a050"}.get(s.container, "#9fc79f")
            c.create_rectangle(X0, Y0, X1, Y1, outline=color, dash=(4, 3))
            if s.container == "scroll":
                content, off = self.info.get(id(e), (h, 0))
                tx = X1 - max(3, 8 * self.scale)
                c.create_rectangle(tx, Y0, X1, Y1, fill="#444", outline="")
                if content > h:
                    frac = h / content
                    t0 = Y0 + (Y1 - Y0) * (off / content)
                    c.create_rectangle(tx, t0, X1, t0 + (Y1 - Y0) * frac, fill=ACCENT, outline="")
                    c.create_text(X1 - 12, Y1 - 3, text=f"content {int(content)}px  (mouse wheel to scroll)",
                                  anchor="se", fill="#d0a050", font=("Segoe UI", 7))
        elif pv == "fill":
            if self.wire.get():
                c.create_rectangle(X0, Y0, X1, Y1, outline=col if e.color else "#8a8a8a")
            elif a > 0.02 and e.color:
                under = self._under((X0 + X1) / 2, (Y0 + Y1) / 2)
                rgb = [u + (float(v) - u) * min(1.0, a) for u, v in zip(under, e.color[:3])]
                c.create_rectangle(X0, Y0, X1, Y1, fill=rgba_hex(rgb), outline="")
                self._fills.append((X0, Y0, X1, Y1, rgb))
            else:
                c.create_rectangle(X0, Y0, X1, Y1, outline="#8a8a8a", dash=(2, 3))
            if e.props.get("Texture"):
                c.create_line(X0, Y0, X1, Y1, fill="#999")
                c.create_line(X0, Y1, X1, Y0, fill="#999")
                c.create_text((X0 + X1) / 2, mid_y, text="texture", fill="#ddd", font=("Segoe UI", 8))
            if s.container == "free":
                c.create_rectangle(X0, Y0, X1, Y1, outline="#a0b4c8", dash=(4, 3))
        elif pv == "text":
            fs = e.props.get("Font Size") or s.pfont
            ha = e.props.get("Horizontal Alignment") or "Left"
            va = e.props.get("Vertical Alignment") or "Top"
            tx = {"Left": X0 + 2, "Center": (X0 + X1) / 2, "Right": X1 - 2}[ha]
            ty = {"Top": Y0 + 1, "Center": mid_y, "Bottom": Y1 - 1}[va]
            anc = {"Top": "n", "Center": "", "Bottom": "s"}[va] + {"Left": "w", "Center": "", "Right": "e"}[ha]
            bold = e.key.startswith("TextHeading") or lab("Font") == "Roboto Bold"
            c.create_text(tx, ty, text=lab("Text"), fill=col, font=self._font(fs, bold), anchor=anc or "center",
                          width=(X1 - X0) if e.props.get("Wrap") or s.cls.startswith("Rich") else 0,
                          justify={"Left": "left", "Center": "center", "Right": "right"}[ha])
            c.create_rectangle(X0, Y0, X1, Y1, outline="#666", dash=(1, 3))
        elif pv == "wbutton":
            c.create_rectangle(X0, Y0, X1, Y1, fill="#202020", outline="#5a5a5a")
            c.create_rectangle(X0, Y1 - 2, X1, Y1, fill=ACCENT, outline="")
            c.create_text((X0 + X1) / 2, mid_y, text=lab("m_sText"), fill="white", font=f)
        elif pv == "navbtn":
            kw = (Y1 - Y0) * 0.9
            c.create_rectangle(X0 + 2, mid_y - kw / 2, X0 + 2 + kw * 1.4, mid_y + kw / 2, outline="#ddd")
            act = lab("m_sActionName")
            key = {"MenuBack": "Esc", "MenuSelect": "Enter"}.get(act, act[:4] or "?")
            c.create_text(X0 + 2 + kw * 0.7, mid_y, text=key, fill="#ddd", font=self._font(min(h * 0.35, 16)))
            c.create_text(X0 + 8 + kw * 1.4, mid_y, text=lab("m_sLabel"), fill="white", font=f, anchor="w")
        elif pv == "checkbox":
            bs = min(Y1 - Y0, 40 * self.scale) * 0.7
            show = e.props.get("m_bUseLabel", True) if e.key.startswith("WLib") else False
            bx = X1 - bs - 4 if show else X0 + 2
            c.create_rectangle(bx, mid_y - bs / 2, bx + bs, mid_y + bs / 2, outline="#ddd", width=2)
            c.create_line(bx + bs * .2, mid_y, bx + bs * .45, mid_y + bs * .3, bx + bs * .8, mid_y - bs * .3,
                          fill=ACCENT, width=2)
            if show:
                c.create_text(X0 + 4, mid_y, text=lab("m_sLabel"), fill="white", font=f, anchor="w")
        elif pv == "slider":
            show = bool(e.props.get("m_bUseLabel")) and e.key.startswith("WLib")
            tx0 = X0 + (X1 - X0) * (0.4 if show else 0.02)
            if show:
                c.create_text(X0 + 4, mid_y, text=lab("m_sLabel"), fill="white", font=f, anchor="w")
            try:
                lo, hi = float(e.props.get("m_fMinValue", 0)), float(e.props.get("m_fMaxValue", 100))
                fr = (float(e.props.get("m_fValue", 50)) - lo) / (hi - lo) if hi != lo else 0.5
            except (TypeError, ValueError):
                fr = 0.5
            if e.key == "Slider":
                fr = float(e.props.get("current") or 0.5)
            fr = max(0.0, min(1.0, fr))
            tx1 = X1 - 6
            c.create_line(tx0, mid_y, tx1, mid_y, fill="#777", width=3)
            kx = tx0 + (tx1 - tx0) * fr
            c.create_line(tx0, mid_y, kx, mid_y, fill=ACCENT, width=3)
            c.create_oval(kx - 5, mid_y - 5, kx + 5, mid_y + 5, fill="white", outline="")
        elif pv == "spin":
            c.create_text(X0 + 4, mid_y, text=lab("m_sLabel"), fill="white", font=f, anchor="w")
            sx = X0 + (X1 - X0) * 0.45
            c.create_rectangle(sx, Y0 + 3, X1 - 2, Y1 - 3, fill="#202020", outline="#555")
            c.create_text(sx + 10, mid_y, text="‹", fill="white", font=f)
            c.create_text(X1 - 12, mid_y, text="›", fill="white", font=f)
            c.create_text((sx + X1) / 2, mid_y, text="Option", fill="#ddd", font=f)
        elif pv == "edit":
            label = lab("m_sLabel")
            bx = X0 + (X1 - X0) * (0.35 if label else 0)
            if label:
                c.create_text(X0 + 4, mid_y, text=label, fill="white", font=f, anchor="w")
            c.create_rectangle(bx, Y0 + 2, X1 - 2, Y1 - 2, fill="#151515", outline="#666")
            c.create_text(bx + 6, Y0 + 6 if e.key == "MultilineEditBox" else mid_y,
                          text=lab("Placeholder text") or "type here...", fill="#777", font=f,
                          anchor="nw" if e.key == "MultilineEditBox" else "w")
        elif pv == "progress":
            bg = rgba_hex(e.props["m_BackgroundColor"]) if e.props.get("m_BackgroundColor") else "#111"
            fg = rgba_hex(e.props["m_SliderColor"]) if e.props.get("m_SliderColor") else (col if e.color else ACCENT)
            v = e.props.get("m_fValue", 0.6)
            v = max(0.0, min(1.0, float(v if v is not None else 0.6)))
            c.create_rectangle(X0, Y0, X1, Y1, fill=bg, outline="#555")
            c.create_rectangle(X0, Y0, X0 + (X1 - X0) * v, Y1, fill=fg, outline="")
        elif pv == "separator":
            c.create_rectangle(X0, Y0, X1, max(Y1, Y0 + 1), fill="#888", outline="")
        elif pv == "blur":
            c.create_rectangle(X0, Y0, X1, Y1, fill=col if e.color else "#333", outline="#888", stipple="gray50")
            c.create_text((X0 + X1) / 2, mid_y, text="blur", fill="#ccc", font=("Segoe UI", 9, "italic"))
        elif pv == "combo":
            c.create_rectangle(X0, Y0, X1, Y1, fill="#202020", outline="#666")
            c.create_text(X0 + 6, mid_y, text="Option", fill="#ddd", font=f, anchor="w")
            c.create_text(X1 - 10, mid_y, text="▼", fill="#ddd", font=f)
        elif pv == "list":
            c.create_rectangle(X0, Y0, X1, Y1, fill="#181818", outline="#666")
            rh = 28 * self.scale
            yy, i = Y0 + 2, 1
            while yy + rh < Y1 and i < 30:
                if i == 2:
                    c.create_rectangle(X0 + 1, yy, X1 - 1, yy + rh, fill="#3a2a1a", outline="")
                c.create_text(X0 + 6, yy + rh / 2, text=f"Item {i}", fill="#ddd", anchor="w",
                              font=self._font(18))
                yy, i = yy + rh, i + 1
        else:  # media / generic
            c.create_rectangle(X0, Y0, X1, Y1, fill="#1c1c24", outline="#7a7aa0")
            c.create_text((X0 + X1) / 2, mid_y, text=s.display, fill="#aab", font=("Segoe UI", 9, "italic"))

        if getattr(e, "preview_img", ""):
            self._draw_preview_img(e, X0, Y0, X1, Y1)
        badges = []
        if getattr(e, "is_master", False):
            badges.append(("MASTER", "#ffcf6e"))
        if getattr(e, "inst_of", None):
            badges.append(("INST", "#ffcf6e"))
        if getattr(e, "states", None):
            badges.append((f"{len(e.states)} STATES", "#ff9ad5"))
        if getattr(e, "ed_lock", False):
            badges.append(("LOCK", "#bbbbbb"))
        if getattr(e, "prefab_ref", None) and not e.children:
            c.create_rectangle(X0, Y0, X1, Y1, outline="#9fb7ff", dash=(5, 3))
            c.create_text((X0 + X1) / 2, (Y0 + Y1) / 2, fill="#9fb7ff", font=("Segoe UI", 8, "italic"),
                          text=str(e.prefab_ref).split("/")[-1] + "\n(linked prefab)", justify="center")
            badges.append(("PREFAB", "#9fb7ff"))
        if getattr(e, "live", False):
            badges.append(("LIVE", "#7fd0ff"))
        if getattr(e, "anim_open", ""):
            badges.append(("ANIM", "#c9a0ff"))
        if getattr(e, "tooltip", ""):
            badges.append(("TIP", "#9fe39f"))
        bx = X1 - 2
        for t, colr in badges:
            tid = c.create_text(bx, Y0 + 1, text=t, anchor="ne", fill=colr, font=("Segoe UI", 7, "bold"))
            bb = c.bbox(tid)
            bx = (bb[0] - 4) if bb else bx - 30
        if is_list(e):
            li = self.info.get(id(e))
            if li and li[0] == "list":
                rx, ry, rw, rh = li[1]
                n_rows = max(3, min(12, len(sample_items(e)))) if getattr(e, "data_file", "") else 3
                for n in range(1, n_rows):
                    gx, gy = (rx, ry + n * rh) if e.spec.container != "horizontal" else (rx + n * rw, ry)
                    if gx + rw <= x + w + 0.5 and gy + rh <= y + h + 0.5:
                        G0, H0 = self.sc(gx, gy)
                        G1, H1 = self.sc(gx + rw, gy + rh)
                        c.create_rectangle(G0 + 2, H0 + 2, G1 - 2, H1 - 2, outline="#4f7f96", dash=(3, 3))
                        c.create_text((G0 + G1) / 2, (H0 + H1) / 2,
                                      text=self._ghost_label(e, n) or f"row {n + 1} (created by script)",
                                      fill="#6fa4bd", font=("Segoe UI", 8, "italic"))
            c.create_rectangle(X0, Y0, X1, Y1, outline="#7fd0ff", dash=(6, 3), width=2)
            c.create_text(X0 + 4, Y1 - 3, text="dynamic list: children = row template", anchor="sw",
                          fill="#7fd0ff", font=("Segoe UI", 7, "bold"))
        if self.names_on.get() and (X1 - X0) > 30 and parent_kind(e) == "free":
            c.create_text(X0 + 2, Y0 - 1, text=e.name, fill="#cfcfcf", anchor="sw", font=("Segoe UI", 7))

    def draw_selection(self, e):
        c = self.canvas
        x, y, w, h = self.rects[id(e)]
        X0, Y0 = self.sc(x, y)
        X1, Y1 = self.sc(x + w, y + h)
        c.create_rectangle(X0, Y0, X1, Y1, outline="#ffb000", width=2)
        hs = self.HANDLE / 2 + 1
        for (hx, hy) in self._handles(e).values():
            c.create_rectangle(hx - hs, hy - hs, hx + hs, hy + hs, fill="#ffb000", outline="#1b1406")
        px, py, pw, ph = self.prect(e)
        if e.parent is not None:
            P0, Q0 = self.sc(px, py)
            P1, Q1 = self.sc(px + pw, py + ph)
            c.create_rectangle(P0, Q0, P1, Q1, outline="#00d0ff", dash=(2, 4))
        if parent_kind(e) == "free":
            a0x, a0y, a1x, a1y = anchor_of(e)
            A0 = self.sc(px + a0x * pw, py + a0y * ph)
            A1 = self.sc(px + a1x * pw, py + a1y * ph)
            if (a0x, a0y) == (a1x, a1y):
                c.create_oval(A0[0] - 6, A0[1] - 6, A0[0] + 6, A0[1] + 6, outline="#00d0ff", width=2)
                c.create_line(*A0, *self.sc(x + a0x * w, y + a0y * h), fill="#00d0ff", dash=(2, 2))
            else:
                c.create_line(*A0, *A1, fill="#00d0ff", width=3)

    # ================================================================ mouse
    def hit(self, rx, ry):
        """Topmost widget under the point. Visible widgets win over empty container frames (pages, layouts),
        so a full-screen frame on top doesn't swallow clicks meant for what you can see."""
        best, best_box = None, None
        for e, (x, y, w, h) in self.draw_list:
            if x <= rx <= x + w and y <= ry <= y + h:
                if e.spec.preview == "container":
                    best_box = e
                else:
                    best = e
        return best if best is not None else best_box

    def on_down(self, ev):
        self.canvas.focus_set()
        if self._space:
            self.pan_start(ev)
            self.drag = None
            return
        if self.mode == "preview":
            self.preview_click(ev)
            self.drag = None
            return
        rx, ry = self.ref(ev.x, ev.y)
        e = self.sel
        if e is not None and id(e) in self.rects and self.screen_w == REF_W:
            for edge, (hx, hy) in self._handles(e).items():
                if abs(ev.x - hx) <= self.HANDLE and abs(ev.y - hy) <= self.HANDLE:
                    if edge == "rb" and parent_kind(e) != "free":
                        self.drag = ["resize", rx, ry, e.w, e.h, False]
                    else:
                        self.drag = ["resize2", rx, ry, (e.x, e.y, e.w, e.h), edge, False]
                    return
        e = self.hit(rx, ry)
        if ev.state & 0x0001:                              # Shift: add/remove from the selection
            self.toggle_multi(e)
            self.drag = None
            return
        if len(self.multi) > 1 and e in self.multi:
            self.sel = e
            self.drag = ["gmove", rx, ry, {id(m): (m.x, m.y) for m in self.multi if parent_kind(m) == "free"}, None, False]
            self.changed(rebuild_props=True)
            return
        if e is not self.sel or self.multi:
            self.select(e)
        if self.screen_w != REF_W:
            self.drag = None
            self.status.config(text="  Preview mode: switch back to 16:9 (View > Preview Screen Shape) to move widgets.")
            return
        if e is not None and parent_kind(e) == "free":
            self.drag = ["move", rx, ry, e.x, e.y, False]
        else:
            self.drag = None

    def on_drag(self, ev):
        if self._pan:
            self.pan_move(ev)
            return
        if self.mode == "preview":
            if self._pv_drag_slider:
                self.preview_motion(ev)
            return
        if not self.drag or self.sel is None:
            return
        rx, ry = self.ref(ev.x, ev.y)
        mode, sx, sy, a, b, started = self.drag
        if not started:
            if abs(rx - sx) < 2 and abs(ry - sy) < 2:
                return
            self.push_undo()
            self.drag[5] = True
        e = self.sel
        if mode == "resize2":
            x0, y0, w0, h0 = a
            dx, dy = rx - sx, ry - sy
            nx, ny, nw, nh = x0, y0, w0, h0
            if "l" in b:
                nx, nw = self.snapv(x0 + dx), w0 - (self.snapv(x0 + dx) - x0)
            if "r" in b:
                nw = self.snapv(w0 + dx)
            if "t" in b:
                ny, nh = self.snapv(y0 + dy), h0 - (self.snapv(y0 + dy) - y0)
            if "b" in b:
                nh = self.snapv(h0 + dy)
            e.x, e.y, e.w, e.h = nx, ny, max(2, nw), max(2, nh)
            self.changed()
            return
        if mode == "gmove":
            dx, dy = rx - sx, ry - sy
            px, py = a.get(id(e), (e.x, e.y))
            nx, ny = self.snapv(px + dx), self.snapv(py + dy)
            if not (ev.state & 0x0008):
                nx, ny = self._smart_snap(e, nx, ny)
            ddx, ddy = nx - px, ny - py
            for m in self.multi:
                if id(m) in a:
                    m.x, m.y = a[id(m)][0] + ddx, a[id(m)][1] + ddy
        elif mode == "move":
            nx, ny = self.snapv(a + rx - sx), self.snapv(b + ry - sy)
            if not (ev.state & 0x0008):
                nx, ny = self._smart_snap(e, nx, ny)
            e.x, e.y = nx, ny
        else:
            e.w = max(2, self.snapv(a + rx - sx))
            e.h = max(2, self.snapv(b + ry - sy))
        self.changed()

    def on_up(self, _):
        if self._pan:
            self.pan_end()
        self._pv_drag_slider = False
        had = bool(self.drag)
        self.drag = None
        self._guides = []
        if had:
            self.redraw()

    def on_motion(self, ev):
        if self.mode == "preview":
            self.preview_motion(ev)
            return
        self._hover_draw(ev)
        rx, ry = self.ref(ev.x, ev.y)
        t = f"  Cursor {int(rx)}, {int(ry)}"
        e = self.sel
        if e is not None and id(e) in self.rects:
            x, y, w, h = self.rects[id(e)]
            t += f"   |   {e.name}  [{e.spec.cls}]  screen rect {int(x)},{int(y)}  {int(w)}x{int(h)}"
            if parent_kind(e) != "free":
                t += "   (position set by parent layout: use Padding / Align / Size Mode)"
        self.status.config(text=t)

    def on_context(self, ev):
        rx, ry = self.ref(ev.x, ev.y)
        e = self.hit(rx, ry)
        if e is not None:
            self.select(e)
            self.ctx.tk_popup(ev.x_root, ev.y_root)

    # ================================================================ properties panel
    def build_props(self):
        f = self.propsf.inner
        for w in f.winfo_children():
            w.destroy()
        self.live = {}
        self._row = 0
        e = self.sel
        if e is None:
            self._section("Layout root")
            self._entry("Root name", lambda: self.root_name, self._set_root_name, str)
            self._entry("Live refresh (ms)", lambda: self.live_ms,
                        lambda v: setattr(self, "live_ms", max(16, v)), int,
                        tip="How often Refresh() updates widgets marked 'Live value'.")
            if self.single_root_slot:
                self._label("Root", f"one imported widget\n({self.single_root_slot.replace('WidgetSlot', '')} slot)")
            self._section("Project settings (used by the script exports)")
            self._entry("Open anim speed", lambda: fmt(self.anim_speed),
                        lambda v: setattr(self, "anim_speed", max(0.1, v)), float,
                        tip="AnimateWidget speed: about 1 / seconds. 4 = a quarter of a second.")
            self._check("Fade menu out on close", lambda: self.fade_close, lambda v: setattr(self, "fade_close", v),
                        tip="Menu export: Close button fades the menu out before closing.")
            self._combo("HUD layer", ["(default)", "OVERLAY", "ALWAYS_TOP"],
                        lambda: self.hud_layer or "(default)",
                        lambda v: setattr(self, "hud_layer", "" if v == "(default)" else v),
                        tip="HUD export: m_eLayer in the setup note. ALWAYS_TOP draws above other HUD.")
            self._entry("Open-menu key", lambda: self.hotkey, lambda v: setattr(self, "hotkey", v.strip()), str,
                        tip="Menu export: e.g. KC_F6 or KC_U. Empty = no hotkey files. Adds <name>Hotkey.c + _INPUT.txt.")
            self._entry("Gamepad input", lambda: self.hotkey_pad, lambda v: setattr(self, "hotkey_pad", v.strip()), str,
                        tip="Optional, e.g. gamepad0:pad_down (any Input name from chimeraInputCommon.conf).")
            self._label("Localised texts", f"{len(self.strings)} in the table" +
                        (f"  (prefix {self.loc_prefix})" if self.loc_prefix else "") +
                        "\nTools > Localise Texts...")
            self._label("Dialogs", f"{len(self.dialogs)} popup(s)\nFile > Configurable Dialogs...")
            ttk.Label(f, text="Select a widget on the canvas or in the hierarchy.\n\n"
                              "New widgets go inside the selected container, or next to the selected widget.",
                      wraplength=290, foreground="#9aa1a9", justify="left").grid(row=self._next(), column=0,
                                                                             columnspan=3, sticky="w", pady=6)
            return
        if len(self.multi) > 1:
            self._section(f"{len(self.multi)} widgets selected")
            ttk.Label(f, text="Last clicked: " + e.name + "\nArrows move them all, Del deletes them all.\n"
                              "Shift+click (canvas) or Ctrl+click (hierarchy) adds or removes one.",
                      foreground="#9aa1a9", justify="left", wraplength=290).grid(row=self._next(), column=0, columnspan=3, sticky="w")
            grid_ = ttk.Frame(f)
            grid_.grid(row=self._next(), column=0, columnspan=3, sticky="w", pady=4)
            for i_, (lbl, how) in enumerate((("Left", "left"), ("Centre", "hcenter"), ("Right", "right"),
                                             ("Top", "top"), ("Middle", "vcenter"), ("Bottom", "bottom"),
                                             ("Space across", "dist_h"), ("Space down", "dist_v"), ("Same width", "same_w"),
                                             ("Same height", "same_h"), ("Same size", "same_size"))):
                ttk.Button(grid_, text=lbl, width=12, command=lambda h=how: self.arrange(h)).grid(
                    row=i_ // 3, column=i_ % 3, padx=1, pady=1)
            bx = ttk.Frame(f)
            bx.grid(row=self._next(), column=0, columnspan=3, sticky="w", pady=4)
            ttk.Button(bx, text="Lock", command=self.toggle_lock).pack(side="left")
            ttk.Button(bx, text="Hide in editor", command=self.toggle_hide).pack(side="left", padx=4)
            ttk.Button(bx, text="Delete all", command=self.delete_multi).pack(side="left")
            if self.colors:
                self._combo("Set named colour", ["(choose)"] + list(self.colors), lambda: "(choose)",
                            lambda v: [self._set_color_ref(x, v) for x in self._sel_list() if x.color is not None]
                            if v != "(choose)" else None)
            return
        s = e.spec
        ir = instance_root(e)
        if ir is not None:
            ttk.Label(f, text=f"Part of instance '{ir.name}'. Changes here are replaced by its master. "
                              "Edit the master, or select the instance and Detach it.",
                      foreground="#e2a750", wraplength=290, justify="left").grid(row=self._next(), column=0,
                                                                                 columnspan=3, sticky="w", pady=(0, 4))
        if getattr(e, "inst_of", None):
            m_ = next((x for x in walk(self.roots) if getattr(x, "mid", None) == e.inst_of), None)
            r_ = self._next()
            ttk.Label(f, text=f"Instance of '{m_.name if m_ else '(missing master)'}'", foreground="#e2a750").grid(
                row=r_, column=0, columnspan=2, sticky="w")
            ttk.Button(f, text="Detach", command=self.detach_instance).grid(row=r_, column=2, sticky="e")
        if getattr(e, "is_master", False):
            n_i = sum(1 for x in walk(self.roots) if getattr(x, "inst_of", None) == getattr(e, "mid", None))
            r_ = self._next()
            ttk.Label(f, text=f"Master: {n_i} instance(s) follow it", foreground="#e2a750").grid(
                row=r_, column=0, columnspan=2, sticky="w")
            ttk.Button(f, text="New instance", command=self.new_instance).grid(row=r_, column=2, sticky="e")
        self._section("Widget")
        self._label("Type", f"{s.display}\n{s.cls}")
        self._entry("Name", lambda: e.name, lambda v: setattr(e, "name", clean_str(v).strip() or e.name), str,
                    tip="Used by FindAnyWidget() in script. Keep it unique.")
        parents = ["(Root)"] + [x.name for x in walk(self.roots)
                                if x.spec.container and x is not e and not self.is_desc(x, e)]
        self._combo("Parent", parents, lambda: e.parent.name if e.parent else "(Root)", self._set_parent(e),
                    tip="Move this widget into another container.", raw=True)
        lk = ttk.Frame(f)
        lk.grid(row=self._next(), column=0, columnspan=3, sticky="w")
        vl = tk.BooleanVar(value=getattr(e, "ed_lock", False))
        vh = tk.BooleanVar(value=getattr(e, "ed_hide", False))
        ttk.Checkbutton(lk, text="Lock in editor", variable=vl,
                        command=lambda: self._commit(lambda v: setattr(e, "ed_lock", v), vl.get())).pack(side="left")
        ttk.Checkbutton(lk, text="Hide in editor", variable=vh,
                        command=lambda: (self._commit(lambda v: setattr(e, "ed_hide", v), vh.get()),
                                         self.rebuild_tree())).pack(side="left", padx=8)
        if getattr(e, "page", False):
            self._section("Page")
            tabs = ["(none)"] + [x.name for x in walk(self.roots)
                                 if x.key in ("Button", "WLibButton", "WLibNavButton", "WLibNavButtonSmall")
                                 and not any(getattr(a, "page", False) for a in [x] + self._ancestors(x))]
            self._combo("Tab button", tabs, lambda: getattr(e, "page_tab", "") or "(none)",
                        lambda v: setattr(e, "page_tab", "" if v == "(none)" else v),
                        tip="Clicking this button shows this page (in the exported <name>Pages.c).")
            ttk.Label(f, text="Only the page picked in the bar above the canvas is drawn. The first page is the one "
                              "the exported layout shows; the others start hidden.",
                      foreground="#9aa1a9", wraplength=290, justify="left").grid(row=self._next(), column=0, columnspan=3,
                                                                             sticky="w")

        pk = parent_kind(e)
        self._section(f"Slot  ({CHILD_SLOT[pk]})")
        if pk == "free":
            for k, lbl in (("x", "X"), ("y", "Y"), ("w", "Width"), ("h", "Height")):
                self._entry(lbl, lambda k=k: getattr(e, k), lambda v, k=k: setattr(e, k, v), int, live=k)
            self._combo("Anchor", list(ANCHORS) + ["Custom"], lambda: e.anchor,
                        lambda v: (self._set_anchor(e, v), self.after_idle(self.build_props)),
                        tip="Which point/edges of the parent this widget sticks to when the screen size changes.")
            if e.anchor == "Custom":
                self._entry("Anchor min/max", lambda: " ".join(fmt(v) for v in (e.anchor_custom or [0, 0, 0, 0])),
                            lambda v: setattr(e, "anchor_custom", v), self._parse_anchor4,
                            tip="x0 y0 x1 y1 from 0 to 1. Equal pairs = point anchor; different = stretch.")
        else:
            if pk == "grid":
                self._entry("Row", lambda: e.slot["row"], lambda v: e.slot.__setitem__("row", max(0, v)), int)
                self._entry("Column", lambda: e.slot["col"], lambda v: e.slot.__setitem__("col", max(0, v)), int)
            self._entry("Padding (L T R B)", lambda: " ".join(fmt(v) for v in e.slot["padding"]),
                        lambda v: e.slot.__setitem__("padding", v), self._parse_pad,
                        tip="Space around the widget inside its slot. One number = all sides.")
            if pk not in ("grid", "wrap"):
                self._combo("Horizontal align", ALIGN_NAMES, lambda: ALIGN_NAMES[e.slot["h_align"]],
                            lambda v: e.slot.__setitem__("h_align", ALIGN_NAMES.index(v)))
                self._combo("Vertical align", ALIGN_NAMES, lambda: ALIGN_NAMES[e.slot["v_align"]],
                            lambda v: e.slot.__setitem__("v_align", ALIGN_NAMES.index(v)))
            if pk in ("vertical", "horizontal"):
                self._combo("Size mode", ["Auto", "Fill"], lambda: e.slot["size_mode"],
                            lambda v: e.slot.__setitem__("size_mode", v),
                            tip="Auto = use preferred size. Fill = share leftover space by Fill weight.")
                self._entry("Fill weight", lambda: fmt(e.slot["fill_weight"]),
                            lambda v: e.slot.__setitem__("fill_weight", v), float)
            self._entry("Preferred width", lambda: e.w, lambda v: setattr(e, "w", max(1, v)), int, live="w",
                        tip="Size used when not stretched (preview only; the real size comes from the content).")
            self._entry("Preferred height", lambda: e.h, lambda v: setattr(e, "h", max(1, v)), int, live="h")

        self._section("Appearance")
        self._check("Visible", lambda: e.visible, lambda v: setattr(e, "visible", v))
        self._entry("Opacity (0-1)", lambda: fmt(e.opacity), lambda v: setattr(e, "opacity", max(0.0, min(1.0, v))),
                    float)
        self._color("Colour", lambda: e.color, lambda v: (setattr(e, "color", v), setattr(e, "color_ref", None)),
                    allow_none=s.color is None)
        if e.color is not None:
            self._combo("Named colour", ["(custom)"] + list(self.colors),
                        lambda: getattr(e, "color_ref", None) if getattr(e, "color_ref", None) in self.colors else "(custom)",
                        lambda v: self._set_color_ref(e, v),
                        tip="Tools > Colours & Text Styles. Change a named colour once and every widget using it updates.")
        if "Font Size" in e.props:
            self._combo("Text style", ["(none)"] + list(self.text_styles),
                        lambda: getattr(e, "text_style", None) if getattr(e, "text_style", None) in self.text_styles else "(none)",
                        lambda v: self._set_text_style(e, v),
                        tip="Font, size, colour and alignment from a named style.")
        if in_template(e) is None:
            self._combo("Open animation", ["(none)"] + ANIMS[1:], lambda: e.anim_open or "(none)",
                        lambda v: setattr(e, "anim_open", "" if v == "(none)" else v),
                        tip="Plays when the menu/HUD opens (PlayOpenAnimations() in the script exports).")
            self._entry("Tooltip", lambda: e.tooltip, lambda v: setattr(e, "tooltip", v), str,
                        tip="Hover text. Generated for styled buttons; see the guide for other widgets.")
        if e.key == "Image" or s.preview == "fill":
            r = self._next()
            ttk.Label(f, text="Preview image").grid(row=r, column=0, sticky="w", pady=1)
            pv_ = ttk.Frame(f)
            pv_.grid(row=r, column=1, columnspan=2, sticky="ew")
            ttk.Label(pv_, text=os.path.basename(e.preview_img) if e.preview_img else "(none)",
                      foreground="#9aa1a9", width=11).pack(side="left")
            ttk.Button(pv_, text="Browse...", command=lambda: self._browse_img(e)).pack(side="left")
            if e.preview_img:
                ttk.Button(pv_, text="X", width=2,
                           command=lambda: (self._commit(lambda v: setattr(e, "preview_img", v), ""),
                                            self.build_props())).pack(side="left")

        if s.props:
            self._section(s.display + " settings")
            for p in s.props:
                lbl = p.label + ("  ⚙" if p.comp else "")
                g = (lambda p=p: e.props.get(p.key, p.default))
                st = (lambda v, p=p: e.props.__setitem__(p.key, v))
                if p.kind == "bool":
                    self._check(lbl, lambda p=p: bool(e.props.get(p.key, p.default)), st, tip=p.tip)
                elif p.kind in ("choice", "font"):
                    self._combo(lbl, p.choices, lambda p=p: e.props.get(p.key) or "", st, tip=p.tip)
                elif p.kind == "color":
                    self._color(lbl, g, st, allow_none=True)
                elif p.kind == "str":
                    self._entry(lbl, lambda p=p: e.props.get(p.key) or "", st, str, tip=p.tip)
                else:
                    conv = int if p.kind in ("int", "override") else float
                    nullable = p.default is None or not p.always
                    self._entry(lbl, lambda p=p: "" if e.props.get(p.key) is None else fmt(e.props[p.key]),
                                st, self._nullable(conv, p.default if not nullable else None), tip=p.tip)
            if s.comp:
                ttk.Label(f, text=f"⚙ = setting on {s.comp[0]}", foreground="#9aa1a9").grid(
                    row=self._next(), column=0, columnspan=3, sticky="w")
        if s.container or getattr(e, "states", None):
            self._section("States (looks)")
            st = getattr(e, "states", {}) or {}
            if st:
                self._combo("Show state", list(st), lambda: getattr(e, "state_shown", "") if getattr(e, "state_shown", "") in st else list(st)[0],
                            lambda v: self.show_state(e, v), raw=True,
                            tip="Puts the saved look back on the canvas. The first state is the exported default.")
            sb_ = ttk.Frame(f)
            sb_.grid(row=self._next(), column=0, columnspan=3, sticky="w")
            ttk.Button(sb_, text="Save look as state...", command=lambda: self.save_state(e)).pack(side="left")
            if st:
                ttk.Button(sb_, text="Delete shown state", command=lambda: self.delete_state(e)).pack(side="left", padx=4)
            ttk.Label(f, text=("Design a look, save it (Open), change colours / hide parts / edit texts, save again "
                               "(Taken)... Menu export writes <name>States.c with SetState functions."),
                      foreground="#9aa1a9", wraplength=290, justify="left").grid(row=self._next(), column=0, columnspan=3,
                                                                             sticky="w")
        if is_list(e):
            self._section("Sample data (preview + fill code)")
            r_ = self._next()
            ttk.Label(f, text="JSON file").grid(row=r_, column=0, sticky="w")
            df = ttk.Frame(f)
            df.grid(row=r_, column=1, columnspan=2, sticky="ew")
            ttk.Label(df, text=os.path.basename(getattr(e, "data_file", "") or "") or "(none)", width=14,
                      foreground="#9aa1a9").pack(side="left")
            ttk.Button(df, text="Browse...", command=lambda: self._browse_data(e)).pack(side="left")
            self._entry("List path", lambda: getattr(e, "data_path", "") or "", lambda v: setattr(e, "data_path", v.strip()),
                        str, tip="Where the list is inside the JSON, e.g. sections or config.sections. Empty = the file is a list.")
            self._entry("Data class", lambda: getattr(e, "data_class", "") or "", lambda v: setattr(e, "data_class", v.strip()),
                        str, tip="Your script class for one item, e.g. TAG_Section. Used in the Fill<List>() method.")
            items = sample_items(e)
            if getattr(e, "data_file", ""):
                self._label("Items found", str(len(items)) + ("" if items else "  (check the list path)"))
            if items:
                fields = ["(none)"] + sample_fields(items)
                texts = [x for x in walk(e.children) if "Text" in x.props]
                for x in texts:
                    self._combo(f"{x.name} ←", fields,
                                lambda x=x: (getattr(e, "bind", {}) or {}).get(x.name) or "(none)",
                                lambda v, x=x: setattr(e, "bind", {**(getattr(e, "bind", {}) or {}),
                                                                    x.name: "" if v == "(none)" else v}),
                                tip="Which field of each item goes in this text.")
                if not texts:
                    self._label("Bindings", "Add Text widgets to the row first.")
        self._section("About")
        ttk.Label(f, text=s.desc, wraplength=290, foreground="#9aa1a9", justify="left").grid(
            row=self._next(), column=0, columnspan=3, sticky="w")

        self._section("Script for this widget")
        if s.container in LIST_KINDS:
            self._check("Dynamic list: children are a row template", lambda: e.list_template,
                        lambda v: (setattr(e, "list_template", v), self.after_idle(self.build_props)),
                        tip="Design ONE row inside; it is exported as its own row .layout and created per item by script.")
        elif not s.container and in_template(e) is None:
            self._check("Live value: refresh from script", lambda: e.live,
                        lambda v: (setattr(e, "live", v), self.after_idle(self.build_props)),
                        tip="Adds an update line for this widget to Refresh(), which runs on a timer.")
        code = widget_snippet(e)
        box = ttk.Frame(f)
        box.grid(row=self._next(), column=0, columnspan=3, sticky="ew")
        txt = tk.Text(box, height=min(16, code.count("\n") + 2), width=40, wrap="none",
                      font=("Consolas", 9), background="#2a2e34", foreground="#d6d8da", relief="flat")
        xs = ttk.Scrollbar(box, orient="horizontal", command=txt.xview)
        txt.configure(xscrollcommand=xs.set)
        txt.insert("1.0", code.replace("\t", "    "))
        txt.configure(state="disabled")
        txt.pack(fill="x")
        xs.pack(fill="x")
        btns = ttk.Frame(f)
        btns.grid(row=self._next(), column=0, columnspan=3, sticky="w", pady=(2, 8))
        ttk.Button(btns, text="Copy code", command=lambda: self._copy(code)).pack(side="left")
        ttk.Button(btns, text="Open guide (F1)", command=lambda: self.open_guide(for_selection=True)).pack(
            side="left", padx=4)


    # ================================================================ v7: high-quality renderer
    def _hq_active(self):
        return HAVE_PIL and self.hq.get()

    def _scene_bg(self, img, box):
        """The 'game world' behind the UI: a dark blue-grey gradient, or the backdrop image."""
        x0, y0, x1, y1 = box
        W, H = max(1, x1 - x0), max(1, y1 - y0)
        key = ("scene", W, H, self.scene_style.get())
        im = self._scene_cache.get(key)
        if im is None:
            style = self.scene_style.get()
            if style == "Checker":
                im = _PImage.new("RGB", (W, H), (70, 70, 70))
                dd = _PDraw.Draw(im)
                s = max(6, int(16 * self.scale))
                for yy in range(0, H, s):
                    for xx in range((yy // s) % 2 * s, W, 2 * s):
                        dd.rectangle((xx, yy, xx + s - 1, yy + s - 1), fill=(95, 95, 95))
            elif style == "Flat":
                im = _PImage.new("RGB", (W, H), (0x3d, 0x4a, 0x3d))
            else:
                from PIL import ImageOps
                g = _PImage.linear_gradient("L").resize((W, H))
                im = ImageOps.colorize(g, black=(46, 56, 58), white=(14, 17, 20))
                glow = _PImage.radial_gradient("L").resize((W, H))
                light = ImageOps.colorize(glow, black=(70, 82, 80), white=(14, 17, 20))
                im = _PImage.blend(im, light, 0.45)
            self._scene_cache = {key: im}
        img.paste(im, (x0, y0))
        bd = self.backdrop or {}
        if bd.get("path") and os.path.isfile(bd["path"]):
            try:
                k2 = ("bd", bd["path"], W, H)
                b = self._scene_cache.get(k2)
                if b is None:
                    b = _PImage.open(bd["path"]).convert("RGB").resize((W, H))
                    self._scene_cache[k2] = b
                img.paste(_PImage.blend(im, b, max(0.05, min(1.0, float(bd.get("opacity", 0.5))))), (x0, y0))
            except Exception:
                pass

    def _render_scene(self):
        import time as _time
        now = _time.time()
        busy = bool(self.drag or self._pan) or (now - getattr(self, "_last_render", 0) < 0.35)
        self._last_render = now
        ss = 2 if (self.sharp.get() and not busy and not getattr(self, "_force_fast", False)) else 1
        if self.sharp.get() and ss == 1:
            if getattr(self, "_sharp_job", None):
                self.after_cancel(self._sharp_job)
            self._sharp_job = self.after(380, self._sharp_redraw)
        if ss == 1:
            return self._render_scene_at(1)
        img = self._render_scene_at(ss)
        c = self.canvas
        return img.resize((max(1, c.winfo_width()), max(1, c.winfo_height())), _PImage.LANCZOS)

    def _sharp_redraw(self):
        self._sharp_job = None
        if self.drag or self._pan:
            self._sharp_job = self.after(300, self._sharp_redraw)
            return
        self._last_render = 0
        self.redraw()

    def _render_scene_at(self, ss):
        c = self.canvas
        o_scale, o_ox, o_oy = self.scale, self.ox, self.oy
        self.scale, self.ox, self.oy = self.scale * ss, self.ox * ss, self.oy * ss
        try:
            return self._render_scene_core(max(1, c.winfo_width()) * ss, max(1, c.winfo_height()) * ss)
        finally:
            self.scale, self.ox, self.oy = o_scale, o_ox, o_oy

    def _render_scene_core(self, cw, ch):
        c = self.canvas
        img = _PImage.new("RGB", (cw, ch), (0x16, 0x18, 0x1b))
        d = _PDraw.Draw(img, "RGBA")
        x0, y0 = self.sc(0, 0)
        x1, y1 = self.sc(self.screen_w, REF_H)
        box = (int(x0), int(y0), int(x1), int(y1))
        d.rectangle((box[0] + 3, box[1] + 5, box[2] + 3, box[3] + 5), fill=(0, 0, 0, 90))   # drop shadow
        self._scene_bg(img, box)
        d = _PDraw.Draw(img, "RGBA")
        if self.mode == "edit" and self.grid_on.get():
            for gx in range(0, self.screen_w + 1, 50):
                sx = self.sc(gx, 0)[0]
                d.line((sx, y0, sx, y1), fill=(255, 255, 255, 22 if gx % 100 else 34))
            for gy in range(0, REF_H + 1, 50):
                sy = self.sc(0, gy)[1]
                d.line((x0, sy, x1, sy), fill=(255, 255, 255, 22 if gy % 100 else 34))
        for e in self.roots:
            self._hq_tree(e, img, d, 1.0, (0, 0), None)
        return img

    def _hq_tree(self, e, img, d, op, off, item, clip=None):
        if getattr(e, "ed_hide", False) or self._page_hidden(e):
            return
        if id(e) not in self.rects or not e.visible:
            return
        x, y, w, h = self.rects[id(e)]
        x, y = x + off[0], y + off[1]
        X0, Y0 = self.sc(x, y)
        X1, Y1 = self.sc(x + w, y + h)
        eop = op * float(e.opacity)
        if eop <= 0.003:
            return
        self._hq_el(e, img, d, X0, Y0, X1, Y1, eop, item)
        if not e.children:
            return
        k = e.spec.container
        if k == "scroll" or (clip is None and False):
            sub = img.copy()
            sd = _PDraw.Draw(sub, "RGBA")
            for c_ in e.children:
                self._hq_tree(c_, sub, sd, eop, off, item)
            bx = (int(max(0, X0)), int(max(0, Y0)), int(X1), int(Y1))
            if bx[2] > bx[0] and bx[3] > bx[1]:
                img.paste(sub.crop(bx), bx[:2])
            return
        for c_ in e.children:
            self._hq_tree(c_, img, d, eop, off, item)
        if is_list(e) and item is None:
            self._hq_rows(e, img, d, eop, off)

    def _hq_rows(self, c, img, d, op, off):
        """Extra rows of a dynamic list: sample data rows, or faint copies of the template while editing."""
        li = self.info.get(id(c))
        if not li or li[0] != "list":
            return
        rx, ry, rw, rh = li[1]
        if rw < 1 or rh < 1:
            return
        items = sample_items(c) if getattr(c, "data_file", "") else []
        if not items and self.mode != "edit":
            return
        row_op = op if items else op * 0.28
        x, y, w, h = self.rects[id(c)]
        k = c.spec.container
        n_max = (len(items) if items else 3)
        positions, px, py = [], rx, ry
        for n in range(1, min(n_max, 40)):
            if k == "horizontal":
                px += rw
            elif k == "wrap":
                px += rw
                if px + rw > x + w + 0.5:
                    px, py = rx, py + rh
            else:
                py += rh
            if px + rw > x + w + 0.5 or py + rh > y + h + 0.5:
                break
            positions.append((n, px - rx, py - ry))
        for n, dx, dy in positions:
            it = items[n] if items and n < len(items) else None
            for ch in c.children:
                self._hq_tree(ch, img, d, row_op, (off[0] + dx, off[1] + dy), it or {"__ghost": True})

    def _hq_text_of(self, e, key, item):
        if item and not item.get("__ghost"):
            c = in_template(e)
            field = (getattr(c, "bind", {}) or {}).get(e.name) if c is not None else None
            if field:
                return sample_value(item, field)
        if item is None and in_template(e) is not None:
            st = self._sample_text(e)
            if st is not None:
                return st
        return self._disp(e.props.get(key, ""))

    def _hq_draw_text(self, d, X0, Y0, X1, Y1, text, face, px, fill, ha="Left", va="Center", wrap=False):
        if not text or px < 3:
            return
        f = pil_font(FONT_FILES.get(face, "Roboto-Regular"), px)
        asc, desc = f.getmetrics()
        lh = asc + desc
        lines = []
        for para in str(text).split("\n"):
            if wrap and X1 - X0 > 10:
                cur = ""
                for word in para.split(" "):
                    t_ = (cur + " " + word).strip()
                    if cur and d.textlength(t_, font=f) > X1 - X0:
                        lines.append(cur)
                        cur = word
                    else:
                        cur = t_
                lines.append(cur)
            else:
                lines.append(para)
        total = lh * len(lines)
        yy = {"Top": Y0, "Bottom": Y1 - total}.get(va, (Y0 + Y1 - total) / 2)
        for ln in lines:
            tw = d.textlength(ln, font=f)
            xx = {"Center": (X0 + X1 - tw) / 2, "Right": X1 - tw}.get(ha, X0)
            d.text((xx, yy), ln, font=f, fill=fill)
            yy += lh

    def _hq_img(self, path, W, H, tint):
        key = ("img", path, W, H, tint)
        im = self._img_cache.get(key)
        if im is None:
            try:
                src = _PImage.open(path).convert("RGBA").resize((max(1, W), max(1, H)))
            except Exception:
                return None
            r, g, b, a = tint
            if (r, g, b) != (255, 255, 255):
                solid = _PImage.new("RGBA", src.size, (r, g, b, 255))
                from PIL import ImageChops
                src = ImageChops.multiply(src, solid)
            if a < 255:
                alpha = src.getchannel("A").point(lambda v: v * a // 255)
                src.putalpha(alpha)
            if len(self._img_cache) > 80:
                self._img_cache.clear()
            self._img_cache[key] = im = src
        return im

    def _is_interactive(self, e):
        return e.key in ("Button", "WLibButton", "WLibNavButton", "WLibNavButtonSmall", "WLibCheckbox", "CheckBox",
                         "WLibSlider", "Slider", "WLibSpinBox", "ComboBox")

    def _hq_el(self, e, img, d, X0, Y0, X1, Y1, op, item):
        s, pv = e.spec, e.spec.preview
        W, H = X1 - X0, Y1 - Y0
        if W < 0.5 or H < 0.5:
            return
        box = (X0, Y0, max(X0, X1 - 1), max(Y0, Y1 - 1))
        col = _c255(e.color, op) if e.color else (255, 255, 255, int(255 * op))
        hover = self.mode == "preview" and self._pv_hover == id(e)
        sc = self.scale
        txt = lambda k: self._hq_text_of(e, k, item)
        face = e.props.get("Font") or ("Roboto Bold" if e.key.startswith("TextHeading") else "")
        mid = (Y0 + Y1) / 2
        fpx = min(H * 0.5, 22 * sc * 1.4)
        if pv == "container":
            return
        if pv == "fill":
            if e.key == "Button" and hover:
                col = _lighten(col, 0.18)
            if col[3] > 0:
                d.rectangle(box, fill=col)
            if getattr(e, "preview_img", "") and os.path.isfile(e.preview_img):
                im = self._hq_img(e.preview_img, int(W), int(H), _c255(e.color, op))
                if im is not None:
                    img.paste(im, (int(X0), int(Y0)), im)
            return
        if pv == "text":
            fs = e.props.get("Font Size") or s.pfont or 18
            self._hq_draw_text(d, X0, Y0, X1, Y1, txt("Text"), face, fs * sc, col,
                               e.props.get("Horizontal Alignment") or "Left", e.props.get("Vertical Alignment") or "Top",
                               bool(e.props.get("Wrap")) or s.cls.startswith("Rich"))
            return
        if pv == "blur":
            bx = (int(max(0, X0)), int(max(0, Y0)), int(min(img.width, X1)), int(min(img.height, Y1)))
            if bx[2] > bx[0] + 2 and bx[3] > bx[1] + 2:
                reg = img.crop(bx).filter(_PFilter.GaussianBlur(max(2, 14 * sc)))
                img.paste(reg, bx[:2])
            tint = _c255(e.color, op) if e.color else (0, 0, 0, int(80 * op))
            d.rectangle(box, fill=tint)
            return
        A = lambda rgb, a: (rgb[0], rgb[1], rgb[2], int(a * op))
        if pv == "wbutton":
            bg = (34, 36, 38, 225) if not hover else (58, 60, 62, 240)
            d.rectangle(box, fill=A(bg, bg[3]))
            d.rectangle(box, outline=A((255, 255, 255), 30))
            d.rectangle((X0, max(Y0, Y1 - max(2, 3 * sc)), max(X0, X1 - 1), max(Y0, Y1 - 1)), fill=A(UI_ACCENT, 255 if hover else 200))
            self._hq_draw_text(d, X0, Y0, X1, Y1, txt("m_sText"), "Roboto Condensed Bold", fpx,
                               A((240, 240, 240), 255), "Center", "Center")
            return
        if pv == "navbtn":
            kh = H * 0.72
            kw = max(kh * 1.5, 30 * sc)
            kx0, ky0 = X0 + 2, mid - kh / 2
            d.rounded_rectangle((kx0, ky0, kx0 + kw, ky0 + kh), radius=max(2, 4 * sc),
                                fill=A(UI_ACCENT if hover else (40, 42, 45), 235), outline=A((255, 255, 255), 90))
            act = txt("m_sActionName") or ""
            key = {"MenuBack": "Esc", "MenuSelect": "Enter"}.get(act, act[:5] or "?")
            self._hq_draw_text(d, kx0, ky0, kx0 + kw, ky0 + kh, key, "Roboto Bold", kh * 0.5,
                               A((20, 16, 8) if hover else (235, 235, 235), 255), "Center", "Center")
            self._hq_draw_text(d, kx0 + kw + 8 * sc, Y0, X1, Y1, txt("m_sLabel"), "Roboto Condensed", fpx,
                               A((240, 240, 240), 255), "Left", "Center")
            return
        if pv == "checkbox":
            st = self._pv_vals.get(id(e))
            on = st if st is not None else bool(e.props.get("m_bChecked", True) if "m_bChecked" in e.props else True)
            bs = min(H * 0.7, 30 * sc)
            show = e.props.get("m_bUseLabel", True) if e.key.startswith("WLib") else False
            bx0 = X1 - bs - 6 * sc if show else X0 + 2
            d.rounded_rectangle((bx0, mid - bs / 2, bx0 + bs, mid + bs / 2), radius=max(1, 3 * sc),
                                fill=A((30, 32, 35), 230), outline=A(UI_ACCENT if hover else (200, 200, 200), 255),
                                width=max(1, int(2 * sc)))
            if on:
                d.line((bx0 + bs * .22, mid, bx0 + bs * .43, mid + bs * .24, bx0 + bs * .8, mid - bs * .26),
                       fill=A(UI_ACCENT, 255), width=max(2, int(3 * sc)))
            if show:
                self._hq_draw_text(d, X0 + 6 * sc, Y0, bx0, Y1, txt("m_sLabel"), "", fpx * 0.9,
                                   A((235, 235, 235), 255), "Left", "Center")
            return
        if pv == "slider":
            show = bool(e.props.get("m_bUseLabel")) and e.key.startswith("WLib")
            tx0 = X0 + W * (0.42 if show else 0.03)
            tx1 = X1 - 10 * sc
            if show:
                self._hq_draw_text(d, X0 + 6 * sc, Y0, tx0, Y1, txt("m_sLabel"), "", fpx * 0.9,
                                   A((235, 235, 235), 255), "Left", "Center")
            fr = self._pv_vals.get(id(e))
            if fr is None:
                try:
                    lo, hi = float(e.props.get("m_fMinValue", 0)), float(e.props.get("m_fMaxValue", 100))
                    fr = (float(e.props.get("m_fValue", 50)) - lo) / (hi - lo) if hi != lo else 0.5
                except (TypeError, ValueError):
                    fr = 0.5
            fr = max(0.0, min(1.0, fr))
            th = max(2, 4 * sc)
            d.rectangle((tx0, mid - th / 2, tx1, mid + th / 2), fill=A((90, 92, 95), 230))
            kx = tx0 + (tx1 - tx0) * fr
            d.rectangle((tx0, mid - th / 2, kx, mid + th / 2), fill=A(UI_ACCENT, 255))
            kr = max(4, 9 * sc)
            d.ellipse((kx - kr, mid - kr, kx + kr, mid + kr), fill=A((245, 245, 245), 255),
                      outline=A(UI_ACCENT, 255) if hover else None, width=max(1, int(2 * sc)))
            return
        if pv == "spin":
            self._hq_draw_text(d, X0 + 6 * sc, Y0, X0 + W * 0.45, Y1, txt("m_sLabel"), "", fpx * 0.9,
                               A((235, 235, 235), 255), "Left", "Center")
            sx = X0 + W * 0.45
            d.rectangle((sx, Y0 + 3 * sc, X1 - 1, Y1 - 3 * sc), fill=A((28, 30, 33), 230),
                        outline=A(UI_ACCENT if hover else (255, 255, 255), 120 if not hover else 255))
            opts = ["Option", "Option 2", "Option 3"]
            i_ = int(self._pv_vals.get(id(e)) or 0) % 3
            self._hq_draw_text(d, sx, Y0, X1, Y1, "‹", "Roboto Bold", fpx * 1.3, A(UI_ACCENT, 255), "Left", "Center")
            self._hq_draw_text(d, sx, Y0, X1 - 6 * sc, Y1, "›", "Roboto Bold", fpx * 1.3, A(UI_ACCENT, 255), "Right", "Center")
            self._hq_draw_text(d, sx, Y0, X1, Y1, opts[i_], "", fpx * 0.9, A((235, 235, 235), 255), "Center", "Center")
            return
        if pv == "edit":
            label = txt("m_sLabel")
            bx0 = X0 + W * (0.35 if label else 0)
            if label:
                self._hq_draw_text(d, X0 + 6 * sc, Y0, bx0, Y1, label, "", fpx * 0.9, A((235, 235, 235), 255), "Left", "Center")
            d.rectangle((bx0, Y0 + 2 * sc, X1 - 1, Y1 - 2 * sc), fill=A((14, 15, 17), 235), outline=A((255, 255, 255), 70))
            self._hq_draw_text(d, bx0 + 8 * sc, Y0 + (6 * sc if e.key == "MultilineEditBox" else 0), X1, Y1,
                               txt("Placeholder text") or "type here...", "", fpx * 0.85, A((140, 140, 140), 255),
                               "Left", "Top" if e.key == "MultilineEditBox" else "Center")
            return
        if pv == "progress":
            bg = _c255(e.props.get("m_BackgroundColor"), op) if e.props.get("m_BackgroundColor") else A((18, 19, 21), 220)
            fg = _c255(e.props.get("m_SliderColor"), op) if e.props.get("m_SliderColor") else (
                col if e.color and e.key == "ProgressBar" else A(UI_ACCENT, 255))
            v = e.props.get("m_fValue", 0.6)
            v = max(0.0, min(1.0, float(v if v is not None else 0.6)))
            d.rectangle(box, fill=bg)
            d.rectangle((X0, Y0, X0 + W * v, max(Y0, Y1 - 1)), fill=fg)
            return
        if pv == "separator":
            d.rectangle((X0, Y0, max(X0, X1 - 1), max(Y0 + 1, Y1 - 1)), fill=col if e.color else A((255, 255, 255), 90))
            return
        if pv == "combo":
            d.rectangle(box, fill=A((28, 30, 33), 235), outline=A(UI_ACCENT if hover else (255, 255, 255), 90))
            self._hq_draw_text(d, X0 + 8 * sc, Y0, X1, Y1, "Option", "", fpx * 0.9, A((235, 235, 235), 255), "Left", "Center")
            self._hq_draw_text(d, X0, Y0, X1 - 8 * sc, Y1, "▾", "Roboto Bold", fpx, A(UI_ACCENT, 255), "Right", "Center")
            return
        if pv == "list":
            d.rectangle(box, fill=A((20, 21, 23), 230), outline=A((255, 255, 255), 50))
            rh = 30 * sc
            yy, i_ = Y0 + 2, 1
            while yy + rh < Y1 and i_ < 30:
                if i_ == 2:
                    d.rectangle((X0 + 1, yy, X1 - 2, yy + rh), fill=A(UI_ACCENT, 70))
                self._hq_draw_text(d, X0 + 8 * sc, yy, X1, yy + rh, f"Item {i_}", "", 17 * sc, A((230, 230, 230), 255),
                                   "Left", "Center")
                yy, i_ = yy + rh, i_ + 1
            return
        # media / generic
        d.rectangle(box, fill=A((24, 26, 34), 230), outline=A((130, 130, 170), 160))
        self._hq_draw_text(d, X0, Y0, X1, Y1, s.display, "Roboto Condensed", min(H * 0.25, 20 * sc), A((170, 170, 200), 255),
                           "Center", "Center")

    # ---- editor overlay on top of the rendered picture (outlines, names, badges; hit-testing list)
    def _overlay_tree(self, e, clip):
        if getattr(e, "ed_hide", False) or self._page_hidden(e):
            return
        if id(e) not in self.rects:
            return
        x, y, w, h = self.rects[id(e)]
        r = (x, y, w, h)
        if clip is not None:
            ix0, iy0 = max(x, clip[0]), max(y, clip[1])
            ix1, iy1 = min(x + w, clip[2]), min(y + h, clip[3])
            if ix1 <= ix0 or iy1 <= iy0:
                return
            r = (ix0, iy0, ix1 - ix0, iy1 - iy0)
        if not e.visible and self.mode == "preview":
            return
        if not getattr(e, "ed_lock", False):
            self.draw_list.append((e, r))
        if self.mode == "edit":
            self._overlay_el(e)
        child_clip = clip
        if e.spec.container == "scroll":
            sc_ = (x, y, x + w, y + h)
            child_clip = sc_ if clip is None else (max(sc_[0], clip[0]), max(sc_[1], clip[1]),
                                                   min(sc_[2], clip[2]), min(sc_[3], clip[3]))
        if not e.visible:
            return
        for c_ in e.children:
            self._overlay_tree(c_, child_clip)

    def _overlay_el(self, e):
        c = self.canvas
        x, y, w, h = self.rects[id(e)]
        X0, Y0 = self.sc(x, y)
        X1, Y1 = self.sc(x + w, y + h)
        s = e.spec
        if not e.visible:
            if (X1 - X0) * (Y1 - Y0) > 2500 and in_template(e) is None:
                c.create_rectangle(X0, Y0, X1, Y1, outline="#6d6d6d", dash=(1, 3))
                c.create_text(X0 + 3, Y0 + 2, text="hidden", anchor="nw", fill="#8a8a8a", font=("Segoe UI", 7, "italic"))
            return
        if self.outlines.get():
            if s.preview == "container" or (s.container and s.preview != "fill"):
                colr = {"free": "#5c6f82", "scroll": "#8a6a30"}.get(s.container, "#4f7a5a")
                if getattr(e, "page", False):
                    colr = "#7a6aa8"
                c.create_rectangle(X0, Y0, X1, Y1, outline=colr, dash=(3, 3))
            elif s.preview == "text" and (X1 - X0) > 6:
                c.create_rectangle(X0, Y0, X1, Y1, outline="#3f464e", dash=(1, 4))
        if s.container == "scroll":
            content, off = self.info.get(id(e), (h, 0))
            if content > h:
                tx = X1 - max(3, 6 * self.scale)
                frac = h / content
                t0 = Y0 + (Y1 - Y0) * (off / content)
                c.create_rectangle(tx, t0, X1, t0 + (Y1 - Y0) * frac, fill=DARK["accent"], outline="")
        if e.props.get("Texture") and not getattr(e, "preview_img", ""):
            c.create_text(X0 + 3, Y1 - 2, text="▦ texture", anchor="sw", fill="#9aa1a9", font=("Segoe UI", 7))
        if is_list(e):
            c.create_rectangle(X0, Y0, X1, Y1, outline="#5fb3d6", dash=(6, 3))
            n = len(sample_items(e)) if getattr(e, "data_file", "") else 0
            c.create_text(X0 + 4, Y1 - 3, anchor="sw", fill="#7fc8e8", font=("Segoe UI", 7, "bold"),
                          text=f"dynamic list · {n} sample items" if n else "dynamic list · first row = template")
        if getattr(e, "prefab_ref", None) and not e.children:
            c.create_rectangle(X0, Y0, X1, Y1, outline="#9fb7ff", dash=(5, 3))
            c.create_text((X0 + X1) / 2, (Y0 + Y1) / 2, fill="#9fb7ff", font=("Segoe UI", 8, "italic"),
                          text=str(e.prefab_ref).split("/")[-1] + "\n(linked prefab)", justify="center")
        badges = []
        for cond, t, colr in ((getattr(e, "is_master", False), "MASTER", "#ffcf6e"),
                              (getattr(e, "inst_of", None), "INST", "#ffcf6e"),
                              (getattr(e, "states", None), f"{len(getattr(e, 'states', {}) or {})} STATES", "#ff9ad5"),
                              (getattr(e, "ed_lock", False), "LOCK", "#bbbbbb"),
                              (getattr(e, "prefab_ref", None) and not e.children, "PREFAB", "#9fb7ff"),
                              (getattr(e, "live", False), "LIVE", "#7fd0ff"),
                              (getattr(e, "anim_open", ""), "ANIM", "#c9a0ff"),
                              (getattr(e, "tooltip", ""), "TIP", "#9fe39f")):
            if cond and self.badges_on.get():
                badges.append((t, colr))
        bx = X1 - 2
        for t, colr in badges:
            tid = c.create_text(bx, Y0 + 1, text=t, anchor="ne", fill=colr, font=("Segoe UI", 7, "bold"))
            bb = c.bbox(tid)
            bx = (bb[0] - 4) if bb else bx - 30
        if self.names_on.get() and (X1 - X0) > 34 and parent_kind(e) == "free" and s.preview in ("container", "fill") \
                and (X1 - X0) * (Y1 - Y0) > 900:
            c.create_text(X0 + 2, Y0 - 1, text=e.name, fill="#7d8790", anchor="sw", font=("Segoe UI", 7))

    # ================================================================ v7: zoom, pan, handles, hover
    def zoom_by(self, factor, cx=None, cy=None):
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        cx = cw / 2 if cx is None else cx
        cy = ch / 2 if cy is None else cy
        rx, ry = self.ref(cx, cy)
        self.zoom = max(0.2, min(8.0, self.zoom * factor))
        self.scale = self.base_scale * self.zoom
        self.ox, self.oy = cx - rx * self.scale, cy - ry * self.scale
        self._update_zoom_label()
        self.redraw()

    def zoom_actual(self):
        self.zoom_by((1.0 / self.base_scale) / self.zoom)

    def _update_zoom_label(self):
        if hasattr(self, "zoom_lbl"):
            self.zoom_lbl.config(text=f"{round(self.scale * 100)}%")

    def on_ctrl_wheel(self, ev, steps):
        self.zoom_by(1.15 ** (-steps), ev.x, ev.y)

    def pan_start(self, ev):
        self._pan = (ev.x, ev.y, self.ox, self.oy)
        self.canvas.config(cursor="fleur")

    def pan_move(self, ev):
        if getattr(self, "_pan", None):
            sx, sy, ox, oy = self._pan
            self.ox, self.oy = ox + ev.x - sx, oy + ev.y - sy
            self.redraw()

    def pan_end(self, _=None):
        self._pan = None
        self.canvas.config(cursor="")

    def _handles(self, e):
        x, y, w, h = self.rects[id(e)]
        X0, Y0 = self.sc(x, y)
        X1, Y1 = self.sc(x + w, y + h)
        Xm, Ym = (X0 + X1) / 2, (Y0 + Y1) / 2
        if parent_kind(e) != "free":
            return {"rb": (X1, Y1)}
        return {"lt": (X0, Y0), "t": (Xm, Y0), "rt": (X1, Y0), "r": (X1, Ym), "rb": (X1, Y1), "b": (Xm, Y1),
                "lb": (X0, Y1), "l": (X0, Ym)}

    def _hover_draw(self, ev):
        c = self.canvas
        c.delete("hover")
        if self.drag or self.mode != "edit":
            return
        rx, ry = self.ref(ev.x, ev.y)
        e = self.hit(rx, ry)
        if e is None or e is self.sel or id(e) not in self.rects:
            return
        x, y, w, h = self.rects[id(e)]
        A, B = self.sc(x, y), self.sc(x + w, y + h)
        c.create_rectangle(*A, *B, outline="#8fd3ff", width=1, tags="hover")
        tags = [t_ for cond, t_ in ((getattr(e, "live", False), "live"), (getattr(e, "states", None), "states"),
                                    (getattr(e, "is_master", False), "master"), (getattr(e, "inst_of", None), "instance"),
                                    (getattr(e, "anim_open", ""), "anim"), (getattr(e, "tooltip", ""), "tooltip"),
                                    (is_list(e), "dynamic list"), (getattr(e, "page", False), "page")) if cond]
        lbl = f"{e.name}  ·  {e.spec.display}" + (f"   [{', '.join(tags)}]" if tags else "")
        tid = c.create_text(A[0] + 4, A[1] - 4, text=lbl, anchor="sw", fill="#0f1114", font=("Segoe UI", 8, "bold"),
                            tags="hover")
        bb = c.bbox(tid)
        if bb:
            bg = c.create_rectangle(bb[0] - 4, bb[1] - 1, bb[2] + 4, bb[3] + 1, fill="#8fd3ff", outline="", tags="hover")
            c.tag_lower(bg, tid)

    # ================================================================ v7: interactive preview
    def set_mode(self, mode):
        if mode == self.mode:
            return
        if mode == "preview":
            self._pv_snap = self.snapshot()
            self._pv_page = self.cur_page
            self._pv_sel = self.sel
            self._pv_vals, self._pv_hover = {}, None
            self.mode = "preview"
            self.multi = []
            self.sel = None
            self.status.config(text="  PREVIEW: hover and click buttons, tabs, checkboxes, sliders and cards with states. "
                                    "Changes here are undone when you go back to Edit (F5 or Esc).")
        else:
            self.mode = "edit"
            snap = getattr(self, "_pv_snap", None)
            if snap:
                self._restore(snap)
            self.cur_page = getattr(self, "_pv_page", self.cur_page)
            self._pv_vals, self._pv_hover = {}, None
            self.canvas.config(cursor="")
        self._update_mode_buttons()
        self.changed(structural=True, rebuild_props=True)

    def toggle_preview(self):
        self.set_mode("edit" if self.mode == "preview" else "preview")

    def _update_mode_buttons(self):
        if hasattr(self, "btn_edit"):
            self.btn_edit.config(style="SegOn.TButton" if self.mode == "edit" else "Seg.TButton")
            self.btn_prev.config(style="SegOn.TButton" if self.mode == "preview" else "Seg.TButton")

    def _pv_target(self, e):
        """What a click in preview acts on: a tab button or a widget with states first, else an interactive widget."""
        chain = []
        while e is not None:
            chain.append(e)
            e = e.parent
        tabs = {getattr(p, "page_tab", "") for p in pages_of(self.roots)}
        for x in chain:
            if x.name in tabs or len(getattr(x, "states", {}) or {}) >= 2:
                return x
        return next((x for x in chain if self._is_interactive(x)), None)

    def preview_motion(self, ev):
        rx, ry = self.ref(ev.x, ev.y)
        t = self._pv_target(self.hit(rx, ry))
        hid = id(t) if t is not None else None
        self.canvas.config(cursor="hand2" if t is not None else "")
        if hid != self._pv_hover:
            self._pv_hover = hid
            self.redraw()
        if t is not None and self._pv_drag_slider and t.spec.preview == "slider":
            self._pv_slider(t, rx)

    def _pv_slider(self, e, rx):
        x, y, w, h = self.rects[id(e)]
        show = bool(e.props.get("m_bUseLabel")) and e.key.startswith("WLib")
        x0 = x + w * (0.42 if show else 0.03)
        x1 = x + w - 10
        self._pv_vals[id(e)] = max(0.0, min(1.0, (rx - x0) / max(1, x1 - x0)))
        self.redraw()

    def preview_click(self, ev):
        rx, ry = self.ref(ev.x, ev.y)
        t = self._pv_target(self.hit(rx, ry))
        if t is None:
            return
        page = next((p for p in pages_of(self.roots) if getattr(p, "page_tab", "") == t.name), None)
        if page is not None:
            self.cur_page = page.name
            for p in pages_of(self.roots):
                tb = next((x for x in walk(self.roots) if x.name == getattr(p, "page_tab", "")), None)
                st = getattr(tb, "states", {}) or {}
                want = "Active" if p is page else "Inactive"
                if tb is not None and want in st:
                    state_apply(tb, st[want])
                    tb.state_shown = want
            self.refresh_pagebar()
            self.status.config(text=f"  PREVIEW: showing page {page.name}")
        elif t.spec.preview == "checkbox":
            cur = self._pv_vals.get(id(t))
            if cur is None:
                cur = bool(t.props.get("m_bChecked", True)) if "m_bChecked" in t.props else True
            self._pv_vals[id(t)] = not cur
        elif t.spec.preview == "slider":
            self._pv_drag_slider = True
            self._pv_slider(t, rx)
            return
        elif t.spec.preview == "spin":
            x, y, w, h = self.rects[id(t)]
            step = -1 if rx < x + w * 0.6 else 1
            self._pv_vals[id(t)] = int(self._pv_vals.get(id(t)) or 0) + step
        elif len(getattr(t, "states", {}) or {}) >= 2:
            names = list(t.states)
            cur = getattr(t, "state_shown", names[0])
            nxt = names[(names.index(cur) + 1) % len(names)] if cur in names else names[0]
            state_apply(t, t.states[nxt])
            t.state_shown = nxt
            self.status.config(text=f"  PREVIEW: {t.name} → {nxt}")
        else:
            self.status.config(text=f"  PREVIEW: clicked {t.name}")
        self.redraw()

    # ================================================================ v7: start screen
    def _draw_start(self):
        c = self.canvas
        cw, ch = c.winfo_width(), c.winfo_height()
        D = DARK
        c.create_rectangle(0, 0, cw, ch, fill=D["canvas"], outline="")
        cx = cw / 2
        top = max(30, ch / 2 - 230)
        c.create_text(cx, top, text="REFORGER UI DESIGNER", fill=D["accent"], font=("Segoe UI", 11, "bold"))
        c.create_text(cx, top + 34, text="Design Arma Reforger menus and HUDs, see them as the game will,",
                      fill=D["text"], font=("Segoe UI", 15))
        c.create_text(cx, top + 60, text="and export the .layout and Enforce Script.", fill=D["text"],
                      font=("Segoe UI", 15))
        cards = [("showcase", "▶  Showcase", "A finished deployment menu: pages, states,\nsample data, named colours. Press F5 on it."),
                 ("example", "⚙  Settings menu", "A small example built from Reforger's\nstyled widgets."),
                 ("blank", "＋  Blank screen", "Start from an empty 1920×1080 screen."),
                 ("open", "📂  Open project...", "A .rui.json project you saved."),
                 ("import", "⇪  Import .layout...", "Rebuild an existing layout to edit it.")]
        cw_, chh, gap = 270, 112, 18
        cols = 3 if cw > 3 * cw_ + 4 * gap else 2
        rows = (len(cards) + cols - 1) // cols
        y = top + 110
        for r_ in range(rows):
            row = cards[r_ * cols:(r_ + 1) * cols]
            x = cx - (len(row) * cw_ + (len(row) - 1) * gap) / 2
            for key, title, desc in row:
                tag = f"card_{key}"
                hi = key == "showcase"
                c.create_rectangle(x, y, x + cw_, y + chh, fill=D["panel2"] if not hi else "#3a2f1c",
                                   outline=D["accent"] if hi else D["line"], width=2 if hi else 1, tags=(tag, "card"))
                c.create_text(x + 16, y + 22, text=title, anchor="w", fill=D["accent"] if hi else D["text"],
                              font=("Segoe UI", 12, "bold"), tags=(tag, "card"))
                c.create_text(x + 16, y + 44, text=desc.replace("\n", " "), anchor="nw", fill=D["muted"],
                              font=("Segoe UI", 9), width=cw_ - 30, tags=(tag, "card"))
                c.tag_bind(tag, "<Button-1>", lambda ev, k=key: self._start_action(k))
                c.tag_bind(tag, "<Enter>", lambda ev: self.canvas.config(cursor="hand2"))
                c.tag_bind(tag, "<Leave>", lambda ev: self.canvas.config(cursor=""))
                x += cw_ + gap
            y += chh + gap
        tip = ("Tip: F1 opens the full Widget & Scripting Guide · F5 previews your screen interactively"
               if HAVE_PIL else
               "Tip: install Pillow (pip install pillow) for the full-quality preview with real fonts and transparency.")
        c.create_text(cx, y + 20, text=tip, fill=D["muted"], font=("Segoe UI", 9))

    def _start_action(self, key):
        self.canvas.config(cursor="")
        if key == "showcase":
            self.load_showcase()
        elif key == "example":
            self.load_example()
        elif key == "blank":
            self._start_dismissed = True
            self.redraw()
        elif key == "open":
            self.open_project()
        elif key == "import":
            self.do_import_layout()

    def show_start(self):
        if self.roots and not messagebox.askyesno("Start screen", "Close the current layout and show the start screen?"):
            return
        self.new_project()

    def load_showcase(self):
        if self.roots and not messagebox.askyesno("Showcase", "Replace the current layout with the showcase?"):
            return
        roots, root_name, extra = build_showcase()
        self.push_undo()
        self.roots, self.root_name = roots, root_name
        self._apply_extra(extra)
        self.project_path = None
        self.cur_page = ""
        self._start_dismissed = True
        self.title(f"{APP_NAME} {APP_VERSION} - showcase: deployment menu")
        self.select(None, structural=True)
        self.status.config(text="  Showcase loaded. Press F5 to try it: hover the buttons, click the tabs, "
                                "click role cards to cycle their states.")

    # ================================================================ v6: pages
    def _build_pagebar(self, mid):
        bar = ttk.Frame(mid, padding=(4, 2))
        bar.pack(side="top", fill="x", before=self.canvas)
        ttk.Label(bar, text="Page:").pack(side="left")
        self.page_var = tk.StringVar(value="")
        self.page_cb = ttk.Combobox(bar, textvariable=self.page_var, state="readonly", width=16)
        self.page_cb.pack(side="left", padx=4)
        self.page_cb.bind("<<ComboboxSelected>>", lambda _: self.show_page(self.page_var.get()))
        ttk.Button(bar, text="+ Page", style="Tool.TButton", command=self.add_page).pack(side="left", padx=1)
        ttk.Button(bar, text="Rename", style="Tool.TButton", command=self.rename_page).pack(side="left", padx=1)
        ttk.Button(bar, text="Delete", style="Tool.TButton", command=self.delete_page).pack(side="left", padx=1)
        self.page_hint = ttk.Label(bar, text="", style="Muted.TLabel")   # shown as the page box tooltip
        self.btn_prev = ttk.Button(bar, text="▶ Preview  F5", style="Seg.TButton", command=lambda: self.set_mode("preview"))
        self.btn_prev.pack(side="right")
        self.btn_edit = ttk.Button(bar, text="✎ Edit", style="SegOn.TButton", command=lambda: self.set_mode("edit"))
        self.btn_edit.pack(side="right", padx=(12, 0))


    def refresh_pagebar(self):
        if not hasattr(self, "page_cb"):
            return
        names = [p.name for p in pages_of(self.roots)]
        if self.cur_page not in names:
            self.cur_page = names[0] if names else ""
        self.page_cb["values"] = names
        self.page_var.set(self.cur_page if names else "(no pages)")
        self.page_hint.config(text=("shared widgets show on every page" if names else "no pages yet"))
        if not getattr(self, "_page_tip_set", False):
            self._tip(self.page_cb, "Pages: one screen per tab. Widgets outside pages (header, footer) show on every page.")
            self._page_tip_set = True

    def show_page(self, name):
        self.cur_page = name
        p = next((x for x in pages_of(self.roots) if x.name == name), None)
        if self.sel is not None and p is not None:
            pg = next((a for a in [self.sel] + self._ancestors(self.sel) if getattr(a, "page", False)), None)
            if pg is not None and pg is not p:
                self.sel = None
        self.multi = []
        self.changed(structural=True)

    def _ancestors(self, e):
        out, p = [], e.parent
        while p is not None:
            out.append(p)
            p = p.parent
        return out

    def _page_hidden(self, e):
        """True if e is a page other than the one being edited."""
        return getattr(e, "page", False) and self.cur_page and e.name != self.cur_page

    def add_page(self):
        name = simpledialog.askstring("New page", "Page name (e.g. Roles, Comms, Overview):", parent=self)
        if not name:
            return
        target = self._target_container()
        if target is not None and (target.spec.container != "free" or getattr(target, "page", False)):
            target = target.parent if getattr(target, "page", False) else None
        pr = self.rects.get(id(target), (0, 0, REF_W, REF_H)) if target else (0, 0, REF_W, REF_H)
        self.push_undo()
        p = El("Frame", self.unique_name("Page_" + ident(name)))
        p.page, p.page_tab = True, ""
        p.anchor = "Stretch: Fill Parent"
        p.x, p.y, p.w, p.h = 0, 0, round(pr[2]), round(pr[3])
        p.parent = target
        (target.children if target else self.roots).append(p)
        self.cur_page = p.name
        self.select(p, structural=True)

    def rename_page(self):
        p = next((x for x in pages_of(self.roots) if x.name == self.cur_page), None)
        if p is None:
            return
        name = simpledialog.askstring("Rename page", "New name:", initialvalue=p.name, parent=self)
        if not name:
            return
        self.push_undo()
        p.name = self.unique_name(ident(name)) if ident(name) != p.name else p.name
        self.cur_page = p.name
        self.changed(structural=True)

    def delete_page(self):
        p = next((x for x in pages_of(self.roots) if x.name == self.cur_page), None)
        if p is None:
            return
        if not messagebox.askyesno("Delete page", f"Delete page {p.name} and everything on it?"):
            return
        self.push_undo()
        self.siblings(p).remove(p)
        self.cur_page = ""
        self.select(None, structural=True)

    # ================================================================ v6: export view (first page, default states)
    def _export_prepare(self):
        """Set what the exported layout should show: the first page of each group, the first saved state.
        Returns a function that puts the editor view back."""
        saved = []
        for grp in page_groups(self.roots):
            for i, p in enumerate(grp):
                saved.append((p, "visible", p.visible))
                p.visible = (i == 0)
        snaps = []
        for e in walk(self.roots):
            st = getattr(e, "states", None)
            if st and len(st) >= 1:
                snaps.append((e, state_snapshot(e)))
                state_apply(e, next(iter(st.values())))

        def restore():
            for obj, attr, val in saved:
                setattr(obj, attr, val)
            for e, snap in snaps:
                state_apply(e, snap)
        return restore

    # ================================================================ v6: multi-select + arrange
    def _sel_list(self):
        return list(self.multi) if len(self.multi) > 1 else ([self.sel] if self.sel is not None else [])

    def toggle_multi(self, e):
        if e is None:
            return
        cur = self._sel_list()
        if e in cur:
            cur.remove(e)
        else:
            cur.append(e)
        self.multi = cur if len(cur) > 1 else []
        self.sel = e if e in cur else (cur[-1] if cur else None)
        self.changed(rebuild_props=True)

    def _free_members(self):
        return [e for e in self._sel_list() if parent_kind(e) == "free" and id(e) in self.rects]

    def arrange(self, how):
        mem = self._free_members()
        if len(mem) < 2 and how not in ("same_w", "same_h", "same_size"):
            self.status.config(text="  Select two or more freely placed widgets (Shift+click) to align them.")
            return
        R = {id(e): self.rects[id(e)] for e in mem}
        self.push_undo()
        if how in ("left", "hcenter", "right", "top", "vcenter", "bottom"):
            xs0 = min(R[id(e)][0] for e in mem)
            xs1 = max(R[id(e)][0] + R[id(e)][2] for e in mem)
            ys0 = min(R[id(e)][1] for e in mem)
            ys1 = max(R[id(e)][1] + R[id(e)][3] for e in mem)
            for e in mem:
                x, y, w, h = R[id(e)]
                if how == "left":
                    e.x += round(xs0 - x)
                elif how == "right":
                    e.x += round(xs1 - (x + w))
                elif how == "hcenter":
                    e.x += round((xs0 + xs1) / 2 - (x + w / 2))
                elif how == "top":
                    e.y += round(ys0 - y)
                elif how == "bottom":
                    e.y += round(ys1 - (y + h))
                elif how == "vcenter":
                    e.y += round((ys0 + ys1) / 2 - (y + h / 2))
        elif how in ("dist_h", "dist_v"):
            if len(mem) < 3:
                self.status.config(text="  Spacing evenly needs three or more widgets.")
                return
            ax = 0 if how == "dist_h" else 1
            mem.sort(key=lambda e: R[id(e)][ax])
            start = R[id(mem[0])][ax]
            end = R[id(mem[-1])][ax] + R[id(mem[-1])][ax + 2]
            total = sum(R[id(e)][ax + 2] for e in mem)
            gap = (end - start - total) / (len(mem) - 1)
            pos = start
            for e in mem:
                cur = R[id(e)][ax]
                if ax == 0:
                    e.x += round(pos - cur)
                else:
                    e.y += round(pos - cur)
                pos += R[id(e)][ax + 2] + gap
        elif how in ("same_w", "same_h", "same_size"):
            prim = self.sel
            if prim is None or id(prim) not in self.rects:
                return
            pw, ph = self.rects[id(prim)][2], self.rects[id(prim)][3]
            for e in self._sel_list():
                if e is prim:
                    continue
                if how in ("same_w", "same_size"):
                    e.w = max(1, round(pw))
                if how in ("same_h", "same_size"):
                    e.h = max(1, round(ph))
        self.changed()

    def delete_multi(self):
        lst = self._sel_list()
        top = [e for e in lst if not any(self.is_desc(e.parent, o) for o in lst if o is not e)]
        self.push_undo()
        for e in top:
            if e in self.siblings(e):
                self.siblings(e).remove(e)
        self.multi = []
        self.select(None, structural=True)

    # ================================================================ v6: smart snapping + measuring
    def _smart_snap(self, e, nx, ny):
        """Snap the moving widget's edges/centre to its siblings and parent. Returns (x, y) and stores guides."""
        self._guides = []
        if not self.smart_snap.get() or id(e) not in self.rects:
            return nx, ny
        x0, y0, w, h = self.rects[id(e)]
        cx, cy = x0 + (nx - e.x), y0 + (ny - e.y)            # candidate rect in screen units
        thr = 6 / max(self.scale, 0.05)
        moving = set(id(m) for m in self._sel_list())
        sib = [s for s in self.siblings(e) if id(s) not in moving and id(s) in self.rects
               and not getattr(s, "ed_hide", False) and not self._page_hidden(s)]
        targets = [self.rects[id(s)] for s in sib]
        pr = self.prect(e)
        tx = [(pr[0], pr), (pr[0] + pr[2] / 2, pr), (pr[0] + pr[2], pr)]
        ty = [(pr[1], pr), (pr[1] + pr[3] / 2, pr), (pr[1] + pr[3], pr)]
        for r_ in targets:
            tx += [(r_[0], r_), (r_[0] + r_[2] / 2, r_), (r_[0] + r_[2], r_)]
            ty += [(r_[1], r_), (r_[1] + r_[3] / 2, r_), (r_[1] + r_[3], r_)]
        best = None
        for off in (0, w / 2, w):
            for t, r_ in tx:
                d = t - (cx + off)
                if abs(d) <= thr and (best is None or abs(d) < abs(best[0])):
                    best = (d, t, r_)
        if best:
            nx += round(best[0])
            cx += best[0]
            r_ = best[2]
            self._guides.append(("v", best[1], min(cy, r_[1]), max(cy + h, r_[1] + r_[3])))
        best = None
        for off in (0, h / 2, h):
            for t, r_ in ty:
                d = t - (cy + off)
                if abs(d) <= thr and (best is None or abs(d) < abs(best[0])):
                    best = (d, t, r_)
        if best:
            ny += round(best[0])
            cy += best[0]
            r_ = best[2]
            self._guides.append(("h", best[1], min(cx, r_[0]), max(cx + w, r_[0] + r_[2])))
        # distances to the nearest neighbour on each side
        for r_ in targets:
            if r_[1] < cy + h and r_[1] + r_[3] > cy:                 # overlaps vertically
                my = (max(cy, r_[1]) + min(cy + h, r_[1] + r_[3])) / 2
                if r_[0] + r_[2] <= cx:
                    self._guides.append(("gap", r_[0] + r_[2], my, cx, my))
                elif r_[0] >= cx + w:
                    self._guides.append(("gap", cx + w, my, r_[0], my))
            if r_[0] < cx + w and r_[0] + r_[2] > cx:                 # overlaps horizontally
                mx = (max(cx, r_[0]) + min(cx + w, r_[0] + r_[2])) / 2
                if r_[1] + r_[3] <= cy:
                    self._guides.append(("gap", mx, r_[1] + r_[3], mx, cy))
                elif r_[1] >= cy + h:
                    self._guides.append(("gap", mx, cy + h, mx, r_[1]))
        # keep only the nearest gap per direction
        gaps = [g for g in self._guides if g[0] == "gap"]
        keep = {}
        for g in gaps:
            dirn = ("h" if g[2] == g[4] else "v") + ("-" if (g[3] <= cx or g[4] <= cy) else "+")
            ln = abs(g[3] - g[1]) + abs(g[4] - g[2])
            if dirn not in keep or ln < keep[dirn][0]:
                keep[dirn] = (ln, g)
        self._guides = [g for g in self._guides if g[0] != "gap"] + [v[1] for v in keep.values()]
        return nx, ny

    def _draw_guides(self):
        c = self.canvas
        for g in getattr(self, "_guides", []) or []:
            if g[0] == "v":
                X, Y0 = self.sc(g[1], g[2])
                _, Y1 = self.sc(g[1], g[3])
                c.create_line(X, Y0 - 8, X, Y1 + 8, fill="#ff4fd8", dash=(4, 2))
            elif g[0] == "h":
                X0, Y = self.sc(g[2], g[1])
                X1, _ = self.sc(g[3], g[1])
                c.create_line(X0 - 8, Y, X1 + 8, Y, fill="#ff4fd8", dash=(4, 2))
            elif g[0] == "gap":
                A = self.sc(g[1], g[2])
                B = self.sc(g[3], g[4])
                c.create_line(*A, *B, fill="#ff6060", arrow="both", arrowshape=(5, 6, 2))
                d = round(abs(g[3] - g[1]) + abs(g[4] - g[2]))
                c.create_text((A[0] + B[0]) / 2 + 3, (A[1] + B[1]) / 2 - 3, text=str(d), anchor="sw",
                              fill="#ff8080", font=("Segoe UI", 8, "bold"))

    # ================================================================ v6: lock / hide in the editor
    def toggle_lock(self):
        lst = self._sel_list()
        if not lst:
            return
        self.push_undo()
        on = not getattr(lst[0], "ed_lock", False)
        for e in lst:
            e.ed_lock = on
        self.changed(structural=True)

    def toggle_hide(self):
        lst = self._sel_list()
        if not lst:
            return
        self.push_undo()
        on = not getattr(lst[0], "ed_hide", False)
        for e in lst:
            e.ed_hide = on
        self.changed(structural=True)

    def show_all_hidden(self):
        hid = [e for e in walk(self.roots) if getattr(e, "ed_hide", False) or getattr(e, "ed_lock", False)]
        if not hid:
            return
        self.push_undo()
        for e in hid:
            e.ed_hide = e.ed_lock = False
        self.changed(structural=True)

    # ================================================================ v6: backdrop
    def choose_backdrop(self):
        p = filedialog.askopenfilename(title="Backdrop image (a screenshot of your design)",
                                       filetypes=[("Images", "*.png *.gif *.jpg *.jpeg"), ("All", "*.*")])
        if not p:
            return
        self.backdrop = {"path": p, "opacity": self.backdrop.get("opacity", 0.5) if self.backdrop else 0.5}
        self.wire.set(True)
        self.redraw()

    def set_backdrop_opacity(self, v):
        if self.backdrop:
            self.backdrop["opacity"] = v
            self.redraw()

    def remove_backdrop(self):
        self.backdrop = {}
        self.redraw()

    def _draw_backdrop(self, x0, y0, x1, y1):
        bd = self.backdrop or {}
        path = bd.get("path")
        if not path:
            return
        W, H = max(1, int(x1 - x0)), max(1, int(y1 - y0))
        op = float(bd.get("opacity", 0.5))
        key = (path, W, H, op)
        img = self._bd_cache.get(key)
        if img is None:
            if not os.path.isfile(path):
                self.canvas.create_text(x0 + 8, y1 - 8, anchor="sw", fill="#e08080",
                                        text=f"Backdrop image not found: {path}")
                return
            try:
                try:
                    from PIL import Image as _I, ImageTk as _IT
                    im = _I.open(path).convert("RGB").resize((W, H))
                    bg = _I.new("RGB", (W, H), (0x3d, 0x4a, 0x3d))
                    img = _IT.PhotoImage(_I.blend(bg, im, max(0.05, min(1.0, op))))
                except ImportError:
                    src = tk.PhotoImage(file=path)
                    sw, sh = src.width(), src.height()
                    z = max(1, min(W // max(1, sw), H // max(1, sh)))
                    if z > 1:
                        src, sw, sh = src.zoom(z), sw * z, sh * z
                    sub = max(1, -(-sw // W), -(-sh // H))
                    img = src.subsample(sub) if sub > 1 else src
            except Exception as ex:
                self.canvas.create_text(x0 + 8, y1 - 8, anchor="sw", fill="#e08080", text=f"Backdrop: {ex}")
                return
            self._bd_cache = {key: img}
        self._img_refs.append(img)
        self.canvas.create_image(x0, y0, image=img, anchor="nw")

    # ================================================================ v6: named colours and text styles
    def open_styles(self):
        w = tk.Toplevel(self)
        w.title("Colours & Text Styles")
        w.geometry("720x480")
        nb = ttk.Notebook(w)
        nb.pack(fill="both", expand=True)

        # ---- colours tab
        cf = ttk.Frame(nb, padding=6)
        nb.add(cf, text="Named colours")
        lb = tk.Listbox(cf, width=26, exportselection=False)
        lb.grid(row=0, column=0, rowspan=8, sticky="ns")
        sw = tk.Label(cf, text="", width=12, height=2, relief="groove")
        sw.grid(row=0, column=1, columnspan=2, sticky="w", padx=8)
        nv, av = tk.StringVar(), tk.StringVar()
        ttk.Label(cf, text="Name").grid(row=1, column=1, sticky="w", padx=8)
        ttk.Entry(cf, textvariable=nv, width=24).grid(row=1, column=2, sticky="w")
        ttk.Label(cf, text="Alpha (0-1)").grid(row=2, column=1, sticky="w", padx=8)
        ttk.Entry(cf, textvariable=av, width=8).grid(row=2, column=2, sticky="w")
        info = ttk.Label(cf, text="", foreground="#9aa1a9", wraplength=380, justify="left")
        info.grid(row=7, column=1, columnspan=3, sticky="w", padx=8, pady=8)
        cur = {"name": None}

        def used(name):
            return sum(1 for e in walk(self.roots) if getattr(e, "color_ref", None) == name)

        def refresh(select=None):
            lb.delete(0, "end")
            for n in self.colors:
                lb.insert("end", n)
            if select in self.colors:
                i = list(self.colors).index(select)
                lb.selection_set(i)
                load(select)

        def load(name):
            cur["name"] = name
            c = self.colors[name]
            sw.config(bg=rgba_hex(c))
            nv.set(name)
            av.set(fmt(c[3] if len(c) > 3 else 1))
            info.config(text=f"Used by {used(name)} widget(s). Changing it updates them all.")

        def on_pick(_=None):
            s_ = lb.curselection()
            if s_:
                load(lb.get(s_[0]))

        def set_color(newc):
            name = cur["name"]
            if not name:
                return
            self.push_undo()
            self.colors[name] = newc
            for e in walk(self.roots):
                if getattr(e, "color_ref", None) == name and e.color is not None:
                    e.color = list(newc)
            for st in self.text_styles.values():
                pass
            self.changed(rebuild_props=True)
            load(name)

        def pick():
            name = cur["name"]
            if not name:
                return
            c0 = self.colors[name]
            res = colorchooser.askcolor(color=rgba_hex(c0), title=name, parent=w)
            if res and res[0]:
                rr, gg, bb = res[0]
                set_color([round(rr / 255, 4), round(gg / 255, 4), round(bb / 255, 4), c0[3] if len(c0) > 3 else 1])

        def apply_fields():
            name = cur["name"]
            if not name:
                return
            try:
                a = max(0.0, min(1.0, float(av.get())))
            except ValueError:
                a = self.colors[name][3]
            c0 = list(self.colors[name])
            new_name = ident(nv.get().strip()) or name
            if new_name != name:
                if new_name in self.colors:
                    messagebox.showerror("Rename", f"{new_name} already exists.", parent=w)
                    return
                self.push_undo()
                self.colors = {(new_name if k == name else k): v for k, v in self.colors.items()}
                for e in walk(self.roots):
                    if getattr(e, "color_ref", None) == name:
                        e.color_ref = new_name
                for st in self.text_styles.values():
                    if st.get("color") == name:
                        st["color"] = new_name
                cur["name"] = new_name
                refresh(new_name)
            if abs(c0[3] - a) > 1e-6:
                set_color(c0[:3] + [a])

        def add(from_sel=False):
            c = [1, 1, 1, 1]
            base = "Colour"
            if from_sel and self.sel is not None and self.sel.color:
                c = list(self.sel.color)
                base = ident(self.sel.name) + "Colour"
            n, i = base, 1
            while n in self.colors:
                i += 1
                n = f"{base}{i}"
            self.push_undo()
            self.colors[n] = c
            if from_sel and self.sel is not None and self.sel.color:
                self.sel.color_ref = n
            refresh(n)
            self.changed(rebuild_props=True)

        def remove():
            name = cur["name"]
            if not name:
                return
            self.push_undo()
            del self.colors[name]
            for e in walk(self.roots):
                if getattr(e, "color_ref", None) == name:
                    e.color_ref = None
            cur["name"] = None
            refresh()
            self.changed(rebuild_props=True)

        def collect():
            """Create named colours from every distinct colour already used in the layout."""
            found = {}
            for e in walk(self.roots):
                if e.color and not color_name_for(self.colors, e.color):
                    k = tuple(round(x, 3) for x in e.color)
                    found.setdefault(k, []).append(e)
            if not found:
                messagebox.showinfo("Collect colours", "Every colour in the layout already has a name.", parent=w)
                return
            self.push_undo()
            for i, (k, es) in enumerate(sorted(found.items(), key=lambda kv: -len(kv[1])), 1):
                n = f"Colour{len(self.colors) + 1}"
                while n in self.colors:
                    n += "_"
                self.colors[n] = list(k)
                for e in es:
                    e.color_ref = n
            refresh()
            self.changed(rebuild_props=True)
            messagebox.showinfo("Collect colours", f"Added {len(found)} named colours. Rename them to what they mean "
                                                   "(Amber, Muted, Panel...).", parent=w)
        lb.bind("<<ListboxSelect>>", on_pick)
        bt = ttk.Frame(cf)
        bt.grid(row=3, column=1, columnspan=3, sticky="w", padx=8, pady=4)
        ttk.Button(bt, text="Pick colour...", command=pick).pack(side="left")
        ttk.Button(bt, text="Apply name/alpha", command=apply_fields).pack(side="left", padx=4)
        bt2 = ttk.Frame(cf)
        bt2.grid(row=4, column=1, columnspan=3, sticky="w", padx=8, pady=4)
        ttk.Button(bt2, text="Add", command=add).pack(side="left")
        ttk.Button(bt2, text="Add from selected widget", command=lambda: add(True)).pack(side="left", padx=4)
        ttk.Button(bt2, text="Delete", command=remove).pack(side="left")
        ttk.Button(cf, text="Collect all colours used in the layout", command=collect).grid(
            row=5, column=1, columnspan=3, sticky="w", padx=8, pady=4)
        refresh(next(iter(self.colors), None))

        # ---- text styles tab
        tf = ttk.Frame(nb, padding=6)
        nb.add(tf, text="Text styles")
        slb = tk.Listbox(tf, width=26, exportselection=False)
        slb.grid(row=0, column=0, rowspan=9, sticky="ns")
        sv = {k: tk.StringVar() for k in ("name", "font", "size", "color", "halign")}
        rows = [("name", "Name", None), ("font", "Font", [k or "(default)" for k in FONTS]),
                ("size", "Size", None), ("color", "Colour", None), ("halign", "Horizontal align", ["", "Left", "Center", "Right"])]
        widgets = {}
        for r_, (k, lbl, vals) in enumerate(rows):
            ttk.Label(tf, text=lbl).grid(row=r_, column=1, sticky="w", padx=8, pady=2)
            if vals is None and k != "color":
                widgets[k] = ttk.Entry(tf, textvariable=sv[k], width=24)
            else:
                widgets[k] = ttk.Combobox(tf, textvariable=sv[k], values=vals or [], state="readonly", width=22)
            widgets[k].grid(row=r_, column=2, sticky="w")
        sinfo = ttk.Label(tf, text="", foreground="#9aa1a9", wraplength=380, justify="left")
        sinfo.grid(row=8, column=1, columnspan=3, sticky="w", padx=8, pady=8)
        scur = {"name": None}

        def s_refresh(select=None):
            widgets["color"]["values"] = ["(keep widget colour)"] + list(self.colors)
            slb.delete(0, "end")
            for n in self.text_styles:
                slb.insert("end", n)
            if select in self.text_styles:
                slb.selection_set(list(self.text_styles).index(select))
                s_load(select)

        def s_load(name):
            scur["name"] = name
            st = self.text_styles[name]
            sv["name"].set(name)
            sv["font"].set(st.get("font") or "(default)")
            sv["size"].set(str(st.get("size") or ""))
            sv["color"].set(st.get("color") or "(keep widget colour)")
            sv["halign"].set(st.get("halign") or "")
            n_ = sum(1 for e in walk(self.roots) if getattr(e, "text_style", None) == name)
            sinfo.config(text=f"Used by {n_} text widget(s). Saving updates them all.")

        def s_save():
            name = scur["name"]
            if not name:
                return
            try:
                size = int(sv["size"].get()) if sv["size"].get().strip() else None
            except ValueError:
                size = None
            st = {"font": "" if sv["font"].get() == "(default)" else sv["font"].get(), "size": size,
                  "color": None if sv["color"].get() in ("", "(keep widget colour)") else sv["color"].get(),
                  "halign": sv["halign"].get() or None}
            new_name = ident(sv["name"].get().strip()) or name
            self.push_undo()
            if new_name != name and new_name not in self.text_styles:
                self.text_styles = {(new_name if k == name else k): v for k, v in self.text_styles.items()}
                for e in walk(self.roots):
                    if getattr(e, "text_style", None) == name:
                        e.text_style = new_name
                name = new_name
            self.text_styles[name] = st
            for e in walk(self.roots):
                if getattr(e, "text_style", None) == name:
                    apply_text_style(e, st, self.colors)
            self.changed(rebuild_props=True)
            s_refresh(name)

        def s_add(from_sel=False):
            st = {"font": "", "size": 18, "color": None, "halign": None}
            base = "Style"
            if from_sel and self.sel is not None and "Font Size" in self.sel.props:
                p = self.sel.props
                st = {"font": p.get("Font") or "", "size": p.get("Font Size"),
                      "color": getattr(self.sel, "color_ref", None) or color_name_for(self.colors, self.sel.color),
                      "halign": p.get("Horizontal Alignment")}
                base = ident(self.sel.name) + "Style"
            n, i = base, 1
            while n in self.text_styles:
                i += 1
                n = f"{base}{i}"
            self.push_undo()
            self.text_styles[n] = st
            if from_sel and self.sel is not None and "Font Size" in self.sel.props:
                self.sel.text_style = n
            s_refresh(n)

        def s_remove():
            name = scur["name"]
            if not name:
                return
            self.push_undo()
            del self.text_styles[name]
            for e in walk(self.roots):
                if getattr(e, "text_style", None) == name:
                    e.text_style = None
            scur["name"] = None
            s_refresh()

        slb.bind("<<ListboxSelect>>", lambda _: slb.curselection() and s_load(slb.get(slb.curselection()[0])))
        sb = ttk.Frame(tf)
        sb.grid(row=6, column=1, columnspan=3, sticky="w", padx=8, pady=4)
        ttk.Button(sb, text="Save style", command=s_save).pack(side="left")
        ttk.Button(sb, text="Add", command=s_add).pack(side="left", padx=4)
        ttk.Button(sb, text="Add from selected text", command=lambda: s_add(True)).pack(side="left")
        ttk.Button(sb, text="Delete", command=s_remove).pack(side="left", padx=4)
        s_refresh(next(iter(self.text_styles), None))

    def _set_color_ref(self, e, name):
        if name == "(custom)":
            e.color_ref = None
        elif name in self.colors and e.color is not None:
            e.color = list(self.colors[name])
            e.color_ref = name

    def _set_text_style(self, e, name):
        if name == "(none)":
            e.text_style = None
        elif name in self.text_styles:
            e.text_style = name
            apply_text_style(e, self.text_styles[name], self.colors)

    # ================================================================ v6: states
    def save_state(self, e):
        name = simpledialog.askstring("Save look as state",
                                      "State name (e.g. Open, Taken, Yours, Closed, Ready).\n"
                                      "Everything inside this widget is remembered: colours, shown/hidden, "
                                      "opacity and texts.\nThe first state is the one the layout starts in.",
                                      initialvalue=getattr(e, "state_shown", "") or ("Default" if not getattr(e, "states", None) else ""),
                                      parent=self)
        if not name:
            return
        name = name.strip()
        self.push_undo()
        st = dict(getattr(e, "states", {}) or {})
        st[name] = state_snapshot(e)
        e.states = st
        e.state_shown = name
        self.changed(rebuild_props=True)

    def show_state(self, e, name):
        st = getattr(e, "states", {}) or {}
        if name not in st:
            return
        self.push_undo()
        state_apply(e, st[name])
        e.state_shown = name
        self.changed(rebuild_props=True)

    def delete_state(self, e):
        name = getattr(e, "state_shown", "")
        st = dict(getattr(e, "states", {}) or {})
        if name not in st:
            return
        self.push_undo()
        del st[name]
        e.states = st
        e.state_shown = next(iter(st), "")
        self.changed(rebuild_props=True)

    # ================================================================ v6: sample data
    def _browse_data(self, c):
        p = filedialog.askopenfilename(title="Sample data (JSON)", filetypes=[("JSON", "*.json"), ("All", "*.*")])
        if p:
            self._commit(lambda v: setattr(c, "data_file", v), p)
            self.build_props()

    def _sample_text(self, e):
        """Text to preview for a widget inside a dynamic-list row that is bound to sample data."""
        c = in_template(e)
        if c is None:
            return None
        field = (getattr(c, "bind", {}) or {}).get(e.name)
        if not field:
            return None
        items = sample_items(c)
        return sample_value(items[0], field) if items else None

    def _ghost_label(self, c, n):
        items = sample_items(c)
        binds = [f for f in (getattr(c, "bind", {}) or {}).values() if f]
        if items and binds and n < len(items):
            return "  ·  ".join(sample_value(items[n], f) for f in binds)[:80]
        return None

    # ================================================================ v6: instances
    def make_master(self):
        e = self.sel
        if e is None or getattr(e, "inst_of", None):
            return
        self.push_undo()
        e.is_master = True
        if not getattr(e, "mid", None):
            e.mid = new_guid()
        self.changed(structural=True, rebuild_props=True)

    def new_instance(self):
        m = self.sel
        if m is None or not getattr(m, "is_master", False):
            messagebox.showinfo("Instance", "Select a master first (Edit > Make Master).")
            return
        self.push_undo()
        inst = El(m.key, self.unique_name(ident(m.name) + "Inst"))
        inst.inst_of = m.mid
        inst.x, inst.y, inst.w, inst.h = m.x + 20, m.y + 20, m.w, m.h
        inst.anchor, inst.anchor_custom = m.anchor, m.anchor_custom
        inst.slot = json.loads(json.dumps(m.slot))
        inst.parent = m.parent
        lst = self.siblings(m)
        lst.insert(lst.index(m) + 1, inst)
        sync_instance(inst, m)
        self.select(inst, structural=True)

    def detach_instance(self):
        e = self.sel
        if e is None or not getattr(e, "inst_of", None):
            return
        self.push_undo()
        e.inst_of = None
        self.changed(structural=True, rebuild_props=True)

    def _sync_instances(self):
        masters = {getattr(m, "mid", None): m for m in walk(self.roots) if getattr(m, "is_master", False)}
        if not masters:
            return False
        did = False
        for inst in [x for x in walk(self.roots) if getattr(x, "inst_of", None)]:
            m = masters.get(inst.inst_of)
            if m is None or self.is_desc(inst, m):
                continue
            sig = (master_signature(m), inst.w, inst.h, inst.name)
            if self._isig.get(inst.guid) != sig:
                sync_instance(inst, m)
                self._isig[inst.guid] = sig
                did = True
        return did

    # ================================================================ v6: border tool
    def add_border(self):
        f = self.sel
        if f is None or f.spec.container != "free":
            messagebox.showinfo("Add border", "Select a Frame (or Panel) to put the border on.")
            return
        w = tk.Toplevel(self)
        w.title("Add border")
        w.transient(self)
        frm = ttk.Frame(w, padding=10)
        frm.pack(fill="both", expand=True)
        names = list(self.colors)
        lc = tk.StringVar(value=next((n for n in names if "line" in n.lower()), "White 9%"))
        cc = tk.StringVar(value=next((n for n in names if "amber" in n.lower() or "accent" in n.lower()), "Amber"))
        defaults = {"White 9%": [1, 1, 1, 0.09], "Amber": [226 / 255, 167 / 255, 80 / 255, 1], "(none)": None}
        ttk.Label(frm, text="Edge lines").grid(row=0, column=0, sticky="w")
        ttk.Combobox(frm, textvariable=lc, values=list(defaults) + names, state="readonly", width=20).grid(row=0, column=1)
        ttk.Label(frm, text="Corner brackets").grid(row=1, column=0, sticky="w")
        ttk.Combobox(frm, textvariable=cc, values=list(defaults) + names, state="readonly", width=20).grid(row=1, column=1)
        vals = {k: tk.StringVar(value=v) for k, v in (("lw", "1"), ("cl", "16"), ("ct", "2"))}
        for r_, (k, lbl) in enumerate((("lw", "Line width"), ("cl", "Bracket length"), ("ct", "Bracket thickness")), 2):
            ttk.Label(frm, text=lbl).grid(row=r_, column=0, sticky="w")
            ttk.Entry(frm, textvariable=vals[k], width=8).grid(row=r_, column=1, sticky="w")

        def col(n):
            return self.colors.get(n) or defaults.get(n)

        def go():
            try:
                lw, cl, ct = int(vals["lw"].get()), int(vals["cl"].get()), int(vals["ct"].get())
            except ValueError:
                return
            self.push_undo()
            b = make_border(f, col(lc.get()), col(cc.get()), lw, cl, ct, name=self.unique_name(ident(f.name) + "Border"))
            for x in walk(b.children):
                x.name = self.unique_name(x.name)
                if x.color and lc.get() in self.colors and x.name.find("Line") >= 0:
                    x.color_ref = lc.get()
                elif x.color and cc.get() in self.colors and x.name.find("Corner") >= 0:
                    x.color_ref = cc.get()
            f.children.append(b)
            w.destroy()
            self.select(b, structural=True)
        ttk.Button(frm, text="Add", command=go).grid(row=6, column=1, sticky="e", pady=(8, 0))

    # ================================================================ v5 helpers
    def _disp(self, v):
        t = str(v or "")
        if t.startswith("#") and t in self.strings:
            t = str(self.strings[t])
        if self.long_text.get() and t:
            t = t + " " + t[: max(4, int(len(t) * 0.5))]     # ~1.5x: German/Polish/Russian often run longer
        return t

    def _draw_preview_img(self, e, X0, Y0, X1, Y1):
        path = e.preview_img
        W, H = max(1, int(X1 - X0)), max(1, int(Y1 - Y0))
        key = (path, W, H)
        img = self._img_cache.get(key)
        if img is None:
            if not os.path.isfile(path):
                self.canvas.create_text((X0 + X1) / 2, (Y0 + Y1) / 2, text="preview image not found",
                                        fill="#e08080", font=("Segoe UI", 8, "italic"))
                return
            try:
                try:
                    from PIL import Image as _PILImage, ImageTk as _PILImageTk
                    im = _PILImage.open(path).convert("RGBA").resize((W, H))
                    img = _PILImageTk.PhotoImage(im)
                except ImportError:
                    src = tk.PhotoImage(file=path)       # PNG / GIF without Pillow
                    sw, sh = src.width(), src.height()
                    z = max(1, min(W // max(1, sw), H // max(1, sh)))
                    if z > 1:
                        src = src.zoom(z)
                        sw, sh = sw * z, sh * z
                    sub = max(1, -(-sw // W), -(-sh // H))
                    img = src.subsample(sub) if sub > 1 else src
            except Exception:
                self.canvas.create_text((X0 + X1) / 2, (Y0 + Y1) / 2, text="can't read image (use PNG)",
                                        fill="#e08080", font=("Segoe UI", 8, "italic"))
                return
            if len(self._img_cache) > 60:
                self._img_cache.clear()
            self._img_cache[key] = img
        self._img_refs.append(img)
        self.canvas.create_image((X0 + X1) / 2, (Y0 + Y1) / 2, image=img)

    def do_import_script(self):
        p = filedialog.askopenfilename(title="Import code-built script",
                                       filetypes=[("Enforce Script", "*.c"), ("All", "*.*")])
        if not p:
            return False
        with open(p, encoding="utf-8", errors="replace") as f:
            text = f.read()
        has_class = bool(re.search(r"\bclass\s+\w+", text))
        if has_class:
            res = self._ask_run_options(p, text)
            if res is None:
                return False
            if res != "static":
                roots, root_name, warn, runner = res
                return self._load_imported(roots, root_name, warn, p, ran=runner)
        try:
            roots, root_name, warn = import_script(text)
        except Exception as ex:
            messagebox.showerror("Import failed", str(ex))
            return False
        return self._load_imported(roots, root_name, warn, p)

    def _load_imported(self, roots, root_name, warn, p, ran=None):
        if not roots:
            messagebox.showerror("Import script", "The script didn't create any widgets.")
            return False
        self.push_undo()
        self.roots, self.root_name, self.single_root_slot = roots, root_name, None
        self.project_path = None
        self.title(f"Reforger UI Designer - from script {os.path.basename(p)}")
        self.select(None, structural=True)
        n = sum(1 for _ in walk(self.roots))
        msg = f"Rebuilt {n} widgets from {os.path.basename(p)}."
        if ran is not None:
            msg += (f"\n\nRan {ran.cname}.{getattr(ran, 'entry_used', '')}() with sample data: texts that come "
                    "from game data show as {name} and are marked Live. Widgets are grouped by the Draw... "
                    "method that made them.")
        if warn:
            uniq = list(dict.fromkeys(warn))
            msg += "\n\nNotes:\n- " + "\n- ".join(uniq[:12]) + (f"\n... and {len(uniq) - 12} more" if len(uniq) > 12 else "")
        msg += "\n\nCheck it on the canvas, then File > Export .layout."
        messagebox.showinfo("Import script", msg)
        return True

    @staticmethod
    def _parse_overrides(s_):
        out = {}
        for part in re.split(r"[,;\n]", s_ or ""):
            if "=" not in part:
                continue
            k, v = (x.strip() for x in part.split("=", 1))
            if not k:
                continue
            if v.lower() in ("true", "false"):
                out[k] = v.lower() == "true"
            elif re.fullmatch(r"-?\d+", v):
                out[k] = int(v)
            elif re.fullmatch(r"-?\d*\.\d+", v):
                out[k] = float(v)
            else:
                out[k] = v.strip('"')
        return out

    def _ask_run_options(self, path, text):
        """Dialog for running a script-built UI. Returns (roots, name, warn, runner), "static" or None."""
        try:
            probe = ScriptUIRunner(text)
        except Exception as ex:
            if messagebox.askyesno("Import script", f"Couldn't read the classes in this script ({ex}).\n\n"
                                                    "Read plain CreateWidget lines instead?"):
                return "static"
            return None
        w = tk.Toplevel(self)
        w.title("Run script-built UI")
        w.transient(self)
        w.grab_set()
        frm = ttk.Frame(w, padding=10)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, wraplength=460, justify="left", text=(
            "This script builds its UI in code. The designer can run the drawing code (its own helper methods, "
            "loops, colours and prefab layouts) with sample data and keep every widget it creates.")
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))
        cls_var = tk.StringVar(value=probe.cname)
        ttk.Label(frm, text="Class").grid(row=1, column=0, sticky="w")
        cls_cb = ttk.Combobox(frm, textvariable=cls_var, values=sorted(probe.classes), state="readonly", width=34)
        cls_cb.grid(row=1, column=1, columnspan=2, sticky="w", pady=2)
        ent_var = tk.StringVar()
        ttk.Label(frm, text="Start at method").grid(row=2, column=0, sticky="w")
        ent_cb = ttk.Combobox(frm, textvariable=ent_var, state="readonly", width=34)
        ent_cb.grid(row=2, column=1, columnspan=2, sticky="w", pady=2)

        def refresh_entries(*_):
            probe.cname = cls_var.get()
            vals = probe.entry_candidates()
            ent_cb["values"] = vals
            ent_var.set(vals[0] if vals else "")
        cls_cb.bind("<<ComboboxSelected>>", refresh_entries)
        refresh_entries()
        samp = tk.IntVar(value=4)
        ttk.Label(frm, text="Items per data list").grid(row=3, column=0, sticky="w")
        ttk.Spinbox(frm, from_=1, to=30, textvariable=samp, width=6).grid(row=3, column=1, sticky="w", pady=2)
        ttk.Label(frm, text="(sections, slots... the real data isn't available here)", foreground="#9aa1a9"
                  ).grid(row=3, column=2, sticky="w")
        ov = tk.StringVar()
        ttk.Label(frm, text="Set values").grid(row=4, column=0, sticky="w")
        ttk.Entry(frm, textvariable=ov, width=36).grid(row=4, column=1, columnspan=2, sticky="w", pady=2)
        ttk.Label(frm, foreground="#9aa1a9", wraplength=460, justify="left",
                  text="Optional, e.g.  m_iView=1, m_bAdmin=true  to draw another tab or state. Works for the "
                       "class's own fields and for data fields with that name.").grid(row=5, column=1, columnspan=2,
                                                                                      sticky="w")
        mod_root = find_mod_root(path)
        mod_var = tk.StringVar(value=mod_root or "")
        ttk.Label(frm, text="Mod folder").grid(row=6, column=0, sticky="w", pady=(6, 0))
        mf = ttk.Frame(frm)
        mf.grid(row=6, column=1, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Entry(mf, textvariable=mod_var, width=40).pack(side="left")
        ttk.Button(mf, text="...", width=3, command=lambda: mod_var.set(
            filedialog.askdirectory(title="Mod folder (with addon.gproj)") or mod_var.get())).pack(side="left")
        ttk.Label(frm, foreground="#9aa1a9", text="Used to find the .layout files the script creates and the menu's own layout."
                  ).grid(row=7, column=1, columnspan=2, sticky="w")
        result = {"v": None}

        def run_it():
            try:
                roots, name, warn, runner = run_script_ui(
                    text, path, cls_var.get(), ent_var.get() or None, samp.get(), self._parse_overrides(ov.get()),
                    mod_var.get() or None)
                runner.entry_used = ent_var.get()
                result["v"] = (roots, name, warn, runner)
            except Exception as ex:
                messagebox.showerror("Run failed", str(ex), parent=w)
                return
            w.destroy()

        bar = ttk.Frame(frm)
        bar.grid(row=8, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(bar, text="Read plain CreateWidget lines only",
                   command=lambda: (result.update(v="static"), w.destroy())).pack(side="left", padx=4)
        ttk.Button(bar, text="Cancel", command=w.destroy).pack(side="left", padx=4)
        ttk.Button(bar, text="Run", command=run_it).pack(side="left")
        self.wait_window(w)
        return result["v"]

    def do_convert_script(self):
        if self.roots and not messagebox.askyesno(
                "Convert Script to .layout",
                "This rebuilds the script's widgets on the canvas (replacing the current layout; Ctrl+Z undoes it)\n"
                "and then saves them as a .layout. Continue?"):
            return
        if self.do_import_script():
            self.do_export_layout()

    def do_convert_layout(self):
        if self.roots and not messagebox.askyesno(
                "Convert .layout to Script",
                "This imports the .layout onto the canvas (replacing the current layout; Ctrl+Z undoes it)\n"
                "and then writes a code-built script for it. Continue?"):
            return
        before = self.roots
        self.do_import_layout()
        if self.roots is before or not self.roots:
            return
        self.do_export_code_built()

    def load_example(self):
        if self.roots and not messagebox.askyesno("Example", "Replace the current layout with the example?"):
            return
        roots, root_name, single, _ = import_layout(EXAMPLE_LAYOUT)
        self._start_dismissed = True
        self.push_undo()
        self.roots, self.root_name, self.single_root_slot = roots, root_name, single
        self.project_path = None
        self.title("Reforger UI Designer - example: ExampleSettingsMenu.layout")
        self.select(None, structural=True)
        messagebox.showinfo("Example layout", (
            "Loaded ExampleSettingsMenu.layout (the same file as Help > Save Example .layout File).\n\n"
            "Things to try:\n"
            "- Click widgets: Window is anchored Center, Buttons and VersionText Bottom Right.\n"
            "- View > Preview Screen Shape > 21:9 to see the anchors at work.\n"
            "- Tools > Check Layout (F7): the texts aren't localised yet.\n"
            "- Tools > Localise Texts, then File > Export String Table (CSV).\n"
            "- Give ApplyButton a Tooltip and the Window an Open animation (Fade in).\n"
            "- File > Export Menu Scripts to get the menu class for it."))

    def save_example(self):
        p = filedialog.asksaveasfilename(defaultextension=".layout", initialfile="ExampleSettingsMenu.layout",
                                         filetypes=[("Enfusion layout", "*.layout")])
        if not p:
            return
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(EXAMPLE_LAYOUT)
        messagebox.showinfo("Saved", f"Saved {p}\n\nOpen it with File > Import .layout, or copy it to your addon's "
                                     "UI/layouts/ and open it in Workbench.")

    def set_screen(self):
        self.screen_w = int(self.screen_var.get())
        self.fit()

    # ---------------------------------------------------------------- import
    def do_import_layout(self):
        p = filedialog.askopenfilename(title="Import .layout", filetypes=[("Enfusion layout", "*.layout"), ("All", "*.*")])
        if not p:
            return
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                roots, root_name, single, warn = import_layout(f.read())
        except Exception as ex:
            messagebox.showerror("Import failed", str(ex))
            return
        self.push_undo()
        self.roots, self.root_name, self.single_root_slot = roots, root_name, single
        self.project_path = None
        self._last_layout = p
        self.title(f"Reforger UI Designer - imported {os.path.basename(p)}")
        self._start_dismissed = True
        self.select(None, structural=True)
        n = sum(1 for _ in walk(self.roots))
        msg = f"Imported {n} widgets from {os.path.basename(p)}."
        if warn:
            uniq = list(dict.fromkeys(warn))
            msg += "\n\nNotes:\n- " + "\n- ".join(uniq[:15]) + (f"\n... and {len(uniq) - 15} more" if len(uniq) > 15 else "")
        msg += ("\n\nSettings the designer doesn't edit are kept and written back out on export."
                "\nSave it as a project (Ctrl+S) to keep working on it.")
        messagebox.showinfo("Import .layout", msg)

    # ---------------------------------------------------------------- reusable widget
    def do_export_reusable(self):
        e = self.sel
        if e is None:
            messagebox.showinfo("Reusable widget", "Select the widget (usually a container) to turn into a reusable widget.")
            return
        name = simpledialog.askstring("Export Reusable Widget",
                                      "Name with your mod prefix (e.g. DMN_PlayerCard).\n"
                                      "Writes <name>.layout (root = the selected widget) and <name>Component.c.",
                                      initialvalue="TAG_" + ident(e.name), parent=self)
        if not name:
            return
        name = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in name.strip())
        folder = filedialog.askdirectory(title="Folder for the files")
        if not folder:
            return
        restore = self._export_prepare()
        try:
            lay, comp = reusable_widget_files(e, name)
        finally:
            restore()
        self._write_files(folder, {f"{name}.layout": lay, f"{name}Component.c": comp},
                          f"Put {name}.layout in UI/layouts/ and {name}Component.c in Scripts/Game/UI/.\n"
                          f"Create copies from script with CreateWidgets(), or drag the .layout into another layout\n"
                          f"in Workbench to use it as a prefab.")

    # ---------------------------------------------------------------- strings
    def do_export_strings(self):
        if not self.strings:
            messagebox.showinfo("String table", "No localised texts yet. Use Tools > Localise Texts... first.")
            return
        p = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                         initialfile=(self.loc_prefix or "strings") + "_strings.csv")
        if not p:
            return
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(string_table_csv(self.strings))
        messagebox.showinfo("Exported", f"Saved {p}\n\nImport it into a string table in Workbench's Localization Editor "
                                        "(see Help > Guide: Polish & tools > Localisation).")

    def do_localise(self):
        prefix = simpledialog.askstring(
            "Localise Texts",
            "Prefix for the string IDs (e.g. your mod tag DMN_SETTINGS).\n"
            "Every text that isn't already a #key becomes #PREFIX_WidgetName and its\n"
            "English text is stored in the project's string table.",
            initialvalue=self.loc_prefix or (self.root_name.upper() if self.root_name != "Root" else "TAG_UI"), parent=self)
        if not prefix:
            return
        prefix = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in prefix.strip()).strip("_") or "TAG"
        self.push_undo()
        self.loc_prefix = prefix
        done = 0
        for e in walk(self.roots):
            for k in TEXT_PROP_KEYS:
                v = e.props.get(k)
                if not isinstance(v, str) or not v.strip() or v.startswith("#"):
                    continue
                suffix = "" if k in ("Text", "m_sText") else "_" + ("Label" if k == "m_sLabel" else "Placeholder")
                key = base = f"#{prefix}_{ident(e.name)}{suffix}"
                i = 2
                while key in self.strings and self.strings[key] != v:
                    key = f"{base}{i}"
                    i += 1
                self.strings[key] = v
                e.props[k] = key
                done += 1
        self.changed(structural=True, rebuild_props=True)
        messagebox.showinfo("Localise Texts", f"Replaced {done} text(s) with #keys ({len(self.strings)} in the table).\n\n"
                                              "The canvas still shows the English text. Export the table with\n"
                                              "File > Export String Table (CSV).")

    # ---------------------------------------------------------------- checker
    def open_checker(self):
        if self.check_win is not None and self.check_win.winfo_exists():
            self.check_win.lift()
            self._fill_checker()
            return
        w = self.check_win = tk.Toplevel(self)
        w.title("Check Layout")
        w.geometry("820x380")
        top = ttk.Frame(w, padding=4)
        top.pack(fill="x")
        self.check_lbl = ttk.Label(top, text="")
        self.check_lbl.pack(side="left")
        ttk.Button(top, text="Re-check", command=self._fill_checker).pack(side="right")
        tv = self.check_tv = ttk.Treeview(w, columns=("lvl", "w", "msg"), show="headings")
        for col, txt, wd in (("lvl", "Level", 70), ("w", "Widget", 150), ("msg", "Problem", 580)):
            tv.heading(col, text=txt)
            tv.column(col, width=wd, stretch=(col == "msg"))
        tv.tag_configure("error", foreground="#b00000")
        tv.tag_configure("warn", foreground="#a06000")
        tv.tag_configure("info", foreground="#305080")
        tv.pack(fill="both", expand=True)
        tv.bind("<Double-1>", self._checker_pick)
        ttk.Label(w, text="Double-click a row to select that widget.", foreground="#9aa1a9").pack(anchor="w", padx=4)
        self._fill_checker()

    def _fill_checker(self):
        tv = self.check_tv
        tv.delete(*tv.get_children())
        self._check_map = {}
        issues = check_layout(self.roots, self.strings, self.colors)
        order = {"error": 0, "warning": 1, "info": 2}
        issues = sorted(issues, key=lambda x: order.get(x[0].lower(), 3))
        for i, (lvl, e, msg) in enumerate(issues):
            iid = f"i{i}"
            tag = {"warning": "warn"}.get(lvl.lower(), lvl.lower())
            tv.insert("", "end", iid=iid, values=(lvl.upper(), e.name if e else "-", msg), tags=(tag,))
            self._check_map[iid] = e
        n = {k: sum(1 for x in issues if x[0].lower() == k) for k in ("error", "warning", "info")}
        self.check_lbl.config(text=(f"{n['error']} error(s), {n['warning']} warning(s), {n['info']} note(s)"
                                    if issues else "No problems found."))

    def _checker_pick(self, _=None):
        sel = self.check_tv.selection()
        if sel:
            e = self._check_map.get(sel[0])
            if e is not None and any(x is e for x in walk(self.roots)):
                self.select(e)

    # ---------------------------------------------------------------- dialogs editor
    def open_dialogs_editor(self):
        w = tk.Toplevel(self)
        w.title("Configurable Dialogs (popups)")
        w.geometry("760x440")
        ttk.Label(w, text="Confirm/cancel popups built from a .conf (SCR_ConfigurableDialogUi). No layout needed.",
                  padding=4).pack(anchor="w")
        body = ttk.Frame(w, padding=4)
        body.pack(fill="both", expand=True)
        lb = tk.Listbox(body, width=24, exportselection=False)
        lb.pack(side="left", fill="y")
        form = ttk.Frame(body, padding=(8, 0))
        form.pack(side="left", fill="both", expand=True)
        fields = [("tag", "Tag (ID used in script)"), ("title", "Title"), ("confirm", "Confirm button label"),
                  ("cancel_label", "Cancel button label")]
        vars_ = {}
        for r, (k, lbl) in enumerate(fields):
            ttk.Label(form, text=lbl).grid(row=r, column=0, sticky="w", pady=2)
            vars_[k] = tk.StringVar()
            ttk.Entry(form, textvariable=vars_[k], width=44).grid(row=r, column=1, sticky="ew", pady=2)
        cancel_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(form, text="Has a Cancel button", variable=cancel_var).grid(row=len(fields), column=1, sticky="w")
        ttk.Label(form, text="Message").grid(row=len(fields) + 1, column=0, sticky="nw", pady=2)
        msg = tk.Text(form, height=6, width=44, wrap="word")
        msg.grid(row=len(fields) + 1, column=1, sticky="nsew", pady=2)
        form.columnconfigure(1, weight=1)
        form.rowconfigure(len(fields) + 1, weight=1)
        ttk.Label(form, foreground="#9aa1a9", wraplength=340, justify="left",
                  text="Labels can be #string keys. Leave the button labels empty for the game's own "
                       "Confirm / Cancel texts.").grid(row=len(fields) + 2, column=1, sticky="w")
        cur = {"i": None}

        def refresh_list():
            lb.delete(0, "end")
            for d in self.dialogs:
                lb.insert("end", d.get("tag") or "?")

        def save_cur():
            i = cur["i"]
            if i is None or i >= len(self.dialogs):
                return
            d = self.dialogs[i]
            for k in vars_:
                d[k] = vars_[k].get().strip()
            d["tag"] = ident(d["tag"] or f"DIALOG_{i + 1}")
            d["cancel"] = bool(cancel_var.get())
            d["message"] = msg.get("1.0", "end").strip()
            lb.delete(i)
            lb.insert(i, d["tag"])

        def load(i):
            cur["i"] = i
            d = self.dialogs[i]
            for k in vars_:
                vars_[k].set(d.get(k, ""))
            cancel_var.set(d.get("cancel", True))
            msg.delete("1.0", "end")
            msg.insert("1.0", d.get("message", ""))

        def on_pick(_=None):
            save_cur()
            sel = lb.curselection()
            if sel:
                load(sel[0])

        def add():
            save_cur()
            self.push_undo()
            n = len(self.dialogs) + 1
            self.dialogs.append({"tag": f"CONFIRM_{n}", "title": "Are you sure?", "message": "This can't be undone.",
                                 "confirm": "", "cancel": True, "cancel_label": ""})
            refresh_list()
            lb.selection_clear(0, "end")
            lb.selection_set("end")
            load(len(self.dialogs) - 1)

        def remove():
            i = cur["i"]
            if i is None or i >= len(self.dialogs):
                return
            self.push_undo()
            del self.dialogs[i]
            cur["i"] = None
            refresh_list()
            for v in vars_.values():
                v.set("")
            msg.delete("1.0", "end")

        def export():
            save_cur()
            if not self.dialogs:
                messagebox.showinfo("Dialogs", "Add a dialog first.", parent=w)
                return
            base, folder = self._ask_base("Export Dialogs")
            if not base:
                return
            conf, cls = dialogs_files(base, self.dialogs)
            self._write_files(folder, {f"{base}_Dialogs.conf": conf, f"{base}Dialogs.c": cls},
                              f"Put {base}_Dialogs.conf in Configs/UI/Dialogs/ and {base}Dialogs.c in Scripts/Game/UI/.\n"
                              f"Then set PRESETS in {base}Dialogs.c to the .conf's resource name\n"
                              f"(right-click it in Workbench > Copy Resource Name).")

        lb.bind("<<ListboxSelect>>", on_pick)
        bar = ttk.Frame(w, padding=4)
        bar.pack(fill="x")
        ttk.Button(bar, text="Add", command=add).pack(side="left")
        ttk.Button(bar, text="Remove", command=remove).pack(side="left", padx=4)
        ttk.Button(bar, text="Export .conf + script...", command=export).pack(side="right")
        ttk.Button(bar, text="Guide", command=lambda: (self.open_guide(), self.guide_win.goto("Configurable dialogs"))
                   ).pack(side="right", padx=4)
        w.protocol("WM_DELETE_WINDOW", lambda: (save_cur(), w.destroy()))
        refresh_list()
        if self.dialogs:
            lb.selection_set(0)
            load(0)

    def _set_anchor(self, e, v):
        prev = anchor_of(e)
        e.anchor = v
        if v == "Custom" and not e.anchor_custom:
            e.anchor_custom = list(prev)

    def _parse_anchor4(self, sv):
        nums = [float(x) for x in sv.replace(",", " ").split()]
        if len(nums) != 4:
            raise ValueError
        return [max(0.0, min(1.0, n)) for n in nums]

    def _browse_img(self, e):
        p = filedialog.askopenfilename(title="Preview image (PNG)", filetypes=[("Images", "*.png *.gif"), ("All", "*.*")])
        if p:
            self._commit(lambda v: setattr(e, "preview_img", v), p)
            self.build_props()

    # ---- property helpers
    def _next(self):
        self._row += 1
        return self._row

    def _section(self, text):
        f = self.propsf.inner
        ttk.Separator(f).grid(row=self._next(), column=0, columnspan=3, sticky="ew", pady=(10, 2))
        ttk.Label(f, text=text, font=("Segoe UI", 9, "bold")).grid(row=self._next(), column=0, columnspan=3, sticky="w")

    def _label(self, label, text):
        r = self._next()
        ttk.Label(self.propsf.inner, text=label).grid(row=r, column=0, sticky="nw", pady=1)
        ttk.Label(self.propsf.inner, text=text, foreground="#9aa1a9").grid(row=r, column=1, columnspan=2, sticky="w")

    def _tip(self, widget, tip):
        if tip:
            widget.bind("<Enter>", lambda e: self.status.config(text="  " + tip))

    def _commit(self, setter, value, getter=None):
        if getter is not None:
            try:
                if getter() == value:
                    return
            except Exception:
                pass
        self.push_undo()
        setter(value)
        self.changed()

    def _entry(self, label, getter, setter, parse, live=None, tip=""):
        r = self._next()
        f = self.propsf.inner
        lw = ttk.Label(f, text=label)
        lw.grid(row=r, column=0, sticky="w", pady=1)
        v = tk.StringVar(value=str(getter()))
        ent = ttk.Entry(f, textvariable=v, width=22)
        ent.grid(row=r, column=1, columnspan=2, sticky="ew", pady=1)
        f.columnconfigure(1, weight=1)
        self._tip(lw, tip)
        self._tip(ent, tip)

        def commit(_=None):
            try:
                val = parse(v.get())
            except (ValueError, TypeError):
                v.set(str(getter()))
                return
            self._commit(setter, val, getter)
        ent.bind("<Return>", commit)
        ent.bind("<FocusOut>", commit)
        if live:
            self.live[live] = (v, getter)
        return v

    def _check(self, label, getter, setter, tip=""):
        r = self._next()
        v = tk.BooleanVar(value=bool(getter()))
        cb = ttk.Checkbutton(self.propsf.inner, text=label, variable=v,
                             command=lambda: self._commit(setter, bool(v.get())))
        cb.grid(row=r, column=0, columnspan=3, sticky="w", pady=1)
        self._tip(cb, tip)

    def _combo(self, label, values, getter, setter, tip="", raw=False):
        r = self._next()
        f = self.propsf.inner
        lw = ttk.Label(f, text=label)
        lw.grid(row=r, column=0, sticky="w", pady=1)
        v = tk.StringVar(value=getter())
        cb = ttk.Combobox(f, textvariable=v, values=values, state="readonly", width=20)
        cb.grid(row=r, column=1, columnspan=2, sticky="ew", pady=1)
        cb.bind("<<ComboboxSelected>>", lambda _: setter(v.get()) if raw else self._commit(setter, v.get(), getter))
        self._tip(lw, tip)
        self._tip(cb, tip)

    def _color(self, label, getter, setter, allow_none=False):
        r = self._next()
        f = self.propsf.inner
        ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", pady=1)
        cur = getter()
        btn = tk.Button(f, text="  " if cur else "inherit", width=10, relief="groove",
                        bg=rgba_hex(cur) if cur else "#e0e0e0")
        btn.grid(row=r, column=1, sticky="w", pady=1)

        def pick():
            c0 = getter()
            res = colorchooser.askcolor(color=rgba_hex(c0) if c0 else "#ffffff", title=label)
            if res and res[0]:
                rr, gg, bb = res[0]
                alpha = c0[3] if c0 else 1
                self._commit(setter, [round(rr / 255, 4), round(gg / 255, 4), round(bb / 255, 4), alpha])
                self.build_props()
        btn.config(command=pick)
        if allow_none:
            ttk.Button(f, text="✕", width=3, command=lambda: (self._commit(setter, None), self.build_props())
                       ).grid(row=r, column=2, sticky="w")
        if cur:
            r2 = self._next()
            ttk.Label(f, text="   alpha").grid(row=r2, column=0, sticky="w")
            av = tk.StringVar(value=fmt(cur[3]))
            ent = ttk.Entry(f, textvariable=av, width=8)
            ent.grid(row=r2, column=1, sticky="w")

            def ca(_=None):
                try:
                    a = max(0.0, min(1.0, float(av.get())))
                except ValueError:
                    return
                c0 = getter()
                if c0 and c0[3] != a:
                    self._commit(setter, list(c0[:3]) + [a])
            ent.bind("<Return>", ca)
            ent.bind("<FocusOut>", ca)

    @staticmethod
    def _parse_pad(s):
        parts = [float(x) for x in s.replace(",", " ").split()]
        if len(parts) == 1:
            parts *= 4
        elif len(parts) == 2:
            parts = parts * 2
        if len(parts) != 4:
            raise ValueError
        return parts

    @staticmethod
    def _nullable(conv, fallback):
        def parse(s):
            s = s.strip()
            if not s:
                return fallback
            return conv(float(s))
        return parse

    def update_live_fields(self):
        for k, (var, getter) in self.live.items():
            try:
                var.set(str(getter()))
            except tk.TclError:
                pass

    def _set_root_name(self, v):
        self.root_name = clean_str(v).strip() or "Root"

    def _set_parent(self, e):
        def setter(name):
            target = None if name == "(Root)" else next((x for x in walk(self.roots) if x.name == name), None)
            if target is not e.parent:
                self.after_idle(lambda: self.reparent(e, target))
        return setter

    # ================================================================ files
    def new_project(self):
        if self.roots and not messagebox.askyesno("New", "Discard the current layout?"):
            return
        self.push_undo()
        self.roots, self.project_path, self.root_name = [], None, "Root"
        self._apply_extra({})
        self._start_dismissed = False
        if self.mode == "preview":
            self.mode = "edit"
            self._update_mode_buttons()
        self.title(f"{APP_NAME} {APP_VERSION}")
        self.select(None, structural=True)

    def save_project(self, save_as=False):
        if save_as or not self.project_path:
            p = filedialog.asksaveasfilename(defaultextension=".rui.json",
                                             filetypes=[("UI Designer project", "*.rui.json"), ("JSON", "*.json")])
            if not p:
                return
            self.project_path = p
        with open(self.project_path, "w", encoding="utf-8") as f:
            json.dump(project_to_json(self.roots, self.root_name, self.live_ms, extra=self._extra()), f, indent=1)
        self.title(f"Reforger UI Designer - {self.project_path}")

    def open_project(self):
        p = filedialog.askopenfilename(filetypes=[("UI Designer project", "*.rui.json *.json")])
        if not p:
            return
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
                self.roots, self.root_name = project_from_json(data)
                self.live_ms = int(data.get("live_ms", 250))
                self._apply_extra(data.get("extra"))
        except Exception as ex:
            messagebox.showerror("Open failed", str(ex))
            return
        self.project_path = p
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.title(f"Reforger UI Designer - {p}")
        self.select(None, structural=True)

    def do_export_layout(self):
        p = filedialog.asksaveasfilename(defaultextension=".layout", filetypes=[("Enfusion layout", "*.layout")])
        if not p:
            return
        restore = self._export_prepare()
        try:
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(export_layout(self.roots, self.root_name, self.single_root_slot))
            self._last_layout = p
            stem = os.path.splitext(os.path.basename(p))[0]
            extra = []
            for c in list_containers(self.roots):
                rp = os.path.join(os.path.dirname(p), row_layout_name(stem, c))
                with open(rp, "w", encoding="utf-8", newline="\n") as f:
                    f.write(export_row_layout(c))
                extra.append(os.path.basename(rp))
        finally:
            restore()
        note = ("\n\nRow layouts for dynamic lists:\n  " + "\n  ".join(extra)) if extra else ""
        messagebox.showinfo("Exported", f"Saved {p}{note}\n\nPut them in your addon (e.g. UI/layouts/) and open them in "
                                        "Workbench's Layout Editor to check them.")

    def do_export_script(self):
        p = filedialog.asksaveasfilename(defaultextension=".c", filetypes=[("Enforce Script", "*.c")])
        if not p:
            return
        cls = ident(os.path.splitext(os.path.basename(p))[0])
        lay = getattr(self, "_last_layout", None)
        lay_path = "UI/layouts/" + os.path.basename(lay) if lay else "UI/layouts/MyMenu.layout"
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(export_script(self.roots, cls, lay_path))
        messagebox.showinfo("Exported", f"Saved {p}")

    def _copy(self, text):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status.config(text="  Code copied to the clipboard")

    def open_guide(self, for_selection=False):
        if self.guide_win is None or not self.guide_win.winfo_exists():
            self.guide_win = GuideWindow(self)
        else:
            self.guide_win.deiconify()
            self.guide_win.lift()
        if for_selection and self.sel is not None:
            e = self.sel
            if is_list(e) or in_template(e):
                self.guide_win.goto("Dynamic lists (row templates)")
            elif e.key == "Canvas":
                self.guide_win.goto("Canvas drawing")
            elif getattr(e, "live", False):
                self.guide_win.goto("Live values")
            else:
                self.guide_win.goto(GUIDE_SECTION.get(e.key, ""))

    def do_export_menu_scripts(self):
        lay = getattr(self, "_last_layout", None)
        default = ident(os.path.splitext(os.path.basename(lay))[0]) if lay else "TAG_MyMenu"
        base = simpledialog.askstring("Export Menu Scripts",
                                      "Menu name with your mod prefix (e.g. DMN_SettingsMenu).\n"
                                      "Files: <name>Widgets.c, <name>UI.c, <name>Preset.c, <name>_SETUP.txt",
                                      initialvalue=default, parent=self)
        if not base:
            return
        base = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in base.strip())
        folder = filedialog.askdirectory(title="Folder for the script files (e.g. your mod's Scripts/Game/UI)")
        if not folder:
            return
        layout_name = os.path.basename(lay) if lay else base + ".layout"
        stem = os.path.splitext(layout_name)[0]
        files = {
            f"{base}Widgets.c": export_script(self.roots, base + "Widgets", "UI/layouts/" + layout_name)
                                + export_row_classes(self.roots, base, stem),
            f"{base}UI.c": export_menu_class(self.roots, base, stem, self.live_ms,
                                             dict(self._opts(), pages=bool(pages_of(self.roots)))),
            f"{base}Preset.c": export_menu_preset(base),
            f"{base}_SETUP.txt": export_setup_note(base, layout_name),
        }
        if self.hotkey:
            conf, comp = hotkey_files(base, self.hotkey, self.hotkey_pad)
            files[f"{base}Hotkey.c"] = comp
            files[f"{base}_INPUT.txt"] = conf
        files.update(self._v6_files(base))
        for name, text in files.items():
            with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        messagebox.showinfo("Exported", "Wrote:\n  " + "\n  ".join(files) +
                            f"\n\nLast step: add a chimeraMenus.conf entry\n  Name = {base}\n  Layout = {layout_name}"
                            f"\n  Class = {base}UI\n(see {base}_SETUP.txt)" +
                            (f"\n\nHotkey: add {base}HotkeyComponent to your player prefab and the action in "
                             f"{base}_INPUT.txt to chimeraInputCommon.conf." if self.hotkey else ""))

    def _v6_files(self, base):
        out = {}
        pg = pages_script(self.roots, base)
        if pg:
            out[f"{base}Pages.c"] = pg
        st = states_script(self.roots, base)
        if st:
            out[f"{base}States.c"] = st
        co = colors_script(self.colors, base)
        if co:
            out[f"{base}Colors.c"] = co
        return out

    def _ask_base(self, title, default_suffix=""):
        lay = getattr(self, "_last_layout", None)
        default = (ident(os.path.splitext(os.path.basename(lay))[0]) if lay else "TAG_My") + default_suffix
        base = simpledialog.askstring(title, "Name with your mod prefix (e.g. DMN_AmmoHud):",
                                      initialvalue=default, parent=self)
        if not base:
            return None, None
        base = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in base.strip())
        folder = filedialog.askdirectory(title="Folder for the script files (e.g. your mod's Scripts/Game/UI)")
        return (base, folder) if folder else (None, None)

    def _write_files(self, folder, files, msg):
        for name, text in files.items():
            with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(text)
        messagebox.showinfo("Exported", "Wrote:\n  " + "\n  ".join(files) + "\n\n" + msg)

    def do_export_hud_scripts(self):
        base, folder = self._ask_base("Export HUD Scripts")
        if not base:
            return
        lay = getattr(self, "_last_layout", None)
        layout_name = os.path.basename(lay) if lay else base + ".layout"
        stem = os.path.splitext(layout_name)[0]
        files = {
            f"{base}Widgets.c": export_script(self.roots, base + "Widgets", "UI/layouts/" + layout_name)
                                + export_row_classes(self.roots, base, stem),
            f"{base}Hud.c": export_hud_class(self.roots, base, stem, self.live_ms, self._opts()),
            f"{base}_HUD_SETUP.txt": hud_setup_note(base, layout_name, self.hud_layer),
        }
        files.update({k: v for k, v in self._v6_files(base).items() if not k.endswith("Pages.c")})
        self._write_files(folder, files, "Register it: open your player character prefab > SCR_BaseHUDComponent >\n"
                                         f"InfoDisplays > + > {base}Hud, and set Layout Path to {layout_name}"
                                         + (f" and Layer to {self.hud_layer}" if self.hud_layer else "") +
                                         f".\n(see {base}_HUD_SETUP.txt)")

    def do_export_code_built(self):
        base, folder = self._ask_base("Export Code-built UI")
        if not base:
            return
        restore = self._export_prepare()
        try:
            files = {f"{base}Built.c": export_code_built(self.roots, base, self.root_name)}
        finally:
            restore()
        self._write_files(folder, files, f"Use it from a menu or HUD:\n  {base}Built ui = new {base}Built();\n"
                                         "  ui.Build(GetRootWidget());   // or m_wRoot in a HUD\n"
                                         "Styled widgets are still created from their Widget Library prefabs.")

    def _open_url(self, url):
        if "OWNER/REPO" in url:
            messagebox.showinfo(APP_NAME, "This copy doesn't have a project page set yet.")
            return
        try:
            webbrowser.open(url)
        except Exception:
            messagebox.showinfo(APP_NAME, url)

    def show_about(self):
        w = tk.Toplevel(self)
        w.title(f"About {APP_NAME}")
        w.transient(self)
        w.resizable(False, False)
        frm = ttk.Frame(w, padding=16)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=APP_NAME, font=("Segoe UI", 14, "bold")).pack(anchor="w")
        ttk.Label(frm, text=f"Version {APP_VERSION}").pack(anchor="w")
        ttk.Label(frm, wraplength=380, justify="left", text=(
            "A visual designer for Arma Reforger / Enfusion user interfaces: build menus and HUDs on a canvas, "
            "export .layout files and the Enforce Script that goes with them.\n\n"
            "Community tool. Not made or endorsed by Bohemia Interactive. Arma Reforger and Enfusion are "
            "trademarks of Bohemia Interactive a.s.\n\n"
            "Preview fonts: Roboto and Roboto Condensed, SIL Open Font License 1.1, "
            "Copyright 2011 The Roboto Project Authors.\n\n"
            "Free and open source under the MIT licence. Python " + ".".join(map(str, __import__("sys").version_info[:3]))
            + ", Tk " + str(self.tk.call("info", "patchlevel")))).pack(anchor="w", pady=(8, 8))
        bar = ttk.Frame(frm)
        bar.pack(anchor="w")
        if "OWNER/REPO" not in PROJECT_URL:
            ttk.Button(bar, text="Project page", command=lambda: self._open_url(PROJECT_URL)).pack(side="left")
            ttk.Button(bar, text="Report a bug", command=lambda: self._open_url(ISSUES_URL)).pack(side="left", padx=4)
        ttk.Button(bar, text="Close", command=w.destroy).pack(side="left")

    def show_help(self):
        messagebox.showinfo("Quick Guide", (
            "ADD: double-click a widget in the palette. It goes inside the selected container, "
            "or next to the selected widget.\n\n"
            "MOVE/RESIZE: drag widgets whose parent is the Root, a Frame or a Panel. Drag the orange corner to resize. "
            "Widgets inside layouts are arranged automatically: use Padding, Align and Size Mode.\n\n"
            "NEST: change 'Parent' in Properties to move a widget into a container.\n\n"
            "ORDER: PgUp/PgDn or the arrows under the hierarchy. Later siblings draw on top "
            "and come later in vertical/horizontal layouts.\n\n"
            "UNDO: Ctrl+Z / Ctrl+Y.\n\n"
            "LAYOUT VS SCRIPT: see Help > Guide: Ways to build UI for when to use a .layout, "
            "a code-built UI, or a layout with live values / dynamic lists.\n\n"
            "SCRIPT HELP: the 'Script for this widget' box in Properties shows ready-to-copy code. "
            "F1 opens the Widget & Scripting Guide at the selected widget.\n\n"
            "LIVE VALUES: tick 'Live value' on widgets that change (ammo, health, timers). They get an update "
            "line in Refresh(), which runs every 'Live refresh (ms)' (click empty canvas to change it).\n\n"
            "DYNAMIC LISTS: tick 'Dynamic list' on a layout container and design ONE row inside it. "
            "It exports as a row .layout plus Add<List>Row() / Clear<List>Rows() code.\n\n"
            "CANVAS: add a Canvas to draw lines, shapes and text from script (Draw<Name>() is generated).\n\n"
            "EXPORT (File menu):\n"
            "  Export .layout: the layout, plus row layouts for dynamic lists\n"
            "  Export Menu Scripts: menu class + menu ID + helper + setup note\n"
            "  Export HUD Scripts: on-screen HUD display (no mouse) + helper\n"
            "  Export Code-built UI: builds everything in script, no .layout\n"
            "  Export Enforce Script helper: just the widget finder class\n"
            "  Import .layout / Import Code-built Script / Reusable Widget / Configurable Dialogs / String Table\n"
            "  Insert .layout into Selected (editable copy or linked prefab)\n"
            "  Tools > Convert .layout Menu to Script, and Convert Script to .layout (both directions)\n\n"
            "VIEW: F5 = interactive preview (hover, click tabs, toggle, drag sliders; Esc to edit). Ctrl+wheel zooms, middle-drag or Space+drag pans, Ctrl+0 fits, Ctrl+1 = 100%. Drag any edge or corner handle to resize.\n\n"
            "EDIT: Ctrl+C / Ctrl+X / Ctrl+V copy, cut and paste a widget with everything inside it; paste goes into the selected container.\n\n"
            "BIG SCREENS: + Page (bar above the canvas) for tabs; Tools > Colours & Text Styles; States (looks) in "
            "Properties; Sample data on dynamic lists; Shift+click to select several + Arrange menu; snapping guides "
            "while dragging (Alt skips); Ctrl+L lock / Ctrl+H hide in editor; View > Backdrop Image; Tools > Add Border; "
            "Edit > Make Master / New Instance. See Help > Guide: Building big screens.\n\n"
            "POLISH: Tools > Check Layout (F7), Tools > Localise Texts, View > Preview Screen Shape and "
            "Long Text Preview. Per widget: Open animation, Tooltip, Preview image. Project settings "
            "(click empty canvas): animation speed, fade on close, open-menu key, HUD layer. "
            "See Help > Guide: Polish & tools.\n\n"
            "EXAMPLE: Help > Load Example Layout opens a ready-made settings menu to try all of this on."))


# ----------------------------------------------------------------------------
# Embedded fonts: Roboto and Roboto Condensed (SIL Open Font License 1.1, Copyright 2011 The Roboto
# Project Authors, https://github.com/googlefonts/roboto-classic). Latin subset, used for the canvas preview.
# ----------------------------------------------------------------------------
_FONT_B64 = {
    "Roboto-Regular": (
        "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"
        "FSUVWxVnFXgViRWaFd4WEhYqFncWohbzF3YXyxf4GEAYhxjUGPYZBBkmGUIZVxmFGcYaGBqNGqwayxrgGvUbDxslG04bchubG7IbuhvCG88b3BvvHAUc"
        "HBwyHEgcVBxgHIYcmxy3HM8c2xzrHQEdoB27HdQd5B4oHk8eXB59Hp4exB7ZHwMfMh97H8kf9iAIIFAgbCCCIIIgiiDCIPohLSFIIXUhgSGNIZkhpSGx"
        "Ib0hySHVIeEh7SH5IgUiESIdIikiNSJBIk0iWSJlInEifSKJIpUioSKtIrkixSLQItsi5yLzIv8jCyMXIyIjLiM5I0QjUCNcI2cjcyN/I4ojlSOhI60j"
        "uSPEI9Aj3CPnI/Mj/iQKJBYkVyTJJNUk4STtJPglBCUQJRwlJyUzJT8lSyVWJWIlbiV6JYYlxiYhJi0mOCZEJk8mWyZmJnImfiaKJpYmoiauJromxibS"
        "Jt4m6ib2JwEnDCcYJyQnMCc8J0gnVCdgJ2wneCeEJ5AnnCeoJ7QnwCfMJ9gn5CfwJ/woBygTKB8oKig2KEIoTihaKGYocih+KIooliihKK0ouSjFKNAo"
        "3CjoKPQo/ykLKRcpIykvKTspRilSKV0paSl1KYEpjSmZKaUp5yoyKj4qSipWKmEqbSp5KoUqkSqdKqkqtCq8KsQqzCroKvUrJwABAAAAAwPXGvw6xl8P"
        "PPUAGwgAAAAAAMTwES4AAAAA5zB78Poa/dUJMQhzAAAACQACAAAAAAAAA4wAZAH8AAACEAChApAAiQTtAHcEfwBuBdwAaQT6AGYBZgBoAr0AhgLJACcD"
        "cgAcBIoATgGTAB0CNgAmAhwAkANNABMEfwBzBH8AqwR/AF4EfwBfBH8ANQR/AJoEfwCFBH8ATgR/AHEEfwBkAfAAhQGxACkEEQBIBGQAmAQvAIcDyABL"
        "By8AbQU4AB0E/ACpBTUAeAVAAKkEjACpBGwAqQVzAHoFtQCpAi0AtwRqADUFBQCpBE8AqQb8AKkFtQCpBYEAdwUMAKkFgQBuBO4AqQTAAFEExgAyBTAA"
        "jAUYAB0HGQA9BQQAOgTOAA8EywBXAh8AkwNJACkCHwAKA1gAQAOcAAQCeQA5BFoAbQR+AIwEMABdBIMAXwQ+AF0CyAA9BH4AYQRoAI0B8gCOAer/vgQO"
        "AI0B8gCcBwQAiwRrAI0EkABcBH4AjASMAF8CtgCNBCEAXwKeAAkEaQCJA+AAIQYDACsD+AAqA8kAFgP4AFkCtQBAAfQAsAK1ABQFcQCDAfQAiwRhAGkE"
        "pwBbBbUAaQQ0AA8B7ACUBOgAWwNZAGUGSQBcA5QAkwPBAGUEbgB/BkoAWwOrAI8C/QCDBEcAYQLvAEIC7wA/AoIAewSJAJsD6gBEAhcAlAH8AHQC7wB7"
        "A6QAewPAAGcF3ABVBjUAUAY5AHADygBEB3r/8QRFAFkFgQB3BLoApwTCAIwGwgBPBLEAfgSSAEcEiQBcBJwAlQTIAF8FmwAeAfsAnAR0AJsETwAjAioA"
        "IwWLAKIEiQCSB6EAaQdEAGEB/AChAgT/tAPEAKoDjgCOA2sAggHyAI4CrgB5AisAMgPGAHsC/ABfAjQAJgI0ACYFQACiBj8AkAOmAA0BmgBhAZoAMAGY"
        "ACQBmgBPAtQAaQLcADwCwgAkBGoARgSQAFcCswCLA8QAlAVaAJQBfwBSB6oARAJnAGwCZwBaA6MAPAR/AF8FAQBoBJMAqAQRAD0ELwCEBAgALAIEAF0E"
        "bwAgBIsAPQbUAD0G1AA9Au8AQgLvAHsC7wA/Au8ANgH+AJ8B/AAAAjYAJgVeACUFXgAlBIYAAQTGADICnv/0BTgAHQU4AB0FOAAdBTgAHQU4AB0FOAAd"
        "BTUAeASMAKkEjACpBIwAqQSMAKkCLf/fAi0AsQIt/+oCLf/VBbUAqQWBAHcFgQB3BYEAdwWBAHcFgQB3BTAAjAUwAIwFMACMBTAAjATOAA8EWgBtBFoA"
        "bQRaAG0EWgBtBFoAbQRaAG0EMABdBD4AXQQ+AF0EPgBdBD4AXQH7/8QB+wCWAfv/zwH7/7oEawCNBJAAXASQAFwEkABcBJAAXASQAFwEaQCJBGkAiQRp"
        "AIkEaQCJA8kAFgPJABYFOAAdBFoAbQU4AB0EWgBtBTgAHQRaAG0FNQB4BDAAXQU1AHgEMABdBTUAeAQwAF0FNQB4BDAAXQVAAKkFGQBfBIwAqQQ+AF0E"
        "jACpBD4AXQSMAKkEPgBdBIwAqQQ+AF0EjACpBD4AXQVzAHoEfgBhBXMAegR+AGEFcwB6BH4AYQVzAHoEfgBhBbUAqQRoAI0CLf+2Afv/mwIt/80B+/+y"
        "Ai3/7AH7/9ECLQAXAfL/+gItAKoGlwC3A9wAjgRqADUCBP+0BQUAqQQOAI0ETwCiAfIAkwRPAKkB8gBWBE8AqQKIAJwETwCpAs4AnAW1AKkEawCNBbUA"
        "qQRrAI0FtQCpBGsAjQRr/7sFgQB3BJAAXAWBAHcEkABcBYEAdwSQAFwE7gCpArYAjQTuAKkCtgBTBO4AqQK2AGQEwABRBCEAXwTAAFEEIQBfBMAAUQQh"
        "AF8EwABRBCEAXwTGADICngAJBMYAMgLGAAkFMACMBGkAiQUwAIwEaQCJBTAAjARpAIkFMACMBGkAiQUwAIwEaQCJBTAAjARpAIkHGQA9BgMAKwTOAA8D"
        "yQAWBM4ADwTLAFcD+ABZBMsAVwP4AFkEywBXA/gAWQFmAGgCkACJBj8AkATVALIAkwCyAAEAAAds/gwAAAlK+hr+SgkxCAAAAAAAAAAAAAAAAAAAAAFz"
        "AAQEhAGQAAUAAAWaBTMAAAEfBZoFMwAAA9EAZgIAAAACAAAAAAAAAAAAgAAABwAAIEoAAAAAAAAAAEdPT0cAQAAgJc8GAP4AAGYHmgIAAAAAkwAAAAAE"
        "OgWwAAAAIAADAAAAAgAAAAMAAAAUAAMAAQAAABQABAHiAAAASABAAAUACAB+AKAArACtAL8AxgDPAOYA7wD+AQ8BEQElAScBMAFTAWUBZwF+AX8gESAV"
        "IB4gIiAnIDAgMyA6IKwhIiISImUloCXLJc///wAAACAAoAChAK0ArgDAAMcA0ADnAPAA/wEQARIBJgEoATEBVAFmAWgBfyAQIBMgFyAgICUgMCAyIDkg"
        "rCEiIhIiZCWgJcolz////+EAIv+/ABb/vgAAAAgAAAACAAD//gAA//wAAP/6AAD/8v9h//D/E+CMAADgieCI4IbgfuE94HbgBt+R3qLeUdvTAADbowAB"
        "AAAAAAAAAAAAAAA+AAAASAAAAHIAAACMAAAAjAAAAIwAAAAAAAAAAAAAAMYAAAAAAAAAAAAAAAAAAAAAAAAAAAAAALQAAAAAAMkAygDLAMwAzQDOAH4A"
        "xQDYANkA2gDbANwA3QB/AIAA3gDfAOAA4QDiAIEAggDjAOQA5QDmAOcA6ACDAIQA8gDzAPQA9QD2APcAhQCGAPgA+QD6APsA/ACHAMQAiACJAMYAigEr"
        "ASwBLQEuAS8BMACLATEBMgEzATQBNQE2ATcBOACMAI0BOQE6ATsBPAE9AT4BPwCOAI8BQAFBAUIBQwFEAUUAkACRAJ4AnwFxALcBdAAAAAAAFAD2AAMA"
        "AQQJAAAAsgAAAAMAAQQJAAEADACyAAMAAQQJAAIADgC+AAMAAQQJAAMAHADMAAMAAQQJAAQAHADMAAMAAQQJAAUAJgDoAAMAAQQJAAYAHAEOAAMAAQQJ"
        "AAcAQAEqAAMAAQQJAAgADAFqAAMAAQQJAAkAJgF2AAMAAQQJAAsAFAGcAAMAAQQJAAwAFAGcAAMAAQQJAA0BIgGwAAMAAQQJAA4ANgLSAAMAAQQJABkA"
        "DACyAAMAAQQJASUACgMIAAMAAQQJAScADAMSAAMAAQQJASgADAMeAAMAAQQJASwADgC+AAMAAQQJATIADAMqAEMAbwBwAHkAcgBpAGcAaAB0ACAAMgAw"
        "ADEAMQAgAFQAaABlACAAUgBvAGIAbwB0AG8AIABQAHIAbwBqAGUAYwB0ACAAQQB1AHQAaABvAHIAcwAgACgAaAB0AHQAcABzADoALwAvAGcAaQB0AGgA"
        "dQBiAC4AYwBvAG0ALwBnAG8AbwBnAGwAZQBmAG8AbgB0AHMALwByAG8AYgBvAHQAbwAtAGMAbABhAHMAcwBpAGMAKQBSAG8AYgBvAHQAbwBSAGUAZwB1"
        "AGwAYQByAFIAbwBiAG8AdABvACAAUgBlAGcAdQBsAGEAcgBWAGUAcgBzAGkAbwBuACAAMwAuADAAMQA1ADsAIAAyADAAMgA2AFIAbwBiAG8AdABvAC0A"
        "UgBlAGcAdQBsAGEAcgBSAG8AYgBvAHQAbwAgAGkAcwAgAGEAIAB0AHIAYQBkAGUAbQBhAHIAawAgAG8AZgAgAEcAbwBvAGcAbABlAC4ARwBvAG8AZwBs"
        "AGUAQwBoAHIAaQBzAHQAaQBhAG4AIABSAG8AYgBlAHIAdABzAG8AbgBHAG8AbwBnAGwAZQAuAGMAbwBtAFQAaABpAHMAIABGAG8AbgB0ACAAUwBvAGYA"
        "dAB3AGEAcgBlACAAaQBzACAAbABpAGMAZQBuAHMAZQBkACAAdQBuAGQAZQByACAAdABoAGUAIABTAEkATAAgAE8AcABlAG4AIABGAG8AbgB0ACAATABp"
        "AGMAZQBuAHMAZQAsACAAVgBlAHIAcwBpAG8AbgAgADEALgAxAC4AIABUAGgAaQBzACAAbABpAGMAZQBuAHMAZQAgAGkAcwAgAGEAdgBhAGkAbABhAGIA"
        "bABlACAAdwBpAHQAaAAgAGEAIABGAEEAUQAgAGEAdAA6ACAAaAB0AHQAcABzADoALwAvAG8AcABlAG4AZgBvAG4AdABsAGkAYwBlAG4AcwBlAC4AbwBy"
        "AGcAaAB0AHQAcABzADoALwAvAG8AcABlAG4AZgBvAG4AdABsAGkAYwBlAG4AcwBlAC4AbwByAGcAVwBpAGQAdABoAE4AbwByAG0AYQBsAFcAZQBpAGcA"
        "aAB0AEkAdABhAGwAaQBjAAMAAAAAAAD/agBkAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQACAAgACP//AA8AAQAAAAwAAAAAAAAAAgANACIAOwABAEEAWwAB"
        "AGcAZwABAG0AbQABAHIAcgABAH4AfgABAIAAgAABAIMAgwABAIYAhgABAIgAkgABALkAvAACAMQBKgABAS0BbgABAAAAAQAAAAoAMABAAARERkxUABpj"
        "eXJsABpncmVrABpsYXRuABoABAAAAAD//wABAAAAAWtlcm4ACAAAAAIAAQAAAAIABhMYAAIACAACAAoG+AABAPgABAAAAHcB6gboBugB+AYiBjAGVAY+"
        "AhYGSAZOBlQDYANqA5QGbgO2BpAGqAbiA8gGWgP+BloElAZaBloGWgZgBPoGogUkBqIFPgboBXQG6AboBugGVAZUBm4GIgYiBiIGIgYiBiIGMAY+Bj4G"
        "PgY+BlQGVAZUBlQGVAaoBloGWgZaBloGWgZaBloGWgZaBloGogaiBiIGIgYiBjAGMAYwBjAGVAY+BloGPgZaBj4GWgY+BloGPgZaBloGSAZOBk4GTgZO"
        "BloGWgZaBloGVAZaBlQGWgZUBloGYAZgBmAGbgZuBpAGqAaiBqgG4gbiBuIG6AboAAEAdwABAAMACAAJACIAJAAlACYAJwAsAC0AMAAxADIAMwA1ADcA"
        "OAA6ADsAPABGAEcASQBMAE4ATwBQAFMAVQBXAFgAWgBcAKEAogCkAKUApgDEAMUAxwDJAMoAywDMAM0AzgDPANAA0QDSANMA2QDaANsA3ADdAOIA6gDr"
        "AOwA7QDyAPMA9AD1APYA9wD8AP0A/gEAAQIBBAEGAQgBCgEMAQ4BDwEQAREBEgETARQBFQEWARcBIQEvATEBMwE1ATcBOgE8AT4BPwFAAUEBQgFDAUQB"
        "RQFHAUkBSwFUAVYBZAFmAWcBaAFpAWsBbQFvAXAAAwA1/9gBVP/YAVb/2AAHADcAFAA4ABIAOgAWAOIAFgFkABIBZgAWAWgAFgBSAA3/FgAP/xYAIv9W"
        "ACv++AA1ABQAQv/eAET/6wBF/+sARv/rAEj/6wBQ/+sAUv/rAFP/5gBW/+oAV//oAFr/6ACR/+sAo/8WAKf/FgCr/xYArP8WAMn/VgDK/1YAy/9WAMz/"
        "VgDN/1YAzv9WAOP/3gDk/94A5f/eAOb/3gDn/94A6P/eAOn/6wDq/+sA6//rAOz/6wDt/+sA8//rAPT/6wD1/+sA9v/rAPf/6wD4/+oA+f/qAPr/6gD7"
        "/+oA/P/oAP3/6AD+/1YA///eAQD/VgEB/94BAv9WAQP/3gEF/+sBB//rAQn/6wEL/+sBDf/rAQ//6wER/+sBE//rARX/6wEX/+sBGf/rARv/6wEd/+sB"
        "H//rAS3++AFB/+sBQ//rAUX/6wFUABQBVgAUAVn/6gFb/+oBXf/qAV//6gFh/+oBY//qAWf/6AACAFUADgB+/58ACgA1/9UAN//kADj/7AA6/90A4v/d"
        "AVT/1QFW/9UBZP/sAWb/3QFo/90ACAA1/7AAN//tADr/0ADi/9ABVP+wAVb/sAFm/9ABaP/QAAQACgAUAD4AEQBT/+IAXgATAA0AK//uADb/7gDe/+4A"
        "3//uAOD/7gDh/+4BLf/uAVj/7gFa/+4BXP/uAV7/7gFg/+4BYv/uACUAAwAQAAgAEAAKABQAPgASAET/6ABF/+gARv/oAEj/6ABS/+gAXgATAJH/6ACh"
        "ABAAogAQAKQAEAClABAApgAQAOn/6ADq/+gA6//oAOz/6ADt/+gBBf/oAQf/6AEJ/+gBC//oAQ3/6AEP/+gBEf/oARP/6AEV/+gBF//oARn/6AEb/+gB"
        "Hf/oAR//6AFvABABcAAQABkARP/sAEX/7ABG/+wASP/sAFL/7ACR/+wA6f/sAOr/7ADr/+wA7P/sAO3/7AEF/+wBB//sAQn/7AEL/+wBDf/sAQ//7AER"
        "/+wBE//sARX/7AEX/+wBGf/sARv/7AEd/+wBH//sAAoAUP/sAKIAAADz/+wA9P/sAPX/7AD2/+wA9//sAUH/7AFD/+wBRf/sAAYADf+EAA//hACj/4QA"
        "p/+EAKv/hACs/4QADQAr/+wANv/sAN7/7ADf/+wA4P/sAOH/7AEt/+wBWP/sAVr/7AFc/+wBXv/sAWD/7AFi/+wAKwBE/8UARf/FAEb/xQBI/8UASQAg"
        "AEwAIABNACAAUP+AAFL/xQBU/5AAWAALAJH/xQDp/8UA6v/FAOv/xQDs/8UA7f/FAPP/gAD0/4AA9f+AAPb/gAD3/4ABBf/FAQf/xQEJ/8UBC//FAQ3/"
        "xQEP/8UBEf/FARP/xQEV/8UBF//FARn/xQEb/8UBHf/FAR//xQFB/4ABQ/+AAUX/gAFN/5ABT/+QAVH/kAFT/5AAAwAg/8MAVf/vAFj/3wADAAr/5gA+"
        "//QAXv/vAAIAR//uAFj/6gABAFj/wQABAFj/pAABAH7/3wABAKL/sAADAEcADwBVADIAWAARAAgAAf/YAFP/tQBY/8cAav64AHn/KAB+/00Ag/+OAIb/"
        "oQAEAAoADwA+AAwAU//rAF4ADgABAEcADQAOAAf/4gAKABQAC//PAD4AEgBH/+oAU//YAFX/6gBeABMAav+uAHn/zQB+/6AAg//BAIb/wACq/9MAAQBY"
        "/+UAAQBYAAsAAgVQAAQAAAZ0CTYAHAAYAAAAAAAAAAAAEgAAAAAAAAAAAAD/5P/jABEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/6wAAAAAA"
        "AAAAAAD/1f/l/+oAAAAAAAAAAAAA/+n/mv/qAAAAAAAAAAAAAP/1AAAAAAAA//T/9f/O/+//ov9/AAAAAP+IAAAAAP+7AAAAAP+pAAAADAAAAAAAAAAA"
        "AAAAAAAAAAAAAP/xAAAAAAAAAAAAAP+9AAAAAAAAAAAAAAAAAAAAAAAAAAD/7QAAAAAAAAAA/+3/7//mAAAAAAAUAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAP/zAAAAAAAAAAAAAP/yAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/xAAAAAAAAAAAAAP94/+sAAAAA"
        "AAAAAAAAAAD/8AAAAAD/8wAAAAAAAP/x//EAAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAD/lQAAAAAAAAAAAAAAAAAAAAD/6gAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+YAAAAAAAAAAAAAAAAAAAAAAAAAAD/v//j/9j/ov+3/7//2f/s"
        "/6AAEgARAA3/xgAA/+n/8AARAAD/LQAS/8z/4v+gAAD/5v/h/+kAAAAA/+X/6f/YAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/8AAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAP/1AAAAAAAAAAAAAP/j//EAAAAAAAAAAAAAAAD/8QAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/jAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAD/5v/nAAAAAAAA/+v/6//hAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAO/9IAAAAAAAD/nf/k/5P/sf+P/53/of+4AAAAEAAQAAD/jAAA/7P/8AAPAAD/"
        "JgAQ/xj/xP8QAAD/xQAA/+z/iP/O/8MAAAAAAAAAAAAAAAD/sAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/1"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAD/7AAAAAAAAAAA/+wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+/AAAAEwAAAAD/1P97/8r/"
        "Ef7tAAAAAAAAAAAAAP9xAAAAAP9RAAAAAAAAAAD/4QAAAAD/1f/f/+H/7QAAAAAAAAAOAAAAAAAAAAAAAAAAAAD/hQAA/8QAAAAAAAD/6//mAAAADQAA"
        "/+v/7f/lAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/"
        "7QAAAAAAAP/Y/+wAAAASAAAAAAAAAAAAAAAQAAAAAAAAAAD/hQAAAAAAAAAAAAD/1P/zAAD/tf/S/9L/5P/1AAAAAAAAAAAAAAAAAAAAAAAAAAD/HwAA"
        "/9sAAAAAAAD/8AAAAAAAAAAA//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/yf/lAAAAAAAAAAAA"
        "AAAAAAAAAP/oAAAAAAAAAAD/8wAAAAD/dv/1//MAAAAPAAAAAAAA/+EAAAAAAAAAAAAA/+b+vAAAAAAAAP84AAIAMAADAAMAAAAIAAgAAQANAA0AAgAP"
        "AA8AAwAiACYABAApADEACQA1ADsAEgBCAEQAGQBGAEYAHABJAEkAHQBOAFEAHgBTAFMAIgBXAFcAIwBZAFsAJACHAIcAJwChAKcAKACrAKwALwDEAMUA"
        "MQDHAMcAMwDJAO0ANADyAPcAWQD8AQwAXwEOARcAcAEgASIAegEkASQAfQEmASYAfgEoASgAfwEqASoAgAEtAS0AgQEvAS8AggExATEAgwEzATMAhAE1"
        "ATUAhQE3ATcAhgE5AUUAhwFHAUcAlAFJAUkAlQFLAUsAlgFUAVQAlwFWAVYAmAFYAVgAmQFaAVoAmgFcAVwAmwFeAV4AnAFgAWAAnQFiAWIAngFkAWQA"
        "nwFmAXAAoAACAHUAAwADABAACAAIABAADQANABYADwAPABYAIgAiAAIAIwAjABoAJAAkAA0AJQAlAAEAJgAmAAQAKwArAAgALAAsAAsALQAtABMAMAAw"
        "AAEAMQAxABsANQA1AA8ANgA2AAgANwA3ABgAOAA4ABQAOQA5AA4AOgA6AAoAOwA7ABUAQgBCAAMAQwBDAAwARABEABEARgBGAAUASQBJAAkATgBPAAkA"
        "UABQAAYAUQBRAAwAUwBTABcAVwBXAAcAWQBZABIAWgBaAAcAWwBbABkAhwCHAAwAoQCiABAAowCjABYApACmABAApwCnABYAqwCsABYAxADFAAEAxwDH"
        "AA8AyQDOAAIAzwDPAA0A0ADTAAQA2QDdAAEA3gDhAAgA4gDiAAoA4wDoAAMA6QDpABEA6gDtAAUA8gDyAAkA8wD3AAYA/AD9AAcA/gD+AAIA/wD/AAMB"
        "AAEAAAIBAQEBAAMBAgECAAIBAwEDAAMBBAEEAA0BBQEFABEBBgEGAA0BBwEHABEBCAEIAA0BCQEJABEBCgEKAA0BCwELABEBDAEMAAEBDgEOAAQBDwEP"
        "AAUBEAEQAAQBEQERAAUBEgESAAQBEwETAAUBFAEUAAQBFQEVAAUBFgEWAAQBFwEXAAUBIQEhAAkBLQEtAAgBLwEvAAsBMQExABMBMwEzABMBNQE1ABMB"
        "NwE3ABMBOgE6AAkBPAE8AAkBPgE/AAkBQAFAAAEBQQFBAAYBQgFCAAEBQwFDAAYBRAFEAAEBRQFFAAYBRwFHABcBSQFJABcBSwFLABcBVAFUAA8BVgFW"
        "AA8BWAFYAAgBWgFaAAgBXAFcAAgBXgFeAAgBYAFgAAgBYgFiAAgBZAFkABQBZgFmAAoBZwFnAAcBaAFoAAoBaQFpABUBagFqABkBawFrABUBbAFsABkB"
        "bQFtABUBbgFuABkBbwFwABAAAQADAW8ADgAAAAAAAAAAAA4AAAAAAAAAAAATABUAEwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAE"
        "AAAAAgAAAAAAAAACAAAAAAAXAAAAAAAAAAAAAgAAAAIAAAAQAAsACQAUABEADAAKABIAAAAAAAAAAAAAAAAABQAAAAEAAQABAAAAAQAAAAAAAAAAAAAA"
        "AwADAAYAAwABAAAADQAAAAcACAAAAA8ACAAWAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABUAFQAAAA4ADgATAA4A"
        "DgAOABMAAAAAAAAAEwATAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAFQAAAAAAAAAAAAAABAAEAAQABAAEAAQAAgAA"
        "AAAAAAAAAAAAAAAAAAAAAAACAAIAAgACAAIACQAJAAkACQAKAAUABQAFAAUABQAFAAEAAQABAAEAAQAAAAAAAAAAAAMABgAGAAYABgAGAAcABwAHAAcA"
        "CAAIAAQABQAEAAUABAAFAAIAAQACAAEAAgABAAIAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQACAAEAAgABAAIAAQACAAEAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAXAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMAAAADAAAAAwADAAIABgACAAYAAgAGAAAAAAAAAAAAAAAAABAADQAQAA0AEAANABAA"
        "DQALAAAACwAAAAkABwAJAAcACQAHAAkABwAJAAcACQAHABEAAAAKAAgACgASABYAEgAWABIAFgAOAA4AFQACAAgAAgAKACIAAQAMAAQAAAABABIAAQAB"
        "ABAAAQAQ/yAAAgAYAAQAAAA6AFwAAgACAAD/lQAA/1YAAQAPAAMACAANAA8AoQCiAKMApAClAKYApwCrAKwBbwFwAAIABQANAA0AAQAPAA8AAQCjAKMA"
        "AQCnAKcAAQCrAKwAAQACAAUAAwADAAEACAAIAAEAoQCiAAEApACmAAEBbwFwAAEAAQAAAAoAWAB0AARERkxUABpjeXJsACRncmVrACRsYXRuACgABAAA"
        "AAD//wAAAAAAAAAWAANBWkUgAB5DUlQgAB5UUksgAB4AAP//AAEAAQAA//8AAQAAAAJsaWdhAA5saWdhABQAAAABAAEAAAACAAAAAQACAAYAKgAEAAAA"
        "AQAIAAEAQAABAAgAAgAGAA4AuwADAEcASgC5AAIASgAEAAAAAQAIAAEAHAABAAgAAgAGAA4AvAADAEcATQC6AAIATQABAAEARwABAAEACAADAAAAFAAD"
        "AAAALAACd2R0aAElAAB3Z2h0ASgAAWl0YWwBMgACAAYAEgAiAAEAAAACAScAZAAAAAMAAQACASwBkAAAArwAAAADAAIAAgEoAAAAAAABAAAAAA=="
    ),
    "Roboto-Bold": (
        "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"
        "B9cH/ggXCFoIggjOCQIJUwlnCYwJqQnbCf0KFwo1CkcKVwppCoMKjwqeCvMLOwt1C70L+wwgDHwMqQzHDPcNHA0qDXcNpQ3jDisOcw6cDukPEA8/D1kP"
        "jA+sD9sP+RAyEEAQehCsEMoREhFNEacR2RHuEnISmBMAE0kTVRNpE+gT9RQhFD0UaxSzFMIU9xUPFSUVRhVYFY4VmhWrFbwVzRYSFkcWXxatFtgXKRes"
        "GAAYLRh1GL0ZDBkvGT0ZYRl9GZMZwhoEGlYazBrrGwsbIRs3G1EbZxuQG7Qb3Rv0G/wcBBwRHB4cMhxIHF8cdhyMHJgcpBzLHOAc/B0UHSAdMB1GHeUd"
        "/x4YHigebB6THqAewR7iHwYfGx9GH3YfwSARID4gUCCYILQgyyDLINMhDCFFIXkhlCHCIc4h2iHmIfIh/iIKIhYiIiIuIjoiRiJSIl4iaiJ2IoIijiKa"
        "IqYisiK+Isoi1iLiIu4i+iMFIxEjHCMnIzIjPiNKI1UjYSNsI3cjgyOOI5ojpiOxI70jySPUI98j6iP2JAIkDSQYJCQkLyQ7JEYkUiRdJJ8lEiUeJSol"
        "NiVBJU0lWSVlJXAlfCWIJZQlnyWrJbYlwiXOJg8maiZ2JoEmjSaYJqQmrya7Jscm0ybfJusm9ycDJw8nGycnJzMnPydKJ1UnYSdtJ3knhSeRJ50nqSe1"
        "J8EnzSfZJ+Un8Sf9KAkoFSghKC0oOShFKFAoXChoKHMofyiKKJYooiiuKLooxijSKN4o6Sj1KQEpDSkYKSQpMCk8KUcpUylfKWspdymDKY4pmimlKbEp"
        "vCnIKdQp4CnsKi8qfCqIKpQqoCqrKrcqwyrPKtsq5yrzKv4rBisOKxYrMis/K3EAAQAAAAMD13NUlS5fDzz1ABsIAAAAAADE8BEuAAAAAOcwe/H6Mf3V"
        "CYkIcwAAAAkAAgAAAAAAAAOMAGQB/QAAAioAegKMAD4EvQA7BJcAXAXqAGAFQgBHAUoAPwLMAH0CzwAoA6IAGwRcADgB+AAmAycAcwJSAH4C+P/yBJcA"
        "XwSXAKgElwBHBJcAPwSXADkElwBpBJcAZASXADwElwBeBJcAVgJBAHsCGwA7BBQANgSXAIgEIQB3A/sALQcsAEwFYAAHBRsAggU8AFYFMwCCBIAAggRk"
        "AIIFdABfBaYAggJXAJYEeAAqBRYAggRUAIIHAQCCBaUAggWEAFYFKACCBYQAVAUgAIIE7QBFBPUAKQVGAHUFOgAHBwAAIwUUABUE9AACBNsASQI3AHkD"
        "X///AjcADQOBAC0DjwABAqQAOARIAEIEgABwBCsAQgSBAEMEUgBHAt0AHASSAEUEewBpAh4AbQIV/5sERgBwAh4AfwbuAG8EfABqBIQAQgSAAHAEgwBD"
        "Au4AcAQcADcCtQAMBHsAaAQNAA0F4AAdBBIAFgQHAAQEEgBKAqMAMAIEAK4CowAiBS8AagJDAIAEnQBlBMEAYwWKAFEESgAMAgIAgAUHAF4DwwBhBkkA"
        "WAONAIoEAABMBGgAfgZJAFgEAQCpAx4AgARMAFgC+wA5AvsAMQKkAGUE8QCMA+kATQJqAI0CJgBhAvsAiQOpAHgEAABWBbsAaAYSAFYGegBfA/wARweC"
        "AAYEPwBBBYIAXQTgAIUFDgCJBsIAQwSZAFUEkABABIMAQgSHAHAFCgBDBcIAIAIvAIYEugCCBHYAHQJ0AB4FogCBBIMAbAe9AGEHOgBTAhEAdAJA/6gD"
        "8wB5A8EAVAOPAGoCHgB2AqcAeAJoACID1QB0A00AOgMmAHMDJgBzBQsAlwYYAGkDkAAEAd4AaAHWADwB/ABEAaoASAM6AG8DQQBJAzUARAROADkEogBj"
        "AuAAiAQtAIcF7QCHAhMAaAexAFoCfwBsAmsAUQOQAB4ElwBZBQ0AdgRwAJIEFAA2BCEAdgQTACAB0gA1BOEAFgTnABwHcAAcB3AAHAL7ADkC+wCJAvsA"
        "MQL7ADYB/QCEAf0AAAMnAHMFUQALBVEACwSZ/+sE9QApArX/5AVgAAcFYAAHBWAABwVgAAcFYAAHBWAABwU8AFYEgACCBIAAggSAAIIEgACCAlf/uwJX"
        "AJYCV/+uAlf/qwWlAIIFhABWBYQAVgWEAFYFhABWBYQAVgVGAHUFRgB1BUYAdQVGAHUE9AACBEgAQgRIAEIESABCBEgAQgRIAEIESABCBCsAQgRSAEcE"
        "UgBHBFIARwRSAEcCL/+oAi8AhgIv/5sCL/+YBHwAagSEAEIEhABCBIQAQgSEAEIEhABCBHsAaAR7AGgEewBoBHsAaAQHAAQEBwAEBWAABwRIAEIFYAAH"
        "BEgAQgVgAAcESABCBTwAVgQrAEIFPABWBCsAQgU8AFYEKwBCBTwAVgQrAEIFMwCABRcAQwSAAIIEUgBHBIAAggRSAEcEgACCBFIARwSAAIIEUgBHBIAA"
        "ggRSAEcFdABfBJIARQV0AF8EkgBFBXQAXwSSAEUFdABfBJIARQWmAIIEewBpAlf/sgIv/6ACV//VAi//wwJX/9ACL/+9AlcAGQIeAAQCVwCWBs8AlgQz"
        "AG0EeAAqAkD/lAUWAIIERgBwBFQAggIeAH8EVACCAh4AXARUAIICtAB/BFQAggL6AH8FpQCCBHwAagWlAIIEfABqBaUAggR8AGoEfP+QBYQAVgSEAEIF"
        "hABWBIQAQgWEAFYEhABCBSAAggLuAHAFIACCAu4AUQUgAIIC7gARBO0ARQQcADcE7QBFBBwANwTtAEUEHAA3BO0ARQQcADcE9QApArUADAT1ACkC3QAM"
        "BUYAdQR7AGgFRgB1BHsAaAVGAHUEewBoBUYAdQR7AGgFRgB1BHsAaAVGAHUEewBoBwAAIwXgAB0E9AACBAcABAT0AAIE2wBJBBIASgTbAEkEEgBKBNsA"
        "SQQSAEoBSgA/AowAPgYYAGkE1QCyAJMAsgABAAAHbP4MAAAJjPox/jMJiQgAAAAAAAAAAAAAAAAAAAABcwAEBJwCvAAFAAAFmgUzAAABHwWaBTMAAAPR"
        "AGYCAAAAAgAAAAAAAAAAAIAAAAcAACBKAAAAAAAAAABHT09HAEAAICXPBgD+AABmB5oCAAAAAJMAAAAABDoFsAAAACAAAwAAAAIAAAADAAAAFAADAAEA"
        "AAAUAAQB4gAAAEgAQAAFAAgAfgCgAKwArQC/AMYAzwDmAO8A/gEPAREBJQEnATABUwFlAWcBfgF/IBEgFSAeICIgJyAwIDMgOiCsISIiEiJlJaAlyyXP"
        "//8AAAAgAKAAoQCtAK4AwADHANAA5wDwAP8BEAESASYBKAExAVQBZgFoAX8gECATIBcgICAlIDAgMiA5IKwhIiISImQloCXKJc/////hACL/vwAW/74A"
        "AAAIAAAAAgAA//4AAP/8AAD/+gAA//L/Yf/w/xPgjAAA4IngiOCG4H7hPeB24Abfkd6i3lHb0wAA26MAAQAAAAAAAAAAAAAAPgAAAEgAAAByAAAAjAAA"
        "AIwAAACMAAAAAAAAAAAAAADGAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAC0AAAAAADJAMoAywDMAM0AzgB+AMUA2ADZANoA2wDcAN0AfwCAAN4A3wDgAOEA"
        "4gCBAIIA4wDkAOUA5gDnAOgAgwCEAPIA8wD0APUA9gD3AIUAhgD4APkA+gD7APwAhwDEAIgAiQDGAIoBKwEsAS0BLgEvATAAiwExATIBMwE0ATUBNgE3"
        "ATgAjACNATkBOgE7ATwBPQE+AT8AjgCPAUABQQFCAUMBRAFFAJAAkQCeAJ8BcQC3AXQAAAAAABQA9gADAAEECQAAALIAAAADAAEECQABAAwAsgADAAEE"
        "CQACAA4AvgADAAEECQADABwAzAADAAEECQAEABwAzAADAAEECQAFACYA6AADAAEECQAGABwBDgADAAEECQAHAEABKgADAAEECQAIAAwBagADAAEECQAJ"
        "ACYBdgADAAEECQALABQBnAADAAEECQAMABQBnAADAAEECQANASIBsAADAAEECQAOADYC0gADAAEECQAZAAwAsgADAAEECQElAAoDCAADAAEECQEnAAwD"
        "EgADAAEECQEoAAwDHgADAAEECQEvAAgDKgADAAEECQEyAAwDMgBDAG8AcAB5AHIAaQBnAGgAdAAgADIAMAAxADEAIABUAGgAZQAgAFIAbwBiAG8AdABv"
        "ACAAUAByAG8AagBlAGMAdAAgAEEAdQB0AGgAbwByAHMAIAAoAGgAdAB0AHAAcwA6AC8ALwBnAGkAdABoAHUAYgAuAGMAbwBtAC8AZwBvAG8AZwBsAGUA"
        "ZgBvAG4AdABzAC8AcgBvAGIAbwB0AG8ALQBjAGwAYQBzAHMAaQBjACkAUgBvAGIAbwB0AG8AUgBlAGcAdQBsAGEAcgBSAG8AYgBvAHQAbwAgAFIAZQBn"
        "AHUAbABhAHIAVgBlAHIAcwBpAG8AbgAgADMALgAwADEANQA7ACAAMgAwADIANgBSAG8AYgBvAHQAbwAtAFIAZQBnAHUAbABhAHIAUgBvAGIAbwB0AG8A"
        "IABpAHMAIABhACAAdAByAGEAZABlAG0AYQByAGsAIABvAGYAIABHAG8AbwBnAGwAZQAuAEcAbwBvAGcAbABlAEMAaAByAGkAcwB0AGkAYQBuACAAUgBv"
        "AGIAZQByAHQAcwBvAG4ARwBvAG8AZwBsAGUALgBjAG8AbQBUAGgAaQBzACAARgBvAG4AdAAgAFMAbwBmAHQAdwBhAHIAZQAgAGkAcwAgAGwAaQBjAGUA"
        "bgBzAGUAZAAgAHUAbgBkAGUAcgAgAHQAaABlACAAUwBJAEwAIABPAHAAZQBuACAARgBvAG4AdAAgAEwAaQBjAGUAbgBzAGUALAAgAFYAZQByAHMAaQBv"
        "AG4AIAAxAC4AMQAuACAAVABoAGkAcwAgAGwAaQBjAGUAbgBzAGUAIABpAHMAIABhAHYAYQBpAGwAYQBiAGwAZQAgAHcAaQB0AGgAIABhACAARgBBAFEA"
        "IABhAHQAOgAgAGgAdAB0AHAAcwA6AC8ALwBvAHAAZQBuAGYAbwBuAHQAbABpAGMAZQBuAHMAZQAuAG8AcgBnAGgAdAB0AHAAcwA6AC8ALwBvAHAAZQBu"
        "AGYAbwBuAHQAbABpAGMAZQBuAHMAZQAuAG8AcgBnAFcAaQBkAHQAaABOAG8AcgBtAGEAbABXAGUAaQBnAGgAdABCAG8AbABkAEkAdABhAGwAaQBjAAMA"
        "AAAAAAD/agBkAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQACAAgACP//AA8AAQAAAAwAAAAAAAAAAgANACIAOwABAEEAWwABAGcAZwABAG0AbQABAHIAcgAB"
        "AH4AfgABAIAAgAABAIMAgwABAIYAhgABAIgAkgABALkAvAACAMQBKgABAS0BbgABAAAAAQAAAAoAMABAAARERkxUABpjeXJsABpncmVrABpsYXRuABoA"
        "BAAAAAD//wABAAAAAWtlcm4ACAAAAAIAAQAAAAIABhMqAAIACAACAAoHCgABAPgABAAAAHcB6gb6BvoB+AYoBjYGZgZEAhYGVAZaBmYDYANqA5QGgAO2"
        "BqIGugb0A8gGTgP+BJQEmgZgBmAGbAZyBQAGtAUqBrQFRAb6BXoG+gb6BvoGZgZmBoAGKAYoBigGKAYoBigGNgZEBkQGRAZEBmYGZgZmBmYGZga6Bk4G"
        "TgZOBk4GYAZsBmwGbAZsBmwGtAa0BigGKAYoBjYGNgY2BjYGZgZEBk4GRAZOBkQGTgZEBk4GRAZOBmAGVAZaBloGWgZaBmAGYAZgBmAGZgZsBmYGbAZm"
        "BmwGcgZyBnIGgAaABqIGuga0BroG9Ab0BvQG+gb6AAEAdwABAAMACAAJACIAJAAlACYAJwAsAC0AMAAxADIAMwA1ADcAOAA6ADsAPABGAEcASQBMAE4A"
        "TwBQAFMAVQBXAFgAWgBcAKEAogCkAKUApgDEAMUAxwDJAMoAywDMAM0AzgDPANAA0QDSANMA2QDaANsA3ADdAOIA6gDrAOwA7QDyAPMA9AD1APYA9wD8"
        "AP0A/gEAAQIBBAEGAQgBCgEMAQ4BDwEQAREBEgETARQBFQEWARcBIQEvATEBMwE1ATcBOgE8AT4BPwFAAUEBQgFDAUQBRQFHAUkBSwFUAVYBZAFmAWcB"
        "aAFpAWsBbQFvAXAAAwA1/8oBVP/KAVb/ygAHADcAFAA4ACAAOgAWAOIAFgFkACABZgAWAWgAFgBSAA3++wAP/vsAIv9HACv/HgA1ABQAQv/eAET/6wBF"
        "/+sARv/rAEj/6wBQ/+sAUv/rAFP/5gBW/+oAV//oAFr/6ACR/+sAo/77AKf++wCr/vsArP77AMn/RwDK/0cAy/9HAMz/RwDN/0cAzv9HAOP/3gDk/94A"
        "5f/eAOb/3gDn/94A6P/eAOn/6wDq/+sA6//rAOz/6wDt/+sA8//rAPT/6wD1/+sA9v/rAPf/6wD4/+oA+f/qAPr/6gD7/+oA/P/oAP3/6AD+/0cA///e"
        "AQD/RwEB/94BAv9HAQP/3gEF/+sBB//rAQn/6wEL/+sBDf/rAQ//6wER/+sBE//rARX/6wEX/+sBGf/rARv/6wEd/+sBH//rAS3/HgFB/+sBQ//rAUX/"
        "6wFUABQBVgAUAVn/6gFb/+oBXf/qAV//6gFh/+oBY//qAWf/6AACAFUADgB+/xcACgA1/9wAN//kADj/7AA6/90A4v/dAVT/3AFW/9wBZP/sAWb/3QFo"
        "/90ACAA1/8QAN//tADr/0ADi/9ABVP/EAVb/xAFm/9ABaP/QAAQACgAUAD4AEQBT/+IAXgATAA0AK//uADb/7gDe/+4A3//uAOD/7gDh/+4BLf/uAVj/"
        "7gFa/+4BXP/uAV7/7gFg/+4BYv/uACUAAwAQAAgAEAAKABQAPgASAET/6ABF/+gARv/oAEj/6ABS/+gAXgATAJH/6AChABAAogAQAKQAEAClABAApgAQ"
        "AOn/6ADq/+gA6//oAOz/6ADt/+gBBf/oAQf/6AEJ/+gBC//oAQ3/6AEP/+gBEf/oARP/6AEV/+gBF//oARn/6AEb/+gBHf/oAR//6AFvABABcAAQAAEA"
        "ov+gABkARP/sAEX/7ABG/+wASP/sAFL/7ACR/+wA6f/sAOr/7ADr/+wA7P/sAO3/7AEF/+wBB//sAQn/7AEL/+wBDf/sAQ//7AER/+wBE//sARX/7AEX"
        "/+wBGf/sARv/7AEd/+wBH//sAAoAUP/lAKIAEADz/+UA9P/lAPX/5QD2/+UA9//lAUH/5QFD/+UBRf/lAAYADf+EAA//hACj/4QAp/+EAKv/hACs/4QA"
        "DQAr/+wANv/sAN7/7ADf/+wA4P/sAOH/7AEt/+wBWP/sAVr/7AFc/+wBXv/sAWD/7AFi/+wAKwBE/6cARf+nAEb/pwBI/6cASQAKAEwACgBNAAoAUP91"
        "AFL/pwBU/z8AWAALAJH/pwDp/6cA6v+nAOv/pwDs/6cA7f+nAPP/dQD0/3UA9f91APb/dQD3/3UBBf+nAQf/pwEJ/6cBC/+nAQ3/pwEP/6cBEf+nARP/"
        "pwEV/6cBF/+nARn/pwEb/6cBHf+nAR//pwFB/3UBQ/91AUX/dQFN/z8BT/8/AVH/PwFT/z8AAwAg/7UAVf/vAFj/3wADAAr/5gA+//QAXv/vAAIAR//u"
        "AFj/6gABAKL/uwABAFj/wQABAFj/vwABAKL/lQABAH7/3wABAKL/mgADAEcAEgBVADIAWAARAAgAAf/KAFP/vABY/84Aav8yAHn/VwB+/0YAg/+iAIb/"
        "oQAEAAoADwA+AAwAU//rAF4ADgABAEcADQAOAAf/4gAKABQAC//PAD4AEgBH/+oAU//YAFX/6gBeABMAav+uAHn/zQB+/6AAg//BAIb/wACq/9MAAQBY"
        "/+UAAQBYAAsAAgVQAAQAAAZ0CTYAHAAYAAAAAAAAAAAAEgAAAAAAAAAAAAD/5P/jABEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/6wAAAAAA"
        "AAAAAAD/1f++/+oAAAAAAAAAAAAA/+n/jP/qAAAAAAAAAAAAAP/u/98AAAAA//T/9f/O/+//fP+FAAAAAP+IAAAAAP/PAAAAAP+wAAAADAAAAAAAAAAA"
        "AAAAAAAAAAAAAP/xAAAAAAAAAAAAAP/fAAAAAAAAAAAAAAAAAAAAAAAAAAD/7QAAAAAAAAAA/+3/7//mAAAAAAAUAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAP/zAAAAAAAAAAAAAP/yAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/xAAAAAAAAAAAAAP+Z/+sAAAAA"
        "AAAAAAAAAAD/8AAAAAD/8wAAAAAAAP/x//EAAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAD/bAAAAAAAAAAAAAAAAAAAAAD/6gAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+oAAAAAAAAAAAAAAAAAAAAAAAAAAD/v//j/9j/fP++/7//2f/s"
        "/6AAEgARAA3/xgAA/+n/8AARAAD/HwAS/4j/4v+gAAD/5v/h//kAAAAA/+X/6f/YAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/3wAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAP/1AAAAAAAAAAAAAP/j//EAAAAAAAAAAAAAAAD/8QAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/jAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAD/5v/nAAAAAAAA/+v/6//hAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAO/4cAAAAAAAD/pP/k/6H/lf9q/1P/tf+xAAAAEAAQAAD/pwAA/7P/8AAPAAD/"
        "CwAQ/v3/xP8gAAD/xQAA/+z/iP/O/68AAAAAAAAAAAAAAAD/qAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/1"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAD/7AAAAAAAAAAA/94AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/AAAAAEwAAAAD/6P+C/97+"
        "9v8cAAAAAAAAAAAAAP+TAAAAAP88AAAAAAAAAAD/4QAAAAD/1f/f/+H/7QAAAAAAAAAOAAAAAAAAAAAAAAAAAAD/dwAA/8QAAAAAAAD/6//mAAAADQAA"
        "/+v/7f/lAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/"
        "7QAAAAAAAP/f/+EAAAASAAAAAAAAAAAAAAAQAAAAAAAAAAD/YwAAAAAAAAAAAAD/1P/zAAD/tf/S/9L/5P/1AAAAAAAAAAAAAAAAAAAAAAAAAAD/JgAA"
        "/4oAAAAAAAD/8AAAAAAAAAAA//AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/yf/lAAAAAAAAAAAA"
        "AAAAAAAAAP/oAAAAAAAAAAD/8wAAAAD/W//1//MAAAAPAAAAAAAA/9MAAAAAAAAAAAAA/9/+hgAAAAAAAP9DAAIAMAADAAMAAAAIAAgAAQANAA0AAgAP"
        "AA8AAwAiACYABAApADEACQA1ADsAEgBCAEQAGQBGAEYAHABJAEkAHQBOAFEAHgBTAFMAIgBXAFcAIwBZAFsAJACHAIcAJwChAKcAKACrAKwALwDEAMUA"
        "MQDHAMcAMwDJAO0ANADyAPcAWQD8AQwAXwEOARcAcAEgASIAegEkASQAfQEmASYAfgEoASgAfwEqASoAgAEtAS0AgQEvAS8AggExATEAgwEzATMAhAE1"
        "ATUAhQE3ATcAhgE5AUUAhwFHAUcAlAFJAUkAlQFLAUsAlgFUAVQAlwFWAVYAmAFYAVgAmQFaAVoAmgFcAVwAmwFeAV4AnAFgAWAAnQFiAWIAngFkAWQA"
        "nwFmAXAAoAACAHUAAwADABAACAAIABAADQANABYADwAPABYAIgAiAAIAIwAjABoAJAAkAA0AJQAlAAEAJgAmAAQAKwArAAgALAAsAAsALQAtABMAMAAw"
        "AAEAMQAxABsANQA1AA8ANgA2AAgANwA3ABgAOAA4ABQAOQA5AA4AOgA6AAoAOwA7ABUAQgBCAAMAQwBDAAwARABEABEARgBGAAUASQBJAAkATgBPAAkA"
        "UABQAAYAUQBRAAwAUwBTABcAVwBXAAcAWQBZABIAWgBaAAcAWwBbABkAhwCHAAwAoQCiABAAowCjABYApACmABAApwCnABYAqwCsABYAxADFAAEAxwDH"
        "AA8AyQDOAAIAzwDPAA0A0ADTAAQA2QDdAAEA3gDhAAgA4gDiAAoA4wDoAAMA6QDpABEA6gDtAAUA8gDyAAkA8wD3AAYA/AD9AAcA/gD+AAIA/wD/AAMB"
        "AAEAAAIBAQEBAAMBAgECAAIBAwEDAAMBBAEEAA0BBQEFABEBBgEGAA0BBwEHABEBCAEIAA0BCQEJABEBCgEKAA0BCwELABEBDAEMAAEBDgEOAAQBDwEP"
        "AAUBEAEQAAQBEQERAAUBEgESAAQBEwETAAUBFAEUAAQBFQEVAAUBFgEWAAQBFwEXAAUBIQEhAAkBLQEtAAgBLwEvAAsBMQExABMBMwEzABMBNQE1ABMB"
        "NwE3ABMBOgE6AAkBPAE8AAkBPgE/AAkBQAFAAAEBQQFBAAYBQgFCAAEBQwFDAAYBRAFEAAEBRQFFAAYBRwFHABcBSQFJABcBSwFLABcBVAFUAA8BVgFW"
        "AA8BWAFYAAgBWgFaAAgBXAFcAAgBXgFeAAgBYAFgAAgBYgFiAAgBZAFkABQBZgFmAAoBZwFnAAcBaAFoAAoBaQFpABUBagFqABkBawFrABUBbAFsABkB"
        "bQFtABUBbgFuABkBbwFwABAAAQADAW8ADgAAAAAAAAAAAA4AAAAAAAAAAAATABUAEwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAE"
        "AAAAAgAAAAAAAAACAAAAAAAXAAAAAAAAAAAAAgAAAAIAAAAQAAsACQAUABEADAAKABIAAAAAAAAAAAAAAAAABQAAAAEAAQABAAAAAQAAAAAAAAAAAAAA"
        "AwADAAYAAwABAAAADQAAAAcACAAAAA8ACAAWAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgABAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABUAFQAAAA4ADgATAA4A"
        "DgAOABMAAAAAAAAAEwATAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAFQAAAAAAAAAAAAAABAAEAAQABAAEAAQAAgAA"
        "AAAAAAAAAAAAAAAAAAAAAAACAAIAAgACAAIACQAJAAkACQAKAAUABQAFAAUABQAFAAEAAQABAAEAAQAAAAAAAAAAAAMABgAGAAYABgAGAAcABwAHAAcA"
        "CAAIAAQABQAEAAUABAAFAAIAAQACAAEAAgABAAIAAQAAAAEAAAABAAAAAQAAAAEAAAABAAAAAQACAAEAAgABAAIAAQACAAEAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAXAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMAAAADAAAAAwADAAIABgACAAYAAgAGAAAAAAAAAAAAAAAAABAADQAQAA0AEAANABAA"
        "DQALAAAACwAAAAkABwAJAAcACQAHAAkABwAJAAcACQAHABEAAAAKAAgACgASABYAEgAWABIAFgAOAA4AFQACAAgAAgAKACIAAQAMAAQAAAABABIAAQAB"
        "ABAAAQAQ/xAAAgAYAAQAAAA6AFwAAgACAAD/xAAA/wgAAQAPAAMACAANAA8AoQCiAKMApAClAKYApwCrAKwBbwFwAAIABQANAA0AAQAPAA8AAQCjAKMA"
        "AQCnAKcAAQCrAKwAAQACAAUAAwADAAEACAAIAAEAoQCiAAEApACmAAEBbwFwAAEAAAABAAAACgBYAHQABERGTFQAGmN5cmwAJGdyZWsAJGxhdG4AKAAE"
        "AAAAAP//AAAAAAAAABYAA0FaRSAAHkNSVCAAHlRSSyAAHgAA//8AAQABAAD//wABAAAAAmxpZ2EADmxpZ2EAFAAAAAEAAQAAAAIAAAABAAIABgAqAAQA"
        "AAABAAgAAQBAAAEACAACAAYADgC7AAMARwBKALkAAgBKAAQAAAABAAgAAQAcAAEACAACAAYADgC8AAMARwBNALoAAgBNAAEAAQBHAAEAAQAIAAMAAAAU"
        "AAMAAAAsAAJ3ZHRoASUAAHdnaHQBKAABaXRhbAEyAAIABgASAB4AAQAAAAIBJwBkAAAAAQABAAABLwK8AAAAAwACAAIBKAAAAAAAAQAAAAA="
    ),
    "RobotoCondensed-Regular": (
        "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"
        "W5v+ujkgRU0sISgTCHoPHWFeNmpiAP//AEcAAAXiBzcGJgA4AAAABwCUAXEBN///ADIAAAT+BgAGJgBYAAAABwCUAOoAAP//AB4AAAQSBzYGJgA6AAAA"
        "BwCUAHIBNv//ACP+SwMtBgAGJgBaAAAABgCUEgD//wAeAAAEEgb8BiYAOgAAAAcAZwB2ATb//wBcAAAD2Qc3BiYAOwAAAAcAcgE6ATf//wBfAAADMgYA"
        "BiYAWwAAAAcAcgDkAAD//wBcAAAD2Qb5BiYAOwAAAAcAlwEgATf//wBfAAADMgXCBiYAWwAAAAcAlwDKAAD//wBcAAAD2Qc2BiYAOwAAAAcAlQCEATf/"
        "/wBfAAADMgX/BiYAWwAAAAYAlS4A//8AaAQiAP4GAAYGAAgAAP//AIkEEwIkBgAGBgADAAD//wCeAosFAQMjBgYAnwAAAAEAAAFyAKkAFQB2AAcAAQAA"
        "AAAAAAAAAAAAAAADAAEAAAAAAAAAHwA4AFsAtQEkAYUBlQHBAe0CEAIlAjsCSAJeAm4CsgLFAvcDSQNmA6QD8AQDBGIErgS6BMYE4QT1BRAFUwXnBgkG"
        "UwaNBr0G3wb7BzsHVgdkB4YHqwe/B+QH/Ag7CGMIqwjeCS4JQglmCYEJswnUCewKCgocCisKPQpWCmIKcQrFCwwLRQuMC8oL7wxKDHcMlQzEDOkM9w1E"
        "DXINsA33Dj8OZw6zDtkPBg8gD1APbw+dD7sP9BACEDwQbhCMENMRDRFnEZcRqxIuElQSvBMFExETJROkE7ET3RP5FCYUbRR8FK8UxhTcFP0VDxVFFVEV"
        "YhVzFYQVyBX8FhQWYRaKFtsXXRexF94YJhhtGLoY3BjqGQwZKBk9GWsZrBn+GnMakhqxGsYa2xr1GwsbNBtYG4EblxufG6cbtBvBG9Qb6hwBHBccLRw5"
        "HEUcaxyAHJwctBzAHNAc5h2FHZ4dth3GHgoeMR4+Hl8egB6lHroe5B8TH1wfqh/XH+kgMCBMIGIgYiBqIKEg2CEMISchVCFgIWwheCGEIZAhnCGoIbQh"
        "wCHMIdgh5CHwIfwiCCIUIiAiLCI4IkQiUCJcImgidCKAIowimCKkIq8iuiLFItEi3SLoIvQi/yMKIxYjISMtIzkjRCNQI1wjZyNyI30jiCOUI58jqiO2"
        "I8EjzSPYI+Qj7yQwJKIkriS6JMYk0STdJOkk9SUAJQwlGCUkJS8lOyVGJVIlXiWeJfkmBSYQJhwmJyYzJj4mSiZWJmImbiZ6JoYmkiaeJqomtibCJs4m"
        "2SbkJvAm/CcIJxQnICcsJzgnRCdQJ1wnaCd0J4AnjCeYJ6QnsCe8J8gn1CffJ+sn9ygCKA4oGSglKDEoPShJKFUoYShtKHgohCiQKJwopyizKL8oyyjW"
        "KOIo7ij6KQYpEikdKSkpNClAKUspVyljKW8peym9KggqFCogKiwqNypDKk8qWypnKnMqfyqKKpIqmiqiAAAAAQAAAAMCDBljXMRfDzz1ABsIAAAAAADE"
        "8BEuAAAAAOcwe/L6Gv3VB/wIcwAAAAkAAgAAAAAAAAMjAGgB1gAAAfgAnQKQAIkEYgCDA/MAbwUQAGsEWgBnAWYAaAKDAIICjQA2A3IAHAP6AFcBkwAd"
        "AfwAMAIcAJAC+AAgA/MAcwPzAKED8wBfA/MAYgPzADwD8wCRA/MAhAPzAFYD8wB1A/MAaAHeAIkBnwArA5EATwPVAJUDrwCIA2EAUAYnAG0EnQArBF4A"
        "nQSJAH0EkQCdA/oAnQPZAJ0EugB8BPYAnQIAAKUD3gA7BF0AnQPOAJ0GCwCdBPUAnQTPAH4EbwCdBM8AdQQ/AJ4EJgBVBCoAPQR+AIIEfAArBhgARwRp"
        "AEUEMwAeBC8AXAIBAIoC9QA0AgEAHwL4AEUDPQAZAnkAOQPVAHID8gCFA7IAYQP4AF8DwABjAogARgPyAGED3QCFAdYAiQHL/+kDmwCGAdYAkwYGAIYD"
        "4ACFBAQAYAPyAIUEAQBfAnAAhQOmAGQCXgAXA94AggNsAC4FMwAyA4MANQNVACMDgwBfAnQASAH0ALACdAAoBLcAfgHbAIkD1wBoBBcAYAW1AGkDtgAe"
        "AewAlARNAFwDWQBlBkkAXAMsAIwDWABiA+YAgAZKAFsDUQCOAv0AgwPDAGoCowBIAqMARgKCAHsD/QCTA3oASAHzAIsB1gB4AqMAegM6AHcDWABmBRoA"
        "UgVsAFAFYwBwA2AARwaA//0DxABcBM8AdQQfAJsELQCFBdQAVAQcAHcEAABQA/0AYgQRAI4EPABfBOUALwHiAJMD7gCTA84ANgIBADQEywCWA/0Aigad"
        "AGsGOABnAeEAmQHo/+EDbQCmAzwAigNrAIIB8gCOAq4AeQIHADsDbACBAqcAWwH9ADAB/QAwBJQAoAVtAJ4DOgAVAY8AZAGPADgBkAAxAY8AUwKsAG0C"
        "swBEAp0AMQPdAFAEAQBeArMAiwNdAI4EuQCOAXUAVgaNAEYCLgBvAi4AXQM6AEUD8wBoBGIAagQAAKIDkQBFA68AhwOLADUB4gBYA+wAKQQJAEYF9QBG"
        "BfUARgKjAEgCowB6AqMARgKjAEAB5gCcAdYAAAH8ADAErwAwBK8AMAP7ABAEKgA9Al4AAgSdACsEnQArBJ0AKwSdACsEnQArBJ0AKwSJAH0D+gCdA/oA"
        "nQP6AJ0D+gCdAgD/yAIAAJoCAP/7AgD/vgT1AJ0EzwB+BM8AfgTPAH4EzwB+BM8AfgR+AIIEfgCCBH4AggR+AIIEMwAeA9UAcgPVAHID1QByA9UAcgPV"
        "AHID1QByA7IAYQPAAGMDwABjA8AAYwPAAGMB4v+3AeIAiQHi/+oB4v+tA+AAhQQEAGAEBABgBAQAYAQEAGAEBABgA94AggPeAIID3gCCA94AggNVACMD"
        "VQAjBJ0AKwPVAHIEnQArA9UAcgSdACsD1QByBIkAfQOyAGEEiQB9A7IAYQSJAH0DsgBhBIkAfQOyAGEEkQCdBI4AXwP6AJ0DwABjA/oAnQPAAGMD+gCd"
        "A8AAYwP6AJ0DwABjA/oAnQPAAGMEugB8A/IAYQS6AHwD8gBhBLoAfAPyAGEEugB8A/IAYQT2AJ0D3QCFAgD/0QHi/8ACAP/jAeL/0gIA/9UB4v/EAgAA"
        "IwHWAA8CAACTBd4ApQOhAIkD3gA7Aej/4QRdAJ0DmwCGA84AkAHWAIUDzgCdAdYAVgPOAJ0CbACTA84AnQKyAJME9QCdA+AAhQT1AJ0D4ACFBPUAnQPg"
        "AIUD4P/TBM8AfgQEAGAEzwB+BAQAYATPAH4EBABgBD8AngJwAIUEPwCeAnAAVQQ/AJ4CcABdBCYAVQOmAGQEJgBVA6YAZAQmAFUDpgBkBCYAVQOmAGQE"
        "KgA9Al4AFwQqAD0ChgAXBH4AggPeAIIEfgCCA94AggR+AIID3gCCBH4AggPeAIIEfgCCA94AggR+AIID3gCCBhgARwUzADIEMwAeA1UAIwQzAB4ELwBc"
        "A4MAXwQvAFwDgwBfBC8AXAODAF8BZgBoApAAiQVtAJ4AAQAAB2z+DAAACDX6Gv5KB/wAAQAAAAAAAAAAAAAAAAAAAXIABAP7AZAABQAABZoFMwAAAR8F"
        "mgUzAAAD0QBmAgAAAAIAAAAAAAAAAACAAAAHAAAgSgAAAAAAAAAAR09PRwBAACAlygYA/gAAZgeaAgAAAACTAAAAAAQ6BbAAAAAgAAMAAAACAAAAAwAA"
        "ABQAAwABAAAAFAAEAc4AAABEAEAABQAEAH4AoACsAK0AvwDGAM8A5gDvAP4BDwERASUBJwEwAVMBZQFnAX4BfyARIBUgHiAiICcgMCAzIDogrCEiIhIi"
        "ZSXK//8AAAAgAKAAoQCtAK4AwADHANAA5wDwAP8BEAESASYBKAExAVQBZgFoAX8gECATIBcgICAlIDAgMiA5IKwhIiISImQlyv///+EAIv+/ABb/vgAA"
        "AAgAAAACAAD//gAA//wAAP/6AAD/8v9h//D/E+CMAADgieCI4IbgfuE94HbgBt+R3qLeUdrtAAEAAAAAAAAAAAAAADoAAABEAAAAbgAAAIgAAACIAAAA"
        "iAAAAAAAAAAAAAAAwgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADJAMoAywDMAM0AzgB+AMUA2ADZANoA2wDcAN0AfwCAAN4A3wDgAOEA4gCBAIIA4wDk"
        "AOUA5gDnAOgAgwCEAPIA8wD0APUA9gD3AIUAhgD4APkA+gD7APwAhwDEAIgAiQDGAIoBKwEsAS0BLgEvATAAiwExATIBMwE0ATUBNgE3ATgAjACNATkB"
        "OgE7ATwBPQE+AT8AjgCPAUABQQFCAUMBRAFFAJAAkQCeAJ8BcQAAAAAAFQECAAMAAQQJAAAAXgAAAAMAAQQJAAEAIABeAAMAAQQJAAIADgB+AAMAAQQJ"
        "AAMASACMAAMAAQQJAAQAMADUAAMAAQQJAAUAJgEEAAMAAQQJAAYALgEqAAMAAQQJAAcAQAFYAAMAAQQJAAgADAGYAAMAAQQJAAkAJgGkAAMAAQQJAAsA"
        "FAHKAAMAAQQJAAwAFAHKAAMAAQQJAA0AXAHeAAMAAQQJAA4AVAI6AAMAAQQJABkAHgKOAAMAAQQJAQAADAKsAAMAAQQJAQEACgK4AAMAAQQJAQIADALC"
        "AAMAAQQJAQYADgB+AAMAAQQJASYAEgLOAAMAAQQJASgACgLgAEMAbwBwAHkAcgBpAGcAaAB0ACAAMgAwADEAMQAgAEcAbwBvAGcAbABlACAASQBuAGMA"
        "LgAgAEEAbABsACAAUgBpAGcAaAB0AHMAIABSAGUAcwBlAHIAdgBlAGQALgBSAG8AYgBvAHQAbwAgAEMAbwBuAGQAZQBuAHMAZQBkAFIAZQBnAHUAbABh"
        "AHIARwBvAG8AZwBsAGUAOgBSAG8AYgBvAHQAbwAgAEMAbwBuAGQAZQBuAHMAZQBkACAAUgBlAGcAdQBsAGEAcgA6ADIAMAAxADYAUgBvAGIAbwB0AG8A"
        "IABDAG8AbgBkAGUAbgBzAGUAZAAgAFIAZQBnAHUAbABhAHIAVgBlAHIAcwBpAG8AbgAgADMALgAwADAAOAA7ACAAMgAwADIAMwBSAG8AYgBvAHQAbwBD"
        "AG8AbgBkAGUAbgBzAGUAZAAtAFIAZQBnAHUAbABhAHIAUgBvAGIAbwB0AG8AIABpAHMAIABhACAAdAByAGEAZABlAG0AYQByAGsAIABvAGYAIABHAG8A"
        "bwBnAGwAZQAuAEcAbwBvAGcAbABlAEMAaAByAGkAcwB0AGkAYQBuACAAUgBvAGIAZQByAHQAcwBvAG4ARwBvAG8AZwBsAGUALgBjAG8AbQBMAGkAYwBl"
        "AG4AcwBlAGQAIAB1AG4AZABlAHIAIAB0AGgAZQAgAEEAcABhAGMAaABlACAATABpAGMAZQBuAHMAZQAsACAAVgBlAHIAcwBpAG8AbgAgADIALgAwAGgA"
        "dAB0AHAAOgAvAC8AdwB3AHcALgBhAHAAYQBjAGgAZQAuAG8AcgBnAC8AbABpAGMAZQBuAHMAZQBzAC8ATABJAEMARQBOAFMARQAtADIALgAwAFIAbwBi"
        "AG8AdABvAEMAbwBuAGQAZQBuAHMAZQBkAFcAZQBpAGcAaAB0AFcAaQBkAHQAaABJAHQAYQBsAGkAYwBDAG8AbgBkAGUAbgBzAGUAZABSAG8AbQBhAG4A"
        "AwAAAAAAAP9qAGQAAAAAAAAAAAAAAAAAAAAAAAAAAAABAAIACAAI//8ADwABAAAADAAAAAAAAAACAA0AIgA7AAEAQQBbAAEAZwBnAAEAbQBtAAEAcgBy"
        "AAEAfgB+AAEAgACAAAEAgwCDAAEAhgCGAAEAiACSAAEAuQC8AAIAxAEqAAEBLQFuAAEAAAABAAAACgBUAIwABERGTFQAGmN5cmwAJmdyZWsAMmxhdG4A"
        "PgAEAAAAAP//AAEAAQAEAAAAAP//AAEAAgAEAAAAAP//AAEAAwAEAAAAAP//AAEAAAAEa2VybgAaa2VybgAia2VybgAoa2VybgAwAAAAAgADAAIAAAAB"
        "AAMAAAACAAMAAAAAAAIAAwABAAQACgAKADwTDAACAAgAAQAIAAIAEAAAAAAAJhOAAAEABAABAAkAAwAIAKEAogCkAKUApgFvAXAAAgAAAAIACAACAAoG"
        "+AABAPgABAAAAHcB6gboBugB+AYiBjAGVAY+AhYGSAZOBlQDYANqA5QGbgO2BpAGqAbiA8gGWgP+BloElAZaBloGWgZgBPoGogUkBqIFPgboBXQG6Abo"
        "BugGVAZUBm4GIgYiBiIGIgYiBiIGMAY+Bj4GPgY+BlQGVAZUBlQGVAaoBloGWgZaBloGWgZaBloGWgZaBloGogaiBiIGIgYiBjAGMAYwBjAGVAY+BloG"
        "PgZaBj4GWgY+BloGPgZaBloGSAZOBk4GTgZOBloGWgZaBloGVAZaBlQGWgZUBloGYAZgBmAGbgZuBpAGqAaiBqgG4gbiBuIG6AboAAEAdwABAAMACAAJ"
        "ACIAJAAlACYAJwAsAC0AMAAxADIAMwA1ADcAOAA6ADsAPABGAEcASQBMAE4ATwBQAFMAVQBXAFgAWgBcAKEAogCkAKUApgDEAMUAxwDJAMoAywDMAM0A"
        "zgDPANAA0QDSANMA2QDaANsA3ADdAOIA6gDrAOwA7QDyAPMA9AD1APYA9wD8AP0A/gEAAQIBBAEGAQgBCgEMAQ4BDwEQAREBEgETARQBFQEWARcBIQEv"
        "ATEBMwE1ATcBOgE8AT4BPwFAAUEBQgFDAUQBRQFHAUkBSwFUAVYBZAFmAWcBaAFpAWsBbQFvAXAAAwA1/9gBVP/YAVb/2AAHADcAFAA4ABIAOgAWAOIA"
        "FgFkABIBZgAWAWgAFgBSAA3/FgAP/xYAIv9WACv++AA1ABQAQv/eAET/6wBF/+sARv/rAEj/6wBQ/+sAUv/rAFP/5gBW/+oAV//oAFr/6ACR/+sAo/8W"
        "AKf/FgCr/xYArP8WAMn/VgDK/1YAy/9WAMz/VgDN/1YAzv9WAOP/3gDk/94A5f/eAOb/3gDn/94A6P/eAOn/6wDq/+sA6//rAOz/6wDt/+sA8//rAPT/"
        "6wD1/+sA9v/rAPf/6wD4/+oA+f/qAPr/6gD7/+oA/P/oAP3/6AD+/1YA///eAQD/VgEB/94BAv9WAQP/3gEF/+sBB//rAQn/6wEL/+sBDf/rAQ//6wER"
        "/+sBE//rARX/6wEX/+sBGf/rARv/6wEd/+sBH//rAS3++AFB/+sBQ//rAUX/6wFUABQBVgAUAVn/6gFb/+oBXf/qAV//6gFh/+oBY//qAWf/6AACAFUA"
        "DgB+/58ACgA1/9UAN//kADj/7AA6/90A4v/dAVT/1QFW/9UBZP/sAWb/3QFo/90ACAA1/7AAN//tADr/0ADi/9ABVP+wAVb/sAFm/9ABaP/QAAQACgAU"
        "AD4AEQBT/+IAXgATAA0AK//uADb/7gDe/+4A3//uAOD/7gDh/+4BLf/uAVj/7gFa/+4BXP/uAV7/7gFg/+4BYv/uACUAAwAQAAgAEAAKABQAPgASAET/"
        "6ABF/+gARv/oAEj/6ABS/+gAXgATAJH/6AChABAAogAQAKQAEAClABAApgAQAOn/6ADq/+gA6//oAOz/6ADt/+gBBf/oAQf/6AEJ/+gBC//oAQ3/6AEP"
        "/+gBEf/oARP/6AEV/+gBF//oARn/6AEb/+gBHf/oAR//6AFvABABcAAQABkARP/sAEX/7ABG/+wASP/sAFL/7ACR/+wA6f/sAOr/7ADr/+wA7P/sAO3/"
        "7AEF/+wBB//sAQn/7AEL/+wBDf/sAQ//7AER/+wBE//sARX/7AEX/+wBGf/sARv/7AEd/+wBH//sAAoAUP/sAKIAAADz/+wA9P/sAPX/7AD2/+wA9//s"
        "AUH/7AFD/+wBRf/sAAYADf+EAA//hACj/4QAp/+EAKv/hACs/4QADQAr/+wANv/sAN7/7ADf/+wA4P/sAOH/7AEt/+wBWP/sAVr/7AFc/+wBXv/sAWD/"
        "7AFi/+wAKwBE/8UARf/FAEb/xQBI/8UASQAgAEwAIABNACAAUP+AAFL/xQBU/5AAWAALAJH/xQDp/8UA6v/FAOv/xQDs/8UA7f/FAPP/gAD0/4AA9f+A"
        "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"
        "ASIAdAEkASQAdwEmASYAeAEoASgAeQEqASoAegEtAS0AewEvAS8AfAExATEAfQEzATMAfgE1ATUAfwE3ATcAgAE5AUUAgQFHAUcAjgFJAUkAjwFLAUsA"
        "kAFUAVQAkQFWAVYAkgFYAVgAkwFaAVoAlAFcAVwAlQFeAV4AlgFgAWAAlwFiAWIAmAFkAWQAmQFmAXAAmgACAHQAAwADAAoACAAIAAoAIgAiAAIAIwAj"
        "ABcAJAAkAAwAJgAmAAQAKQAqAAEAKwArAAcALAAsABUALQAtAA0ALgAvAAEAMQAxABgANQA1AA4ANgA2AAcANwA3ABYAOAA4AA8AOQA5ABkAOgA6AAsA"
        "OwA7ABIAQgBCAAMAQwBDABMARABEABAARgBGAAUASQBJAAgATgBPAAgAUABQAAYAUQBRABMAUwBTABEAVwBXAAkAWQBZABoAWgBaAAkAWwBbABQAhwCH"
        "ABMAoQCiAAoApACmAAoAxwDHAA4AyQDOAAIAzwDPAAwA0ADTAAQA1ADYAAEA3gDhAAcA4gDiAAsA4wDoAAMA6QDpABAA6gDtAAUA8gDyAAgA8wD3AAYA"
        "/AD9AAkA/gD+AAIA/wD/AAMBAAEAAAIBAQEBAAMBAgECAAIBAwEDAAMBBAEEAAwBBQEFABABBgEGAAwBBwEHABABCAEIAAwBCQEJABABCgEKAAwBCwEL"
        "ABABDgEOAAQBDwEPAAUBEAEQAAQBEQERAAUBEgESAAQBEwETAAUBFAEUAAQBFQEVAAUBFgEWAAQBFwEXAAUBIAEgAAEBIQEhAAgBIgEiAAEBJAEkAAEB"
        "JgEmAAEBKAEoAAEBKgEqAAEBLQEtAAcBLwEvABUBMQExAA0BMwEzAA0BNQE1AA0BNwE3AA0BOQE5AAEBOgE6AAgBOwE7AAEBPAE8AAgBPQE9AAEBPgE/"
        "AAgBQQFBAAYBQwFDAAYBRQFFAAYBRwFHABEBSQFJABEBSwFLABEBVAFUAA4BVgFWAA4BWAFYAAcBWgFaAAcBXAFcAAcBXgFeAAcBYAFgAAcBYgFiAAcB"
        "ZAFkAA8BZgFmAAsBZwFnAAkBaAFoAAsBaQFpABIBagFqABQBawFrABIBbAFsABQBbQFtABIBbgFuABQBbwFwAAoAAQADAW8ACgAAAAAAAAAAAAoAAAAA"
        "AAAAAAAPABIADwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADAAAAAQAAAAAAAAABAAAAAAAVAAAAAAAAAAAAAQAAAAEAAAANABAA"
        "BwAUAA4AFgALABEAAAAAAAAAAAAAAAAABAAAAAIAAgACAAAAAgAAAAAAAAAAAAAACAAIAAYACAACAAAADAAAAAUACQAAABcACQATAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAQACAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABIAEgAAAAoACgAPAAoACgAKAA8AAAAAAAAADwAPAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAEgAAAAAAAAAAAAAAAwADAAMAAwADAAMAAQAAAAAAAAAAAAAAAAAAAAAAAAABAAEAAQABAAEABwAHAAcABwALAAQA"
        "BAAEAAQABAAEAAIAAgACAAIAAgAAAAAAAAAAAAgABgAGAAYABgAGAAUABQAFAAUACQAJAAMABAADAAQAAwAEAAEAAgABAAIAAQACAAEAAgAAAAIAAAAC"
        "AAAAAgAAAAIAAAACAAAAAgABAAIAAQACAAEAAgABAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAVAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgA"
        "AAAIAAAACAAIAAEABgABAAYAAQAGAAAAAAAAAAAAAAAAAA0ADAANAAwADQAMAA0ADAAQAAAAEAAAAAcABQAHAAUABwAFAAcABQAHAAUABwAFAA4AAAAL"
        "AAkACwARABMAEQATABEAEwAKAAoAEgACAAgAAgAKACIAAQAMAAQAAAABABIAAQABABAAAQAQ/yAAAgAgAAQAAABCAGQAAgAEAAD/lQAAAAAAAP9WAAAA"
        "AAABAA8AAwAIAA0ADwChAKIAowCkAKUApgCnAKsArAFvAXAAAgAFAA0ADQABAA8ADwABAKMAowABAKcApwABAKsArAABAAIADgADAAMAAQAIAAgAAQAN"
        "AA0AAgAOAA4AAwAPAA8AAgCeAJ8AAwChAKIAAQCjAKMAAgCkAKYAAQCnAKcAAgCrAKwAAgDDAMMAAwFvAXAAAQFxAXEAAwAAAAEAAAAKAHgApgAEREZM"
        "VAAaY3lybAAkZ3JlawAkbGF0bgAoAAQAAAAA//8AAAAAAAAALgAHQVpFIAA+Q1JUIAA+RlJBIAA2TU9MIAA2TkFWIAA2Uk9NIAA2VFJLIAA+AAD//wAB"
        "AAIAAP//AAEAAQAA//8AAQAAAANsaWdhABRsaWdhABpsaWdhACYAAAABAAEAAAAEAAAAAQAAAAEAAAACAAAAAQACAAYAKgAEAAAAAQAIAAEAQAABAAgA"
        "AgAGAA4AuwADAEcASgC5AAIASgAEAAAAAQAIAAEAHAABAAgAAgAGAA4AvAADAEcATQC6AAIATQABAAEARwAAAAEAAQAIAAMAAAAUAAMAAAAsAAJ3ZHRo"
        "AQEAAHdnaHQBAAABaXRhbAECAAIABgASACIAAQAAAAIBJgBLAAAAAwABAAIBBgGQAAACvAAAAAMAAgACASgAAAAAAAEAAAAA"
    ),
    "RobotoCondensed-Bold": (
        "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"
        "AAMAYf5aA4wEOgAEABsAMQAAQREhESETNxQOAiMiLgI1ESERFB4CMzI2NhMXDgIVFBYzMjY3FwYGIyImNTQ2NgJzARn++A9OKlN/VkJvUC0BGQ8dJhhC"
        "TSBMjSo2GxccFR8KGhVGNlN3HlMBBAM2+8YB4wJtuYhLLWGZawK8/UIsPygRRXn+pjwcNjskHCQNB50PHWpmM2FYAP//AC4AAAXUBzcGJgA4AAAABwCU"
        "AT4BNv//ACMAAATtBgEGJgBYAAAABwCUAL4AAP//ABAAAARHBzcGJgA6AAAABwCUAGMBNv//ABL+SwN+BgEGJgBaAAAABgCU/wD//wAQAAAERwcLBiYA"
        "OgAAAAcAZwBQATb//wBIAAAD/Qc2BiYAOwAAAAcAcgE4ATb//wBQAAADTAYABiYAWwAAAAcAcgDfAAD//wBIAAAD/QcvBiYAOwAAAAcAlwEcAUf//wBQ"
        "AAADTAX5BiYAWwAAAAcAlwDBABH//wBIAAAD/Qc3BiYAOwAAAAcAlQB1ATb//wBQAAADTAYBBiYAWwAAAAYAlRkA//8AQAPZARMGAAYGAAgAAP//AEAD"
        "2wJPBgEGBgADAAD//wB6AlUFCwNABgYAnwAAAAEAAAFyAKkAFQB2AAcAAQAAAAAAAAAAAAAAAAADAAEAAAAAAAAAHwA4AFsAtgElAYcBlwHDAe8CEgIo"
        "Aj4CSwJhAnECtQLIAvoDTQNqA6gD9AQIBGgEtQTBBM0E6AT8BRcFWwXvBhIGXAaWBsYG6AcEB0MHXwdtB5AHtgfKB/EICghJCHEIugjuCT8JUwl4CZQJ"
        "xAnkCf0KGwotCj0KTwpoCnQKgwrYCyALWguiC+AMBQxgDI0MqwzbDP8NDQ1cDYsNyQ4RDlkOgg7PDvUPJA8+D3APkA++D9wQFRAjEF0QjxCtEPYRMBGK"
        "EbsR0BJUEnoS4hMrEzcTSxPKE9cUAxQfFEwUkxSiFNcU7xUFFSYVOBVuFXoVixWcFa0V8hYnFj8WjRa3FwgXixfeGAsYUxibGOkZDBkaGTwZWBluGZ0Z"
        "3xoxGqcaxhrmGvwbEhssG0IbaxuPG7gbzhvWG94b6xv4HAwcIhw5HFAcZhxyHH4cpRy6HNYc7hz6HQodIB2+Hdcd7x3/HkMeah53HpgeuR7dHvIfHR9N"
        "H5gf6CAVICcgbiCKIKEgoSCpIOAhFyFLIWYhkyGfIashtyHDIc8h2yHnIfMh/yILIhciIyIvIjsiRyJTIl8iayJ3IoMijyKbIqcisyK/Issi1iLiIu0i"
        "+CMDIw8jGyMmIzIjPSNII1QjXyNrI3cjgiONI5kjpCOvI7ojxSPRI9wj5yPzI/4kCiQVJCEkLCRuJOEk7ST5JQUlECUcJSglNCU/JUslVyVjJW4leiWF"
        "JZElnSXeJjkmRSZQJlwmZyZzJn4miiaWJqImria6JsYm0ibeJuom9icCJw4nGSckJzAnPCdIJ1QnYCdsJ3gnhCeQJ5wnqCe0J8AnzCfYJ+Qn8Cf8KAgo"
        "FCgfKCsoNyhCKE4oWShlKHEofSiIKJQooCisKLcowyjPKNso5ijyKP4pCikVKSEpLSk5KUUpUSlcKWgpcyl/KYoplimiKa4puin9KkoqVipiKm4qeSqF"
        "KpEqnSqpKrUqwSrMKtQq3CrkAAAAAQAAAAMCDNEeoPRfDzz1ABsIAAAAAADE8BEuAAAAAOcwe/P6L/3VCFIIcwAAAAkAAgAAAAAAAAMjAGgB2AAAAhYA"
        "eAKRAEAEOQBMBAsAXQUbAGIEoQBJAUsAQAKWAHkClwA4A6EAGwPOAEIB9QAkAuMAeQJTAH8CqP//BAsAXwQLAJ4ECwBIBAsARAQLAD8ECwBhBAsAZQQL"
        "AEQECwBjBAsAWgIvAH8CBwA8A5MAPQQGAIYDogB7A5QAMwYhAE0ExwAXBH0AdgSPAFwEhQB2A+0AdgPPAHYErwBgBOkAdgIpAIMD7AAuBG0AdgPUAHYG"
        "EQB2BOYAdgTUAF4EjAB2BNQAWwRtAHcEUQBKBFcANASRAGsEnwAWBf8ALgR6ACEEVwAQBD4ASAIcAHADDAALAhwAIwMgADIDMwAVAqYANAPFAEoD9gBp"
        "A64ARwP3AEMD1ABOAp8AJgQHAEUD8ABhAgQAaAH2/8oD0wBoAgQAdQXvAGkD8ABiA/sASAP2AGkD+gBDAqYAaAOiADwCdAAYA+8AYQOXABsFEQAjA54A"
        "IQOQABIDngBQAmMAOAIGAK4CYwA1BHcAZQIrAH4EEQBiBDEAaAWKAFIDzQAZAgQAgARrAF4DvQBfBkcAVwMmAIMDlwBJA+EAfwZHAFcDqACoAxwAfwPH"
        "AGICrwA/Aq8AOAKnAGYEYwCEA3wAUAJGAIQB/gBhAq8AhwM/AHMDmABVBPsAYgVNAFUFoQBfA5IASQaLAA8DwABCBNEAXARDAHkEdwCBBdQASAQFAE0D"
        "/wBJA/kASQP/AGkEfwBDBQwAMQIYAH0ENAB7A/QAMAJJADEE4AB1A/kAZga7AGMGLABZAfgAbQIl/9kDnwB3A3IAUwOOAGsCHwB2AqoAeAJGACsDfwB7"
        "AvQANQLkAHkC5AB5BGIAlgVJAHoDJgAKAdQAawHMAEMB9ABPAaEATAMWAHQDHQBRAxQATwPCAEMEEwBpAuEAiAPEAIAFSgCAAgYAawaRAFkCRgBvAjIA"
        "VAMoACcECwBiBG4AdwPfAI0DkwA9A6IAewOVACgBtAAwBFwAHgRlACYGjwAmBo8AJgKvAD8CrwCHAq8AOAKvAD8B6QCDAdgAAALjAHkEowAUBKMAFAQO"
        "//gEVwA0AnT/8ATHABcExwAXBMcAFwTHABcExwAXBMcAFwSQAFwD7gB2A+4AdgPuAHYD7gB2Air/ogIqAIMCKv/AAir/lQTlAHYE1ABeBNQAXgTUAF4E"
        "1ABeBNQAXgSRAGsEkQBrBJEAawSRAGsEVwAQA8UASgPFAEoDxQBKA8UASgPFAEoDxQBKA60ARwPUAE4D1ABOA9QATgPUAE4CGP+aAhgAfQIY/7gCGP+N"
        "A/EAYgP7AEgD+wBIA/sASAP7AEgD+wBIA/AAYQPwAGED8ABhA/AAYQOQABIDkAASBMcAFwPFAEoExwAXA8UASgTHABcDxQBKBJAAXAOtAEcEkABcA60A"
        "RwSQAFwDrQBHBJAAXAOtAEcEhABjBIwAQwPuAHYD1ABOA+4AdgPUAE4D7gB2A9QATgPtAHYD1ABOA+4AdgPUAE4ErgBgBAYARQSuAGAEBgBFBK4AYAQG"
        "AEUErgBgBAYARQTpAHYD8ABhAir/zQIY/8UCKv/qAhj/4wIq/7sCGP+zAioAJQIEABkCKgB/BhYAgwP4AGgD7AAuAiT/sgRuAHYD0wBoA9MAdgIEAHUD"
        "0wB2AgQAXAPTAHYCmgB1A9MAdgLgAHUE5QB2A/EAYgTlAHYD8QBiBOUAdgPxAGID8f+oBNQAXgP7AEgE1ABeA/sASATUAF4D+wBIBG0AdwKmAGgEbQB3"
        "AqYAUwRtAHcCpgANBFEASgOhADwEUQBKA6EAPARRAEoDoQA8BFEASgOhADwEVwA0AnUAGARXADQCnQAYBJEAawPwAGEEkQBrA/AAYQSRAGsD8ABhBJEA"
        "awPwAGEEkQBrA/AAYQSRAGsD7wBhBf8ALgUQACMEVwAQA5AAEgRXABAEPwBIA50AUAQ/AEgDnQBQBD8ASAOdAFABSwBAApEAQAVJAHoAAQAAB2z+DAAA"
        "CGb6L/41CFIAAQAAAAAAAAAAAAAAAAAAAXIABAQSArwABQAABZoFMwAAAR8FmgUzAAAD0QBmAgAAAAIAAAAAAAAAAACAAAAHAAAgSgAAAAAAAAAAR09P"
        "RwBAACAlygYA/gAAZgeaAgAAAACTAAAAAAQ6BbAAAAAgAAMAAAACAAAAAwAAABQAAwABAAAAFAAEAc4AAABEAEAABQAEAH4AoACsAK0AvwDGAM8A5gDv"
        "AP4BDwERASUBJwEwAVMBZQFnAX4BfyARIBUgHiAiICcgMCAzIDogrCEiIhIiZSXK//8AAAAgAKAAoQCtAK4AwADHANAA5wDwAP8BEAESASYBKAExAVQB"
        "ZgFoAX8gECATIBcgICAlIDAgMiA5IKwhIiISImQlyv///+EAIv+/ABb/vgAAAAgAAAACAAD//gAA//wAAP/6AAD/8v9h//D/E+CMAADgieCI4IbgfuE9"
        "4HbgBt+R3qLeUdrtAAEAAAAAAAAAAAAAADoAAABEAAAAbgAAAIgAAACIAAAAiAAAAAAAAAAAAAAAwgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADJAMoA"
        "ywDMAM0AzgB+AMUA2ADZANoA2wDcAN0AfwCAAN4A3wDgAOEA4gCBAIIA4wDkAOUA5gDnAOgAgwCEAPIA8wD0APUA9gD3AIUAhgD4APkA+gD7APwAhwDE"
        "AIgAiQDGAIoBKwEsAS0BLgEvATAAiwExATIBMwE0ATUBNgE3ATgAjACNATkBOgE7ATwBPQE+AT8AjgCPAUABQQFCAUMBRAFFAJAAkQCeAJ8BcQAAAAAA"
        "FQECAAMAAQQJAAAAXgAAAAMAAQQJAAEAIABeAAMAAQQJAAIADgB+AAMAAQQJAAMASACMAAMAAQQJAAQAMADUAAMAAQQJAAUAJgEEAAMAAQQJAAYALgEq"
        "AAMAAQQJAAcAQAFYAAMAAQQJAAgADAGYAAMAAQQJAAkAJgGkAAMAAQQJAAsAFAHKAAMAAQQJAAwAFAHKAAMAAQQJAA0AXAHeAAMAAQQJAA4AVAI6AAMA"
        "AQQJABkAHgKOAAMAAQQJAQAADAKsAAMAAQQJAQEACgK4AAMAAQQJAQIADALCAAMAAQQJAQkACALOAAMAAQQJASYAEgLWAAMAAQQJASgACgLoAEMAbwBw"
        "AHkAcgBpAGcAaAB0ACAAMgAwADEAMQAgAEcAbwBvAGcAbABlACAASQBuAGMALgAgAEEAbABsACAAUgBpAGcAaAB0AHMAIABSAGUAcwBlAHIAdgBlAGQA"
        "LgBSAG8AYgBvAHQAbwAgAEMAbwBuAGQAZQBuAHMAZQBkAFIAZQBnAHUAbABhAHIARwBvAG8AZwBsAGUAOgBSAG8AYgBvAHQAbwAgAEMAbwBuAGQAZQBu"
        "AHMAZQBkACAAUgBlAGcAdQBsAGEAcgA6ADIAMAAxADYAUgBvAGIAbwB0AG8AIABDAG8AbgBkAGUAbgBzAGUAZAAgAFIAZQBnAHUAbABhAHIAVgBlAHIA"
        "cwBpAG8AbgAgADMALgAwADAAOAA7ACAAMgAwADIAMwBSAG8AYgBvAHQAbwBDAG8AbgBkAGUAbgBzAGUAZAAtAFIAZQBnAHUAbABhAHIAUgBvAGIAbwB0"
        "AG8AIABpAHMAIABhACAAdAByAGEAZABlAG0AYQByAGsAIABvAGYAIABHAG8AbwBnAGwAZQAuAEcAbwBvAGcAbABlAEMAaAByAGkAcwB0AGkAYQBuACAA"
        "UgBvAGIAZQByAHQAcwBvAG4ARwBvAG8AZwBsAGUALgBjAG8AbQBMAGkAYwBlAG4AcwBlAGQAIAB1AG4AZABlAHIAIAB0AGgAZQAgAEEAcABhAGMAaABl"
        "ACAATABpAGMAZQBuAHMAZQAsACAAVgBlAHIAcwBpAG8AbgAgADIALgAwAGgAdAB0AHAAOgAvAC8AdwB3AHcALgBhAHAAYQBjAGgAZQAuAG8AcgBnAC8A"
        "bABpAGMAZQBuAHMAZQBzAC8ATABJAEMARQBOAFMARQAtADIALgAwAFIAbwBiAG8AdABvAEMAbwBuAGQAZQBuAHMAZQBkAFcAZQBpAGcAaAB0AFcAaQBk"
        "AHQAaABJAHQAYQBsAGkAYwBCAG8AbABkAEMAbwBuAGQAZQBuAHMAZQBkAFIAbwBtAGEAbgADAAAAAAAA/2oAZAAAAAAAAAAAAAAAAAAAAAAAAAAAAAEA"
        "AgAIAAj//wAPAAEAAAAMAAAAAAAAAAIADQAiADsAAQBBAFsAAQBnAGcAAQBtAG0AAQByAHIAAQB+AH4AAQCAAIAAAQCDAIMAAQCGAIYAAQCIAJIAAQC5"
        "ALwAAgDEASoAAQEtAW4AAQAAAAEAAAAKAFQAjAAEREZMVAAaY3lybAAmZ3JlawAybGF0bgA+AAQAAAAA//8AAQABAAQAAAAA//8AAQACAAQAAAAA//8A"
        "AQADAAQAAAAA//8AAQAAAARrZXJuABprZXJuACJrZXJuAChrZXJuADAAAAACAAMAAgAAAAEAAwAAAAIAAwAAAAAAAgADAAEABAAKAAoAPBMeAAIACAAB"
        "AAgAAgAQAAAAAAAmE5IAAQAEAAEACQADAAgAoQCiAKQApQCmAW8BcAACAAAAAgAIAAIACgcKAAEA+AAEAAAAdwHqBvoG+gH4BigGNgZmBkQCFgZUBloG"
        "ZgNgA2oDlAaAA7YGoga6BvQDyAZOA/4ElASaBmAGYAZsBnIFAAa0BSoGtAVEBvoFegb6BvoG+gZmBmYGgAYoBigGKAYoBigGKAY2BkQGRAZEBkQGZgZm"
        "BmYGZgZmBroGTgZOBk4GTgZgBmwGbAZsBmwGbAa0BrQGKAYoBigGNgY2BjYGNgZmBkQGTgZEBk4GRAZOBkQGTgZEBk4GYAZUBloGWgZaBloGYAZgBmAG"
        "YAZmBmwGZgZsBmYGbAZyBnIGcgaABoAGoga6BrQGugb0BvQG9Ab6BvoAAQB3AAEAAwAIAAkAIgAkACUAJgAnACwALQAwADEAMgAzADUANwA4ADoAOwA8"
        "AEYARwBJAEwATgBPAFAAUwBVAFcAWABaAFwAoQCiAKQApQCmAMQAxQDHAMkAygDLAMwAzQDOAM8A0ADRANIA0wDZANoA2wDcAN0A4gDqAOsA7ADtAPIA"
        "8wD0APUA9gD3APwA/QD+AQABAgEEAQYBCAEKAQwBDgEPARABEQESARMBFAEVARYBFwEhAS8BMQEzATUBNwE6ATwBPgE/AUABQQFCAUMBRAFFAUcBSQFL"
        "AVQBVgFkAWYBZwFoAWkBawFtAW8BcAADADX/xQFU/8UBVv/FAAcANwAUADgAJQA6ABYA4gAWAWQAJQFmABYBaAAWAFIADf7vAA/+7wAi/0AAK/8vADUA"
        "FABC/94ARP/rAEX/6wBG/+sASP/rAFD/6wBS/+sAU//mAFb/6gBX/+gAWv/oAJH/6wCj/u8Ap/7vAKv+7wCs/u8Ayf9AAMr/QADL/0AAzP9AAM3/QADO"
        "/0AA4//eAOT/3gDl/94A5v/eAOf/3gDo/94A6f/rAOr/6wDr/+sA7P/rAO3/6wDz/+sA9P/rAPX/6wD2/+sA9//rAPj/6gD5/+oA+v/qAPv/6gD8/+gA"
        "/f/oAP7/QAD//94BAP9AAQH/3gEC/0ABA//eAQX/6wEH/+sBCf/rAQv/6wEN/+sBD//rARH/6wET/+sBFf/rARf/6wEZ/+sBG//rAR3/6wEf/+sBLf8v"
        "AUH/6wFD/+sBRf/rAVQAFAFWABQBWf/qAVv/6gFd/+oBX//qAWH/6gFj/+oBZ//oAAIAVQAOAH7+3AAKADX/3wA3/+QAOP/sADr/3QDi/90BVP/fAVb/"
        "3wFk/+wBZv/dAWj/3QAIADX/zQA3/+0AOv/QAOL/0AFU/80BVv/NAWb/0AFo/9AABAAKABQAPgARAFP/4gBeABMADQAr/+4ANv/uAN7/7gDf/+4A4P/u"
        "AOH/7gEt/+4BWP/uAVr/7gFc/+4BXv/uAWD/7gFi/+4AJQADABAACAAQAAoAFAA+ABIARP/oAEX/6ABG/+gASP/oAFL/6ABeABMAkf/oAKEAEACiABAA"
        "pAAQAKUAEACmABAA6f/oAOr/6ADr/+gA7P/oAO3/6AEF/+gBB//oAQn/6AEL/+gBDf/oAQ//6AER/+gBE//oARX/6AEX/+gBGf/oARv/6AEd/+gBH//o"
        "AW8AEAFwABAAAQCi/5kAGQBE/+wARf/sAEb/7ABI/+wAUv/sAJH/7ADp/+wA6v/sAOv/7ADs/+wA7f/sAQX/7AEH/+wBCf/sAQv/7AEN/+wBD//sARH/"
        "7AET/+wBFf/sARf/7AEZ/+wBG//sAR3/7AEf/+wACgBQ/+IAogAXAPP/4gD0/+IA9f/iAPb/4gD3/+IBQf/iAUP/4gFF/+IABgAN/4QAD/+EAKP/hACn"
        "/4QAq/+EAKz/hAANACv/7AA2/+wA3v/sAN//7ADg/+wA4f/sAS3/7AFY/+wBWv/sAVz/7AFe/+wBYP/sAWL/7AArAET/mQBF/5kARv+ZAEj/mQBJAAEA"
        "TAABAE0AAQBQ/3AAUv+ZAFT/GwBYAAsAkf+ZAOn/mQDq/5kA6/+ZAOz/mQDt/5kA8/9wAPT/cAD1/3AA9v9wAPf/cAEF/5kBB/+ZAQn/mQEL/5kBDf+Z"
        "AQ//mQER/5kBE/+ZARX/mQEX/5kBGf+ZARv/mQEd/5kBH/+ZAUH/cAFD/3ABRf9wAU3/GwFP/xsBUf8bAVP/GwADACD/sABV/+8AWP/fAAMACv/mAD7/"
        "9ABe/+8AAgBH/+4AWP/qAAEAov/AAAEAWP/BAAEAWP/LAAEAov+JAAEAfv/fAAEAov+RAAMARwAUAFUAMgBYABEACAAB/8UAU/+/AFj/0QBq/2gAef9s"
        "AH7/QwCD/6sAhv+hAAQACgAPAD4ADABT/+sAXgAOAAEARwANAA4AB//iAAoAFAAL/88APgASAEf/6gBT/9gAVf/qAF4AEwBq/64Aef/NAH7/oACD/8EA"
        "hv/AAKr/0wABAFj/5QABAFgACwACBSAABAAABjgI9AAbABgAAAAAAAD/6wAAAAAAAAAAAAAAAAAA/9UAAAAAAAD/h/+s/+kAAAAA/+oAAP/qAAAAAAAA"
        "AAAAEgAAAAAAAAAAAAAAAAAA/+QAAAAAAAAAAP/jAAAAAAAAAAAAAAARAAAAAP/rAAAAAAAA//X/9P/v/9H/zv+I/2sAAAAA/9gAAP+IAAAAAAAM/7MA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/8f/uAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/+0AAAAA/+//7QAAAAD/5gAAAAAAAAAAAAAAAAAU"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/8//yAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/8f+nAAAA"
        "AAAAAAAAAAAAAAAAAP/wAAAAAAAA/+sAAAAAAAD/6gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAP+vAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA//MAAP/xAAD/8QAAAAAAAAAPAAAAAAAAAAD/WwAAAAAAAAAAAAAAAAAAAAAAAAAA/8X/"
        "iP/OAAD/pgAA/+wAAAAAAAD/pAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/j/7//a//B/9n/v/+g/9j/7AAAABL/xv/wABH/GgARAAD/av/iABL/oAAN"
        "/+kAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/jAAAAAAAAAAAAAAAAAAAAAP/AAAAAEwAA//EAAP/nAAD/hQAA/uoAAAAA/6IAAP8xAAAA"
        "AAAA/zMAAAAAAAAAAP/k/6f/if9Z/77/MwAA/6b/rgAAABD/s//wAA/+/wAQAAD+8f/EABD/JwAA/7MAAAAA/+H/1f/f/+3/4QAAAAAAAAAAAAAAAAAA"
        "AAD/cgAOAAD/xAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/1AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/+0AAP/iAAD/3AAAAAAA"
        "EgAQAAAAAAAAAAD/VAAAAAAAAAAAAAAAAAAAAAAAAP/m/+sADQAA/+3/6wAAAAD/5QAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAD/9f/jAAAAAAAAAAAAAAAAAAAAAP/xAAAAAAAA//EAAAAA//AAAAAAAAD/8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AP/h/+YAAAAA/+n/5QAA////2AAAAAAAAAAAAAAAAAAAAAD/XgAAAAAAAAAAAAAAAP/z/9T/tf/S/+T/0gAAAAD/9QAAAAAAAAAAAAD/KQAAAAD/ZgAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/8kAAAAAAAAAAP/lAAAAAAAA/+gAAAAAAAAAAAAA//P/T//1AAD/8wAAAAAADwAAAAAAAAAAAAD+"
        "bgAA/9wAAAAAAAD/SP/OAAAAAP/n/+YAAAAA/+v/6wAAAAD/4QAAAAAAAAAAAAAAAAAAAAD/ZgAAAA4AAAAAAAAAAAAA/+wAAAAAAAD/2QAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAuAAMAAwAAAAgACAABACIAJgACACkAMQAHADUAOwAQAEIARAAXAEYARgAaAEkASQAbAE4AUQAcAFMA"
        "UwAgAFcAVwAhAFkAWwAiAIcAhwAlAKEAogAmAKQApgAoAMQAxQArAMcAxwAtAMkA7QAuAPIA9wBTAPwBDABZAQ4BFwBqASABIgB0ASQBJAB3ASYBJgB4"
        "ASgBKAB5ASoBKgB6AS0BLQB7AS8BLwB8ATEBMQB9ATMBMwB+ATUBNQB/ATcBNwCAATkBRQCBAUcBRwCOAUkBSQCPAUsBSwCQAVQBVACRAVYBVgCSAVgB"
        "WACTAVoBWgCUAVwBXACVAV4BXgCWAWABYACXAWIBYgCYAWQBZACZAWYBcACaAAIAdAADAAMACgAIAAgACgAiACIAAgAjACMAFwAkACQADAAmACYABAAp"
        "ACoAAQArACsABwAsACwAFQAtAC0ADQAuAC8AAQAxADEAGAA1ADUADgA2ADYABwA3ADcAFgA4ADgADwA5ADkAGQA6ADoACwA7ADsAEgBCAEIAAwBDAEMA"
        "EwBEAEQAEABGAEYABQBJAEkACABOAE8ACABQAFAABgBRAFEAEwBTAFMAEQBXAFcACQBZAFkAGgBaAFoACQBbAFsAFACHAIcAEwChAKIACgCkAKYACgDH"
        "AMcADgDJAM4AAgDPAM8ADADQANMABADUANgAAQDeAOEABwDiAOIACwDjAOgAAwDpAOkAEADqAO0ABQDyAPIACADzAPcABgD8AP0ACQD+AP4AAgD/AP8A"
        "AwEAAQAAAgEBAQEAAwECAQIAAgEDAQMAAwEEAQQADAEFAQUAEAEGAQYADAEHAQcAEAEIAQgADAEJAQkAEAEKAQoADAELAQsAEAEOAQ4ABAEPAQ8ABQEQ"
        "ARAABAERAREABQESARIABAETARMABQEUARQABAEVARUABQEWARYABAEXARcABQEgASAAAQEhASEACAEiASIAAQEkASQAAQEmASYAAQEoASgAAQEqASoA"
        "AQEtAS0ABwEvAS8AFQExATEADQEzATMADQE1ATUADQE3ATcADQE5ATkAAQE6AToACAE7ATsAAQE8ATwACAE9AT0AAQE+AT8ACAFBAUEABgFDAUMABgFF"
        "AUUABgFHAUcAEQFJAUkAEQFLAUsAEQFUAVQADgFWAVYADgFYAVgABwFaAVoABwFcAVwABwFeAV4ABwFgAWAABwFiAWIABwFkAWQADwFmAWYACwFnAWcA"
        "CQFoAWgACwFpAWkAEgFqAWoAFAFrAWsAEgFsAWwAFAFtAW0AEgFuAW4AFAFvAXAACgABAAMBbwAKAAAAAAAAAAAACgAAAAAAAAAAAA8AEgAPAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMAAAABAAAAAAAAAAEAAAAAABUAAAAAAAAAAAABAAAAAQAAAA0AEAAHABQADgAWAAsAEQAAAAAA"
        "AAAAAAAAAAAEAAAAAgACAAIAAAACAAAAAAAAAAAAAAAIAAgABgAIAAIAAAAMAAAABQAJAAAAFwAJABMAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABAAIAAAAAAAAA"
        "AAAAAAAAAAAAAAAAAAAAAAAAEgASAAAACgAKAA8ACgAKAAoADwAAAAAAAAAPAA8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        "AAAAAAASAAAAAAAAAAAAAAADAAMAAwADAAMAAwABAAAAAAAAAAAAAAAAAAAAAAAAAAEAAQABAAEAAQAHAAcABwAHAAsABAAEAAQABAAEAAQAAgACAAIA"
        "AgACAAAAAAAAAAAACAAGAAYABgAGAAYABQAFAAUABQAJAAkAAwAEAAMABAADAAQAAQACAAEAAgABAAIAAQACAAAAAgAAAAIAAAACAAAAAgAAAAIAAAAC"
        "AAEAAgABAAIAAQACAAEAAgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABUAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAACAAAAAgAAAAIAAgAAQAGAAEA"
        "BgABAAYAAAAAAAAAAAAAAAAADQAMAA0ADAANAAwADQAMABAAAAAQAAAABwAFAAcABQAHAAUABwAFAAcABQAHAAUADgAAAAsACQALABEAEwARABMAEQAT"
        "AAoACgASAAIACAACAAoAIgABAAwABAAAAAEAEgABAAEAEAABABD/CQACACAABAAAAEIAZAACAAQAAP/ZAAAAAAAA/uYAAAAAAAEADwADAAgADQAPAKEA"
        "ogCjAKQApQCmAKcAqwCsAW8BcAACAAUADQANAAEADwAPAAEAowCjAAEApwCnAAEAqwCsAAEAAgAOAAMAAwABAAgACAABAA0ADQACAA4ADgADAA8ADwAC"
        "AJ4AnwADAKEAogABAKMAowACAKQApgABAKcApwACAKsArAACAMMAwwADAW8BcAABAXEBcQADAAEAAAAKAHgApgAEREZMVAAaY3lybAAkZ3JlawAkbGF0"
        "bgAoAAQAAAAA//8AAAAAAAAALgAHQVpFIAA+Q1JUIAA+RlJBIAA2TU9MIAA2TkFWIAA2Uk9NIAA2VFJLIAA+AAD//wABAAIAAP//AAEAAQAA//8AAQAA"
        "AANsaWdhABRsaWdhABpsaWdhACYAAAABAAEAAAAEAAAAAQAAAAEAAAACAAAAAQACAAYAKgAEAAAAAQAIAAEAQAABAAgAAgAGAA4AuwADAEcASgC5AAIA"
        "SgAEAAAAAQAIAAEAHAABAAgAAgAGAA4AvAADAEcATQC6AAIATQABAAEARwAAAAEAAQAIAAMAAAAUAAMAAAAsAAJ3ZHRoAQEAAHdnaHQBAAABaXRhbAEC"
        "AAIABgASAB4AAQAAAAIBJgBLAAAAAQABAAABCQK8AAAAAwACAAIBKAAAAAAAAQAAAAA="
    ),
}


# ----------------------------------------------------------------------------
# Example layout (Help > Load Example Layout / Save Example .layout File)
# ----------------------------------------------------------------------------
EXAMPLE_LAYOUT = r'''FrameWidgetClass {
 Name "ExampleSettingsMenu"
 Slot FrameWidgetSlot "{B13D6509E6E9E257}" {
  Anchor 0 0 1 1
  PositionX 0
  OffsetLeft 0
  PositionY 0
  OffsetTop 0
  SizeX 0
  OffsetRight 0
  SizeY 0
  OffsetBottom 0
 }
 {
  BlurWidgetClass "{8AEC451D8974AD2A}" : "{352322057FD78AE1}UI/layouts/WidgetLibrary/BaseElements/WLib_Blur.layout" {
   Name "Background"
   Slot FrameWidgetSlot "{B2C0B9004BEFDA30}" {
    Anchor 0 0 1 1
    PositionX 0
    OffsetLeft 0
    PositionY 0
    OffsetTop 0
    SizeX 1920
    OffsetRight 0
    SizeY 1080
    OffsetBottom 0
   }
  }
  PanelWidgetClass "{4E411412590346BD}" {
   Name "Window"
   Slot FrameWidgetSlot "{DD0FBCC28C05857E}" {
    Anchor 0.5 0.5 0.5 0.5
    PositionX 0
    OffsetLeft 0
    PositionY 0
    OffsetTop 0
    SizeX 800
    OffsetRight -800
    SizeY 700
    OffsetBottom -700
    Alignment 0.5 0.5
   }
   Color 0.0072 0.0072 0.0072 0.92
   {
    TextWidgetClass "{79CECA981A311CD8}" : "{9D643D214767D616}UI/layouts/WidgetLibrary/TextWidgets/Text_Heading2.layout" {
     Name "Title"
     Slot FrameWidgetSlot "{69C5D53C7B74F1B4}" {
      PositionX 40
      OffsetLeft 40
      PositionY 30
      OffsetTop 30
      SizeX 720
      OffsetRight -760
      SizeY 50
      OffsetBottom -80
     }
     Text "Game Settings"
    }
    ImageWidgetClass "{25C53B0CB43387AC}" : "{199E5807E8619522}UI/layouts/WidgetLibrary/WLib_Separator.layout" {
     Name "TitleLine"
     Slot FrameWidgetSlot "{00B85B0A81E82BC3}" {
      Anchor 0 0 1 0
      PositionX 40
      OffsetLeft 40
      PositionY 90
      OffsetTop 90
      SizeX 720
      OffsetRight 40
      SizeY 2
      OffsetBottom -92
     }
    }
    VerticalLayoutWidgetClass "{A87A69AED4C504DA}" {
     Name "SettingsList"
     Slot FrameWidgetSlot "{FAA46F5898120A80}" {
      PositionX 40
      OffsetLeft 40
      PositionY 120
      OffsetTop 120
      SizeX 720
      OffsetRight -760
      SizeY 430
      OffsetBottom -550
     }
     {
      ButtonWidgetClass "{050153A50A2E9986}" : "{5D5055E10FD00549}UI/layouts/WidgetLibrary/ToolBoxes/WLib_Checkbox.layout" {
       Name "ShowHud"
       Slot LayoutSlot "{3B827417898EAE1A}" {
        HorizontalAlign 3
        VerticalAlign 0
        Padding 0 4 0 4
       }
       components {
        SCR_CheckboxComponent "{546A9B7B0A8AD927}" {
         m_bUseLabel 1
         m_sLabel "Show HUD"
        }
       }
      }
      ButtonWidgetClass "{9E8F0FB9B66C0CB4}" : "{4A41296C0E9A889F}UI/layouts/WidgetLibrary/WLib_Slider.layout" {
       Name "Volume"
       Slot LayoutSlot "{19C85F2D2F161A06}" {
        HorizontalAlign 3
        VerticalAlign 0
        Padding 0 4 0 4
       }
       components {
        SCR_SliderComponent "{548294960C7399D9}" {
         m_bUseLabel 1
         m_sLabel "Master volume"
         m_fMinValue 0
         m_fMaxValue 100
         m_fStep 1
         m_fValue 80
        }
       }
      }
      ButtonWidgetClass "{8AB5452F3277ADF0}" : "{C9DF0E6590F6C388}UI/layouts/WidgetLibrary/SpinBox/WLib_SpinBox.layout" {
       Name "Difficulty"
       Slot LayoutSlot "{C640DB0156503BBB}" {
        HorizontalAlign 3
        VerticalAlign 0
        Padding 0 4 0 4
       }
       components {
        SCR_SpinBoxComponent "{5472C6CBC0640458}" {
         m_sLabel "Difficulty"
        }
       }
      }
      ButtonWidgetClass "{6A66C0C28ECA9D93}" : "{0022F0B45ADBC5AC}UI/layouts/WidgetLibrary/EditBox/WLib_EditBox.layout" {
       Name "PlayerName"
       Slot LayoutSlot "{CDA6CC3D395EC7D2}" {
        HorizontalAlign 3
        VerticalAlign 0
        Padding 0 4 0 4
       }
       components {
        SCR_EditBoxComponent "{547290FFBD5B33E9}" {
         m_sLabel "Callsign"
        }
       }
      }
      TextWidgetClass "{D73BD7BB5146A139}" : "{B537936D5B7E2BA1}UI/layouts/WidgetLibrary/TextWidgets/Text_BodySmall.layout" {
       Name "LoadLabel"
       Slot LayoutSlot "{F6A54A7A897017EC}" {
        HorizontalAlign 3
        VerticalAlign 0
        Padding 0 12 0 4
       }
       Text "Loading map data..."
      }
      SizeLayoutWidgetClass "{7651E834534E6E39}" : "{8C63C2E7AE0092B7}UI/layouts/WidgetLibrary/WLib_ProgressBar.layout" {
       Name "LoadBar"
       Slot LayoutSlot "{17B351EB91E99AE8}" {
        HorizontalAlign 3
        VerticalAlign 0
       }
       components {
        SCR_WLibProgressBarComponent "{5570DACE374D2D4B}" {
         m_fValue 0.45
        }
       }
      }
     }
    }
    HorizontalLayoutWidgetClass "{D5E1018DC71319C9}" {
     Name "Buttons"
     Slot FrameWidgetSlot "{29CF0B09AE697F1B}" {
      Anchor 1 1 1 1
      PositionX -40
      OffsetLeft -40
      PositionY -40
      OffsetTop -40
      SizeX 420
      OffsetRight -380
      SizeY 50
      OffsetBottom -10
      Alignment 1 1
     }
     {
      ButtonWidgetClass "{F414E30CFD7299DB}" : "{08CF3B69CB1ACBC4}UI/layouts/WidgetLibrary/Buttons/WLib_NavigationButton.layout" {
       Name "BackButton"
       Slot LayoutSlot "{A168F18432A33D4C}" {
        HorizontalAlign 0
        VerticalAlign 3
        Padding 0 0 10 0
        SizeMode Fill
       }
       components {
        SCR_InputButtonComponent "{5D346C3DD81D95CD}" {
         m_sLabel "Back"
         m_sActionName "MenuBack"
        }
       }
      }
      ButtonWidgetClass "{D1193C639B844643}" : "{75C912A1C89BE6C2}UI/layouts/WidgetLibrary/Buttons/WLib_ButtonText.layout" {
       Name "ApplyButton"
       Slot LayoutSlot "{84C24EBFD4138873}" {
        HorizontalAlign 0
        VerticalAlign 3
        SizeMode Fill
       }
       components {
        SCR_ButtonTextComponent "{5548F0143AE99095}" {
         m_sText "Apply"
        }
       }
      }
     }
    }
   }
  }
  ImageWidgetClass "{0972796BAF775211}" {
   Name "Logo"
   Slot FrameWidgetSlot "{B9568C90C2BA6919}" {
    PositionX 40
    OffsetLeft 40
    PositionY 40
    OffsetTop 40
    SizeX 128
    OffsetRight -168
    SizeY 128
    OffsetBottom -168
   }
   Color 0.01 0.01 0.01 0.8
  }
  TextWidgetClass "{96F3AB4B26EAD845}" : "{B537936D5B7E2BA1}UI/layouts/WidgetLibrary/TextWidgets/Text_BodySmall.layout" {
   Name "VersionText"
   Slot FrameWidgetSlot "{A8B75FDE1CBA6C6D}" {
    Anchor 1 1 1 1
    PositionX -20
    OffsetLeft -20
    PositionY -20
    OffsetTop -20
    SizeX 300
    OffsetRight -280
    SizeY 30
    OffsetBottom -10
    Alignment 1 1
   }
   Text "Example UI v1.0"
   "Horizontal Alignment" Right
  }
 }
}
'''


# ----------------------------------------------------------------------------
# Widget & Scripting Guide (shown by Help > Widget & Scripting Guide / F1)
# ----------------------------------------------------------------------------
GUIDE_MD = r'''# Reforger UI Designer: Widget & Scripting Guide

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
'''


if __name__ == "__main__":
    Designer().mainloop()
