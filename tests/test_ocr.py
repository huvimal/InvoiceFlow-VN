import json
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

import ocr
from api import app
from invoice import Invoice, issues
from suggest import suggest

ROOT = Path(__file__).resolve().parents[1]
BASE = {"seller": "A", "invoice_no": "B1", "invoice_date": "2026-01-02", "subtotal": 300, "tax": 30, "total": 330,
        "lines": [{"description": "x", "quantity": 2, "unit_price": 100, "amount": 200},
                  {"description": "y", "quantity": 1, "unit_price": 100, "amount": 100}]}


def invoice(**changes):
    data = json.loads(json.dumps(BASE))
    for key, value in changes.items():
        if "__" in key:
            field, line = key.split("__")
            data["lines"][int(line)][field] = value
        else:
            data[key] = value
    return Invoice.model_validate(data)


def words(*rows):
    """Build word boxes from (text, left) pairs; each argument is one visual row."""
    return [ocr.Word(t, left, 60 * i, 12 * len(t), 24) for i, row in enumerate(rows) for t, left in row]


class ParseTests(unittest.TestCase):
    def test_money_is_strict(self):
        self.assertEqual(ocr.money("1.820.000"), 1820000)
        self.assertEqual(ocr.money("0"), 0)
        for bad in ("1.82.000", "l05.000", "12a", ""):
            self.assertIsNone(ocr.money(bad))

    def test_table_with_row_numbers_and_reordered_columns(self):
        data = ocr.parse(words(
            [("STT", 0), ("Mặt", 100), ("hàng", 145), ("Thành", 500), ("tiền", 565), ("SL", 750), ("Đơn", 900), ("giá", 945)],
            [("1", 5), ("Xe", 100), ("8", 130), ("tấn", 150), ("480.000", 500), ("2", 750), ("240.000", 900)],
            [("Tổng", 600), ("cộng", 655), ("480.000", 900)]))
        self.assertEqual(data["lines"], [{"description": "Xe 8 tấn", "quantity": 2, "unit_price": 240000, "amount": 480000}])
        self.assertEqual(data["total"], 480000)

    def test_unreadable_number_stays_null(self):
        data = ocr.parse(words(
            [("Mặt", 100), ("hàng", 145), ("SL", 400), ("Đơn", 600), ("giá", 645), ("Thành", 900), ("tiền", 965)],
            [("Bút", 100), ("l?", 400), ("5.000", 600), ("5.000", 900)]))
        self.assertIsNone(data["lines"][0]["quantity"])

    def test_impossible_date_is_null(self):
        self.assertIsNone(ocr.parse(words([("Ngày:", 0), ("31/02/2026", 90)]))["invoice_date"])


class SuggestTests(unittest.TestCase):
    def test_consistent_invoice_has_no_suggestion(self):
        self.assertEqual(suggest(invoice()), [])

    def test_single_misread_amount_is_located(self):
        self.assertEqual(suggest(invoice(amount__0=700)), [{"field": "amount", "line": 0, "current": 700, "suggested": 200}])

    def test_one_digit_fix_outranks_rewriting_the_price(self):
        self.assertEqual(suggest(invoice(quantity__1=4)), [{"field": "quantity", "line": 1, "current": 4, "suggested": 1}])

    def test_two_errors_or_missing_values_give_nothing(self):
        self.assertEqual(suggest(invoice(amount__0=700, total=999)), [])
        self.assertEqual(suggest(invoice(total=None)), [])

    def test_input_is_not_modified(self):
        broken = invoice(amount__0=700)
        suggest(broken)
        self.assertEqual(broken.lines[0].amount, 700)


class ImageTests(unittest.TestCase):
    """Run the real OCR engine, so Tesseract with Vietnamese data must be installed."""

    def post(self, path):
        with TestClient(app) as client:
            return client.post("/extract", files={"file": (path.name, path.read_bytes(), "image/png")})

    def test_ruled_freight_table_keeps_every_number(self):
        case = next(c for c in json.loads((ROOT/"data/freight/cases.json").read_text(encoding="utf-8"))["cases"] if c["id"] == "statement-03")
        body = self.post(ROOT/"data/freight"/case["image"]).json()
        self.assertFalse(body["needs_review"], body["problems"])
        self.assertEqual([x["amount"] for x in body["invoice"]["lines"]], [x["amount"] for x in case["reference"]["lines"]])
        self.assertEqual(body["invoice"]["total"], case["reference"]["total"])

    def test_api_rejects_non_image(self):
        with TestClient(app) as client:
            self.assertEqual(client.post("/extract", files={"file": ("a.png", b"not an image")}).status_code, 422)

    def test_invoice_printed_with_wrong_total_is_flagged_not_repaired(self):
        body = self.post(ROOT/"data/benchmark/images/INV-011.png").json()
        self.assertTrue(body["needs_review"])
        self.assertEqual(body["invoice"]["total"], 813500)
        self.assertTrue(issues(Invoice.model_validate(body["invoice"])))


if __name__ == "__main__":
    unittest.main()
