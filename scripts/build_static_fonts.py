"""Instantiate static TrueType font weights from local Windows variable fonts.

Chromium/Skia often falls back to Type3 per-glyph outline streams when
exporting CJK variable fonts at custom intermediate weights, inflating PDF
file size by 5-10x. Generating discrete static TTF instances avoids Type3
fallback and lets Chromium embed compact Type0 TrueType subsets.
"""

import argparse
import os
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont


WINDOWS_FONTS = Path(os.environ.get("WINDOWS_FONTS_DIR", r"C:\Windows\Fonts"))
SKILL_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = SKILL_DIR / "resources" / "fonts"

INSTANCES = [
    ("NotoSerifSC-VF.ttf", "NotoSerifSC-Regular.ttf", {"wght": 400}),
    ("NotoSerifSC-VF.ttf", "NotoSerifSC-Bold.ttf", {"wght": 700}),
    ("NotoSerifSC-VF.ttf", "NotoSerifSC-ExtraBold.ttf", {"wght": 850}),
    ("NotoSansSC-VF.ttf", "NotoSansSC-Regular.ttf", {"wght": 400}),
    ("NotoSansSC-VF.ttf", "NotoSansSC-Bold.ttf", {"wght": 750}),
    ("bahnschrift.ttf", "Bahnschrift-Regular.ttf", {"wght": 400, "wdth": 100}),
    ("bahnschrift.ttf", "Bahnschrift-Bold.ttf", {"wght": 700, "wdth": 100}),
]


def build_fonts(force: bool = False) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for src_name, dst_name, coords in INSTANCES:
        src_path = WINDOWS_FONTS / src_name
        dst_path = OUT_DIR / dst_name
        if not src_path.exists():
            raise FileNotFoundError(f"Source variable font not found: {src_path}")

        if dst_path.exists() and not force:
            with TTFont(dst_path) as check:
                assert "fvar" not in check, f"Existing font is still variable: {dst_path}"
            print(f"[SKIP] {dst_name} ({dst_path.stat().st_size / (1024 * 1024):.2f} MB)")
            continue

        with TTFont(src_path) as vf:
            static_font = instantiateVariableFont(vf, coords)
            static_font.save(dst_path)

        with TTFont(dst_path) as verify:
            assert "fvar" not in verify, f"Failed to strip fvar axis from {dst_path}"

        print(f"[OK]   {dst_name} <- {src_name} {coords} ({dst_path.stat().st_size / (1024 * 1024):.2f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build static font instances for bilibili-vod-dossier.")
    parser.add_argument("--force", action="store_true", help="Overwrite existing static TTF files.")
    args = parser.parse_args()
    build_fonts(force=args.force)


if __name__ == "__main__":
    main()
