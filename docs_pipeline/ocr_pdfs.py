"""OCR scanned PDFs into text, ready for the Stage 2 extraction prompt.

Setup (macOS, once):
  brew install tesseract tesseract-lang ocrmypdf
Usage:
  python ocr_pdfs.py input.pdf [more.pdf ...]
Output: ocr_out/<name>.txt  (+ searchable <name>.ocr.pdf)
"""

import pathlib
import subprocess
import sys


def ocr(pdf: pathlib.Path, out_dir: pathlib.Path, langs: str = "eng+hin") -> pathlib.Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    txt = out_dir / f"{pdf.stem}.txt"
    searchable = out_dir / f"{pdf.stem}.ocr.pdf"
    subprocess.run(
        [
            "ocrmypdf",
            "--force-ocr",
            "--deskew",
            "-l",
            langs,
            "--sidecar",
            str(txt),
            str(pdf),
            str(searchable),
        ],
        check=True,
    )
    chars = len(txt.read_text(encoding="utf-8", errors="ignore").strip())
    print(f"{pdf.name}: {chars} characters extracted")
    if chars < 200:
        print("  WARNING: very little text. Scan may be poor; check manually.")
    return txt


if __name__ == "__main__":
    base = pathlib.Path(__file__).resolve().parent / "ocr_out"
    for p in sys.argv[1:]:
        ocr(pathlib.Path(p), base)
