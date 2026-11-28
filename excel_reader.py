import re
import pandas as pd
from pathlib import Path
from logger import get_logger
from config import EXCEL_PATH, SYMBOL_COLUMN

log = get_logger()


def normalize_symbol(raw: str) -> str | None:
    """
    Normalize a stock symbol to plain uppercase NSE format.

    Handles:
        CUPID           → CUPID
        cupid           → CUPID
        CUPID.NS        → CUPID
        NSE:CUPID       → CUPID
        BSE:CUPID       → CUPID
        CUPID,          → CUPID
        " CUPID "       → CUPID
        123             → None  (purely numeric — invalid)
        (empty)         → None
    """
    if not isinstance(raw, str):
        try:
            raw = str(raw)
        except Exception:
            return None

    symbol = raw.strip()

    # Remove exchange prefix: NSE:, BSE:, MCX:, etc.
    symbol = re.sub(r"^[A-Z]+:", "", symbol, flags=re.IGNORECASE)

    # Remove common suffixes
    symbol = re.sub(r"\.(NS|BO|NSE|BSE)$", "", symbol, flags=re.IGNORECASE)

    # Remove trailing punctuation
    symbol = symbol.strip(".,;: ")

    # Uppercase
    symbol = symbol.upper()

    # Reject empty
    if not symbol:
        return None

    # Reject purely numeric (not a valid stock symbol)
    if symbol.isdigit():
        return None

    # Reject symbols with spaces (likely corrupted data)
    if " " in symbol:
        return None

    # Basic validity: only alphanumeric + hyphen (e.g., M&M is stored as MM on NSE)
    if not re.match(r"^[A-Z0-9&\-]+$", symbol):
        return None

    return symbol


def load_symbols(excel_path: Path = EXCEL_PATH) -> list[str]:
    """
    Load and return a deduplicated, normalized list of stock symbols
    from the screened_stocks.xlsx file.
    """
    log.info(f"Loading Excel: {excel_path}")

    if not excel_path.exists():
        raise FileNotFoundError(f"Excel file not found: {excel_path}")

    try:
        df = pd.read_excel(excel_path, engine="openpyxl")
    except Exception as e:
        raise RuntimeError(f"Failed to read Excel file: {e}") from e

    log.info(f"Found {len(df)} rows in Excel")

    if SYMBOL_COLUMN not in df.columns:
        available = list(df.columns)
        raise ValueError(
            f"Column '{SYMBOL_COLUMN}' not found in Excel. "
            f"Available columns: {available}"
        )

    raw_symbols = df[SYMBOL_COLUMN].tolist()
    log.debug(f"Raw symbols (first 10): {raw_symbols[:10]}")

    normalized = []
    skipped_blank = 0
    skipped_invalid = 0

    for raw in raw_symbols:
        sym = normalize_symbol(raw)
        if sym is None:
            if pd.isna(raw) or str(raw).strip() == "":
                skipped_blank += 1
            else:
                skipped_invalid += 1
                log.warning(f"Invalid symbol skipped: {repr(raw)}")
            continue
        normalized.append(sym)

    # Deduplicate, preserving order
    seen = set()
    unique = []
    duplicates = []
    for sym in normalized:
        if sym in seen:
            duplicates.append(sym)
        else:
            seen.add(sym)
            unique.append(sym)

    log.info(f"Symbols found:     {len(normalized)}")
    log.info(f"Unique symbols:    {len(unique)}")
    if skipped_blank:
        log.info(f"Blank rows skipped: {skipped_blank}")
    if skipped_invalid:
        log.warning(f"Invalid symbols skipped: {skipped_invalid}")
    if duplicates:
        log.warning(f"Duplicates removed: {len(duplicates)} — {duplicates[:10]}")

    if not unique:
        raise ValueError("No valid symbols found in Excel file.")

    return unique