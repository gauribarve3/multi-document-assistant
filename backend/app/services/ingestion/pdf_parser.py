import pdfplumber
from typing import List, Dict, Any, Tuple

def parse_pdf(file_path: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Parses a PDF file page by page.
    Extracts plain text and detects tables, formatting tables as Markdown 
    to preserve row-column relationships for numerical reasoning.
    
    Returns:
        Tuple: (List of chunk dicts containing content and metadata, raw full text for hashing)
    """
    chunks = []
    full_text_list = []
    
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
            
            # Only add chunks that have actual content
            if combined_content.strip():
                chunks.append({
                    "content": combined_content,
                    "metadata": {
                        "page_number": page_num,
                        "tables_found": len(table_markdowns) > 0,
                        "num_tables": len(table_markdowns)
                    }
                })
                full_text_list.append(combined_content)
                
    return chunks, "\n".join(full_text_list)
