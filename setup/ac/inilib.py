"""Small library for editing Assetto Corsa .ini files (keeps the order and the rest of the file)."""
import os, re
def ini_set(path, changes, crlf=True):
    lines = open(path, encoding="utf-8-sig", errors="replace").read().splitlines() if os.path.exists(path) else []
    for sec, kv in changes.items():
        start = next((i for i, l in enumerate(lines) if l.strip() == f"[{sec}]"), None)
        if start is None:
            if lines and lines[-1].strip(): lines.append("")
            lines.append(f"[{sec}]"); start = len(lines) - 1
        end = next((i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("[")), len(lines))
        for k, v in kv.items():
            idx = next((i for i in range(start + 1, end) if re.match(rf"\s*{re.escape(k)}\s*=", lines[i])), None)
            if idx is None:
                ins = end
                while ins > start + 1 and not lines[ins - 1].strip(): ins -= 1
                lines.insert(ins, f"{k}={v}"); end += 1
            else: lines[idx] = f"{k}={v}"
    open(path, "w", encoding="utf-8", newline="\r\n" if crlf else "\n").write("\n".join(lines) + "\n")
def ini_get(path, sec, key, default=None):
    cur = None
    for l in open(path, encoding="utf-8-sig", errors="replace").read().splitlines():
        s = l.strip()
        if s.startswith("["): cur = s[1:-1]
        elif cur == sec and re.match(rf"{re.escape(key)}\s*=", s): return s.split("=", 1)[1].strip()
    return default
