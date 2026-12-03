// Tests of the PS VR2 gaze reader (no headset needed):
//   g++ -std=c++17 test_psvr2_gaze.cpp -o /tmp/test_psvr2_gaze && /tmp/test_psvr2_gaze
#include "psvr2_gaze.h"

#include <cassert>
#include <cmath>
#include <cstdio>

using namespace vrsfov;

static bool near(float a, float b, float tol = 1e-3f) { return std::fabs(a - b) < tol; }

// projection read from the PS VR2 (GetProjectionRaw): left, right, top, bottom
static const float L[4] = {-1.8418f, 0.9472f, -1.329f, 1.329f};
static const float R[4] = {-0.9472f, 1.8418f, -1.329f, 1.329f};

static hmd2_gaze_status_t makeStatus() {
  hmd2_gaze_status_t s{};
  s.magic[0] = 'G'; s.magic[1] = 'S';
  s.size = sizeof(s);
  return s;
}

int main() {
  // the structure must keep the size of the headset's packet
  assert(sizeof(hmd2_gaze_status_t) == 0x148);

  float u, v;
  // gaze straight ahead: left eye off-centre towards the nose, vertically centred
  const float ahead[3] = {0, 0, 1};
  assert(psvr2DirToUv(ahead, L, u, v));
  assert(near(u, 0.6604f) && near(v, 0.5f));
  assert(psvr2DirToUv(ahead, R, u, v));
  assert(near(u, 0.3396f) && near(v, 0.5f));

  // headset frame: x towards the LEFT, y up, z forward
  const float toLeft[3] = {0.5f, 0, 0.866f};
  float u2, v2;
  assert(psvr2DirToUv(toLeft, L, u2, v2) && u2 < 0.6604f);
  const float upwards[3] = {0, 0.5f, 0.866f};
  assert(psvr2DirToUv(upwards, L, u2, v2) && v2 < 0.5f);          // v is measured from the top of the image
  // left edge of the left eye's field: tangent 1.8418 -> u = 0
  const float edge[3] = {1.8418f, 0, 1};
  assert(psvr2DirToUv(edge, L, u2, v2) && near(u2, 0.f));
  // gaze backwards or zero vector: rejected
  const float behind[3] = {0, 0, -1}, zero[3] = {0, 0, 0};
  assert(!psvr2DirToUv(behind, L, u2, v2) && !psvr2DirToUv(zero, L, u2, v2));

  // direction choice: each eye if valid, otherwise the combined gaze, otherwise the other eye
  hmd2_gaze_status_t s = makeStatus();
  float dl[3], dr[3];
  assert(!psvr2GazeDirs(s, dl, dr));                              // nothing valid (headset not worn)
  s.wearable.left.is_gaze_dir_valid = HMD2_GAZE_BOOL_TRUE;
  s.wearable.left.gaze_dir_norm = {0.1f, 0.2f, 0.97f};
  assert(psvr2GazeDirs(s, dl, dr) && near(dl[0], 0.1f) && near(dr[0], 0.1f));   // right eye closed: use the left one
  s.wearable.is_gaze_dir_combined_valid = HMD2_GAZE_BOOL_TRUE;
  s.wearable.gaze_dir_combined_norm = {0.3f, 0, 0.95f};
  assert(psvr2GazeDirs(s, dl, dr) && near(dl[0], 0.1f) && near(dr[0], 0.3f));
  s.magic[1] = 'X';
  assert(!psvr2GazeDirs(s, dl, dr));                              // another packet type

  // blink: keep the last gaze for a short moment, then fall back to straight ahead
  Psvr2GazeHold h;
  float o[4];
  const float seenUv[4] = {0.2f, 0.3f, 0.1f, 0.3f}, centre[4] = {0.66f, 0.5f, 0.34f, 0.5f};
  h.update(true, seenUv, centre, 1000, o);
  assert(near(o[0], 0.2f));
  h.update(false, nullptr, centre, 1000 + 200, o);
  assert(near(o[0], 0.2f));                                     // 200 ms: blink
  h.update(false, nullptr, centre, 1000 + 400, o);
  assert(near(o[0], 0.66f) && near(o[2], 0.34f));             // 400 ms: gaze lost
  Psvr2GazeHold h2;
  h2.update(false, nullptr, centre, 5, o);
  assert(near(o[0], 0.66f));                                    // never seen: straight ahead

  puts("psvr2_gaze: all tests pass");
  return 0;
}
