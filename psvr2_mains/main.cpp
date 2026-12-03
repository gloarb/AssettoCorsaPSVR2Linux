// psvr2_mains: hand tracking with the PS VR2's bottom cameras and Mercury (Monado).
// Reads the camera frames from Ignition's shared memory and publishes the hands in 3D (OpenVR head frame) to a JSON file.
// usage: psvr2_mains MODELS_DIR OUTPUT_JSON DURATION_S [transpose_R]
// Names: mains = hands, gauche = left, droite = right, graine = seed, tete = head, brut = raw.
#include "tracking/t_hand_tracking.h"
#include "tracking/t_tracking.h"
#include "util/u_frame.h"
#include "os/os_time.h"
#include "hg_interface.h"
#include <cstdio>
#include <cmath>
#include <algorithm>
#include <cstring>
#include <cstdlib>
#include <vector>
#include <string>
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#include <opencv2/imgcodecs.hpp>
#include <opencv2/core.hpp>
#include <opencv2/imgproc.hpp>
#include <glob.h>
#include <sys/stat.h>
#include <time.h>

static const int W = 1016, H = 1016, FW = 2032;
static int TAILLE = getenv("PSVR2_TAILLE") ? atoi(getenv("PSVR2_TAILLE")) : 320;
static int NREP = getenv("PSVR2_NREP") ? atoi(getenv("PSVR2_NREP")) : 8;
// intrinsics published by PSVR2Toolkit (vrserver.txt) and SteamVR extrinsics (Prop_CameraToHeadTransforms, OpenGL frame)
static const double CAM[2][7] = {{382.2428, 508.9839, 506.8507, 0.021025, -0.004324, 0.000132, -0.000573},
                                 {383.94388, 502.85754, 507.32803, 0.022998, -0.007550, 0.002658, -0.001483}};
static const double EXT[2][3][4] = {
    {{0.9655, 0.0032, 0.2605, -0.04}, {-0.1335, 0.8648, 0.4841, -0.0392}, {-0.2237, -0.5021, 0.8354, -0.0809}},
    {{0.9661, 0.0112, -0.2579, 0.039}, {0.1187, 0.8677, 0.4827, -0.04}, {0.2292, -0.4969, 0.837, -0.0804}}};

extern "C" { extern float psvr2_graine[2][2][4]; extern long psvr2_graines_utilisees; }
// Reads a seed file: lines "view hand cx cy size". Missing or unreadable file = no seed.
static void lit_graines(const char *chemin)
{
	memset(psvr2_graine, 0, sizeof psvr2_graine);
	FILE *f = chemin ? fopen(chemin, "r") : NULL;
	if (!f) return;
	int v, h; float cx, cy, t;
	while (fscanf(f, "%d %d %f %f %f", &v, &h, &cx, &cy, &t) == 5)
		if (v >= 0 && v < 2 && h >= 0 && h < 2 && fabsf(cx) < 1 && fabsf(cy) < 1 && t > 0.05f && t < 0.8f) {
			psvr2_graine[v][h][0] = 1; psvr2_graine[v][h][1] = cx; psvr2_graine[v][h][2] = cy; psvr2_graine[v][h][3] = t; }
	fclose(f);
}

// Backlight (bright window behind the wheel): the hands are very dark. PSVR2_ECLAIR = "gamma:0.5", "clahe" or "clahe+gamma:0.6"
static void eclaircit(cv::Mat &im)
{
	static const char *mode = getenv("PSVR2_ECLAIR");
	if (!mode || !*mode || !strcmp(mode, "0")) return;
	if (strstr(mode, "clahe")) {
		static cv::Ptr<cv::CLAHE> cl = cv::createCLAHE(3.0, cv::Size(8, 8));
		cv::Mat o; cl->apply(im, o); im = o;
	}
	const char *g = strstr(mode, "gamma:");
	if (g) {
		static cv::Mat lut;
		if (lut.empty()) { double e = atof(g + 6); lut = cv::Mat(1, 256, CV_8UC1); for (int i = 0; i < 256; i++) lut.at<uint8_t>(i) = (uint8_t)std::lround(255.0 * pow(i / 255.0, e)); }
		cv::Mat o; cv::LUT(im, lut, o); im = o;
	}
}

