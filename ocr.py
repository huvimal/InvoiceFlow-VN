"""Offline invoice extraction: Tesseract word boxes plus layout rules. No API key, no upload.

The result uses the same strict schema as the vision model path in vision.py. Fields that
cannot be read stay null; numbers are never repaired here (see suggest.py).
"""
import re
import shutil
import statistics
import unicodedata
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher

import cv2
import numpy as np
from PIL import Image
from pydantic import ValidationError

from invoice import Invoice
from vision import ExtractionError

OCR_VERSION = "tesseract-layout-v2"
COLUMNS = {
    "description": ("mat hang", "dien giai", "noi dung", "ten hang", "tuyen duong", "dich vu"),
    "quantity": ("sl", "so luong", "so chuyen"),
    "unit_price": ("don gia", "cuoc/chuyen", "cuoc phi"),
    "amount": ("thanh tien",),
}
TOTALS = {
    "total": ("tong thanh toan", "tong cong", "tong tien thanh toan"),
    "subtotal": ("tam tinh", "cong tien hang", "cong tien cuoc"),
    "tax": ("thue", "tien thue"),
}
TITLES = ("hoa don", "phieu", "chi tiet", "bang ke", "invoice", "vnd", "don vi tien")
FULL_TITLES = ("hoa don ban hang", "phieu ban hang", "hoa don thanh toan", "bang ke cuoc van chuyen")
NUMBER_LABEL = re.compile(r"^(?:so hoa don|so phieu|so)\s*[:.]\s*(.*)$")
DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
MONEY = re.compile(r"^\d{1,3}(?:[.,]\d{3})+$|^\d+$")
RECEIPT_LINE = re.compile(r"^(\d+)\s*[x×*]\s*([\d.,]+)$")


@dataclass
class Word:
    text: str
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self):
        return self.left + self.width

    @property
    def middle(self):
        return self.top + self.height / 2


def plain(text):
    """Lowercase without accents, so labels still match when OCR drops a mark."""
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def money(text):
    text = text.strip().rstrip("đ").strip()
    return int(re.sub(r"[.,]", "", text)) if MONEY.match(text) else None


def skew(image, limit=6.0, step=0.5):
    """Angle that makes text rows sharpest, from the variance of row sums."""
    small = image.convert("L")
    small.thumbnail((800, 800))
    ink = Image.fromarray(((np.asarray(small) < np.percentile(np.asarray(small), 50) - 25) * 255).astype(np.uint8))

    def sharpness(angle):
        rows = np.asarray(ink.rotate(angle, fillcolor=0), dtype=np.float32).sum(axis=1)
        return float(((rows[1:] - rows[:-1]) ** 2).sum())
    best = max(np.arange(-limit, limit + step, step), key=sharpness)
    return float(max(np.arange(best - step, best + step, step / 5), key=sharpness))


