#!/usr/bin/env python3
"""Install an opencv-python wheel that matches numpy 2 into Autovisor's packages/.

The bundled installer picks opencv-python 4.10.0.82 (built against numpy 1.x)
because of a version-normalisation bug, which fails against the bundled
numpy 2.1.3. This helper installs the numpy 2 compatible 4.10.0.84 build.

Usage:
    python install_opencv.py --app "D:\\...\\Autovisor by loory"
    python install_opencv.py --app <dir> --wheel opencv_python-4.10.0.84-cp37-abi3-win_amd64.whl
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

VERSION = "4.10.0.84"
MIRROR = "https://mirrors.huaweicloud.com/repository/pypi/simple"


def find_wheel(src_dir):
    for name in os.listdir(src_dir):
        if name.startswith("opencv_python-") and name.endswith(".whl"):
            return os.path.join(src_dir, name)
    raise SystemExit(f"no opencv_python wheel found in {src_dir}")


def download_wheel(tmpdir):
    cmd = [
        sys.executable, "-m", "pip", "download", f"opencv-python=={VERSION}",
        "--only-binary=:all:", "--no-deps", "-d", tmpdir,
        "-i", MIRROR, "--trusted-host", "mirrors.huaweicloud.com",
    ]
    print("downloading wheel:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    return find_wheel(tmpdir)


def remove_stale(packages):
    for name in ("cv2", "opencv_python-4.10.0.82.dist-info"):
        path = os.path.join(packages, name)
        if os.path.isdir(path):
            shutil.rmtree(path)
            print("removed", path)
        elif os.path.isfile(path):
            os.remove(path)
            print("removed", path)
    # leftover zero-byte wheel files from failed downloads
    for name in os.listdir(packages):
        path = os.path.join(packages, name)
        if name.endswith(".whl") and os.path.isfile(path) and os.path.getsize(path) == 0:
            os.remove(path)
            print("removed empty wheel", path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--app", required=True, help="directory that contains Autovisor.exe")
    ap.add_argument("--wheel", help="local opencv_python wheel (skips download)")
    args = ap.parse_args()

    app = os.path.abspath(args.app)
    packages = os.path.join(app, "packages")
    if not os.path.isdir(packages):
        raise SystemExit(f"not found: {packages}")

    tmpdir = tempfile.mkdtemp(prefix="opencv-wheel-")
    try:
        wheel = args.wheel or download_wheel(tmpdir)
        print("using wheel:", wheel)
        remove_stale(packages)
        with zipfile.ZipFile(wheel) as z:
            z.extractall(packages)
        print(f"extracted {len(z.namelist())} entries into {packages}")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    cv2_config = os.path.join(packages, "cv2", "config.py")
    print("cv2/config.py present:", os.path.isfile(cv2_config))


if __name__ == "__main__":
    main()
