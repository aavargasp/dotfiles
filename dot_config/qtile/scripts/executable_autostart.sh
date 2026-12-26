#!/bin/bash

# picom.conf = plain (xrender, no blur/corners/fade), only for Intel driving external monitors (iGPU saturates).
# Effects when NVIDIA renders, or Intel with the laptop panel alone (measured 2026-12-25: no extra battery draw)
# corner radius 8px like the bar pills, doubled at 2x (Xft.dpi 192 on the laptop alone)
dpi=$(xrdb -query 2>/dev/null | awk '/^Xft.dpi:/ {print int($2)}')
radius=$((8 * ${dpi:-96} / 96))
screens=$(xrandr --query | grep -c ' connected')
if [ "$GPU_MODE" = nvidia ] || [ "$screens" = 1 ]; then
    picom --daemon --config $HOME/.config/qtile/scripts/picom.conf --backend glx --corner-radius $radius --blur-method dual_kawase --blur-strength 9 --fading &
else
    picom --daemon --config $HOME/.config/qtile/scripts/picom.conf &
fi
/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1 &
# GTK widgets/icons at 2x (laptop panel alone): XSETTINGS window scale, read only by GTK.
# Not GDK_SCALE: Chromium/Electron apps read it too and end up at 4x (they already scale from Xft.dpi)
if [ "${dpi:-96}" -ge 192 ]; then
    conf="$XDG_RUNTIME_DIR/xsettingsd.conf"
    printf 'Gdk/WindowScalingFactor 2\nGdk/UnscaledDPI %s\nXft/DPI %s\n' $((96 * 1024)) $((dpi * 1024)) > "$conf"
    # cursor too: once XSETTINGS runs, Brave/Sublime take the size from it (else default 24 = tiny); GTK doesn't double it
    printf 'Gtk/CursorThemeName "catppuccin-mocha-dark-cursors"\nGtk/CursorThemeSize %s\n' $((24 * dpi / 96)) >> "$conf"
    xsettingsd -c "$conf" &
fi

# notifications: dunst scale from Xft.dpi (its auto mode reads physical DPI instead);
# scale doesn't enlarge a px font → font size scaled here too (13px like the bar)
mkdir -p "$HOME/.config/dunst/dunstrc.d"
s=$(( ${dpi:-96} / 96 ))
printf '[global]\n    scale = %s\n    font = MesloLGS Nerd Font Mono Bold %spx\n' "$s" "$(( 13 * s ))" > "$HOME/.config/dunst/dunstrc.d/50-scale.conf"
dunst &
eval $(gnome-keyring-daemon --start) 
$HOME/.local/bin/dock-lid &   # docked: closing the lid doesn't suspend
nm-applet &
blueman-applet &
clipcatd   # clipboard history (daemonizes itself; skips 1Password secrets)
command -v libinput-gestures >/dev/null && libinput-gestures &   # touchpad gestures (~/.config/libinput-gestures.conf)
systemctl --user start openlogi-agent.service   # Logitech mice; its unit waits for graphical-session.target, which Qtile doesn't start
thunar --daemon &   # removable-media automount (thunar-volman); Qtile ignores ~/.config/autostart
1password --silent &   # tray only; needed for SSH agent + git signing

