// PS VR2 gaze source for the vrsfov-gaze publisher.
//
// With a PS VR2, SteamVR on Linux may return nothing from
// IVRSystem::GetEyeTrackedFoveationCenter, while the driver (PSVR2Toolkit) does
// receive the headset's gaze stream and copyVecs it into a shared memory segment.
// This header reads that segment directly; the publisher uses it as a fallback.
//
// The hmd2_gaze_* structures mirror projects/common/hmd2_gaze.h from
// PSVR2Toolkit (BnuuySolutions, MIT licence).
#pragma once

#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>

#include <cmath>
#include <cstdint>
#include <cstring>

namespace vrsfov {

enum hmd2_gaze_bool_t : uint32_t { HMD2_GAZE_BOOL_FALSE, HMD2_GAZE_BOOL_TRUE };

struct hmd2_gaze_vec2_t {
  float x, y;
};
struct hmd2_gaze_vec3_t {
  float x, y, z;
};
struct hmd2_gaze_lens_config_t {
  hmd2_gaze_vec3_t left, right;
};

struct hmd2_gaze_wearable_eye_t {
  hmd2_gaze_bool_t is_gaze_origin_valid;
  hmd2_gaze_vec3_t gaze_origin_mm;
  hmd2_gaze_bool_t is_gaze_dir_valid;
  hmd2_gaze_vec3_t gaze_dir_norm;
  hmd2_gaze_bool_t is_pupil_dia_valid;
  float pupil_dia_mm;
  hmd2_gaze_bool_t is_pupil_pos_in_sensor_area_valid;
  hmd2_gaze_vec2_t pupil_pos_in_sensor_area;
  hmd2_gaze_bool_t is_pos_guide_valid;
  hmd2_gaze_vec2_t pos_guide;
  hmd2_gaze_bool_t is_blink_valid;
  hmd2_gaze_bool_t blink;
};

struct hmd2_gaze_wearable_data_t {
  int64_t timestamp;
  uint32_t frame_counter;
  hmd2_gaze_wearable_eye_t left, right;
  hmd2_gaze_bool_t is_gaze_origin_combined_valid;
  hmd2_gaze_vec3_t gaze_origin_combined_mm;
  hmd2_gaze_bool_t is_gaze_dir_combined_valid;
  hmd2_gaze_vec3_t gaze_dir_combined_norm;
  hmd2_gaze_bool_t is_convergence_distance_valid;
};

struct hmd2_gaze_foveated_gaze_t {
  int64_t timestamp;
  uint32_t frame_counter;
  uint32_t tracking_state;
  hmd2_gaze_vec3_t gaze_dir_left_norm, gaze_dir_right_norm, gaze_dir_combined_norm;
  float convergence_distance_mm;
};

struct hmd2_gaze_status_t {
  uint8_t magic[2];  // 'G','S' for a status packet
  uint16_t version;
  uint32_t size;
  float exp_l, exp_r;
  uint32_t led_status;
  uint32_t exp_counter_l, exp_counter_r;
  uint32_t led_counter;
  int dsp_return_code;
  hmd2_gaze_lens_config_t lens_config;
  uint32_t user_calibration_id;
  hmd2_gaze_vec3_t fr_gaze_origin;
  uint8_t enabled_eye;
  uint8_t motor_sequence;
  uint8_t motor_strength;
  hmd2_gaze_wearable_data_t wearable;
  hmd2_gaze_foveated_gaze_t foveated;
};
static_assert(sizeof(hmd2_gaze_status_t) == 0x148, "size of the PS VR2 gaze packet");

// Gaze direction (headset frame: x towards the wearer's LEFT, y up, z forward)
// -> UV in the eye image (0..1, v measured from the top).
// proj = GetProjectionRaw of the eye: left, right, top, bottom (tangents; in
// OpenVR "top" is the negative bound, which corresponds to the bottom of the field).
inline bool psvr2DirToUv(const float d[3], const float proj[4], float& u, float& v) {
  if (!(d[2] > 0.05f)) return false;  // backwards, zero or NaN
  const float tx = -d[0] / d[2];      // tangent towards the right
  const float ty = d[1] / d[2];       // tangent upwards
  const float l = proj[0], r = proj[1], t = proj[2], b = proj[3];
  if (!(r > l) || !(b > t)) return false;
  const float ndcX = (2.f * tx - (r + l)) / (r - l);
  const float ndcY = (2.f * ty - (b + t)) / (b - t);
  u = 0.5f * (ndcX + 1.f);
  v = 0.5f * (1.f - ndcY);
  u = u < 0.f ? 0.f : (u > 1.f ? 1.f : u);
  v = v < 0.f ? 0.f : (v > 1.f ? 1.f : v);
  return true;
}

// Direction to use for each eye: its own if valid, otherwise the combined gaze,
// otherwise the other eye's. Returns false if nothing is usable.
inline bool psvr2GazeDirs(const hmd2_gaze_status_t& s, float left[3], float right[3]) {
  if (s.magic[0] != 'G' || s.magic[1] != 'S') return false;
  const auto& w = s.wearable;
  const bool okL = w.left.is_gaze_dir_valid == HMD2_GAZE_BOOL_TRUE;
  const bool okR = w.right.is_gaze_dir_valid == HMD2_GAZE_BOOL_TRUE;
  const bool okC = w.is_gaze_dir_combined_valid == HMD2_GAZE_BOOL_TRUE;
  if (!okL && !okR && !okC) return false;
  auto copyVec = [](float o[3], const hmd2_gaze_vec3_t& v) { o[0] = v.x, o[1] = v.y, o[2] = v.z; };
  copyVec(left, okL ? w.left.gaze_dir_norm : (okC ? w.gaze_dir_combined_norm : w.right.gaze_dir_norm));
  copyVec(right, okR ? w.right.gaze_dir_norm : (okC ? w.gaze_dir_combined_norm : w.left.gaze_dir_norm));
  return true;
}

// Holds the last gaze during a blink, then falls back to straight ahead when the
// gaze is lost for longer (headset taken off, eyes outside the sensors' field).
struct Psvr2GazeHold {
  static constexpr int64_t kBlinkMs = 300;
  float last[4] = {0, 0, 0, 0};
  int64_t lastMs = 0;
  bool have = false;

