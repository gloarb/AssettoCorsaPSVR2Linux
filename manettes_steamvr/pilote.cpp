// SteamVR driver: two virtual controllers whose pose is that of the tracked hands (file written by volant.publie).
// File read: /dev/shm/psvr2_manettes.txt, one line per hand "hand valid x y z qw qx qy qz trigger" (raw tracking frame).
// A missing hand, or a file older than 0.3 s, gives a "not tracked" controller: the game ignores it.
// Names: pilote = driver, manette = controller, main = hand, gauche = left, droite = right, gachette = trigger.
#include <openvr_driver.h>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <sys/stat.h>
#include <thread>
#include <time.h>
#include <unistd.h>

using namespace vr;

static const char *FICHIER = "/dev/shm/psvr2_manettes.txt";
static const double AGE_MAX_S = 0.3;

struct Lecture { bool valide; double p[3], q[4], gachette; };

// Reads the file; returns false if it is missing, too old or malformed (both hands are then absent).
static bool lit(Lecture m[2])
{
	m[0].valide = m[1].valide = false;
	struct stat st; struct timespec maintenant;
	if (stat(FICHIER, &st) != 0) return false;
	clock_gettime(CLOCK_REALTIME, &maintenant);
	double age = (maintenant.tv_sec - st.st_mtim.tv_sec) + (maintenant.tv_nsec - st.st_mtim.tv_nsec) * 1e-9;
	if (age > AGE_MAX_S || age < -1.0) return false;
	FILE *f = fopen(FICHIER, "r");
	if (!f) return false;
	for (int k = 0; k < 2; k++) {
		int i, v; Lecture l;
		if (fscanf(f, "%d %d %lf %lf %lf %lf %lf %lf %lf %lf", &i, &v, &l.p[0], &l.p[1], &l.p[2], &l.q[0], &l.q[1], &l.q[2], &l.q[3], &l.gachette) != 10) break;
		if (i < 0 || i > 1) continue;
		double n = std::sqrt(l.q[0] * l.q[0] + l.q[1] * l.q[1] + l.q[2] * l.q[2] + l.q[3] * l.q[3]);
		bool fini = std::isfinite(n) && std::isfinite(l.p[0]) && std::isfinite(l.p[1]) && std::isfinite(l.p[2]);
		l.valide = v == 1 && fini && n > 0.9 && n < 1.1;
		m[i] = l;
	}
	fclose(f);
	return true;
}

class Manette : public ITrackedDeviceServerDriver
{
public:
	explicit Manette(int main) : main_(main) {}

	EVRInitError Activate(uint32_t id) override
	{
		id_ = id;
		PropertyContainerHandle_t c = VRProperties()->TrackedDeviceToPropertyContainer(id);
		VRProperties()->SetStringProperty(c, Prop_ModelNumber_String, "PSVR2 Hands");
		VRProperties()->SetStringProperty(c, Prop_ManufacturerName_String, "HTC");
		VRProperties()->SetStringProperty(c, Prop_RenderModelName_String, "vr_controller_vive_1_5");
		VRProperties()->SetStringProperty(c, Prop_ControllerType_String, "vive_controller");
		VRProperties()->SetStringProperty(c, Prop_InputProfilePath_String, "{htc}/input/vive_controller_profile.json");
		VRProperties()->SetInt32Property(c, Prop_ControllerRoleHint_Int32, main_ == 0 ? TrackedControllerRole_LeftHand : TrackedControllerRole_RightHand);
		VRProperties()->SetInt32Property(c, Prop_DeviceClass_Int32, TrackedDeviceClass_Controller);
		VRDriverInput()->CreateBooleanComponent(c, "/input/trigger/click", &clic_);
		VRDriverInput()->CreateScalarComponent(c, "/input/trigger/value", &valeur_, VRScalarType_Absolute, VRScalarUnits_NormalizedOneSided);
		VRDriverInput()->CreateBooleanComponent(c, "/input/grip/click", &autre_[0]);
		VRDriverInput()->CreateBooleanComponent(c, "/input/application_menu/click", &autre_[1]);
		VRDriverInput()->CreateBooleanComponent(c, "/input/system/click", &autre_[2]);
		VRDriverInput()->CreateBooleanComponent(c, "/input/trackpad/click", &autre_[3]);
		VRDriverInput()->CreateBooleanComponent(c, "/input/trackpad/touch", &autre_[4]);
		VRInputComponentHandle_t h;
		VRDriverInput()->CreateScalarComponent(c, "/input/trackpad/x", &h, VRScalarType_Absolute, VRScalarUnits_NormalizedTwoSided);
		VRDriverInput()->CreateScalarComponent(c, "/input/trackpad/y", &h, VRScalarType_Absolute, VRScalarUnits_NormalizedTwoSided);
		VRDriverInput()->CreateHapticComponent(c, "/output/haptic", &h);
		return VRInitError_None;
	}
	void Deactivate() override { id_ = k_unTrackedDeviceIndexInvalid; }
	void EnterStandby() override {}
	void *GetComponent(const char *) override { return nullptr; }
	void DebugRequest(const char *, char *reponse, uint32_t taille) override { if (taille) reponse[0] = 0; }
	DriverPose_t GetPose() override { return pose(Lecture{}); }

