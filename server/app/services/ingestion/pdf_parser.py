import os
# pyrefly: ignore [missing-import]
import pdfplumber
from typing import List, Dict, Any, Tuple

# Minimum characters per page to consider it "has text"
_MIN_TEXT_THRESHOLD = 50


def _render_page_to_image_bytes(file_path: str, page_num: int) -> bytes:
    """
    Render a single PDF page to a PNG image using PyMuPDF (fitz).
    Returns raw PNG bytes suitable for sending to a vision model.
    page_num is 0-indexed.
    """
    # pyrefly: ignore [missing-import]
    import fitz  # PyMuPDF
    doc = fitz.open(file_path)
    page = doc.load_page(page_num)
    # Render at 2x resolution for better OCR accuracy
    pix = page.get_pixmap(dpi=200)
    png_bytes = pix.tobytes("png")
    doc.close()
    return png_bytes


def _ocr_page_with_gemini(file_path: str, page_num: int) -> str:
    """
    Send a rendered PDF page image to Gemini Vision for OCR extraction.
    Returns extracted text content.
    """
    from app.core.ai_client import ai_client
    from app.core.config import settings

    if not settings.GEMINI_API_KEY:
        return ""

    png_bytes = _render_page_to_image_bytes(file_path, page_num)

    prompt = (
        "Perform detailed OCR on this document page image. "
        "Extract ALL text content, preserving the reading order and paragraph structure. "
        "If there are tables, recreate them in clean Markdown table format "
        "with proper headers and row separators. "
        "If there are charts or diagrams, describe the key data points. "
        "Do not add commentary — only return the extracted content."
    )

    try:
        extracted = ai_client.generate_multimodal(
            model="gemini-2.5-flash",
            prompt=prompt,
            file_bytes=png_bytes,
            mime_type="image/png",
        )
        return extracted.strip()
    except Exception as e:
        print(f"[PDFParser] Gemini OCR failed for page {page_num + 1}: {e}")
        return ""


def parse_pdf(file_path: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Parses a PDF file page by page with a hybrid strategy:
    
    1. Attempts digital text extraction using pdfplumber (fast, accurate for digital PDFs).
    2. For pages with negligible text (<50 characters), falls back to Gemini Vision OCR
       by rendering the page to an image — handles scanned documents automatically.
    3. Tables found by pdfplumber are converted to Markdown for preserving structure.
    
    Returns:
        Tuple: (List of chunk dicts containing content and metadata, raw full text for hashing)
    """
    chunks = []
    full_text_list = []
    ocr_page_count = 0

    with pdfplumber.open(file_path) as pdf:
        for idx, page in enumerate(pdf.pages):
            page_num = idx + 1

            # Extract tables
            tables = page.extract_tables()
            table_markdowns = []
            if tables:
                for table in tables:
                    if not table or not any(table):
                        continue

                    # Read headers (first row)
                    headers = table[0]
                    headers = [str(h).replace("\n", " ").strip() if h is not None else "" for h in headers]

                    md = []
                    md.append("| " + " | ".join(headers) + " |")
                    md.append("| " + " | ".join(["---"] * len(headers)) + " |")

                    # Read data rows
                    for row in table[1:]:
                        row_vals = [str(v).replace("\n", " ").strip() if v is not None else "" for v in row]
                        # Pad row if columns don't match headers
                        if len(row_vals) < len(headers):
                            row_vals += [""] * (len(headers) - len(row_vals))
                        elif len(row_vals) > len(headers):
                            row_vals = row_vals[:len(headers)]
                        md.append("| " + " | ".join(row_vals) + " |")

                    table_md = "\n".join(md)
                    table_markdowns.append(table_md)

            # Extract page text
            page_text = page.extract_text() or ""

            # Combine page text and table markdowns
            combined_content = page_text.strip()
            if table_markdowns:
                combined_content += "\n\n### Extracted Tables:\n" + "\n\n".join(table_markdowns)

            # OCR fallback: if page has very little text, it's likely scanned
            is_ocr = False
            if len(combined_content.strip()) < _MIN_TEXT_THRESHOLD:
                ocr_text = _ocr_page_with_gemini(file_path, idx)
                if ocr_text:
                    combined_content = ocr_text
                    is_ocr = True
                    ocr_page_count += 1

            # Only add chunks that have actual content
            if combined_content.strip():
                chunks.append({
                    "content": combined_content,
                    "metadata": {
                        "page_number": page_num,
                        "tables_found": len(table_markdowns) > 0,
                        "num_tables": len(table_markdowns),
                        "ocr_extracted": is_ocr,
                    }
                })
                full_text_list.append(combined_content)

    if ocr_page_count > 0:
        print(f"[PDFParser] Used Gemini Vision OCR on {ocr_page_count} scanned page(s).")

    return chunks, "\n".join(full_text_list)
