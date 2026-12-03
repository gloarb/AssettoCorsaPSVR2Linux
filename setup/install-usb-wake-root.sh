#!/bin/bash
# Run ONCE:  sudo bash install-usb-wake-root.sh <xhci-pci-address>      e.g. 0000:0a:00.3
# Installs the root-side "wake the PS VR2 USB port" helper plus the right to run it without a password
# (only that one script, which is owned by root and takes no argument).
# <xhci-pci-address> is the PCI address of the USB controller the PS VR2 adapter is plugged into; it is
# machine-specific. See setup/README.md ("Finding the xHCI controller") for how to find yours.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo"; exit 1; }
C=${1:?usage: sudo bash $0 <xhci-pci-address, e.g. 0000:0a:00.3>}
[ -e "/sys/bus/pci/devices/$C" ] || { echo "No PCI device $C"; exit 1; }
WHO=${SUDO_USER:?run through sudo from your normal user account}
cat > /usr/local/sbin/psvr2-usb-wake <<S
#!/bin/bash
# Wakes the USB port of the PS VR2 adapter (xHCI controller $C).
C=$C
[ -e /sys/bus/pci/devices/\$C ] || exit 1
[ -e /sys/bus/pci/drivers/xhci_hcd/\$C ] && { echo \$C > /sys/bus/pci/drivers/xhci_hcd/unbind; sleep 3; }
echo \$C > /sys/bus/pci/drivers/xhci_hcd/bind; sleep 5
S
chown root:root /usr/local/sbin/psvr2-usb-wake; chmod 755 /usr/local/sbin/psvr2-usb-wake
T=$(mktemp)
echo "$WHO ALL=(root) NOPASSWD: /usr/local/sbin/psvr2-usb-wake \"\"" > "$T"
visudo -cf "$T" >/dev/null
install -o root -g root -m 440 "$T" /etc/sudoers.d/psvr2-usb-wake; rm -f "$T"
visudo -c >/dev/null && echo "OK: the \"Assetto Corsa VR\" launcher will no longer ask for a password."
