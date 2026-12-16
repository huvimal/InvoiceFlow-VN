"""Render fictional freight documents in two layout families.

statement: ruled table, serif font. The first version of ocr.py failed on it (26% of fields),
           so it became development data.
service:   row numbers, sans font, other wording and positions. Rendered only after ocr.py was
           frozen again, so it stays a held-out test.
"""
import argparse
import hashlib
import json
import random
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from invoice import Invoice, issues

ROOT = Path(__file__).resolve().parent / "data" / "freight"
CARRIERS = ["Vận tải Phương Đông", "Công ty Vận tải Hải Long", "Logistics Nam Việt", "Vận tải Thành Công"]
ROUTES = ["TP.HCM - Cần Thơ", "Bình Dương - Vũng Tàu", "Đồng Nai - Đà Lạt", "Long An - Tây Ninh", "TP.HCM - Phan Thiết"]
TRUCKS = ["xe 8 tấn", "xe 15 tấn", "container 40ft", "xe lạnh"]


def dong(value):
    return f"{value:,}".replace(",", ".")


def record(rng, number):
    lines = []
    for _ in range(rng.randint(2, 6)):
        quantity, price = rng.randint(1, 12), rng.randrange(1_200, 9_500, 50) * 1000
        lines.append({"description": f"{rng.choice(ROUTES)}, {rng.choice(TRUCKS)}", "quantity": quantity,
                      "unit_price": price, "amount": quantity * price})
    subtotal = sum(x["amount"] for x in lines)
    tax = round(subtotal * 0.08)
    return Invoice.model_validate({
        "seller": rng.choice(CARRIERS), "invoice_no": f"VT26-{number:04d}",
        "invoice_date": (date(2026, 9, 1) + timedelta(days=rng.randint(0, 100))).isoformat(),
        "lines": lines, "subtotal": subtotal, "tax": tax, "total": subtotal + tax})


def render(inv, fonts):
    regular, bold = fonts
    image = Image.new("RGB", (1240, 1000), "white")
    draw = ImageDraw.Draw(image)

    def text(x, y, value, size=24, font=regular, right=False):
        draw.text((x, y), value, font=ImageFont.truetype(font, size), fill="#111111", anchor="ra" if right else "la")
    text(60, 40, f"Đơn vị vận chuyển: {inv.seller}", 26, bold)
    text(60, 110, "BẢNG KÊ CƯỚC VẬN CHUYỂN", 38, bold)
    text(60, 180, f"Số: {inv.invoice_no}")
    text(800, 180, f"Ngày: {inv.invoice_date:%d/%m/%Y}")
    edges = [60, 590, 740, 950, 1180]
    top, height = 250, 52
    for x, label, right in ((75, "Tuyến đường", False), (725, "Số chuyến", True), (935, "Đơn giá", True), (1165, "Thành tiền", True)):
        text(x, top + 12, label, 24, bold, right)
    for i, line in enumerate(inv.lines, 1):
        y = top + i * height + 12
        text(75, y, line.description)
        for x, value in ((725, str(line.quantity)), (935, dong(line.unit_price)), (1165, dong(line.amount))):
            text(x, y, value, right=True)
    bottom = top + (len(inv.lines) + 1) * height
    for i in range(len(inv.lines) + 2):
        draw.line((edges[0], top + i * height, edges[-1], top + i * height), fill="#777777", width=2)
    for x in edges:
        draw.line((x, top, x, bottom), fill="#777777", width=2)
    for i, (label, value) in enumerate((("Cộng tiền cước", inv.subtotal), ("Thuế GTGT 8%", inv.tax), ("Tổng cộng", inv.total))):
        text(700, bottom + 30 + i * 45, label, 24, bold if i == 2 else regular)
        text(1165, bottom + 30 + i * 45, dong(value), 24, bold if i == 2 else regular, right=True)
    text(60, 950, "DỮ LIỆU GIẢ LẬP. Không phải chứng từ thật.", 18)
    return image


def render_service(inv, fonts):
    regular, bold = fonts
    image = Image.new("RGB", (1400, 1050), "white")
    draw = ImageDraw.Draw(image)

    def text(x, y, value, size=23, font=regular, right=False):
        draw.text((x, y), value, font=ImageFont.truetype(font, size), fill="#1d1d1d", anchor="ra" if right else "la")
    text(70, 45, "HÓA ĐƠN DỊCH VỤ VẬN TẢI", 36, bold)
    text(70, 120, f"Bên bán: {inv.seller}", 25)
    text(70, 165, f"Số phiếu: {inv.invoice_no}")
    text(620, 165, f"Ngày: {inv.invoice_date:%d/%m/%Y}")
    draw.rectangle((60, 235, 1340, 285), fill="#dfe6ea")
    for x, label, right in ((75, "STT", False), (160, "Nội dung", False), (860, "Số lượng", True), (1070, "Đơn giá", True), (1320, "Thành tiền", True)):
        text(x, 247, label, 23, bold, right)
    y = 300
    for i, line in enumerate(inv.lines, 1):
        text(85, y, str(i))
        text(160, y, line.description)
        for x, value in ((860, str(line.quantity)), (1070, dong(line.unit_price)), (1320, dong(line.amount))):
            text(x, y, value, right=True)
        draw.line((60, y + 40, 1340, y + 40), fill="#b5bec4", width=1)
        y += 54
    for i, (label, value) in enumerate((("Tạm tính", inv.subtotal), ("Thuế GTGT", inv.tax), ("Tổng cộng", inv.total))):
        text(70, y + 35 + i * 44, label, 23, bold if i == 2 else regular)
        text(520, y + 35 + i * 44, dong(value), 23, bold if i == 2 else regular, right=True)
    text(70, 1000, "DỮ LIỆU GIẢ LẬP. Không phải chứng từ thật.", 17)
    return image


FAMILIES = {
    # family: (seed, renderer, regular font, bold font)
    "statement": (815, render, "dejavu/DejaVuSerif.ttf", "dejavu/DejaVuSerif-Bold.ttf"),
    "service": (2026, render_service, "dejavu/DejaVuSans.ttf", "dejavu/DejaVuSans-Bold.ttf"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fonts", type=Path, default=Path("/usr/share/fonts/truetype"))
    args = parser.parse_args()
    (ROOT / "images").mkdir(parents=True, exist_ok=True)
    cases = []
    for family, (seed, draw, regular, bold) in FAMILIES.items():
        rng = random.Random(seed)
        for number in range(1, 13):
            inv = record(rng, number)
            condition = ["clean", "tilted", "blurred"][number % 3]
            image = draw(inv, (str(args.fonts / regular), str(args.fonts / bold)))
            if condition == "tilted":
                image = image.rotate(rng.choice([-2.2, 1.7]), expand=True, fillcolor="white", resample=Image.Resampling.BICUBIC)
            elif condition == "blurred":
                image = image.filter(ImageFilter.GaussianBlur(1.2))
            path = ROOT / "images" / f"{family}-{number:02d}.png"
            image.save(path)
            assert not issues(inv)
            cases.append({"id": path.stem, "family": family, "condition": condition, "image": f"images/{path.name}",
                          "image_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "reference": inv.model_dump(mode="json")})
    (ROOT / "cases.json").write_text(json.dumps({"synthetic": True, "cases": cases}, ensure_ascii=False, indent=1) + "\n",
                                     encoding="utf-8", newline="\n")
    print(f"{len(cases)} freight documents in {ROOT}")


if __name__ == "__main__":
    main()
