"""Checks the Linux runner's display-backend decisions (UID 1523).

linux/runner/display_backend.h has no GTK or X11 dependency, so a small
driver program is compiled with the host C++ compiler and its answers are
compared here. Skipped when no compiler is available.
"""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
HEADER_DIR = ROOT / "linux" / "runner"

DRIVER = r"""
#include <stdio.h>
#include "display_backend.h"
using namespace newchirp_runner;
int main() {
  const char* dpis[] = {nullptr, "", "abc", "96", "120", "144", "168",
                        "192", "288", "960", "-5"};
  for (const char* d : dpis) printf("dpi %s %d\n", d ? d : "(null)",
                                    WindowScaleForXftDpi(d));
  for (int bits = 0; bits < 32; ++bits) {
    BackendInputs in;
    in.wayland_display = bits & 1;
    in.x11_display = bits & 2;
    in.force_wayland = bits & 4;
    in.force_x11 = bits & 8;
    in.nvidia_driver = bits & 16;
    printf("backend %d %d\n", bits, ShouldPreferXWayland(in) ? 1 : 0);
  }
  return 0;
}
"""


def _compiler():
    for name in ("c++", "g++", "clang++"):
        path = shutil.which(name)
        if path:
            return path
    return None


@unittest.skipIf(_compiler() is None, "no C++ compiler")
class LinuxDisplayBackendTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "driver.cc"
            binary = Path(tmp) / "driver"
            source.write_text(DRIVER)
            subprocess.run(
                [_compiler(), "-std=c++17", "-I", str(HEADER_DIR),
                 str(source), "-o", str(binary)],
                check=True,
            )
            output = subprocess.run(
                [str(binary)], check=True, capture_output=True, text=True
            ).stdout
        cls.scales = {}
        cls.backend = {}
        for line in output.splitlines():
            kind, key, value = line.split(" ")
            if kind == "dpi":
                cls.scales[key] = int(value)
            else:
                cls.backend[int(key)] = value == "1"

    def test_xft_dpi_rounds_to_whole_window_scale(self):
        self.assertEqual(self.scales["(null)"], 1)
        self.assertEqual(self.scales[""], 1)
        self.assertEqual(self.scales["abc"], 1)
        self.assertEqual(self.scales["-5"], 1)
        self.assertEqual(self.scales["96"], 1)
        self.assertEqual(self.scales["120"], 1)  # 125% stays 1x
        self.assertEqual(self.scales["144"], 2)  # 150%
        self.assertEqual(self.scales["168"], 2)  # 175%
        self.assertEqual(self.scales["192"], 2)  # 200%
        self.assertEqual(self.scales["288"], 3)
        self.assertEqual(self.scales["960"], 4)  # capped

    def test_xwayland_only_on_wayland_with_xwayland_and_nvidia_or_opt_in(self):
        for bits, chosen in self.backend.items():
            wayland, x11 = bool(bits & 1), bool(bits & 2)
            force_wayland, force_x11 = bool(bits & 4), bool(bits & 8)
            nvidia = bool(bits & 16)
            if not (wayland and x11) or force_wayland:
                expected = False
            else:
                expected = force_x11 or nvidia
            self.assertEqual(chosen, expected, bits)

    def test_kde_wayland_without_nvidia_stays_native(self):
        # UID 1523: Kubuntu Wayland on a Framework laptop (no NVIDIA).
        self.assertFalse(self.backend[1 | 2])
        # w-20261121-ab4d: KDE Wayland with Intel + NVIDIA keeps XWayland.
        self.assertTrue(self.backend[1 | 2 | 16])


if __name__ == "__main__":
    unittest.main()
