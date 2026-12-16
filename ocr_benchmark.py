"""Measure offline OCR extraction, including errors that arithmetic checks cannot see.

    python ocr_benchmark.py                 # write results/ocr.json and results/ocr.md
    python ocr_benchmark.py --check         # fail if development accuracy drops
"""
import argparse
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from invoice import Invoice, issues
from ocr import OCR_VERSION, extract_ocr
from scoring import compare
from suggest import suggest
from vision import ExtractionError

ROOT = Path(__file__).resolve().parent
# Field accuracy on the development invoices must not fall below this.
FLOOR = 0.95


def load():
    """Sets by role. "statement" was held out once, failed, and then became development data."""
    manifest = json.loads((ROOT / "data/benchmark/manifest.json").read_text(encoding="utf-8"))
    cases = [{"id": c["id"], "set": c["split"], "image": ROOT / "data/benchmark" / c["image"],
              "reference": Invoice.model_validate_json((ROOT / "data/benchmark" / c["reference"]).read_text(encoding="utf-8"))}
             for c in manifest["cases"]]
    freight = json.loads((ROOT / "data/freight/cases.json").read_text(encoding="utf-8"))
    return cases + [{"id": c["id"], "set": c["family"], "image": ROOT / "data/freight" / c["image"],
                     "reference": Invoice.model_validate(c["reference"])} for c in freight["cases"]]


def shadow(image):
    """Uneven light from one corner, as in a phone photo."""
    h, w = image.height, image.width
    slope = np.linspace(1.0, 0.45, w)[None, :, None] * np.linspace(1.0, 0.8, h)[:, None, None]
    return Image.fromarray((np.asarray(image) * slope).astype(np.uint8))


def jpeg(image, quality):
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    return Image.open(io.BytesIO(buffer.getvalue())).convert("RGB")


def shrink(image, width):
    return image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS)


DAMAGE = {
    "original": lambda im: im,
    "shadow": shadow,
    "JPEG quality 20": lambda im: jpeg(im, 20),
    "rotated 4°": lambda im: im.rotate(4, expand=True, fillcolor="white", resample=Image.Resampling.BICUBIC),
    "blur radius 2.5": lambda im: im.filter(ImageFilter.GaussianBlur(2.5)),
    "700 px wide": lambda im: shrink(im, 700),
    "500 px wide": lambda im: shrink(im, 500),
    "phone photo (shadow, 2° tilt, 900 px, JPEG 50)":
        lambda im: jpeg(shrink(shadow(im.rotate(2, expand=True, fillcolor="white")), 900), 50),
}
SETS = {"dev": "Shop invoices, 3 layouts (development)", "statement": "Freight statements (development)",
        "test": "Shop invoices, 2 other layouts (held out)", "service": "Freight service invoices (held out)"}
DEVELOPMENT = ("dev", "statement")
NUMERIC = ("quantity", "unit_price", "amount", "subtotal", "tax", "total")


def number_errors(score):
    return [d for d in score["differences"] if d["field"].split(".")[-1] in NUMERIC]


def right_suggestion(reference, predicted):
    """True only when there is a single suggestion and applying it restores the printed number."""
    options = suggest(predicted)
    if len(options) != 1:
        return False
    option = options[0]
    fixed = predicted.model_copy(deep=True)
    setattr(fixed if option["line"] is None else fixed.lines[option["line"]], option["field"], option["suggested"])
    return not number_errors(compare(reference, fixed))


def evaluate(case, damage="original"):
    row = {"id": case["id"], "set": case["set"], "damage": damage}
    try:
        predicted = extract_ocr(DAMAGE[damage](Image.open(case["image"]).convert("RGB")))
    except ExtractionError as error:
        return row | {"failed": error.kind}
    score = compare(case["reference"], predicted)
    wrong = number_errors(score)
    return row | {"matched": score["matched"], "fields": score["total_fields"], "exact": score["exact_invoice"],
                  "numbers_wrong": bool(wrong), "flagged": bool(issues(predicted)),
                  "reference_flagged": bool(issues(case["reference"])),
                  "suggestion_correct": bool(wrong) and right_suggestion(case["reference"], predicted),
                  "differences": [{k: d[k] for k in ("field", "expected", "actual")} for d in score["differences"]]}


def summarize(rows):
    read = [r for r in rows if "failed" not in r]
    wrong = [r for r in read if r["numbers_wrong"]]
    return {"invoices": len(rows), "failed": len(rows) - len(read),
            "field_accuracy": sum(r["matched"] for r in read) / sum(r["fields"] for r in read) if read else 0.0,
            "exact": sum(r["exact"] for r in read), "numbers_right": sum(not r["numbers_wrong"] for r in read),
            "wrong_numbers": len(wrong), "wrong_numbers_flagged": sum(r["flagged"] for r in wrong),
            "silent_errors": sum(not r["flagged"] for r in wrong),
            "correct_single_suggestion": sum(r["suggestion_correct"] for r in wrong)}


def markdown(report):
    out = ["# Offline OCR results\n", f"Engine: {report['engine']}, rules {report['rules']}. All invoices are synthetic.\n",
           "## By dataset\n", "| Set | Invoices | Fields correct | Fully correct | All numbers correct |", "| --- | ---: | ---: | ---: | ---: |"]
    for name, s in report["sets"].items():
        out.append(f"| {SETS[name]} | {s['invoices']} | {s['field_accuracy']:.1%} | {s['exact']}/{s['invoices']} | {s['numbers_right']}/{s['invoices']} |")
    out += ["\n## When the image gets worse (held-out sets)\n",
            "| Damage | Fields correct | Invoices with a wrong number | Caught by arithmetic | Missed (silent) | Fixed by the single suggestion |",
            "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, s in report["damage"].items():
        out.append(f"| {name} | {s['field_accuracy']:.1%} | {s['wrong_numbers']}/{s['invoices']} | {s['wrong_numbers_flagged']} | {s['silent_errors']} | {s['correct_single_suggestion']} |")
    out += ["\n## Errors on undamaged held-out invoices\n"]
    for r in report["rows"]:
        if r["damage"] == "original" and r["set"] not in DEVELOPMENT and r.get("differences"):
            out.append(f"- {r['id']}: " + "; ".join(f"{d['field']} expected `{d['expected']}`, got `{d['actual']}`" for d in r["differences"][:6]))
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    cases = load()
    dev = [c for c in cases if c["set"] in DEVELOPMENT]
    if args.check:
        accuracy = summarize([evaluate(c) for c in dev])["field_accuracy"]
        print(f"Development field accuracy {accuracy:.3f}, floor {FLOOR}")
        return int(accuracy < FLOOR)
    held_out = [c for c in cases if c["set"] not in DEVELOPMENT]
    jobs = [(c, "original") for c in cases] + [(c, d) for d in DAMAGE if d != "original" for c in held_out]
    with ThreadPoolExecutor(args.workers) as pool:
        rows = list(pool.map(lambda job: evaluate(*job), jobs))
    import pytesseract
    report = {"engine": f"Tesseract {pytesseract.get_tesseract_version()}", "rules": OCR_VERSION,
              "sets": {s: summarize([r for r in rows if r["set"] == s and r["damage"] == "original"]) for s in SETS},
              "damage": {d: summarize([r for r in rows if r["damage"] == d and r["set"] not in DEVELOPMENT]) for d in DAMAGE}, "rows": rows}
    folder = ROOT / "results"
    folder.mkdir(exist_ok=True)
    (folder / "ocr.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    (folder / "ocr.md").write_text(markdown(report), encoding="utf-8", newline="\n")
    print(markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
