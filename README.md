# InvoiceFlow VN

Reads Vietnamese invoices and freight statements from images, flags numbers that do not add up, and exports only what a person has approved. Runs offline with Tesseract OCR. A vision model through Groq is optional.

![A freight statement read offline](docs/demo.png)

## Results

Offline reading, all invoices synthetic:

| Invoices | Count | Fields correct | All numbers correct |
| --- | ---: | ---: | ---: |
| Shop invoices, 2 held-out layouts | 8 | 93.8% | 6/8 |
| Freight service invoices, held-out document type | 12 | 94.7% | 12/12 |

**No wrong number went unnoticed.** I degraded the 20 held-out images in seven ways (shadow, blur, rotation, low resolution and so on), giving 160 readings with the originals. 62 of them contained a wrong or missing number, and the arithmetic checks flagged all 62. Wrong text, such as `Số tay` for `Sổ tay`, is not caught this way, so a person still compares names, dates and invoice numbers with the image.

Full tables, including the conditions where reading fails, are in [results/ocr.md](results/ocr.md).

## What went wrong first

The first version read 96% of fields on new shop layouts but only **26% on freight statements**. Table borders made Tesseract drop whole tables. Erasing ruled lines, evening out the light and tolerating damaged column headings raised that set to 99.6%. Since I had then tuned on it, I built a second freight layout, froze the code and measured once. That is the 94.7% above. The remaining errors there are row numbers read into the description.

## How it works

```mermaid
flowchart LR
    I[Image] --> P[Straighten, even light, erase table lines]
    P --> O[OCR word positions]
    O --> L[Find columns from headings]
    L --> C{Sums agree?}
    C -- no --> S[Point to the likely misread number]
    C -- yes --> R
    S --> R[Person compares with the image]
    R --> A[Approve] --> E[CSV export with audit trail]
```

- **Columns are found from their headings**, not fixed positions, so reordered columns and row numbers work.
- **Suggestions are never applied automatically.** If changing one number makes every sum agree, the app proposes it. An invoice can be printed with a real mistake, and one sample is.
- **Approval is tied to the exact data.** Editing a value or reading the image again cancels the approval.

## Run it

Install Tesseract with Vietnamese data (Ubuntu: `sudo apt install tesseract-ocr tesseract-ocr-vie`; Windows: the [UB Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki), selecting Vietnamese), then:

```bash
pip install -r requirements.txt
streamlit run app.py          # review app
uvicorn api:app --port 8504   # API, docs at /docs
```

Docker includes Tesseract:

```bash
docker build -t invoiceflow . && docker run -p 8504:8504 invoiceflow
curl -F file=@data/freight/images/statement-03.png http://127.0.0.1:8504/extract
```

Tests and benchmark: `pip install -r requirements-dev.txt`, then `python -m unittest discover -s tests` and `python ocr_benchmark.py`.

## Limits

- Every invoice here is generated. Real scans, stamps, handwriting and crumpled paper have not been tested.
- The two held-out shop layouts come from the same generator as the development ones, and I had seen their design.
- Heavy blur makes the text unreadable (8.6% of fields). At 500 px wide, about 78% are correct.
- Automatic suggestions fixed only 5 of the 62 wrong readings. Most had missing numbers or more than one error.
- No PDF input, login or accounting integration.
- The Groq vision path has not been benchmarked on these sets. Its earlier tooling is described in [docs/vision-benchmark.md](docs/vision-benchmark.md).
