"""HTTP API for offline extraction: uvicorn api:app --host 127.0.0.1 --port 8504"""
from fastapi import FastAPI, HTTPException, UploadFile

from invoice import issues
from ocr import OCR_VERSION, extract_ocr
from suggest import suggest
from vision import ExtractionError, read_image

MAX_BYTES = 5_000_000
app = FastAPI(title="InvoiceFlow VN", version="0.3.0")


@app.get("/health")
def health():
    return {"status": "ok", "extractor": OCR_VERSION}


@app.post("/extract")
def extract(file: UploadFile):
    """Read one JPG/PNG invoice. needs_review is true when any field is missing or the sums disagree."""
    data = file.file.read(MAX_BYTES + 1)
    try:
        image = read_image(data)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    try:
        invoice = extract_ocr(image)
    except ExtractionError as error:
        raise HTTPException(503 if error.kind == "configuration_error" else 422, str(error)) from None
    problems = issues(invoice)
    return {"invoice": invoice.model_dump(mode="json"), "needs_review": bool(problems), "problems": problems,
            "suggestions": suggest(invoice), "extractor": OCR_VERSION}
