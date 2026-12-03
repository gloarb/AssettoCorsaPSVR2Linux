#!/bin/bash
# Wakes the USB port of the PS VR2 adapter, which stays dead after the headset is switched off
# (or hot-unplugged): unbinds and rebinds the xHCI controller it is plugged into.
# Usage: sudo ~/vr/psvr2/usb-wake.sh <xhci-pci-address>      e.g. 0000:0a:00.3 (machine-specific)
# Every USB device on that controller disconnects for a few seconds.
[ "$(id -u)" = 0 ] || { echo "Run: sudo ~/vr/psvr2/usb-wake.sh <xhci-pci-address>"; exit 1; }
C=${1:?usage: sudo $0 <xhci-pci-address, e.g. 0000:0a:00.3>}
[ -e "/sys/bus/pci/devices/$C" ] || { echo "No PCI device $C"; exit 1; }
echo "$C" > /sys/bus/pci/drivers/xhci_hcd/unbind; sleep 3
echo "$C" > /sys/bus/pci/drivers/xhci_hcd/bind; sleep 5
lsusb | grep -i 054c && echo "HEADSET DETECTED" || echo "headset still absent (is it switched on?)"
