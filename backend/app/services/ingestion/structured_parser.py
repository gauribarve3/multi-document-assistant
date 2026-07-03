import pandas as pd
import json
from typing import List, Dict, Any, Tuple

def parse_csv(file_path: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Parses a CSV file. Translates each row into a semantic description and
    also attaches a Markdown format version of the dataset if it's small,
    ensuring correct row-column relationship mapping.
    
    Returns:
        Tuple: (List of chunk dicts, string representation of dataframe)
    """
    df = pd.read_csv(file_path)
    
    chunks = []
    headers = list(df.columns)
    
    # 1. Create semantic record-level chunks
    for idx, row in df.iterrows():
        row_details = []
        for col in headers:
            row_details.append(f"- {col}: {row[col]}")
        row_str = f"CSV Record (Row {idx + 1}):\n" + "\n".join(row_details)
        chunks.append({
            "content": row_str,
            "metadata": {
                "row_index": idx + 1,
                "type": "row_record"
            }
        })
        
    # 2. Add complete markdown table as a chunk for overview if size is reasonable
    if len(df) <= 100:
        md = []
        md.append("| " + " | ".join(str(h) for h in headers) + " |")
        md.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for _, row in df.iterrows():
            row_vals = [str(row[col]).replace("\n", " ").strip() for col in headers]
            md.append("| " + " | ".join(row_vals) + " |")
        md_table = "\n".join(md)
        chunks.append({
            "content": f"### Entire Table Dataset:\n\n{md_table}",
            "metadata": {
                "type": "dataset_table"
            }
        })
        
    full_text = df.to_string()
    return chunks, full_text

def parse_json(file_path: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Parses a JSON file. Segments list of dictionaries into separate items, 
    and dictionary keys into grouped records.
    
    Returns:
        Tuple: (List of chunk dicts, full pretty-printed JSON string)
    """
    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    chunks = []
    
    if isinstance(data, list):
        for idx, item in enumerate(data):
            pretty_item = json.dumps(item, indent=2)
            chunks.append({
                "content": f"JSON List Item {idx + 1}:\n```json\n{pretty_item}\n```",
                "metadata": {
                    "object_index": idx + 1,
                    "type": "json_list_item"
                }
            })
    elif isinstance(data, dict):
        # If dictionary has multiple top-level sections, chunk them separately
        if len(data.keys()) > 5:
            for key, val in data.items():
                pretty_val = json.dumps({key: val}, indent=2)
                chunks.append({
                    "content": f"JSON Section '{key}':\n```json\n{pretty_val}\n```",
                    "metadata": {
                        "json_key": key,
                        "type": "json_key_value"
                    }
                })
        else:
            pretty_data = json.dumps(data, indent=2)
            chunks.append({
                "content": f"JSON Data:\n```json\n{pretty_data}\n```",
                "metadata": {
                    "type": "json_document"
                }
            })
    else:
        # Fallback for scalar json
        chunks.append({
            "content": str(data),
            "metadata": {"type": "json_scalar"}
        })
        
    full_text = json.dumps(data, indent=2)
    return chunks, full_text
