import pandas as pd
import json
from typing import List, Dict, Any, Tuple

# Batch size for grouping rows in large CSVs
_BATCH_SIZE = 20


def parse_csv(file_path: str) -> Tuple[List[Dict[str, Any]], str]:
    """
    Parses a CSV file with an intelligent chunking strategy:
    
    For small datasets (≤100 rows):
      - Creates individual row-level semantic chunks
      - Appends a full Markdown table chunk for overview queries
    
    For large datasets (>100 rows):
      - Groups rows into batches of 20 with column headers preserved
      - Adds a statistical summary chunk (types, min/max/mean, unique counts)
      - Adds a full Markdown table for the first 50 rows as a preview
    
    Returns:
        Tuple: (List of chunk dicts, string representation of dataframe)
    """
    df = pd.read_csv(file_path)
    
    chunks = []
    headers = list(df.columns)
    num_rows = len(df)
    
    if num_rows <= 100:
        # ── Small dataset: row-by-row semantic chunks ─────────────────────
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
            
        # Full markdown table chunk
        md = _dataframe_to_markdown(df, headers)
        chunks.append({
            "content": f"### Entire Table Dataset ({num_rows} rows):\n\n{md}",
            "metadata": {
                "type": "dataset_table",
                "total_rows": num_rows,
            }
        })
    else:
        # ── Large dataset: batch chunking + stats ─────────────────────────
        for batch_start in range(0, num_rows, _BATCH_SIZE):
            batch_end = min(batch_start + _BATCH_SIZE, num_rows)
            batch_df = df.iloc[batch_start:batch_end]
            
            md = _dataframe_to_markdown(batch_df, headers)
            chunks.append({
                "content": f"### CSV Data (Rows {batch_start + 1}–{batch_end} of {num_rows}):\n\n{md}",
                "metadata": {
                    "type": "row_batch",
                    "batch_start": batch_start + 1,
                    "batch_end": batch_end,
                    "total_rows": num_rows,
                }
            })
        
        # Statistical summary chunk
        stats_text = _generate_stats_summary(df, headers, num_rows)
        chunks.append({
            "content": stats_text,
            "metadata": {
                "type": "statistical_summary",
                "total_rows": num_rows,
                "total_columns": len(headers),
            }
        })
        
        # Preview table: first 50 rows as Markdown for overview queries
        preview_df = df.head(50)
        preview_md = _dataframe_to_markdown(preview_df, headers)
        chunks.append({
            "content": f"### Dataset Preview (First 50 of {num_rows} rows):\n\n{preview_md}",
            "metadata": {
                "type": "dataset_preview",
                "total_rows": num_rows,
            }
        })
        
    full_text = df.to_string()
    return chunks, full_text


def _dataframe_to_markdown(df: pd.DataFrame, headers: List[str]) -> str:
    """Convert a DataFrame to a Markdown table string."""
    md = []
    md.append("| " + " | ".join(str(h) for h in headers) + " |")
    md.append("| " + " | ".join(["---"] * len(headers)) + " |")
    for _, row in df.iterrows():
        row_vals = [str(row[col]).replace("\n", " ").strip() for col in headers]
        md.append("| " + " | ".join(row_vals) + " |")
    return "\n".join(md)


def _generate_stats_summary(df: pd.DataFrame, headers: List[str], num_rows: int) -> str:
    """Generate a structured statistical summary of the dataset."""
    lines = [
        f"### Dataset Statistical Summary",
        f"- **Total Rows**: {num_rows}",
        f"- **Total Columns**: {len(headers)}",
        f"- **Columns**: {', '.join(headers)}",
        "",
    ]
    
    for col in headers:
        dtype = str(df[col].dtype)
        null_count = int(df[col].isnull().sum())
        
        if pd.api.types.is_numeric_dtype(df[col]):
            desc = df[col].describe()
            lines.append(
                f"**{col}** (numeric, {dtype}): "
                f"min={desc.get('min', 'N/A')}, max={desc.get('max', 'N/A')}, "
                f"mean={desc.get('mean', 'N/A'):.2f}, median={desc.get('50%', 'N/A')}, "
                f"nulls={null_count}"
            )
        else:
            unique_count = df[col].nunique()
            top_values = df[col].value_counts().head(5).to_dict()
            top_str = ", ".join(f"'{k}' ({v})" for k, v in top_values.items())
            lines.append(
                f"**{col}** (categorical, {dtype}): "
                f"unique={unique_count}, nulls={null_count}, "
                f"top values: {top_str}"
            )
    
    return "\n".join(lines)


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
