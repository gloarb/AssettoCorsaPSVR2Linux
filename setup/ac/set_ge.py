# With Steam closed: maps Assetto Corsa (app 244210) to a Proton build and sets its launch options.
# usage: set_ge.py <Steam>/config/config.vdf <Steam>/userdata/<id>/config/localconfig.vdf TOOL "launch options"
#   e.g. TOOL = GE-Proton11-14-x86_64, options = "VRSFOV_ENABLE=1 WINE_DBGHELP_OLD_PDB=1 %command%"
# AC must already have a compatibility tool forced once in the Steam UI (the 244210 entry must exist).
import sys, re
cfg, loc, tool, opts = sys.argv[1:5]
s = open(cfg).read()
i = s.index('"CompatToolMapping"'); m = re.compile(r'("244210"\s*\{\s*"name"\s*")[^"]*(")').search(s, i)
s = s[:m.start()] + m.group(1) + tool + m.group(2) + s[m.end():]; open(cfg, "w").write(s)
t = open(loc).read()
m = re.search(r'\n(\t+)"244210"\n\t+\{\n', t)
ind = m.group(1) + "\t"
blk_end = t.index("\n" + m.group(1) + "}", m.end())
body = re.sub(r'\n\t+"LaunchOptions"\t\t"[^\n]*"', "", t[m.end():blk_end])
line = ind + '"LaunchOptions"\t\t"' + opts.replace("\\", "\\\\").replace('"', '\\"') + '"\n' if opts else ""
t = t[:m.end()] + line + body + t[blk_end:]; open(loc, "w").write(t)
print("ok", tool, repr(opts))
