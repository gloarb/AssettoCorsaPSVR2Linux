#!/usr/bin/python3 -I
# Records one sample per second during each Assetto Corsa race (acs.exe):
# GPU (load, VRAM, temperature, watts, clock), CPU (busiest core, average, acs CPU), then appends the
# SteamVR summary (reprojected frames) at the end of the race. Output: ~/vr/monitor/
# Needs nvidia-smi.
import os, subprocess, time, csv, re, datetime
OUT = os.path.expanduser("~/vr/monitor"); os.makedirs(OUT, exist_ok=True)
VRLOG = os.path.expanduser("~/.local/share/Steam/logs/vrcompositor.txt")
def acs_pid():
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                if open(f"/proc/{p}/comm").read().strip().startswith("acs"): return int(p)
            except OSError: pass
def cpu_times():
    d = {}
    for l in open("/proc/stat"):
        if l.startswith("cpu"):
            f = l.split(); v = list(map(int, f[1:9])); d[f[0]] = (sum(v), v[3] + v[4])
    return d
def proc_ticks(pid):
    try: f = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split(); return int(f[11]) + int(f[12])
    except OSError: return None
def gpu():
    o = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,temperature.gpu,power.draw,clocks.gr",
                        "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.strip().split(", ")
    return o if len(o) == 5 else ["", "", "", "", ""]
while True:
    pid = acs_pid()
    if not pid: time.sleep(2); continue
    start = datetime.datetime.now(); name = start.strftime("%Y-%m-%d_%H-%M-%S")
    path = f"{OUT}/race_{name}.csv"; rows = []
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["t", "gpu_pct", "vram_mib", "gpu_temp", "gpu_w", "gpu_mhz", "cpu_avg_pct", "cpu_max_core_pct", "acs_cpu_pct"])
        prev = cpu_times(); pt = proc_ticks(pid); t0 = time.time()
        while os.path.exists(f"/proc/{pid}"):
            time.sleep(1); cur = cpu_times(); ct = proc_ticks(pid)
            use = {k: 100 * (1 - (cur[k][1] - prev[k][1]) / max(1, cur[k][0] - prev[k][0])) for k in cur if k in prev}
            cores = [v for k, v in use.items() if k != "cpu"]
            acs = (ct - pt) if (ct is not None and pt is not None) else 0
            r = [round(time.time() - t0)] + gpu() + [round(use.get("cpu", 0)), round(max(cores) if cores else 0), acs]
            w.writerow(r); fh.flush(); rows.append(r); prev, pt = cur, ct
    time.sleep(8)
    stats = ""
    try:
        txt = open(VRLOG, errors="replace").read()
        blocks = txt.split("Cumulative stats for pid:")
        if len(blocks) > 1: stats = "\n".join(l.split("] - ", 1)[-1] for l in blocks[-1].splitlines()[:8])
    except OSError: pass
    def col(i): return [float(r[i]) for r in rows if r[i] not in ("", None)]
    def s(i):
        v = col(i); return f"avg {sum(v)/len(v):.0f}, max {max(v):.0f}" if v else "?"
    with open(f"{OUT}/race_{name}.txt", "w") as fh:
        fh.write(f"Race of {start:%d/%m %H:%M:%S}, duration {len(rows)} s\nGPU %: {s(1)}\nVRAM MiB: {s(2)}\nGPU deg C: {s(3)}\nGPU W: {s(4)}\n"
                 f"CPU average %: {s(6)}\nBusiest core %: {s(7)}\nacs.exe CPU % (100 = 1 core): {s(8)}\n"
                 f"Seconds with GPU >= 97 %: {sum(1 for v in col(1) if v >= 97)}\nSeconds with one core >= 95 %: {sum(1 for v in col(7) if v >= 95)}\n\nSteamVR:\n{stats}\n")
