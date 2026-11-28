import json
from datetime import datetime
from pathlib import Path
from config import STATE_FILE
from logger import get_logger

log = get_logger()


def load_state() -> dict:
    """Load state from disk. Returns empty state if file missing or corrupt."""
    if not STATE_FILE.exists():
        log.debug("No state file found — starting fresh.")
        return {"managed_tabs": {}, "last_updated": None}

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
        log.debug(f"State loaded: {len(state.get('managed_tabs', {}))} tracked symbols")
        return state
    except (json.JSONDecodeError, KeyError) as e:
        log.warning(f"State file corrupt ({e}) — resetting.")
        return {"managed_tabs": {}, "last_updated": None}


def save_state(managed_symbols: set[str]) -> None:
    """
    Save the set of currently managed symbols to disk.
    Simple structure — we only need to know WHICH symbols are managed.
    Tab verification is done live against the browser.
    """
    state = {
        "managed_tabs": {
            sym: {"status": "open"}
            for sym in sorted(managed_symbols)
        },
        "last_updated": datetime.now().isoformat()
    }

    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)

    log.debug(f"State saved: {len(managed_symbols)} symbols")


def get_state_symbols() -> set[str]:
    """Return the set of symbols the state file believes are managed."""
    state = load_state()
    return set(state.get("managed_tabs", {}).keys())


# ---------------------------------------------------------------------------
# Batch progress helpers
# ---------------------------------------------------------------------------

def save_batch_progress(managed_symbols: set[str], batch_offset: int, pending_symbols: list[str]) -> None:
    """
    Save managed tabs AND the current batch cursor so a resumed run picks up
    from where it left off.

    Args:
        managed_symbols:  Symbols that have been successfully opened so far.
        batch_offset:     Index into the full to_open list — next symbol to open.
        pending_symbols:  The ordered list of ALL symbols that still need to be opened
                          (same order as the original plan). Stored so a restart doesn't
                          have to recompute the plan from scratch.
    """
    state = {
        "managed_tabs": {
            sym: {"status": "open"}
            for sym in sorted(managed_symbols)
        },
        "batch_progress": {
            "batch_offset": batch_offset,
            "pending_symbols": pending_symbols,
        },
        "last_updated": datetime.now().isoformat()
    }

    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    log.debug(f"Batch progress saved: offset={batch_offset}, managed={len(managed_symbols)}")


def load_batch_progress() -> tuple[int, list[str]] | tuple[None, None]:
    """
    Load saved batch progress.
    Returns (batch_offset, pending_symbols) if a previous partial run exists,
    otherwise (None, None).
    """
    state = load_state()
    bp = state.get("batch_progress")
    if not bp:
        return None, None
    offset = bp.get("batch_offset", 0)
    pending = bp.get("pending_symbols", [])
    if offset >= len(pending):
        # All pending already opened — progress is complete
        return None, None
    return offset, pending


def clear_batch_progress() -> None:
    """Remove batch cursor after all batches are done."""
    state = load_state()
    state.pop("batch_progress", None)
    state["last_updated"] = datetime.now().isoformat()
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    log.debug("Batch progress cleared (all batches complete).")