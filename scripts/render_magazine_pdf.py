"""Render magazine HTML to A4 PDF via Playwright/Chrome, audit leakage, and export PNG previews."""

import argparse
import os
import re
import sys
import unicodedata
from pathlib import Path
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
import pymupdf

DEFAULT_BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]

REDLINE_PATTERN = re.compile(
    r"61%|35%|左栏|右栏|炭黑|信号红|普鲁士钢蓝|宋体|楷体|黑体|四级字体|教辅|TUTOR|"
    r"CONSTRUCTIVIST|就近穿插|微型图钉|微型结构钉|话术解构|切割策略|逻辑盲区|"
    r"不可证伪|二阶警报|二阶译码|ASR\s*校注|听写校注|完整版补录"
)


def find_browser(explicit_path: str | None) -> str:
    """Locate a local Chromium/Chrome/Edge executable."""
    if explicit_path:
        if os.path.exists(explicit_path):
            return explicit_path
        raise FileNotFoundError(f"Browser executable not found: {explicit_path}")
    for candidate in DEFAULT_BROWSERS:
        if os.path.exists(candidate):
            return candidate
    raise FileNotFoundError("No local Chrome or Edge installation found; pass --chrome explicitly.")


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


def render_pdf(
    html_path: Path,
    pdf_path: Path,
    preview_dir: Path,
    dpi: int,
    browser_exe: str,
    strict_audit: bool = False,
) -> Path:
    """Render HTML to A4 PDF with lock fallback, audit text, and export PNG previews."""
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    preview_dir.mkdir(parents=True, exist_ok=True)

    file_url = html_path.resolve().as_uri()
    print(f"[RENDER] HTML: {file_url}", flush=True)
    print(f"[RENDER] Browser: {browser_exe}", flush=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=browser_exe,
            headless=True,
            args=["--allow-file-access-from-files", "--disable-web-security"],
        )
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
    args = parser.parse_args()

    html_path = Path(args.html).resolve()
    if not html_path.exists():
        raise FileNotFoundError(f"HTML file not found: {html_path}")

    pdf_path = Path(args.pdf).resolve()
    preview_dir = Path(args.preview_dir).resolve() if args.preview_dir else (html_path.parent / "preview_pages")
    browser_exe = find_browser(args.chrome)

    render_pdf(html_path, pdf_path, preview_dir, args.dpi, browser_exe, strict_audit=args.strict_audit)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