	static DriverPose_t pose(const Lecture &l)
	{
		DriverPose_t p; memset(&p, 0, sizeof p);
		p.qWorldFromDriverRotation.w = p.qDriverFromHeadRotation.w = p.qRotation.w = 1.0;
		p.deviceIsConnected = true;
		p.poseIsValid = l.valide;
		p.result = l.valide ? TrackingResult_Running_OK : TrackingResult_Running_OutOfRange;
		if (l.valide) {
			for (int i = 0; i < 3; i++) p.vecPosition[i] = l.p[i];
			p.qRotation.w = l.q[0]; p.qRotation.x = l.q[1]; p.qRotation.y = l.q[2]; p.qRotation.z = l.q[3];
		}
		return p;
	}

	void met_a_jour(const Lecture &l)
	{
		if (id_ == k_unTrackedDeviceIndexInvalid) return;
		VRServerDriverHost()->TrackedDevicePoseUpdated(id_, pose(l), sizeof(DriverPose_t));
		double g = l.valide ? l.gachette : 0.0;
		VRDriverInput()->UpdateScalarComponent(valeur_, (float)g, 0);
		VRDriverInput()->UpdateBooleanComponent(clic_, g > 0.75, 0);
	}

private:
	int main_;
	std::atomic<uint32_t> id_{k_unTrackedDeviceIndexInvalid};
	VRInputComponentHandle_t clic_ = 0, valeur_ = 0, autre_[5] = {};
};

class Fournisseur : public IServerTrackedDeviceProvider
{
public:
	EVRInitError Init(IVRDriverContext *contexte) override
	{
		VR_INIT_SERVER_DRIVER_CONTEXT(contexte);
		VRServerDriverHost()->TrackedDeviceAdded("psvr2_main_gauche", TrackedDeviceClass_Controller, &gauche_);
		VRServerDriverHost()->TrackedDeviceAdded("psvr2_main_droite", TrackedDeviceClass_Controller, &droite_);
		marche_ = true;
		fil_ = std::thread([this] {
			while (marche_) {
				Lecture m[2]; lit(m);
				gauche_.met_a_jour(m[0]); droite_.met_a_jour(m[1]);
				usleep(8000);
			}
		});
		VRDriverLog()->Log("psvr2_manettes: two virtual controllers registered");
		return VRInitError_None;
	}
	void Cleanup() override { marche_ = false; if (fil_.joinable()) fil_.join(); VR_CLEANUP_SERVER_DRIVER_CONTEXT(); }
	const char *const *GetInterfaceVersions() override { return k_InterfaceVersions; }
	void RunFrame() override {}
	bool ShouldBlockStandbyMode() override { return false; }
	void EnterStandby() override {}
	void LeaveStandby() override {}

private:
	Manette gauche_{0}, droite_{1};
	std::atomic<bool> marche_{false};
	std::thread fil_;
};

static Fournisseur fournisseur;

extern "C" __attribute__((visibility("default"))) void *HmdDriverFactory(const char *interface, int *code)
{
	if (strcmp(interface, IServerTrackedDeviceProvider_Version) == 0) return &fournisseur;
	if (code) *code = VRInitError_Init_InterfaceNotFound;
	return nullptr;
}
