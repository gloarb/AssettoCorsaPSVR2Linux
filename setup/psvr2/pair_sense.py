#!/usr/bin/env python3
"""Pairs the two PS VR2 Sense controllers in ONE bluetoothctl session (the agent stays alive) for 150 s.
Running bluetoothctl as separate commands loses the pairing agent, and pairing then fails.

usage: pair_sense.py <MAC of right controller> <MAC of left controller>
Put both controllers in pairing mode first. Their MAC addresses show up in `bluetoothctl scan on`.
Afterwards it is the controllers that connect to the PC (press their PS button), not the other way round."""
import subprocess, time, re, sys, threading
if len(sys.argv) != 3: sys.exit(__doc__)
MACS = {sys.argv[1].upper(): "R", sys.argv[2].upper(): "L"}
p = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
out = []
def reader():
    for line in p.stdout:
        line = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
        out.append(line); print(line, flush=True)
threading.Thread(target=reader, daemon=True).start()
def cmd(c, wait=1.0):
    p.stdin.write(c + "\n"); p.stdin.flush(); time.sleep(wait)
cmd("agent NoInputNoOutput"); cmd("default-agent"); cmd("pairable on"); cmd("scan on", 3)
for mac in MACS: cmd(f"remove {mac}", 1)
done = set(); t0 = time.time()
while time.time() - t0 < 150 and len(done) < 2:
    for mac, side in MACS.items():
        if mac in done: continue
        cmd(f"pair {mac}", 12)
        if any(("Pairing successful" in l or "AlreadyExists" in l) for l in out[-40:]):
            cmd(f"trust {mac}", 1); cmd(f"connect {mac}", 6); done.add(mac); print(f"### CONTROLLER {side} PAIRED", flush=True)
    time.sleep(2)
cmd("scan off"); cmd("quit", 1)
print("### END, paired:", [MACS[m] for m in done], flush=True)
