"""Adds the PS VR2 gaze source to the vrsfov-gaze publisher.

usage: integrate.py VRSFOV_DIR   (copy psvr2_gaze.h into VRSFOV_DIR/src/common/ first)

Same change as the gaze part of vrsfov-psvr2-gaze.patch, done by text replacement, so it can
survive small upstream changes. Run it ONCE on a clean tree: a second run stops on an assertion
(the last replacement edits text inserted by an earlier one).
It does not include the null-instance fix (vrsfov-null-instance-fix.patch)."""
import sys
root = sys.argv[1]

def replace_in(path, before, after, n=1):
    s = open(f"{root}/{path}").read()
    if after in s: return
    assert s.count(before) == n, (path, before[:50], s.count(before))
    open(f"{root}/{path}", "w").write(s.replace(before, after))

replace_in("src/common/openvr_gaze.h", "// Tears down the publisher's own OpenVR client.",
"""// Raw projection tangents of one eye (left, right, top, bottom), for sources that
// provide a gaze direction instead of a foveation centre (PS VR2).
bool openvrGazeEyeProjection(int eye, float proj[4]);

// Tears down the publisher's own OpenVR client.""")

replace_in("src/common/openvr_gaze.cpp", "void openvrGazeShutdown() { resetClient(); }",
"""bool openvrGazeEyeProjection(int eye, float proj[4]) {
  if (!g_available || !g_system) return false;
  g_system->GetProjectionRaw(eye == 0 ? vr::Eye_Left : vr::Eye_Right, &proj[0], &proj[1], &proj[2],
                             &proj[3]);
  return proj[1] > proj[0] && proj[3] > proj[2];
}

void openvrGazeShutdown() { resetClient(); }""")

m = "tools/gaze/main.cpp"
replace_in(m, '#include "common/openvr_gaze.h"\n', '#include "common/openvr_gaze.h"\n#include "common/psvr2_gaze.h"\n')
replace_in(m, "constexpr int kSampleHz = 60;", "constexpr int kSampleHz = 120;  // PS VR2 gaze stream rate")
replace_in(m, "  uint32_t recommendedW = 0, recommendedH = 0;\n\n",
"""  uint32_t recommendedW = 0, recommendedH = 0;

  // PS VR2: SteamVR has no foveation centre, the driver's shared memory has the gaze.
  vrsfov::Psvr2GazeShm psvr2;
  vrsfov::Psvr2GazeHold psvr2Hold;
  float projL[4] = {0, 0, 0, 0}, projR[4] = {0, 0, 0, 0};
  bool haveProj = false, loggedPsvr2 = false;
  int32_t psvr2Counter = 0;
  int64_t psvr2CounterNs = 0;

""")
replace_in(m, '      fprintf(stderr, "vrsfov-gaze: connected: %s\\n", report.c_str());\n',
"""      fprintf(stderr, "vrsfov-gaze: connected: %s\\n", report.c_str());
      haveProj = vrsfov::openvrGazeEyeProjection(0, projL) && vrsfov::openvrGazeEyeProjection(1, projR);
      loggedPsvr2 = false;
""")
replace_in(m, "    const bool ok = vrsfov::openvrGazeRead(u0, v0, u1, v1);\n",
"""    bool ok = vrsfov::openvrGazeRead(u0, v0, u1, v1);
    if (!ok && haveProj) {
      vrsfov::hmd2_gaze_status_t st;
      int32_t counter = 0;
      if (psvr2.read(st, counter)) {
        if (counter != psvr2Counter) psvr2Counter = counter, psvr2CounterNs = now;
        // the stream must be advancing: a frozen record means the headset or the driver is gone
        if (now - psvr2CounterNs < 500LL * 1000 * 1000) {
          const float ahead[3] = {0.f, 0.f, 1.f};
          float centre[4] = {0.5f, 0.5f, 0.5f, 0.5f}, uv[4] = {0, 0, 0, 0}, out[4];
          vrsfov::psvr2DirToUv(ahead, projL, centre[0], centre[1]);
          vrsfov::psvr2DirToUv(ahead, projR, centre[2], centre[3]);
          float dl[3], dr[3];
          const bool seen = vrsfov::psvr2GazeDirs(st, dl, dr) &&
                            vrsfov::psvr2DirToUv(dl, projL, uv[0], uv[1]) &&
                            vrsfov::psvr2DirToUv(dr, projR, uv[2], uv[3]);
          psvr2Hold.update(seen, uv, centre, now / 1000000, out);
          u0 = out[0], v0 = out[1], u1 = out[2], v1 = out[3];
          ok = true;
          if (!loggedPsvr2) {
            loggedPsvr2 = true;
            fprintf(stderr, "vrsfov-gaze: PS VR2 gaze stream in use (%s)\\n",
                    seen ? "eyes tracked" : "eyes not seen yet, looking straight ahead");
          }
        }
      }
    }
""")
# every 10 s in the journal: share of the time the eyes are seen, and where the gaze goes
replace_in(m, "          psvr2Hold.update(seen, uv, centre, now / 1000000, out);\n",
"""          psvr2Hold.update(seen, uv, centre, now / 1000000, out);
          static int nAll = 0, nSeen = 0;
          static float su = 0, sv = 0, minU = 1, maxU = 0, minV = 1, maxV = 0;
          static int64_t statNs = 0;
          ++nAll;
          if (seen) {
            ++nSeen, su += uv[0], sv += uv[1];
            minU = uv[0] < minU ? uv[0] : minU, maxU = uv[0] > maxU ? uv[0] : maxU;
            minV = uv[1] < minV ? uv[1] : minV, maxV = uv[1] > maxV ? uv[1] : maxV;
          }
          if (now - statNs > 10LL * 1000 * 1000 * 1000) {
            if (statNs && nSeen) {
              fprintf(stderr,
                      "vrsfov-gaze: PS VR2 10 s: eyes seen %d%%, left eye mean (%.3f, %.3f) straight ahead "
                      "(%.3f, %.3f), u %.2f..%.2f v %.2f..%.2f\\n",
                      100 * nSeen / nAll, (double)(su / nSeen), (double)(sv / nSeen), (double)centre[0],
                      (double)centre[1], (double)minU, (double)maxU, (double)minV, (double)maxV);
            } else if (statNs) {
              fprintf(stderr, "vrsfov-gaze: PS VR2 10 s: eyes not seen\\n");
            }
            statNs = now, nAll = nSeen = 0, su = sv = 0, minU = minV = 1, maxU = maxV = 0;
          }
""")
print("integrated")
