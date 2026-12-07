"""Render magazine HTML to A4 PDF via Playwright/Chrome, audit leakage, and export PNG previews."""

import argparse
import os
import re
import shutil
import sys
import tempfile
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
import pymupdf

DEFAULT_BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]

SKILL_DIR = Path(__file__).resolve().parent.parent
STATIC_FONT_DIR = SKILL_DIR / "resources" / "fonts"

REDLINE_PATTERN = re.compile(
    r"61%|35%|左栏|右栏|炭黑|信号红|普鲁士钢蓝|宋体|楷体|黑体|四级字体|教辅|TUTOR|"
    r"CONSTRUCTIVIST|就近穿插|微型图钉|微型结构钉|话术解构|切割策略|逻辑盲区|"
    r"不可证伪|二阶警报|二阶译码|ASR\s*校注|听写校注|完整版补录"
)


def find_browser(explicit_path: str | None) -> str | None:
    """Locate a local Chromium/Chrome/Edge executable, or None to use Playwright's bundled Chromium."""
    if explicit_path:
        if os.path.exists(explicit_path):
            return explicit_path
        raise FileNotFoundError(f"Browser executable not found: {explicit_path}")
    for candidate in DEFAULT_BROWSERS:
        if os.path.exists(candidate):
            return candidate
    return None


def write_pdf_with_lock_fallback(pdf_bytes: bytes, target_pdf: Path) -> Path:
    """Write rendered PDF bytes to target path, falling back to _v2/_v3 if locked by a viewer."""
    stem = re.sub(r"_v\d+$", "", target_pdf.stem)
    candidates = [target_pdf] + [
        target_pdf.with_name(f"{stem}_v{idx}{target_pdf.suffix}") for idx in range(2, 20)
    ]
    last_err: Exception | None = None
    for candidate in candidates:
        try:
            candidate.write_bytes(pdf_bytes)
            if candidate != target_pdf:
                print(
                    f"[LOCK FALLBACK] {target_pdf.name} is open/locked; saved updated PDF to {candidate}",
                    flush=True,
                )
            return candidate
        except PermissionError as exc:
            last_err = exc
        except OSError as exc:
            if exc.errno in (13, 32):
                last_err = exc
            else:
                raise
    raise PermissionError(f"Unable to write PDF (all candidates locked): {last_err}")


def audit_rendered_pdf(pdf_path: Path, strict_audit: bool) -> list[tuple[int, list[str]]]:
    """Extract PDF page text, log summaries, and scan for banned meta-discourse strings."""
    reader = PdfReader(str(pdf_path))
    num_pages = len(reader.pages)
    print(f"[PYPDF] Total pages: {num_pages}", flush=True)

    hits: list[tuple[int, list[str]]] = []
    for idx, pg in enumerate(reader.pages, 1):
        raw_txt = unicodedata.normalize("NFKC", pg.extract_text() or "")
        flat_txt = raw_txt.strip().replace("\n", " ")
        compact_txt = re.sub(r"\s+", "", raw_txt)
        print(f"  Page {idx:02d}: {len(flat_txt)} chars | {flat_txt[:60]}...", flush=True)

        matched = sorted(set(REDLINE_PATTERN.findall(raw_txt) + REDLINE_PATTERN.findall(compact_txt)))
        if matched:
            hits.append((idx, matched))

    print(f"[AUDIT] Redline hits: {hits}", flush=True)
    if hits and strict_audit:
        raise RuntimeError(f"Strict meta-discourse audit failed on pages: {hits}")
    return hits


def _resolve_local_img(src: str, html_dir: Path) -> Path | None:
    """Resolve an <img src> string to a local file path if applicable."""
    if not src or src.startswith(("data:", "http://", "https://", "blob:")):
        return None
    if src.startswith("file://"):
        parsed = urllib.parse.urlparse(src)
        path_str = urllib.request.url2pathname(parsed.path)
        return Path(path_str)
    return (html_dir / urllib.parse.unquote(src)).resolve()


