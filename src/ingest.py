"""OMR ingest: PDF (or image) -> MusicXML.

Default engine is oemer (end-to-end, Python, no Java). PDF pages are rasterized
to PNG (poppler pdftoppm if present, else pdf2image), optionally preprocessed for
scanned/photographed sources, then each page is transcribed and the parts merged.

An Audiveris (Java) path is stubbed for higher-accuracy scans but not wired until
the clean-PDF path is solid (needs a JDK / sudo) -- see PROGRESS.md parking lot.
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import tempfile
from typing import List

from PIL import Image, ImageOps

# Raster image formats we accept as score input (anything Pillow can open and
# oemer can transcribe). Multi-frame formats are flattened to the first frame.
IMAGE_EXTS = ("png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp", "gif", "ppm", "pgm")
SYMBOLIC_EXTS = ("xml", "musicxml", "mxl", "mid", "midi")


def normalize_image(img_path: str, out_dir: str) -> str:
    """Open any Pillow-supported image, flatten transparency/animation onto a
    white background, and save a clean RGB PNG that oemer can consume reliably."""
    os.makedirs(out_dir, exist_ok=True)
    img = Image.open(img_path)
    if getattr(img, "is_animated", False):  # gif/webp animation -> first frame
        img.seek(0)
    img = img.convert("RGBA")
    bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
    img = Image.alpha_composite(bg, img).convert("RGB")
    stem = os.path.splitext(os.path.basename(img_path))[0]
    out = os.path.join(out_dir, stem + "_norm.png")
    img.save(out)
    return out


def pdf_to_images(pdf_path: str, out_dir: str, dpi: int = 300) -> List[str]:
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, "page")
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm:
        subprocess.run([pdftoppm, "-png", "-r", str(dpi), pdf_path, stem], check=True)
        return sorted(glob.glob(stem + "*.png"))
    # Fallback to pdf2image (also uses poppler under the hood).
    from pdf2image import convert_from_path
    pages = convert_from_path(pdf_path, dpi=dpi)
    paths = []
    for i, img in enumerate(pages):
        p = f"{stem}-{i+1:02d}.png"
        img.save(p)
        paths.append(p)
    return paths


def preprocess_scan(img_path: str) -> str:
    """Light cleanup for scanned/photographed scores: grayscale, autocontrast,
    binarize. Deskew is intentionally omitted in v1 (add only if a real scan needs
    it). Returns a new path; the original is left untouched."""
    img = Image.open(img_path).convert("L")
    img = ImageOps.autocontrast(img, cutoff=1)
    # Simple global threshold; oemer's own model is robust to the rest.
    img = img.point(lambda x: 0 if x < 160 else 255, mode="1").convert("L")
    out = img_path.rsplit(".", 1)[0] + "_pre.png"
    img.save(out)
    return out


class OMRError(RuntimeError):
    """Raised when the OMR engine cannot transcribe an image."""


def image_to_musicxml(img_path: str, out_dir: str, engine: str = "oemer") -> str:
    """Run an OMR engine on a single image, returning the produced MusicXML path.

    engine='oemer' : end-to-end CNN OMR (no GPU needed, weaker on dense scores).
    engine='homr'  : TrOMR-based transformer (PRAIG-style), markedly more accurate
                     on the benchmark; CPU-runnable here (slower). Writes
                     <stem>.musicxml next to the input image.
    """
    os.makedirs(out_dir, exist_ok=True)
    if engine == "homr":
        return _run_homr(img_path, out_dir)
    if engine == "audiveris":
        return _run_audiveris(img_path, out_dir)
    if engine != "oemer":
        raise OMRError(f"Unknown OMR engine '{engine}'.")
    # oemer CLI: `oemer <img> -o <dir>` writes <stem>.musicxml into out_dir.
    proc = subprocess.run(["oemer", img_path, "-o", out_dir],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        raise OMRError(
            "OMR engine (oemer) could not read this image.\n  "
            + "\n  ".join(tail)
            + "\n\nTips: use a higher-resolution, sharp scan (PNG beats JPEG; "
            "JPEG artifacts around staff lines often break detection); try "
            "--scanned to clean a photo, --engine homr, or --from-musicxml."
        )
    stem = os.path.splitext(os.path.basename(img_path))[0]
    cand = os.path.join(out_dir, stem + ".musicxml")
    if os.path.exists(cand):
        return cand
    produced = sorted(glob.glob(os.path.join(out_dir, "*.musicxml")))
    if not produced:
        raise OMRError(f"oemer produced no MusicXML for {img_path}")
    return produced[-1]


def _run_homr(img_path: str, out_dir: str) -> str:
    """Run the homr CLI; it writes <stem>.musicxml beside the input image."""
    proc = subprocess.run(["homr", img_path], capture_output=True, text=True)
    produced = os.path.splitext(img_path)[0] + ".musicxml"
    if proc.returncode != 0 or not os.path.exists(produced):
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        raise OMRError("OMR engine (homr) could not read this image.\n  "
                       + "\n  ".join(tail))
    dest = os.path.join(out_dir, os.path.basename(produced))
    if os.path.abspath(dest) != os.path.abspath(produced):
        shutil.copyfile(produced, dest)
    return dest


def _run_audiveris(img_path: str, out_dir: str) -> str:
    """Run the locally-built Audiveris in batch mode and return its exported
    MusicXML. Audiveris writes a compressed .mxl (music21 reads it natively)."""
    from config import AUDIVERIS
    if not os.path.exists(AUDIVERIS):
        raise OMRError(f"Audiveris launcher not found at {AUDIVERIS}. "
                       "Build it: cd tools/audiveris && ./gradlew installDist")
    proc = subprocess.run(
        [AUDIVERIS, "-batch", "-export", "-output", out_dir, "--", img_path],
        capture_output=True, text=True,
    )
    produced = sorted(glob.glob(os.path.join(out_dir, "**", "*.mxl"), recursive=True)
                      + glob.glob(os.path.join(out_dir, "**", "*.musicxml"), recursive=True))
    if proc.returncode != 0 or not produced:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-3:]
        raise OMRError("OMR engine (Audiveris) produced no MusicXML.\n  "
                       + "\n  ".join(tail))
    return produced[-1]


def pdf_to_musicxml(pdf_path: str, work_dir: str = None, scanned: bool = False,
                    engine: str = "oemer"):
    """Full PDF -> MusicXML. Returns a single path for one page, or a list of
    per-page paths for multi-page (stitched later at the Score level)."""
    work_dir = work_dir or tempfile.mkdtemp(prefix="omr_")
    images = pdf_to_images(pdf_path, work_dir)
    if not images:
        raise RuntimeError(f"No pages rasterized from {pdf_path}")

    xmls = []
    for i, img in enumerate(images, 1):
        src = preprocess_scan(img) if scanned else img
        try:
            xmls.append(image_to_musicxml(src, work_dir, engine=engine))
            print(f"  [OMR] page {i}/{len(images)} ok")
        except OMRError as e:
            print(f"  [OMR] page {i}/{len(images)} FAILED, skipping: "
                  f"{str(e).splitlines()[0]}")

    if not xmls:
        raise OMRError(f"OMR failed on every page of {pdf_path}.")
    return xmls[0] if len(xmls) == 1 else xmls


def _merge_musicxml(xmls: List[str], out_path: str) -> str:
    """Concatenate multi-page transcriptions into one score (append measures)."""
    import music21 as m21
    base = m21.converter.parse(xmls[0])
    base_part = base.parts[0] if base.parts else base
    for x in xmls[1:]:
        nxt = m21.converter.parse(x)
        nxt_part = nxt.parts[0] if nxt.parts else nxt
        for meas in nxt_part.getElementsByClass(m21.stream.Measure):
            base_part.append(meas)
    base.write("musicxml", fp=out_path)
    return out_path


def images_to_musicxml(img_paths: List[str], work_dir: str,
                       scanned: bool = False, engine: str = "oemer") -> str:
    """Transcribe one or more score images and merge them into a single score
    (each image treated as a page, in the given order)."""
    os.makedirs(work_dir, exist_ok=True)
    xmls = []
    for p in img_paths:
        norm = normalize_image(p, work_dir)          # accept any Pillow format
        src = preprocess_scan(norm) if scanned else norm
        xmls.append(image_to_musicxml(src, work_dir, engine=engine))
    # Return per-page list for multi-page; the Score-level concat in score_model
    # stitches them (we deliberately do NOT re-export a merged MusicXML).
    return xmls[0] if len(xmls) == 1 else xmls


def _ext(path: str) -> str:
    return path.lower().rsplit(".", 1)[-1] if "." in path else ""


def resolve_to_musicxml(input_path: str, work_dir: str, from_musicxml: bool = False,
                        scanned: bool = False, engine: str = "oemer") -> str:
    """Single-input convenience wrapper around resolve_inputs_to_musicxml."""
    return resolve_inputs_to_musicxml([input_path], work_dir,
                                      from_musicxml=from_musicxml,
                                      scanned=scanned, engine=engine)


def resolve_inputs_to_musicxml(input_paths: List[str], work_dir: str,
                               from_musicxml: bool = False, scanned: bool = False,
                               engine: str = "oemer") -> str:
    """Top-level: turn whatever the user passed (one path or several) into a
    MusicXML path. Accepts: a symbolic file (.musicxml/.mid), one PDF, or one or
    more raster images (any IMAGE_EXTS) which are merged as consecutive pages."""
    if not input_paths:
        raise ValueError("No input provided.")

    exts = [_ext(p) for p in input_paths]

    # Symbolic / MIDI: only meaningful as a single file.
    if from_musicxml or (len(input_paths) == 1 and exts[0] in SYMBOLIC_EXTS):
        return input_paths[0]

    # PDF: single file (already multi-page aware).
    if len(input_paths) == 1 and exts[0] == "pdf":
        return pdf_to_musicxml(input_paths[0], work_dir, scanned=scanned, engine=engine)

    # One or more images.
    if all(e in IMAGE_EXTS for e in exts):
        return images_to_musicxml(input_paths, work_dir, scanned=scanned, engine=engine)

    raise ValueError(
        "Unsupported / mixed input. Give a single .musicxml/.mid, a single .pdf, "
        f"or one-or-more images ({', '.join(IMAGE_EXTS)}). Got: {input_paths}"
    )
