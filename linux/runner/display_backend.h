#ifndef RUNNER_DISPLAY_BACKEND_H_
#define RUNNER_DISPLAY_BACKEND_H_

// Pure decisions for the Linux display backend, kept free of GTK and X11 so
// they can be checked without a display (test/linux_display_backend_test.py).

#include <stdlib.h>

namespace newchirp_runner {

struct BackendInputs {
  bool wayland_display = false;  // WAYLAND_DISPLAY is set.
  bool x11_display = false;      // DISPLAY is set (XWayland is available).
  bool force_wayland = false;    // NEWCHIRP_WAYLAND=1.
  bool force_x11 = false;        // NEWCHIRP_X11=1.
  bool nvidia_driver = false;    // The proprietary NVIDIA driver is loaded.
};

// Whether to start GTK on XWayland instead of native Wayland. Only Wayland
// sessions that also offer XWayland are candidates. NEWCHIRP_WAYLAND=1 wins
// over NEWCHIRP_X11=1; otherwise XWayland is used where the window freeze was
// seen (NVIDIA driver loaded, ledger w-20261121-ab4d).
inline bool ShouldPreferXWayland(const BackendInputs& in) {
  if (!in.wayland_display || !in.x11_display) return false;
  if (in.force_wayland) return false;
  if (in.force_x11) return true;
  return in.nvidia_driver;
}

// Integer GDK window scale for an Xft.dpi resource value: 96 dpi is 1x.
// Rounds to the nearest whole scale, so 125% stays 1x and 150% or 175% become
// 2x (slightly large but readable, rather than tiny). Returns 1 for a missing
// or unparseable value and caps at 4.
inline int WindowScaleForXftDpi(const char* dpi) {
  if (dpi == nullptr || dpi[0] == '\0') return 1;
  char* end = nullptr;
  const double value = strtod(dpi, &end);
  if (end == dpi || !(value > 0)) return 1;
  int scale = static_cast<int>(value / 96.0 + 0.5);
  if (scale < 1) scale = 1;
  if (scale > 4) scale = 4;
  return scale;
}

}  // namespace newchirp_runner

#endif  // RUNNER_DISPLAY_BACKEND_H_
