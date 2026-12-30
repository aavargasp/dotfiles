# Copyright (c) 2010 Aldo Cortesi
# Copyright (c) 2010, 2014 dequis
# Copyright (c) 2012 Randall Ma
# Copyright (c) 2012-2014 Tycho Andersen
# Copyright (c) 2012 Craig Barnes
# Copyright (c) 2013 horsik
# Copyright (c) 2013 Tao Sauvage
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in
# all copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

from libqtile import bar, layout, widget, hook, qtile
from libqtile.config import Click, Drag, Group, Key, Match, hook, Screen, KeyChord
from libqtile.lazy import lazy
from libqtile.utils import guess_terminal
from libqtile.dgroups import simple_key_binder
from qtile_extras import widget
from qtile_extras.widget.decorations import RectDecoration
from qtile_extras.widget.groupbox2 import Box, GroupBoxRule
from colors import mocha, ACCENT
from libqtile import pangocffi
from libqtile.backend.base import drawer
import os
import subprocess
import threading

# UI scale from Xft.dpi (set in ~/.xprofile: 192 on the laptop alone, unset = 96 docked)
def ui_dpi():
    try:
        out = subprocess.run(["xrdb", "-query"], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            if line.startswith("Xft.dpi:"):
                return int(float(line.split()[1]))
    except Exception:
        pass
    return 96

DPI = ui_dpi()

def px(n):
    return round(n * DPI / 96)

# rofi theme (catppuccin-bar) sizes are in em, so -dpi scales everything
ROFI = f"rofi -dpi {DPI} -modi drun,run -show drun"   # apps + run (Ctrl+Tab); windows = Alt+Tab
ROFI_WINDOWS = f"rofi -dpi {DPI} -modi window -show window"   # windows only
OSD = os.path.expanduser("~/.local/bin/osd")   # volume/brightness popups (dunst)
CLIPBOARD = ["clipcat-menu", f"--rofi-extra-arguments=-dpi,{DPI}"]   # "=": else -dpi is read as its own option; clipcatd: Qtile autostart


mod = "mod4" #aka Windows key
terminal = "kitty"
mod1 = "mod1" #alt key
filemanager = "thunar"
SHOT = os.path.expanduser("~/.local/bin/screenshot")   # maim → file + clipboard → satty preview

# Sticky windows

sticky_windows = []

@lazy.function
def toggle_sticky_windows(qtile, window=None):
    if window is None:
        window = qtile.current_screen.group.current_window
    if window in sticky_windows:
        sticky_windows.remove(window)
    else:
        sticky_windows.append(window)
    return window

@hook.subscribe.setgroup
def move_sticky_windows():
    for window in sticky_windows:
        window.togroup()
    return

@hook.subscribe.client_killed
def remove_sticky_windows(window):
    if window in sticky_windows:
        sticky_windows.remove(window)

# Below is an example how to make Firefox Picture-in-Picture windows automatically sticky.
@hook.subscribe.client_managed
def auto_sticky_windows(window):
    info = window.info()
    if (info['wm_class'] == ['Toolkit', 'firefox']
            and info['name'] == 'Picture-in-Picture'):
        sticky_windows.append(window)

# █▄▀ █▀▀ █▄█ █▄▄ █ █▄░█ █▀▄ █▀
# █░█ ██▄ ░█░ █▄█ █ █░▀█ █▄▀ ▄█

# Monitors in desk order (left → right by position), not Qtile's index order; no wrap-around
def _monitor_beside(qtile, step):
    order = sorted(qtile.screens, key=lambda s: (s.x, s.y))
    i = order.index(qtile.current_screen) + step
    return order[i] if 0 <= i < len(order) else None

@lazy.function
def focus_monitor(qtile, step):
    target = _monitor_beside(qtile, step)
    if target:
        qtile.focus_screen(target.index, warp=False)
        qtile.warp_to_screen()   # pointer to its centre, else follow-mouse focus pulls it back

@lazy.function
def send_to_monitor(qtile, step):
    target = _monitor_beside(qtile, step)
    if target and qtile.current_window:
        qtile.current_window.toscreen(target.index)   # you stay on this monitor

# Super+/ cheatsheet: every key from the live config (desc=), grouped, + reminders for non-Qtile keys
_MODS = [("mod4", "Super"), ("control", "Ctrl"), ("mod1", "Alt"), ("shift", "Shift")]
_KEYNAMES = {"comma": ",", "period": ".", "grave": "`", "slash": "/", "space": "Space", "Return": "Enter"}
_SECTIONS = ["Launchers", "Windows", "Workspaces", "Monitors", "Layouts", "Session", "Screenshots"]
_FAMILIES = [("h", "l", "j", "k"), ("comma", "period")]   # shown as one line per modifier set
_REMINDERS = [
    ("Super + left-drag", "Move window (floats it)"), ("Super + right-drag", "Resize window"),
    ("Super + middle-click", "Bring floating window to front"),
    ("rofi Ctrl+Tab", "Switch apps / run"),
    ("satty Ctrl+C / Ctrl+S", "Copy / save screenshot (close = discard)"),
    ("Rainy75 Fn+F6…F12", "Print, prev/play/next, mute/vol−/vol+ (Fn+M 3 s = Mac mode)"),
]

def _key_section(k):
    m, key = set(k.modifiers), k.key
    if key == "Print" or (key == "s" and m & {"shift", "control"}):
        return "Screenshots"
    if key == "Tab" and "control" in m:
        return "Layouts"
    if key == "Tab" and "mod4" in m:
        return "Workspaces"
    if key in ("comma", "period", "p"):
        return "Monitors"
    if key in ("slash", "r") or (key == "q" and "shift" in m):
        return "Session"
    if key in ("h", "j", "k", "l", "n", "f", "m", "v", "q", "s"):
        return "Windows"
    return "Launchers"

def _keyname(key):
    return _KEYNAMES.get(key, key.upper() if len(key) == 1 else key)

def _merge(items):
    """(mods, key, desc) → (combo, desc); H/L/J/K and ,/. with the same mods become one line."""
    out, done = [], set()
    for mods, key, desc in items:
        fam = next((f for f in _FAMILIES if key in f), None)
        if not fam:
            out.append((_combo(mods, [key]), desc))
            continue
        tag = (fam, frozenset(mods))
        if tag in done:
            continue
        done.add(tag)
        group = {k: d for m, k, d in items if k in fam and frozenset(m) == tag[1]}
        keys_ = [k for k in fam if k in group]
        words = [group[k].split() for k in keys_]   # "Focus left" + "Focus right" → "Focus left/right"
        out.append((_combo(mods, keys_), " ".join(words[0][:-1] + ["/".join(w[-1] for w in words)])))
    return out

def _combo(mods, keys_):
    return " + ".join([n for m, n in _MODS if m in mods] + ["/".join(_keyname(k) for k in keys_)])

@lazy.function
def show_keys(qtile):
    items = {s: [] for s in _SECTIONS}
    for k in qtile.config.keys:
        if k.key.isdigit() or k.key.startswith("XF86"):
            continue   # digits collapsed below; media/volume/brightness keys are obvious
        items[_key_section(k)].append((k.modifiers, k.key, k.desc))
    rows = {s: _merge(v) for s, v in items.items()}
    ws = [r for r in rows["Workspaces"] if r[0].endswith("+ Tab")]
    if len(ws) == 2:   # Super+Tab / Super+Shift+Tab → one line
        rows["Workspaces"] = [r for r in rows["Workspaces"] if r not in ws]
        rows["Workspaces"].insert(0, ("Super + (Shift) + Tab", "Next / previous workspace (skips empty)"))
    rows["Screenshots"] = [(c, d.removeprefix("Screenshot: ")[:1].upper() + d.removeprefix("Screenshot: ")[1:]) for c, d in rows["Screenshots"]]
    rows["Workspaces"] += [("Super + 1…9", "Go to workspace (again = back to the last one)"),
                           ("Super + Shift + 1…9", "Send window to workspace (stay here)")]
    lines = []
    for sec in _SECTIONS + ["Mouse, apps, keyboard"]:
        lines.append(f"── {sec} ──")
        lines += [f"{c:<26}{d}" for c, d in (rows.get(sec) or _REMINDERS)]
        lines.append("")
    p = subprocess.Popen(["rofi", "-dmenu", "-i", "-no-custom", "-p", "keys", "-dpi", str(DPI), "-theme-str",
                          'window { width: 60em; } listview { lines: 24; } element-text { font: "monospace 10"; }'],
                         stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
    threading.Thread(target=p.communicate, args=("\n".join(lines),), daemon=True).start()   # don't block Qtile

keys = [
    Key([mod], "p", lazy.spawn("autorandr --change"), desc="Apply monitor layout (autorandr; laptop: Fn projector key)"),
    # A list of available commands that can be bound to keys can be found
    # at https://docs.qtile.org/en/latest/manual/config/lazy.html
    # Switch between windows
    Key([mod], "h", lazy.layout.left(), desc="Focus left"),
    Key([mod], "l", lazy.layout.right(), desc="Focus right"),
    Key([mod], "j", lazy.layout.down(), desc="Focus down"),
    Key([mod], "k", lazy.layout.up(), desc="Focus up"),
    # Move windows between left/right columns or move up/down in current stack.
    # Moving out of range in Columns layout will create new column.
    Key([mod, "shift"], "h", lazy.layout.shuffle_left(), desc="Move window left"),
    Key([mod, "shift"], "l", lazy.layout.shuffle_right(), desc="Move window right"),
    Key([mod, "shift"], "j", lazy.layout.shuffle_down(), desc="Move window down"),
    Key([mod, "shift"], "k", lazy.layout.shuffle_up(), desc="Move window up"),
    # Grow windows. If current window is on the edge of screen and direction
    # will be to screen edge - window would shrink.
    Key([mod, "control"], "h", lazy.layout.grow_left(), desc="Grow window left"),
    Key([mod, "control"], "l", lazy.layout.grow_right(), desc="Grow window right"),
    Key([mod, "control"], "j", lazy.layout.grow_down(), desc="Grow window down"),
    Key([mod, "control"], "k", lazy.layout.grow_up(), desc="Grow window up"),
    Key([mod], "n", lazy.layout.normalize(), desc="Reset window sizes"),
    Key([mod], "f", lazy.window.toggle_fullscreen(), desc="Fullscreen on/off"),
    Key([mod], "m", lazy.window.toggle_maximize(), desc="Maximize on/off (bar stays)"),
    Key([mod], "v", lazy.window.toggle_floating(), desc="Floating on/off"),
    Key([mod], "Return", lazy.spawn(terminal), desc="Terminal"),
    Key([mod], "Tab", lazy.screen.next_group(skip_empty=True), desc="Next workspace (skips empty)"),
    Key([mod, "shift"], "Tab", lazy.screen.prev_group(skip_empty=True), desc="Previous workspace (skips empty)"),
    Key([mod, "control"], "Tab", lazy.next_layout(), desc="Next layout (this workspace)"),
    Key([mod], "q", lazy.window.kill(), desc="Close window"),
    Key([mod, "control"], "r", lazy.reload_config(), desc="Reload Qtile config"),
    Key([mod], "slash", show_keys(), desc="Keybind cheatsheet (this list)"),
    Key([mod, "shift"], "q", lazy.spawn(os.path.expanduser("~/.local/bin/powermenu")), desc="Power menu (log out / suspend / reboot / shut down)"),
    # Super+Ctrl+Q reserved for the screen locker (= Ctrl+Cmd+Q on macOS)
    Key([mod], "space", lazy.spawn(ROFI), desc="Apps / run launcher (Ctrl+Tab switches)"),
    Key([mod, "shift"], "space", lazy.spawn("1password --quick-access"), desc="1Password Quick Access (= Cmd+Shift+Space on macOS)"),
    Key([mod], "b", lazy.spawn("brave"), desc="Browser (Brave)"),
    Key([mod1], "Tab", lazy.spawn(ROFI_WINDOWS), desc="Window switcher (all workspaces)"),
    Key([mod, "shift"], "c", lazy.spawn(CLIPBOARD), desc="Clipboard history"),
    Key([mod], "grave", lazy.spawn("dunstctl history-pop"), desc="Show last notification again"),
    Key([mod, "shift"], "grave", lazy.spawn("dunstctl close-all"), desc="Close all notifications"),


##CUSTOM
    Key([], "XF86AudioRaiseVolume", lazy.spawn(f"{OSD} vol-up"), desc="Volume up"),
    Key([], "XF86AudioLowerVolume", lazy.spawn(f"{OSD} vol-down"), desc="Volume down"),
    Key([], "XF86AudioMute", lazy.spawn(f"{OSD} vol-mute"), desc="Mute"),
    Key([], "XF86AudioPlay", lazy.spawn("playerctl play-pause"), desc="Media: play/pause"),
    Key([], "XF86AudioPrev", lazy.spawn("playerctl previous"), desc="Media: previous"),
    Key([], "XF86AudioNext", lazy.spawn("playerctl next"), desc="Media: next"),
    Key([], "XF86MonBrightnessUp", lazy.spawn(f"{OSD} bright-up"), desc="Brightness up"),
    Key([], "XF86MonBrightnessDown", lazy.spawn(f"{OSD} bright-down"), desc="Brightness down"),
    
##Misc keybinds
    Key([], "Print", lazy.spawn(f"{SHOT} area"), desc="Screenshot: area / click a window (laptop Fn+F12, Rainy75 Fn+F6)"),
    Key([mod, "shift"], "s", lazy.spawn(f"{SHOT} area"), desc="Screenshot: area / click a window"),
    Key([mod, "control"], "s", lazy.spawn(f"{SHOT} monitor"), desc="Screenshot: monitor under the mouse"),
    Key(["control"], "Print", lazy.spawn(f"{SHOT} all"), desc="Screenshot: all monitors"),
    Key([mod], "e", lazy.spawn(filemanager), desc="File manager (Thunar)"),
    Key([mod], "s",toggle_sticky_windows(), desc="Sticky on/off (follows you across workspaces)"),
    Key([mod], "comma", focus_monitor(-1), desc="Focus monitor on the left"),
    Key([mod], "period", focus_monitor(1), desc="Focus monitor on the right"),
    Key([mod, "shift"], "comma", send_to_monitor(-1), desc="Send window to the monitor on the left"),
    Key([mod, "shift"], "period", send_to_monitor(1), desc="Send window to the monitor on the right"),
]   

# █▀▀ █▀█ █▀█ █░█ █▀█ █▀
# █▄█ █▀▄ █▄█ █▄█ █▀▀ ▄█


groups = [Group(f"{i+1}", label=f"{i+1}") for i in range(9)]

for i in groups:
    keys.extend(
            [
                Key(
                    [mod],
                    i.name,
                    lazy.group[i.name].toscreen(toggle=True),
                    desc="Switch to group {} (again = back to the last one)".format(i.name),
                    ),
                Key(
                    [mod, "shift"],
                    i.name,
                    lazy.window.togroup(i.name, switch_group=False),
                    desc="Send focused window to group {} (stay here)".format(i.name),
                    ),
                ]
            )


###𝙇𝙖𝙮𝙤𝙪𝙩###

# windows: 2px borders (blue accent focused, almost invisible unfocused), 6px gaps everywhere:
# each window keeps GAP around it (GAP+GAP between windows) and the screen/bar add GAP (see make_bar, Screen)
GAP = px(3)
BORDERS = dict(
    border_focus=ACCENT, border_normal=mocha["base"],
    border_width=px(2), margin=GAP,
)

layouts = [
    layout.Columns(**BORDERS, border_focus_stack=ACCENT, border_normal_stack=mocha["base"],
                   border_on_single=False),
    layout.Max(margin=GAP, border_width=0),
    layout.Matrix(**BORDERS),
    layout.MonadWide(**BORDERS),
    layout.Tile(**BORDERS),
]


# █▄▄ ▄▀█ █▀█
# █▄█ █▀█ █▀▄
# Catppuccin Mocha, rounded pills (qtile-extras RectDecoration); icons from Symbols Nerd Font
c = mocha
FONT = "MesloLGS Nerd Font Mono Bold"
# Qtile centres text by its line box (+1px), and Inter/Nerd Font glyphs sit low in it → draw all bar text
# TEXT_SHIFT px higher (measured from screenshots; pango "rise" can't do it: the line box grows with it)
TEXT_SHIFT = px(1)
# keep the original across config reloads (patching the patched method would recurse)
_draw_text = drawer.TextLayout.__dict__.get("_unshifted_draw", drawer.TextLayout.draw)
drawer.TextLayout._unshifted_draw = _draw_text
def _draw_text_shifted(self, x, y, _orig=_draw_text):
    _orig(self, x, y - TEXT_SHIFT)
drawer.TextLayout.draw = _draw_text_shifted
# GroupBox2 centres its numbers without Qtile's +1px, so they're already centred: draw them unshifted
def _box_draw_text(self):
    self.layout.colour = self.text_colour
    _draw_text(self.layout, self.padding_x, (self.bar.height - self.layout.height) // 2)
Box.draw_text = _box_draw_text
ICONS = "Symbols Nerd Font"

widget_defaults = dict(
    font = FONT,
    fontsize = px(13),
    padding = px(4),
    foreground = c["text"],
)

extension_defaults = widget_defaults.copy()


def open_launcher():
    qtile.spawn(ROFI)

def open_btop():
    qtile.spawn("kitty --hold btop")

def icon(glyph, colour=ACCENT):
    return f"<span font_family='{ICONS}' foreground='{colour}' rise='{px(1) * 0.75}pt'>{glyph}</span>"   # Nerd Font icons sit 1px lower than text

def pill():
    # consecutive widgets with group=True share one pill
    return [RectDecoration(colour=c["surface0"], radius=px(8), filled=True, padding_y=px(4), group=True)]

# clock → gsimplecal, placed centred under the clock that was clicked
_calendar = {"clock": None}

def open_calendar(clock):
    _calendar["clock"] = clock
    qtile.spawn("gsimplecal")

@hook.subscribe.client_managed
def place_calendar(win):
    clock = _calendar["clock"]
    if clock is None or "gsimplecal" not in (win.get_wm_class() or []):
        return
    screen = clock.bar.screen
    x = screen.x + clock.offsetx + clock.width // 2 - win.width // 2
    win.set_position_floating(x, screen.y + clock.bar.height + px(4))

def wifi_text():
    # "" when not on Wi-Fi: the widget disappears (Ethernet only, or Wi-Fi off)
    try:
        out = subprocess.run(["nmcli", "-t", "-f", "ACTIVE,SIGNAL,SSID", "device", "wifi", "list", "--rescan", "no"],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return ""
    for line in out.splitlines():
        active, signal, ssid = line.split(":", 2)
        if active == "yes":
            level = min(int(signal or 0) // 25, 3)
            glyph = ["\U000f091f", "\U000f0922", "\U000f0925", "\U000f0928"][level]
            return icon(glyph) + " " + pangocffi.markup_escape_text(ssid.replace("\\:", ":"))
    return ""

def gap():
    return widget.Spacer(length=px(6))

def corner_mark(box):
    # dwm-style mark: workspace has windows
    size = px(3)
    box.drawer.set_source_rgb(box.text_colour)
    box.drawer.ctx.rectangle(box.margin_x + px(3), box.margin_y + px(2), size, size)
    box.drawer.ctx.fill()

GROUP_RULES = [
    GroupBoxRule(custom_draw=corner_mark).when(occupied=True),
    GroupBoxRule(block_colour=ACCENT, text_colour=c["crust"]).when(screen=GroupBoxRule.SCREEN_THIS, focused=True),
    GroupBoxRule(block_colour=c["surface2"], text_colour=c["text"]).when(screen=GroupBoxRule.SCREEN_THIS),
    GroupBoxRule(block_border_colour=c["overlay1"], block_border_width=px(1), text_colour=c["text"]).when(screen=GroupBoxRule.SCREEN_OTHER),
    GroupBoxRule(text_colour=c["text"]).when(occupied=True),
    GroupBoxRule(text_colour=c["overlay0"]).when(occupied=False),
]

def make_bar(main):
    # main = primary monitor: only it gets the tray (X11 allows a single system tray) and the stats
    left = [
        widget.Image(filename="~/.config/qtile/Assets/launch_Icon.png", margin_x=px(9), margin_y=px(5),
                     decorations=pill(), mouse_callbacks={"Button1": open_launcher}),   # CachyOS logo
        gap(),
        widget.GroupBox2(
            font=FONT, fontsize=px(13), padding_x=px(7), margin_x=px(1), margin_y=px(7),
            rules=GROUP_RULES, block_corner_radius=px(6), disable_drag=True, decorations=pill(),
        ),
        gap(),
        widget.CurrentLayout(foreground=c["subtext0"], padding=px(10), decorations=pill()),   # every monitor: layouts are per workspace
        widget.WindowName(format="{name}", empty_group_string="Desktop", max_chars=60,
                          width=bar.CALCULATED, padding=px(10), decorations=pill()),
    ]
    clock = widget.Clock(format="%a %d %b - %H:%M", padding=px(12), decorations=pill())
    clock.mouse_callbacks = {"Button1": lambda: open_calendar(clock)}
    centre = [
        widget.Spacer(),
        clock,
        gap(),
        widget.Mpris2(format="{xesam:title} - {xesam:artist}", paused_text="Paused · {track}",
                      no_metadata_text="", stopped_text="", max_chars=45, scroll=False,
                      fmt=icon("\U000f075a") + " {}", padding=px(10), decorations=pill()),
        widget.Spacer(),
    ]
    right = [
        widget.TextBox(icon("\U000f08ae") + " " + os.environ.get("GPU_MODE", "?"), padding=px(10), decorations=pill()),
        widget.CPU(format=icon("\uf4bc") + " {load_percent:.0f}%", decorations=pill(),
                   mouse_callbacks={"Button1": open_btop}),
        widget.Memory(format=icon("\uefc5") + " {MemPercent:.0f}%", padding=px(10), decorations=pill(),
                      mouse_callbacks={"Button1": open_btop}),
        gap(),
        widget.PulseVolume(unmute_format=icon("\U000f057e") + " {volume}%", mute_format=icon("\U000f075f") + " mute",
                           padding=px(10), decorations=pill()),
        widget.Battery(battery="BAT0", format="{char} {percent:2.0%}",   # explicit: auto-detect can pick a Logitech mouse (hidpp_battery_*)
                       charge_char=icon("\U000f0084"), discharge_char=icon("\U000f0079"),
                       full_char=icon("\U000f0079"), not_charging_char=icon("\U000f06a5"),
                       empty_char=icon("\U000f008e", c["red"]), unknown_char=icon("\U000f0091"),
                       show_short_text=False, update_interval=30, decorations=pill()),
        widget.GenPollText(func=wifi_text, update_interval=10, padding=px(10), decorations=pill()),
        gap(),
        widget.Systray(icon_size=px(18), padding=px(6), decorations=pill()),
        widget.StatusNotifier(   # SNI tray (Karere, libappindicator apps); Systray only does XEmbed
            icon_size=px(18), padding=px(6), decorations=pill(),
            # right-click menus are drawn by qtile-extras: fixed small sizes/grey by default
            menu_font=FONT, menu_fontsize=px(13), menu_icon_size=px(16), highlight_radius=px(6),
            menu_width=px(240), menu_offset_y=px(4), menu_border_width=px(2), menu_border=ACCENT,
            menu_background=c["base"], menu_foreground=c["text"], menu_foreground_disabled=c["overlay0"],
            menu_foreground_highlighted=c["crust"], highlight_colour=ACCENT, separator_colour=c["surface1"]),
        gap(),
        widget.TextBox(icon("\U000f0425"), fontsize=px(16), padding=px(10), decorations=pill(),
                       mouse_callbacks={"Button1": lambda: qtile.spawn(os.path.expanduser("~/.local/bin/powermenu"))}),
    ] if main else []
    return bar.Bar(
        [widget.Spacer(length=px(6)), *left, *centre, *right, widget.Spacer(length=px(6))],
        px(32),
        background=c["base"],
        margin=[0, 0, GAP, 0],   # window gap below the bar (wallpaper shows through)
    )


# One screen per monitor (wallpaper + bar on all, tray on the xrandr primary).
# Screens are reused per port: Qtile compares screens by port, so a fresh Screen for a port
# that stays connected would leave the old bar alive.
import subprocess

WALLPAPER = '~/.config/qtile/Wallpaper/wallhaven-vq1ezm.png'   # 1997x1159: soft on 4K/ultrawide, look for a bigger version
_screens = {}   # port -> Screen
_roles = {}     # port -> is main

def primary_port():
    try:
        out = subprocess.run(["xrandr", "--query"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return None
    for line in out.splitlines():
        if " connected primary" in line:
            return line.split()[0]
    return None

def generate_screens(outputs):
    ports = [o.port for o in outputs]
    primary = primary_port()
    if primary not in ports:
        primary = ports[0] if ports else None
    for port in list(_screens):
        if port not in ports:   # unplugged: Qtile finalizes its bar, start fresh if it comes back
            del _screens[port], _roles[port]
    result = []
    for port in ports:
        main = port == primary
        if port in _screens and _roles[port] != main:
            _screens[port].finalize_gaps()   # primary moved: drop the old bar ourselves
            del _screens[port]
        if port not in _screens:
            _screens[port] = Screen(top=make_bar(main), left=bar.Gap(GAP), right=bar.Gap(GAP), bottom=bar.Gap(GAP),
                                    wallpaper=WALLPAPER, wallpaper_mode="fill")
            _roles[port] = main
        result.append(_screens[port])
    return result

# Drag floating layouts.
mouse = [
    Drag([mod], "Button1", lazy.window.set_position_floating(), start=lazy.window.get_position()),
    Drag([mod], "Button3", lazy.window.set_size_floating(), start=lazy.window.get_size()),
    Click([mod], "Button2", lazy.window.bring_to_front()),
]

dgroups_key_binder = None
dgroups_app_rules = []  # type: list
follow_mouse_focus = True
bring_front_click = False
cursor_warp = False #This basically puts your mouse in the center on the screen after you switch to another workspace
floating_layout = layout.Floating(
    border_focus=ACCENT,
    border_normal=mocha["base"],
    border_width=px(2),
    float_rules=[
        # Run the utility of `xprop` to see the wm class and name of an X client.
        *layout.Floating.default_float_rules,
        Match(wm_class="confirmreset"),  # gitk
        Match(wm_class="makebranch"),  # gitk
        Match(wm_class="maketag"),  # gitk
        Match(wm_class="ssh-askpass"),  # ssh-askpass
        Match(title="branchdialog"),  # gitk
        Match(title="pinentry"),  # GPG key password entry
        Match(wm_class="gsimplecal"),  # bar clock calendar
        Match(wm_class="satty"),  # screenshot preview/annotate (~/.local/bin/screenshot)
    ]
)

from libqtile import hook
# some other imports
import os
import subprocess
# stuff
@hook.subscribe.startup_once
def autostart():
    home = os.path.expanduser('~/.config/qtile/scripts/autostart.sh') # path to my script, under my user directory
    subprocess.call([home])

auto_fullscreen = True
focus_on_window_activation = "smart" #or focus
reconfigure_screens = True

# If things like steam games want to auto-minimize themselves when losing
# focus, should we respect this or not?
auto_minimize = True

# When using the Wayland backend, this can be used to configure input devices.
wl_input_rules = None

# XXX: Gasp! We're lying here. In fact, nobody really uses or cares about this
# string besides java UI toolkits; you can see several discussions on the
# mailing lists, GitHub issues, and other WM documentation that suggest setting
# this string if your java app doesn't work correctly. We may as well just lie
# and say that we're a working one by default.
#
# We choose LG3D to maximize irony: it is a 3D non-reparenting WM written in
# java that happens to be on java's whitelist.
wmname = "LG3D"


def hide_orphan_groups():
    # Qtile bug: a group on a removed screen whose port still exists is never hidden
    for g in qtile.groups:
        if g.screen is not None and not any(s.group is g for s in qtile.screens):
            g.hide()

@hook.subscribe.screens_reconfigured
@hook.subscribe.setgroup
def hide_orphan_groups_later():
    # deferred: setgroup also fires while Qtile is still assigning groups at login, before qtile.screens
    # is filled in; cleaning up right then freed group 1 again and every monitor got group 1
    qtile.call_soon(hide_orphan_groups)