int main(int argc, char **argv)
{
	if (argc < 4) { fprintf(stderr, "usage: %s models_dir output.json duration_s [transpose]\n", argv[0]); return 1; }
	const char *models = argv[1], *sortie = argv[2];
	double duree = atof(argv[3]);
	bool transpose = argc > 4 && atoi(argv[4]) == 1;

	struct t_stereo_camera_calibration *calib = NULL;
	t_stereo_camera_calibration_alloc(&calib, T_DISTORTION_FISHEYE_KB4);
	for (int i = 0; i < 2; i++) {
		calib->view[i].image_size_pixels.w = W;
		calib->view[i].image_size_pixels.h = H;
		t_camera_calibration_fill_intrinsics(&calib->view[i], CAM[i][0], CAM[i][0], CAM[i][1], CAM[i][2]);
		calib->view[i].kb4.k1 = CAM[i][3]; calib->view[i].kb4.k2 = CAM[i][4];
		calib->view[i].kb4.k3 = CAM[i][5]; calib->view[i].kb4.k4 = CAM[i][6];
		calib->view[i].distortion_model = T_DISTORTION_FISHEYE_KB4;
	}
	// OpenCV convention: x_right = R x_left + T; OpenCV camera frame = F * OpenGL, F = diag(1,-1,-1)
	double F[3] = {1, -1, -1}, R[3][3], T[3];
	for (int a = 0; a < 3; a++) {
		for (int b = 0; b < 3; b++) {
			double s = 0;
			for (int k = 0; k < 3; k++) s += EXT[1][k][a] * EXT[0][k][b]; // R1^T R0
			R[a][b] = F[a] * s * F[b];
		}
		double s = 0;
		for (int k = 0; k < 3; k++) s += EXT[1][k][a] * (EXT[0][k][3] - EXT[1][k][3]);
		T[a] = F[a] * s;
	}
	for (int a = 0; a < 3; a++) {
		calib->camera_translation[a] = T[a];
		for (int b = 0; b < 3; b++) calib->camera_rotation[a][b] = transpose ? R[b][a] : R[a][b];
	}
	fprintf(stderr, "T = %.4f %.4f %.4f (baseline %.1f mm)\n", T[0], T[1], T[2], 1000 * sqrt(T[0] * T[0] + T[1] * T[1] + T[2] * T[2]));

	struct t_hand_tracking_create_info info = {};
	for (int i = 0; i < 2; i++) {
		info.cams_info.views[i].boundary_type = HT_IMAGE_BOUNDARY_CIRCLE;
		info.cams_info.views[i].boundary.circle.normalized_center = {0.5f, 0.5f};
		info.cams_info.views[i].boundary.circle.normalized_radius = 0.55f;
		info.cams_info.views[i].camera_orientation = CAMERA_ORIENTATION_0;
	}
	struct t_hand_tracking_sync *sync = t_hand_tracking_sync_mercury_create(calib, info, models);
	if (!sync) { fprintf(stderr, "could not create the Mercury tracker\n"); return 1; }

	// file mode: if PSVR2_IMAGES=pattern (e.g. captures/img_*.png), recorded frames are replayed (each frame repeated PSVR2_NREP times, 8 by default)
	const char *motif = getenv("PSVR2_IMAGES");
	if (motif) {
		glob_t gl; glob(motif, 0, NULL, &gl);
		for (size_t k = 0; k < gl.gl_pathc; k++) {
			cv::Mat im = cv::imread(gl.gl_pathv[k], cv::IMREAD_GRAYSCALE);
			if (getenv("PSVR2_DBG")) fprintf(stderr, "[%dx%d type %d mean %.1f] ", im.cols, im.rows, im.type(), cv::mean(im)[0]);
			if (getenv("PSVR2_GRAINES")) {   // replay: one DIR/img_XXXXX.txt per frame
				std::string nom(gl.gl_pathv[k]); size_t b = nom.find_last_of('/');
				nom = std::string(getenv("PSVR2_GRAINES")) + "/" + nom.substr(b == std::string::npos ? 0 : b + 1);
				nom.replace(nom.size() - 3, 3, "txt"); lit_graines(nom.c_str());
			}
			for (int rep = 0; rep < NREP; rep++) {
				usleep(16000); struct xrt_frame *fr[2] = {NULL, NULL}; int64_t ts = os_monotonic_get_ns();
				for (int i = 0; i < 2; i++) { cv::Mat vue = im(cv::Rect(i * W, 0, W, H)), petite;
					cv::resize(vue, petite, cv::Size(TAILLE, TAILLE), 0, 0, cv::INTER_AREA); eclaircit(petite);
					u_frame_create_one_off(XRT_FORMAT_L8, TAILLE, TAILLE, &fr[i]); fr[i]->timestamp = ts;
					for (int y = 0; y < TAILLE; y++) memcpy(fr[i]->data + y * fr[i]->stride, petite.ptr(y), TAILLE); }
				struct xrt_hand_joint_set m2[2] = {}; int64_t o = 0;
				t_ht_sync_process(sync, fr[0], fr[1], &m2[0], &m2[1], &o);
				xrt_frame_reference(&fr[0], NULL); xrt_frame_reference(&fr[1], NULL);
				if (getenv("PSVR2_DBG")) fprintf(stderr, "%d%d ", m2[0].is_active, m2[1].is_active);
				if (rep < NREP - 1) continue;
				// one line per frame, parsed by outils_essai/juge.py: G = left hand, D = right hand, brut = left-camera frame, tete = head frame
				printf("%s", gl.gl_pathv[k]);
				for (int h = 0; h < 2; h++) {
					if (!m2[h].is_active) { printf(" -"); continue; }
					struct xrt_vec3 p = m2[h].values.hand_joint_set_default[XRT_HAND_JOINT_PALM].relation.pose.position;
					double ph[3]; for (int r = 0; r < 3; r++) ph[r] = EXT[0][r][0] * p.x + EXT[0][r][1] * p.y + EXT[0][r][2] * p.z + EXT[0][r][3];
					printf(" %c brut(%.3f,%.3f,%.3f) tete(%.3f,%.3f,%.3f)", h ? 68 : 71, p.x, p.y, p.z, ph[0], ph[1], ph[2]);
				}
				printf("\n");
			}
		}
		fprintf(stderr, "seeds used: %ld\n", psvr2_graines_utilisees);
		return 0;
	}
	int fd = open(getenv("PSVR2_SHM") ? getenv("PSVR2_SHM") : "/dev/shm/ignition_bq__lighthouse_camera_raw_frames_shm", O_RDONLY);
	if (fd < 0) { perror("shm"); return 1; }
	const uint8_t *shm = (const uint8_t *)mmap(NULL, FW * H, PROT_READ, MAP_SHARED, fd, 0);
	std::vector<uint8_t> a(FW * H), b(FW * H), prec(FW * H, 0);

	int64_t t0 = os_monotonic_get_ns();
	long images = 0, actif[2] = {0, 0};
	double calc = 0;
	std::string tmp = std::string(sortie) + ".tmp";
	while ((os_monotonic_get_ns() - t0) / 1e9 < duree) {
		memcpy(a.data(), shm, FW * H);
		if (a == prec) { usleep(1500); continue; }
		usleep(1500);
		memcpy(b.data(), shm, FW * H);
		if (a != b) continue; // frame being written
		prec.swap(a);
		struct xrt_frame *fr[2] = {NULL, NULL};
		int64_t ts = os_monotonic_get_ns();
		for (int i = 0; i < 2; i++) {
			// Mercury shrinks the frame to 160 px without smoothing: shrink it properly ourselves first (size PSVR2_TAILLE)
			cv::Mat vue(H, W, CV_8UC1, prec.data() + i * W, FW), petite;
			cv::resize(vue, petite, cv::Size(TAILLE, TAILLE), 0, 0, cv::INTER_AREA);
			eclaircit(petite);
			u_frame_create_one_off(XRT_FORMAT_L8, TAILLE, TAILLE, &fr[i]);
			fr[i]->timestamp = ts;
			for (int y = 0; y < TAILLE; y++) memcpy(fr[i]->data + y * fr[i]->stride, petite.ptr(y), TAILLE);
		}
		// live seeds: file rewritten continuously by the psvr2-piece service; ignored when older than half a second
		static const char *gd = getenv("PSVR2_GRAINES_DIRECT");
		if (gd) {
			struct stat st; struct timespec maint; clock_gettime(CLOCK_REALTIME, &maint);
			if (stat(gd, &st) == 0 && (maint.tv_sec - st.st_mtim.tv_sec) + (maint.tv_nsec - st.st_mtim.tv_nsec) / 1e9 < 0.5) lit_graines(gd);
			else memset(psvr2_graine, 0, sizeof psvr2_graine);
		}
		struct xrt_hand_joint_set main[2] = {};
		int64_t out_ts = 0;
		int64_t c0 = os_monotonic_get_ns();
		t_ht_sync_process(sync, fr[0], fr[1], &main[0], &main[1], &out_ts);
		calc += (os_monotonic_get_ns() - c0) / 1e6;
		xrt_frame_reference(&fr[0], NULL);
		xrt_frame_reference(&fr[1], NULL);
		images++;
		if (getenv("PSVR2_REC") && images % 15 == 0) {
			char nomf[512]; snprintf(nomf, sizeof nomf, "%s/img_%05ld.png", getenv("PSVR2_REC"), images);
			cv::Mat m(H, FW, CV_8UC1, prec.data()); cv::imwrite(nomf, m);
			FILE *lg = fopen((std::string(getenv("PSVR2_REC")) + "/mercury.txt").c_str(), "a");
			fprintf(lg, "img_%05ld.png", images);
			for (int h = 0; h < 2; h++) {
				if (!main[h].is_active) { fprintf(lg, " -"); continue; }
				for (int j : {0, 1, 11}) { struct xrt_vec3 p = main[h].values.hand_joint_set_default[j].relation.pose.position; fprintf(lg, " %.4f %.4f %.4f", p.x, p.y, p.z); }
			}
			fprintf(lg, "\n"); fclose(lg);
		}
		FILE *f = fopen(tmp.c_str(), "w");
		fprintf(f, "{\"t\": %.4f", (os_monotonic_get_ns() - t0) / 1e9);
		const char *nom[2] = {"gauche", "droite"};
		for (int h = 0; h < 2; h++) {
			if (!main[h].is_active) continue;
			actif[h]++;
			fprintf(f, ", \"%s\": [", nom[h]);
			for (int j = 0; j < XRT_HAND_JOINT_COUNT; j++) {
				struct xrt_vec3 p = main[h].values.hand_joint_set_default[j].relation.pose.position;
				struct xrt_quat q = main[h].values.hand_joint_set_default[j].relation.pose.orientation;
				// left camera frame (OpenGL) -> head frame: p_head = R0 p + t0 (the rotation would be R0 * q; it is left untouched here)
				double ph[3];
				for (int r = 0; r < 3; r++) ph[r] = EXT[0][r][0] * p.x + EXT[0][r][1] * p.y + EXT[0][r][2] * p.z + EXT[0][r][3];
				fprintf(f, "%s[%.4f, %.4f, %.4f, %.4f, %.4f, %.4f, %.4f]", j ? ", " : "", ph[0], ph[1], ph[2], q.x, q.y, q.z, q.w);
			}
			fprintf(f, "]");
		}
		fprintf(f, "}\n");
		fclose(f);
		rename(tmp.c_str(), sortie);
	}
	double el = (os_monotonic_get_ns() - t0) / 1e9;
	printf("%ld frames in %.0f s = %.1f frames/s; Mercury %.1f ms per frame on average\n", images, el, images / el, calc / std::max(1L, images));
	printf("seeds used: %ld\n", psvr2_graines_utilisees);
	printf("left hand active %ld/%ld (%.0f %%), right hand %ld/%ld (%.0f %%)\n", actif[0], images, 100.0 * actif[0] / std::max(1L, images), actif[1], images, 100.0 * actif[1] / std::max(1L, images));
	t_ht_sync_destroy(&sync);
	return 0;
}