def even_light(gray):
    """Divide by the local paper brightness, which removes shadows and tinted backgrounds."""
    gray = gray.copy()
    tiny = cv2.resize(gray, None, fx=0.1, fy=0.1, interpolation=cv2.INTER_AREA)
    # Solid dark banners hold white-on-dark titles, which are decoration here. Blank them.
    banner = cv2.resize((cv2.medianBlur(tiny, 9) < 80).astype(np.uint8), (gray.shape[1], gray.shape[0]),
                        interpolation=cv2.INTER_NEAREST)
    gray[cv2.dilate(banner, np.ones((25, 25), np.uint8)) > 0] = 255
    size = max(31, min(gray.shape) // 20) | 1
    small = cv2.resize(gray, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
    paper = cv2.medianBlur(cv2.dilate(small, np.ones((7, 7), np.uint8)), min(size // 4 | 1, 255))
    paper = cv2.resize(paper, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_LINEAR)
    return cv2.divide(gray, np.maximum(paper, 1), scale=255)


def erase_rules(gray):
    """Paint over table borders. Tesseract otherwise reads them as characters or drops the table."""
    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 12)
    length = max(40, gray.shape[1] // 18)
    horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, length), np.uint8))
    # A vertical rule must be taller than any letter.
    vertical = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((max(60, gray.shape[0] // 18), 1), np.uint8))
    mask = cv2.dilate(cv2.bitwise_or(horizontal, vertical), np.ones((3, 3), np.uint8))
    clean = gray.copy()
    clean[mask > 0] = 255
    return clean


def prepare(image):
    gray = image.convert("L")
    angle = skew(gray)
    if abs(angle) >= 0.2:
        gray = gray.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    if gray.width < 1500:
        scale = min(3.5, 1800 / gray.width)
        gray = gray.resize((round(gray.width * scale), round(gray.height * scale)), Image.Resampling.LANCZOS)
    return Image.fromarray(erase_rules(even_light(np.asarray(gray))))


def read_words(image):
    if not shutil.which("tesseract"):
        raise ExtractionError("Chưa cài Tesseract OCR. Xem README để cài kèm tiếng Việt.", "configuration_error")
    import pytesseract
    try:
        data = pytesseract.image_to_data(prepare(image), lang="vie", config="--psm 6", timeout=60,
                                         output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractError:
        raise ExtractionError("Tesseract thiếu dữ liệu tiếng Việt (vie.traineddata).", "configuration_error") from None
    except RuntimeError:
        raise ExtractionError("OCR quá thời gian chờ.", "request_error") from None
    return [Word(t.strip(), *box) for t, conf, *box in zip(
        data["text"], data["conf"], data["left"], data["top"], data["width"], data["height"], strict=True)
        if t.strip() and float(conf) > 10]


def rows_of(words):
    """Group words into visual rows by vertical centre, independent of Tesseract's own blocks."""
    if not words:
        return []
    height = statistics.median(w.height for w in words)
    rows = []
    for word in sorted(words, key=lambda w: w.middle):
        if rows and word.middle - statistics.mean(w.middle for w in rows[-1]) < height * 0.7:
            rows[-1].append(word)
        else:
            rows.append([word])
    return [sorted(row, key=lambda w: w.left) for row in rows]


def segments(row):
    """Split a row where the gap is clearly wider than a space."""
    height = statistics.median(w.height for w in row)
    parts = [[row[0]]]
    for word in row[1:]:
        if word.left - parts[-1][-1].right > height * 1.8:
            parts.append([])
        parts[-1].append(word)
    return parts


def join(words):
    return " ".join(w.text for w in words)


def similar(label, options):
    """OCR often damages one letter of a heading ("'3o chuyen"), so allow a near match."""
    return max(SequenceMatcher(None, label, option).ratio() for option in options)


def is_title(label):
    return any(label.startswith(t) for t in TITLES) or similar(label, FULL_TITLES) >= 0.7


def header_columns(row):
    found = {}
    for part in segments(row):
        label = re.sub(r"[^a-z0-9/ ]", "", plain(join(part))).strip()
        scores = {name: similar(label, options) for name, options in COLUMNS.items() if name not in found}
        best = max(scores, key=scores.get, default=None)
        if best and scores[best] >= 0.75:
            found[best] = (part[0].left, part[-1].right)
    return found if {"description", "amount"} <= found.keys() and len(found) >= 3 else None


def totals_field(row):
    label = plain(join(row))
    for name, options in TOTALS.items():
        if any(label.startswith(option) for option in options):
            return name
    return None


def last_money(row):
    """Join trailing pieces such as "1.820" ".000", which OCR sometimes splits."""
    for start in range(len(row)):
        value = money("".join(w.text for w in row[start:]))
        if value is not None:
            return value
    return None


def table_line(row, columns):
    """Assign each word to the column whose horizontal span is closest."""
    cells = {name: [] for name in columns}
    first_number = min(span[0] for name, span in columns.items() if name != "description")
    for word in row:
        if word.right < columns["description"][0]:
            continue  # row number (STT) printed left of the description
        # Digits inside a description ("Xe 8 tấn") end before the first numeric column starts.
        before_numbers = word.right < first_number
        if before_numbers or (money(word.text) is None and word.left < first_number):
            cells["description"].append(word)
            continue
        distance = {name: 0 if word.left <= right and word.right >= left else min(abs(word.left - right), abs(word.right - left))
                    for name, (left, right) in columns.items()}
        cells[min(distance, key=distance.get)].append(word)
    values = {name: money("".join(w.text for w in cells.get(name, []))) for name in ("quantity", "unit_price", "amount")}
    description = join(cells["description"]) or None
    if description is None or all(v is None for v in values.values()):
        return None
    return {"description": description, **values}


def parse(words):
    data = {"seller": None, "invoice_no": None, "invoice_date": None, "lines": [],
            "subtotal": None, "tax": None, "total": None}
    columns, pending = None, None
    for row in rows_of(words):
        text = join(row)
        name = totals_field(row)
        if name:
            data[name] = last_money(row)
            columns, pending = None, None
            continue
        found = header_columns(row)
        if found:
            columns = found
            continue
        if columns:
            line = table_line(row, columns)
            if line:
                data["lines"].append(line)
            continue
        parts = segments(row)
        receipt = RECEIPT_LINE.match(join(parts[0]).replace("X", "x"))
        if receipt and pending:
            data["lines"].append({"description": pending, "quantity": money(receipt[1]), "unit_price": money(receipt[2]),
                                  "amount": last_money(parts[-1]) if len(parts) > 1 else None})
            pending = None
            continue
        if data["subtotal"] is not None or data["total"] is not None:
            continue
        header_fields = False
        for part in parts:
            label = plain(join(part))
            if label.startswith("ngay"):
                header_fields = True
                match = DATE.search(re.sub(r"\s", "", join(part)))
                if match:
                    try:
                        data["invoice_date"] = date(int(match[3]), int(match[2]), int(match[1])).isoformat()
                    except ValueError:
                        pass
            elif NUMBER_LABEL.match(label):
                header_fields = True
                value = re.split(r"[:.]", join(part), maxsplit=1)[1].strip()
                data["invoice_no"] = value if re.search(r"\w", value) and re.search(r"\d", value) else None
            elif data["seller"] is None and data["invoice_no"] is None and not is_title(label):
                if sum(c.isalpha() for c in label) >= 3 and not data["invoice_date"]:
                    data["seller"] = re.sub(r"^(?:Đơn vị bán|Đơn vị vận chuyển|Bên bán)\s*:\s*", "", join(part))
                    header_fields = True
        if not header_fields and sum(c.isalpha() for c in text) >= 2:
            pending = text
    return data


def extract_ocr(image, *_unused):
    """Same signature as vision.extract, so the app and the benchmark can swap the two."""
    try:
        return Invoice.model_validate(parse(read_words(image)))
    except ValidationError:
        raise ExtractionError("Kết quả OCR không khớp schema hóa đơn. Hãy nhập tay hoặc thử ảnh rõ hơn.", "schema_error") from None
