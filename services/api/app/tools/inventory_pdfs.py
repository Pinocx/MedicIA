"""Inventario de PDFs: paginas, capa de texto, idioma aproximado, sha256.

Uso (dentro del contenedor):
    python -m app.tools.inventory_pdfs --out /reports/inventory.csv
"""
import argparse
import csv
import hashlib
import re
import statistics
from collections import defaultdict
from pathlib import Path

from pypdf import PdfReader

ES = {"de", "la", "que", "el", "en", "los", "las", "del", "y", "para", "con", "por", "una", "se", "es"}
EN = {"the", "of", "and", "to", "in", "is", "with", "for", "are", "that", "by", "as", "from", "or"}
WORD = re.compile(r"[a-záéíóúñü]+")
FIELDS = ["path", "size_mb", "sha256", "pages", "text_layer", "avg_chars", "lang", "title", "error"]


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def guess_lang(text: str) -> str:
    words = WORD.findall(text.lower())
    if len(words) < 50:
        return "unknown"
    es = sum(w in ES for w in words)
    en = sum(w in EN for w in words)
    if es > en * 1.5:
        return "es"
    if en > es * 1.5:
        return "en"
    return "mixed"


def sample_indices(n: int, k: int = 9) -> list[int]:
    if n <= k:
        return list(range(n))
    return sorted({min(n - 1, int(n * (i + 1) / (k + 1))) for i in range(k)})


def classify(avg_chars: float) -> str:
    if avg_chars >= 400:
        return "yes"
    if avg_chars >= 80:
        return "partial"
    return "none"  # probable PDF escaneado: requiere OCR


def inspect(path: Path, root: Path) -> dict:
    row = {k: "" for k in FIELDS}
    row["path"] = str(path.relative_to(root)).replace("\\", "/")
    row["size_mb"] = round(path.stat().st_size / 1e6, 1)
    try:
        row["sha256"] = sha256_of(path)
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            reader.decrypt("")
        n = len(reader.pages)
        row["pages"] = n
        lengths, samples = [], []
        for i in sample_indices(n):
            try:
                text = reader.pages[i].extract_text() or ""
            except Exception:  # noqa: BLE001
                text = ""
            lengths.append(len(text.strip()))
            samples.append(text)
        avg = statistics.mean(lengths) if lengths else 0
        row["avg_chars"] = int(avg)
        row["text_layer"] = classify(avg)
        row["lang"] = guess_lang(" ".join(samples))
        meta = reader.metadata
        row["title"] = (meta.title or "").strip()[:120] if meta else ""
    except Exception as exc:  # noqa: BLE001
        row["error"] = f"{type(exc).__name__}: {exc}"[:200]
    return row


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/data/incoming_originals")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    root = Path(args.root)
    pdfs = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf")
    print(f"{len(pdfs)} PDFs en {root}\n")

    rows = []
    for p in pdfs:
        row = inspect(p, root)
        rows.append(row)
        print(
            f"{str(row['pages']):>5} pag  {row['text_layer']:<8} {row['lang']:<7} "
            f"{row['size_mb']:>7} MB  {row['path']}"
            + (f"  ERROR: {row['error']}" if row["error"] else "")
        )

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows)
        print(f"\nCSV: {out}")

    total_pages = sum(r["pages"] for r in rows if isinstance(r["pages"], int))
    by_layer = defaultdict(list)
    for r in rows:
        by_layer[r["text_layer"] or "error"].append(r)
    dups = defaultdict(list)
    for r in rows:
        if r["sha256"]:
            dups[r["sha256"]].append(r["path"])

    print("\n--- Resumen ---")
    print(f"Paginas totales: {total_pages}")
    for layer, items in sorted(by_layer.items()):
        pages = sum(r["pages"] for r in items if isinstance(r["pages"], int))
        print(f"Capa de texto '{layer}': {len(items)} docs, {pages} paginas")
    for paths in dups.values():
        if len(paths) > 1:
            print("Duplicado exacto:", " == ".join(paths))


if __name__ == "__main__":
    main()