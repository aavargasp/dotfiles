#!/bin/bash

# picom.conf = Intel-safe (xrender, no blur/corners/fade); NVIDIA renders the desktop → full effects
# corner radius 8px like the bar pills, doubled at 2x (Xft.dpi 192 on the laptop alone)
dpi=$(xrdb -query 2>/dev/null | awk '/^Xft.dpi:/ {print int($2)}')
radius=$((8 * ${dpi:-96} / 96))
if [ "$GPU_MODE" = nvidia ]; then
    picom --daemon --config $HOME/.config/qtile/scripts/picom.conf --backend glx --corner-radius $radius --blur-method dual_kawase --blur-strength 9 --fading &
else
    picom --daemon --config $HOME/.config/qtile/scripts/picom.conf &
fi
/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1 &
# notifications: dunst scale from Xft.dpi (its auto mode reads physical DPI instead)
mkdir -p "$HOME/.config/dunst/dunstrc.d"
printf '[global]\n    scale = %s\n' "$(( ${dpi:-96} / 96 ))" > "$HOME/.config/dunst/dunstrc.d/50-scale.conf"
dunst &
eval $(gnome-keyring-daemon --start) 
$HOME/.local/bin/dock-lid &   # docked: closing the lid doesn't suspend
nm-applet &
blueman-applet &
clipcatd   # clipboard history (daemonizes itself; skips 1Password secrets)
thunar --daemon &   # removable-media automount (thunar-volman); Qtile ignores ~/.config/autostart
1password --silent &   # tray only; needed for SSH agent + git signing