  // uv = {left u, left v, right u, right v}; centre = gaze straight ahead.
  void update(bool valid, const float uv[4], const float centre[4], int64_t nowMs, float out[4]) {
    if (valid) {
      memcpy(last, uv, sizeof(last));
      lastMs = nowMs;
      have = true;
    }
    const bool hold = have && nowMs - lastMs <= kBlinkMs;
    memcpy(out, hold ? last : centre, sizeof(last));
  }
};

// Read-only view of the driver's shared memory (PSVR2Toolkit's BufferData: the
// gaze status first, followed by a counter that advances with every packet).
class Psvr2GazeShm {
 public:
  static constexpr const char* kPath = "/dev/shm/CUSTOM_SHARE_VRT2_WIN";

  ~Psvr2GazeShm() { close(); }

  bool open() {
    if (m_map) return true;
    const int fd = ::open(kPath, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return false;
    void* p = mmap(nullptr, kSize, PROT_READ, MAP_SHARED, fd, 0);
    ::close(fd);
    if (p == MAP_FAILED) return false;
    m_map = static_cast<const uint8_t*>(p);
    return true;
  }

  void close() {
    if (m_map) munmap(const_cast<uint8_t*>(m_map), kSize);
    m_map = nullptr;
  }

  // Consistent copy of the status (the driver writes without us taking its lock:
  // re-read while the counter moved during the copy). `counter` lets the caller
  // tell whether the stream is advancing.
  bool read(hmd2_gaze_status_t& out, int32_t& counter) {
    if (!open()) return false;
    for (int attempt = 0; attempt < 4; ++attempt) {
      int32_t before, after;
      memcpy(&before, m_map + sizeof(out), sizeof(before));
      memcpy(&out, m_map, sizeof(out));
      memcpy(&after, m_map + sizeof(out), sizeof(after));
      if (before == after) {
        counter = after;
        return true;
      }
    }
    return false;
  }

 private:
  static constexpr size_t kSize = 0x1000;
  const uint8_t* m_map = nullptr;
};

}  // namespace vrsfov
