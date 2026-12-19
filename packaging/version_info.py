import re
import sys
from pathlib import Path

TEMPLATE = """VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({major}, {minor}, {patch}, 0),
    prodvers=({major}, {minor}, {patch}, 0),
    mask=0x3F,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0),
  ),
  kids=[
    StringFileInfo(
      [
        StringTable(
          "040904B0",
          [
            StringStruct("CompanyName", "Anjali Shakya & Ayush Bajpai"),
            StringStruct("FileDescription", "Auto Brightness for Windows"),
            StringStruct("FileVersion", "{version}.0"),
            StringStruct("InternalName", "AutoBrightness"),
            StringStruct("LegalCopyright", "Copyright (c) 2023-2026 Ayush Bajpai & Anjali Shakya"),
            StringStruct("OriginalFilename", "AutoBrightness.exe"),
            StringStruct("ProductName", "Auto Brightness"),
            StringStruct("ProductVersion", "{version}.0"),
          ],
        )
      ]
    ),
    VarFileInfo([VarStruct("Translation", [1033, 1200])]),
  ],
)
"""


def parse_version(raw):
    cleaned = raw.strip().lstrip("v")
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", cleaned)
    if not match:
        raise ValueError(f"Expected X.Y.Z version, got: {raw!r}")
    return match.groups()


def write_version_info(raw_version, output_path):
    major, minor, patch = parse_version(raw_version)
    version = f"{major}.{minor}.{patch}"
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        TEMPLATE.format(major=major, minor=minor, patch=patch, version=version),
        encoding="utf-8",
    )
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python packaging/version_info.py <X.Y.Z> [output_path]")
    target = sys.argv[2] if len(sys.argv) >= 3 else "build/version_info.txt"
    print(write_version_info(sys.argv[1], target))
