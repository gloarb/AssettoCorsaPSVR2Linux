#!/bin/bash
# The "needs root" part of the Assetto Corsa VR install (PS VR2 + Logitech wheel).
# Run:  sudo bash install-root.sh /path/to/70-xrhardware.rules /path/to/new-lg4ff-source
#   70-xrhardware.rules : udev rules from the xr-hardware project (access to the headset's USB devices)
#   new-lg4ff-source    : a checkout of the new-lg4ff driver (version 0.5.0 was used)
# Neither is shipped here; see setup/README.md for where to get them.
[ "$(id -u)" = 0 ] || { echo "Run with sudo: sudo bash $0 <70-xrhardware.rules> <new-lg4ff-source-dir>"; exit 1; }
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
XR_RULES=${1:?path to 70-xrhardware.rules}
LG4FF_SRC=${2:?path to the new-lg4ff source directory}
LG4FF_VERSION=${LG4FF_VERSION:-0.5.0}
echo "== 1/4 USB rules for the headset (xr-hardware) and the wheel (Oversteer)"
install -m 644 "$XR_RULES" /etc/udev/rules.d/70-xrhardware.rules
install -m 644 "$HERE/udev/99-logitech-wheel-perms.rules" /etc/udev/rules.d/99-logitech-wheel-perms.rules
udevadm control --reload-rules && udevadm trigger
echo "== 2/4 Proton tools (protontricks, winetricks)"
apt-get install -y protontricks winetricks
echo "== 3/4 Wheel driver new-lg4ff (DKMS; signed with the machine's own Secure Boot key if DKMS is set up for it)"
if dkms status new-lg4ff 2>/dev/null | grep -q installed; then echo "already installed"; else
  rm -rf /usr/src/new-lg4ff-$LG4FF_VERSION && cp -a "$LG4FF_SRC" /usr/src/new-lg4ff-$LG4FF_VERSION && rm -rf /usr/src/new-lg4ff-$LG4FF_VERSION/.git
  if dkms install new-lg4ff/$LG4FF_VERSION; then
    echo "== 4/4 Updating the boot image"; update-initramfs -u
    echo "WHEEL DRIVER: OK (active after the next reboot)"
  else
    echo "WHEEL DRIVER: build FAILED -> removed; the stock Linux driver stays (basic force feedback)"
    dkms remove new-lg4ff/$LG4FF_VERSION --all >/dev/null 2>&1; rm -rf /usr/src/new-lg4ff-$LG4FF_VERSION
  fi
fi
echo "DONE"
