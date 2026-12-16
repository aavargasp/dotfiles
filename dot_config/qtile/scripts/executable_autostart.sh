#!/bin/bash
autorandr --change

picom --daemon --config $HOME/.config/qtile/scripts/picom.conf & 
/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1 &
/usr/bin/wired &
eval $(gnome-keyring-daemon --start) 
nm-applet &
blueman-applet &
thunar --daemon &   # removable-media automount (thunar-volman); Qtile ignores ~/.config/autostart
1password --silent &   # tray only; needed for SSH agent + git signing

