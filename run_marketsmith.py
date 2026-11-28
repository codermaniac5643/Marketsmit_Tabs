"""
MarketSmith Browser Tab Automation
-----------------------------------
Usage:
    python run_marketsmith.py           # Normal sync
    python run_marketsmith.py --dry-run # Preview changes only
"""

import sys
import argparse
from logger import get_logger
from excel_reader import load_symbols
from browser_manager import BrowserManager
from tab_manager import sync_tabs

log = get_logger()


def parse_args():
    parser = argparse.ArgumentParser(
        description="Sync screened_stocks.xlsx → MarketSmith browser tabs"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview sync plan without making any browser changes.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    dry_run = args.dry_run

    if dry_run:
        log.info("DRY RUN MODE — no browser changes will be made.")

    # --- Step 1: Load symbols from Excel ---
    try:
        symbols = load_symbols()
    except FileNotFoundError as e:
        log.error(str(e))
        log.error("Please ensure screened_stocks.xlsx exists at the configured path.")
        sys.exit(1)
    except ValueError as e:
        log.error(str(e))
        sys.exit(1)
    except Exception as e:
        log.error(f"Unexpected error loading Excel: {e}")
        sys.exit(1)

    log.info(f"Loaded {len(symbols)} unique symbols from Excel.")

    # --- Step 2: Launch browser ---
    browser = BrowserManager()

    try:
        browser.start()

        # --- Step 3: Ensure authenticated ---
        if not dry_run:
            authenticated = browser.ensure_authenticated()
            if not authenticated:
                log.error("Authentication failed or timed out. Exiting.")
                sys.exit(1)
        else:
            # In dry run, still open browser to inspect existing tabs
            browser.ensure_authenticated()

        # --- Step 4: Sync tabs ---
        final_tabs = sync_tabs(
            browser=browser,
            excel_symbols=symbols,
            dry_run=dry_run,
        )

        if not dry_run:
            log.info("Synchronization complete.")
            log.info(f"MarketSmith now has {len(final_tabs)} managed stock tabs.")
            log.info("Press Ctrl+C to exit (browser will remain open).")

            # Keep the script alive so the browser stays open
            # The user manages the browser from here
            try:
                while True:
                    import time
                    time.sleep(60)
            except KeyboardInterrupt:
                log.info("Exiting — browser will close.")

    except KeyboardInterrupt:
        log.info("Interrupted by user.")
    except Exception as e:
        log.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)
    finally:
        browser.stop()


if __name__ == "__main__":
    main()