#include <X11/Xlib.h>
#include <stdlib.h>
#include <unistd.h>

#include "display_backend.h"
#include "my_application.h"

static bool env_is_set(const char* name) {
  const char* value = getenv(name);
  return value != nullptr && value[0] != '\0';
}

static bool env_is_one(const char* name) {
  const char* value = getenv(name);
  return value != nullptr && value[0] == '1';
}

// True when the proprietary NVIDIA kernel driver is loaded.
static bool nvidia_driver_loaded() {
  return access("/sys/module/nvidia", F_OK) == 0 ||
         access("/proc/driver/nvidia/version", F_OK) == 0;
}

// Flutter's GTK window can stop presenting frames on some Wayland sessions
// while the app keeps running: on KDE Plasma with Intel + NVIDIA graphics a
// radio write finished but the window stayed on 18% until it was killed, and
// the same write ran normally with GDK_BACKEND=x11 (ledger w-20261121-ab4d).
// From 1.0.74 to 1.0.96 every Wayland session was sent to XWayland, which
// left HiDPI screens unscaled on KDE (tiny text, UID 1523). XWayland is now
// used only where the freeze was seen: the NVIDIA driver is loaded. Other
// Wayland sessions keep native Wayland, which scales correctly.
//
// Overrides: GDK_BACKEND set by the user wins, NEWCHIRP_WAYLAND=1 keeps native
// Wayland, NEWCHIRP_X11=1 uses XWayland on any Wayland session.
static bool prefer_xwayland() {
  if (env_is_set("GDK_BACKEND")) return false;
  newchirp_runner::BackendInputs inputs;
  inputs.wayland_display = env_is_set("WAYLAND_DISPLAY");
  inputs.x11_display = env_is_set("DISPLAY");
  inputs.force_wayland = env_is_one("NEWCHIRP_WAYLAND");
  inputs.force_x11 = env_is_one("NEWCHIRP_X11");
  inputs.nvidia_driver = nvidia_driver_loaded();
  if (!newchirp_runner::ShouldPreferXWayland(inputs)) return false;
  setenv("GDK_BACKEND", "x11", 0);
  return true;
}

// Under XWayland, KDE's default "Apply scaling themselves" leaves X11 windows
// at 1x and publishes the desktop scale as Xft.dpi (192 for 200%). Flutter
// takes its pixel ratio from GDK's integer window scale, so without this a
// HiDPI laptop shows microscopic text. GDK_SCALE set by the user wins. When
// KDE scales X11 apps itself, Xft.dpi stays at 96 and nothing changes.
static void apply_xwayland_scale() {
  if (env_is_set("GDK_SCALE")) return;
  Display* display = XOpenDisplay(nullptr);
  if (display == nullptr) return;
  const char* dpi = XGetDefault(display, "Xft", "dpi");
  const int scale = newchirp_runner::WindowScaleForXftDpi(dpi);
  XCloseDisplay(display);
  if (scale < 2) return;
  char value[4];
  value[0] = static_cast<char>('0' + scale);
  value[1] = '\0';
  setenv("GDK_SCALE", value, 0);
}

int main(int argc, char** argv) {
  if (prefer_xwayland()) apply_xwayland_scale();
  g_autoptr(MyApplication) app = my_application_new();
  return g_application_run(G_APPLICATION(app), argc, argv);
}
