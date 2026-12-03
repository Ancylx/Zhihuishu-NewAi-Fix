import os
import shutil
import subprocess
import sys

from modules.version import __version__

name = "Autovisor"

# 必须与 modules.installer.SUPPORTED_PYTHON 一致: 冻结产物内嵌的解释器会由
# Autovisor.exe 启动时校验, 不在范围内会直接拒绝运行。
BUILD_PYTHON = ((3, 10), (3, 11), (3, 12), (3, 13))

ROOT = os.path.dirname(os.path.abspath(__file__))


def check_build_python():
    """用固定的解释器构建, 避免 PATH 上另一个 pyinstaller 悄悄换掉运行时。"""
    if sys.version_info[:2] not in BUILD_PYTHON:
        supported = ", ".join(f"{major}.{minor}" for major, minor in BUILD_PYTHON)
        raise SystemExit(
            f"构建需要 Python {supported}, 当前是 {sys.version_info[0]}.{sys.version_info[1]}"
            f"({sys.executable}); 否则打包出来的 Autovisor.exe 会在启动时拒绝运行。"
        )
    try:
        import PyInstaller  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            f"当前 Python 缺少 PyInstaller: {sys.executable}\n"
            "可执行: uv run --with pyinstaller python build.py"
        ) from exc


def parse_version_tuple(version_str: str) -> tuple[int, int, int, int]:
    parts = [int(part) for part in version_str.split(".")[:3]]
    while len(parts) < 3:
        parts.append(0)
    return (parts[0], parts[1], parts[2], 0)


def write_version_info(path: str) -> None:
    ver_tuple = parse_version_tuple(__version__)
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={ver_tuple},
    prodvers={ver_tuple},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '080404B0',
        [
          StringStruct('CompanyName', 'loory'),
          StringStruct('FileDescription', 'Autovisor 智慧树课程自动化工具 (by loory)'),
          StringStruct('FileVersion', '{__version__}'),
          StringStruct('InternalName', 'Autovisor'),
          StringStruct('LegalCopyright', 'Copyright (c) 2024 PengChengxu; Copyright (c) 2026 loory'),
          StringStruct('OriginalFilename', 'Autovisor.exe'),
          StringStruct('ProductName', 'Autovisor'),
          StringStruct('ProductVersion', '{__version__}')
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"""
    with open(path, "w", encoding="utf-8") as file:
        file.write(content)


check_build_python()

version_file = os.path.join(ROOT, "version_info.txt")
spec_file = os.path.join(ROOT, f"{name}.spec")

cmd = [
    sys.executable, "-m", "PyInstaller",
    "--log-level=INFO",
    "--noconfirm",
    "-c",
    "-i", os.path.join(ROOT, "resources", "zhs.ico"),
    "--onedir",
    "--contents-directory=internal",
    f"--name={name}",
    os.path.join(ROOT, "Autovisor.py"),
    "--exclude-module", "cv2",
    "--exclude-module", "numpy",
]

if os.name == "nt":
    write_version_info(version_file)
    cmd.extend(["--version-file", version_file])

try:
    code = subprocess.call(cmd, cwd=ROOT)
    if code != 0:
        raise SystemExit(f"pyinstaller 构建失败: {name} (exit={code})")

    dist_dir = os.path.join(ROOT, "dist", name)
    os.makedirs(os.path.join(dist_dir, "resources"), exist_ok=True)
    os.makedirs(os.path.join(dist_dir, "data"), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, "config.ini.example"), os.path.join(dist_dir, "config.ini"))
    shutil.copyfile(os.path.join(ROOT, "data", "mirrors.json"), os.path.join(dist_dir, "data", "mirrors.json"))
    shutil.copyfile(os.path.join(ROOT, "resources", "stealth.min.js"), os.path.join(dist_dir, "resources", "stealth.min.js"))
    shutil.copyfile(os.path.join(ROOT, "LICENSE"), os.path.join(dist_dir, "LICENSE"))

    # 稳定 ABI (abi3) 扩展(如 opencv 的 cv2.pyd)依赖 python3.dll,
    # PyInstaller 不会自动收集,必须随包提供,否则运行时报 "DLL load failed while importing cv2".
    python3_dll = os.path.join(sys.base_prefix, "python3.dll")
    if os.path.isfile(python3_dll):
        shutil.copyfile(python3_dll, os.path.join(dist_dir, "internal", "python3.dll"))
    else:
        print(f"WARNING: 未找到 {python3_dll}, 发行版可能因缺少 python3.dll 导致 cv2 加载失败!")
finally:
    shutil.rmtree(os.path.join(ROOT, "build"), ignore_errors=True)
    if os.path.isfile(spec_file):
        os.remove(spec_file)
    if os.path.isfile(version_file):
        os.remove(version_file)