def _has_real_transparency(img: Image.Image) -> bool:
    """Return True if an image uses non-opaque alpha pixels that JPEG would flatten."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        alpha = img.convert("RGBA").getchannel("A")
        min_alpha, _ = alpha.getextrema()
        return min_alpha < 250
    return False


def _resolve_static_fonts(raw_html: str) -> tuple[str, bool]:
    """Resolve relative url('fonts/*.ttf') references to local skill static fonts, building them if needed."""
    font_pattern = re.compile(r"""url\((['"]?)fonts/([^'")\s]+\.ttf)\1\)""")
    matches = font_pattern.findall(raw_html)
    if not matches:
        return raw_html, False

    needed = {name for _, name in matches}
    missing = [name for name in sorted(needed) if not (STATIC_FONT_DIR / name).exists()]
    if missing:
        print(f"[FONTS] Generating missing static fonts in {STATIC_FONT_DIR}: {missing}", flush=True)
        script_dir = str(Path(__file__).resolve().parent)
        if script_dir not in sys.path:
            sys.path.insert(0, script_dir)
        from build_static_fonts import build_fonts

        build_fonts(force=False)

    def replace_font(match: re.Match[str]) -> str:
        quote, font_name = match.groups()
        font_path = STATIC_FONT_DIR / font_name
        if not font_path.exists():
            raise FileNotFoundError(f"Static font not found: {font_path}")
        q = quote or "'"
        return f"url({q}{font_path.resolve().as_uri()}{q})"

    return font_pattern.sub(replace_font, raw_html), True


def prepare_render_html(
    html_path: Path,
    optimize_images: bool = True,
    max_px: int = 2400,
    quality: int = 88,
    min_kb: int = 350,
) -> tuple[Path, Path | None]:
    """Prepare a temporary HTML copy with resolved static font URIs and JPEG-optimized raster images.

    Original source images and the caller's HTML file remain untouched on disk.
    """
    raw_html = html_path.read_text(encoding="utf-8")
    new_html, fonts_rewritten = _resolve_static_fonts(raw_html)

    img_pattern = re.compile(r'(<img\b[^>]*\bsrc=)(["\'])([^"\']+)\2', re.IGNORECASE)
    min_bytes = min_kb * 1024
    cache: dict[Path, Path] = {}
    tmp_dir: Path | None = None
    saved_bytes = 0

    def convert_src(match: re.Match[str]) -> str:
        nonlocal tmp_dir, saved_bytes
        prefix, quote, src = match.groups()
        local_path = _resolve_local_img(src, html_path.parent)
        if not local_path or not local_path.exists():
            return match.group(0)
        ext = local_path.suffix.lower()
        if ext not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
            return match.group(0)
        orig_size = local_path.stat().st_size
        if orig_size < min_bytes:
            return match.group(0)

        if local_path in cache:
            out_jpg = cache[local_path]
            return f"{prefix}{quote}{out_jpg.resolve().as_uri()}{quote}"

        try:
            with Image.open(local_path) as im:
                if _has_real_transparency(im):
                    return match.group(0)
                w, h = im.size
                scale = min(1.0, max_px / float(max(w, h))) if max(w, h) > max_px else 1.0
                if scale < 1.0:
                    im = im.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.Resampling.LANCZOS)
                rgb = im.convert("RGB")
                if tmp_dir is None:
                    tmp_dir = Path(tempfile.mkdtemp(prefix="bili_pdf_opt_"))
                out_jpg = tmp_dir / f"{len(cache):03d}_{local_path.stem}.jpg"
                rgb.save(out_jpg, format="JPEG", quality=quality, optimize=True, progressive=True)
        except Exception as exc:
            print(f"[IMG-OPT] Skip {local_path.name}: {exc}", flush=True)
            return match.group(0)

        new_size = out_jpg.stat().st_size
        if new_size >= orig_size:
            out_jpg.unlink(missing_ok=True)
            return match.group(0)

        cache[local_path] = out_jpg
        saved_bytes += orig_size - new_size
        print(
            f"[IMG-OPT] {local_path.name}: {orig_size / 1024:.0f} KB -> {new_size / 1024:.0f} KB JPEG",
            flush=True,
        )
        return f"{prefix}{quote}{out_jpg.resolve().as_uri()}{quote}"

    if optimize_images:
        new_html = img_pattern.sub(convert_src, new_html)

    if not fonts_rewritten and not cache:
        if tmp_dir is not None:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        return html_path, None

    if tmp_dir is None:
        tmp_dir = Path(tempfile.mkdtemp(prefix="bili_pdf_opt_"))

    base_tag = f'<base href="{html_path.parent.resolve().as_uri()}/">'
    if "<head>" in new_html and "<base " not in new_html:
        new_html = new_html.replace("<head>", f"<head>\n{base_tag}", 1)
    tmp_html = tmp_dir / html_path.name
    tmp_html.write_text(new_html, encoding="utf-8")
    if cache:
        print(f"[IMG-OPT] Optimized {len(cache)} image(s), saved {saved_bytes / (1024 * 1024):.2f} MB before PDF print", flush=True)
    return tmp_html, tmp_dir


def render_pdf(
    html_path: Path,
    pdf_path: Path,
    preview_dir: Path,
    dpi: int,
    browser_exe: str | None,
    strict_audit: bool = False,
    optimize_images: bool = True,
    image_max_px: int = 2400,
    image_quality: int = 88,
    image_min_kb: int = 350,
) -> Path:
    """Render HTML to A4 PDF with lock fallback, audit text, and export PNG previews."""
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)

    render_html_path, tmp_dir = prepare_render_html(
        html_path,
        optimize_images=optimize_images,
        max_px=image_max_px,
        quality=image_quality,
        min_kb=image_min_kb,
    )

    try:
        file_url = render_html_path.resolve().as_uri()
        print(f"[RENDER] HTML: {file_url}", flush=True)
        print(f"[RENDER] Browser: {browser_exe or 'Playwright bundled Chromium'}", flush=True)

        launch_kwargs: dict = {
            "headless": True,
            "args": ["--allow-file-access-from-files", "--disable-web-security"],
        }
        if browser_exe:
            launch_kwargs["executable_path"] = browser_exe

        with sync_playwright() as p:
            browser = p.chromium.launch(**launch_kwargs)
            page = browser.new_page(viewport={"width": 1240, "height": 1754})
            page.goto(file_url, wait_until="networkidle")
            page.evaluate("() => document.fonts.ready")
            page.wait_for_timeout(400)
            pdf_bytes = page.pdf(
                format="A4",
                print_background=True,
                prefer_css_page_size=True,
            )
            browser.close()
    finally:
        if tmp_dir is not None:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    actual_pdf_path = write_pdf_with_lock_fallback(pdf_bytes, pdf_path)
    print(f"[PDF] Saved: {actual_pdf_path} ({actual_pdf_path.stat().st_size} bytes)", flush=True)

    audit_rendered_pdf(actual_pdf_path, strict_audit)

    for old_png in preview_dir.glob("page_*.png"):
        old_png.unlink()

    doc = pymupdf.open(str(actual_pdf_path))
    num_pages = len(doc)
    for i, page in enumerate(doc, 1):
        pix = page.get_pixmap(dpi=dpi)
        png_path = preview_dir / f"page_{i:02d}.png"
        pix.save(str(png_path))
    doc.close()
    print(f"[PREVIEW] Exported {num_pages} PNGs ({dpi} DPI) to {preview_dir}", flush=True)
    return actual_pdf_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Render editorial HTML magazine dossier to A4 PDF and PNG previews.")
    parser.add_argument("--html", required=True, help="Path to source HTML file")
    parser.add_argument("--pdf", required=True, help="Output PDF file path")
    parser.add_argument("--preview-dir", default=None, help="Directory for page_XX.png previews")
    parser.add_argument("--dpi", type=int, default=150, help="Preview PNG DPI (default: 150)")
    parser.add_argument("--chrome", default=None, help="Optional path to Chrome/Edge executable")
    parser.add_argument(
        "--strict-audit",
        action="store_true",
        help="Exit non-zero if banned meta-discourse strings appear in rendered PDF text",
    )
    parser.add_argument(
        "--no-optimize-images",
        action="store_true",
        help="Disable automatic JPEG downscaling/recompression for large embedded raster images",
    )
    parser.add_argument("--image-max-px", type=int, default=2400, help="Max edge px for embedded raster images (default: 2400)")
    parser.add_argument("--image-quality", type=int, default=88, help="JPEG quality for optimized images (default: 88)")
    parser.add_argument("--image-min-kb", type=int, default=350, help="Only optimize images >= this size in KB (default: 350)")
    args = parser.parse_args()

    html_path = Path(args.html).resolve()
    if not html_path.exists():
        raise FileNotFoundError(f"HTML file not found: {html_path}")

    pdf_path = Path(args.pdf).resolve()
    preview_dir = Path(args.preview_dir).resolve() if args.preview_dir else (html_path.parent / "preview_pages")
    browser_exe = find_browser(args.chrome)

    render_pdf(
        html_path,
        pdf_path,
        preview_dir,
        args.dpi,
        browser_exe,
        strict_audit=args.strict_audit,
        optimize_images=not args.no_optimize_images,
        image_max_px=args.image_max_px,
        image_quality=args.image_quality,
        image_min_kb=args.image_min_kb,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
