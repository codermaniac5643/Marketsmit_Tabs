import time
from playwright.sync_api import Page
from browser_manager import BrowserManager, build_stock_url, wait_for_internet, is_internet_connected
from state_manager import save_state, save_batch_progress, load_batch_progress, clear_batch_progress
from config import BATCH_SIZE, BATCH_DELAY, CONSECUTIVE_FAIL_THRESHOLD
from logger import get_logger

log = get_logger()


def compute_sync_plan(
    excel_symbols: list[str],
    open_managed: dict[str, Page],
) -> tuple[set[str], set[str], set[str]]:
    """
    Given:
        excel_symbols  — what SHOULD be open (from Excel)
        open_managed   — what IS currently open (symbol → Page)

    Returns:
        keep_symbols   — already open, keep as-is
        open_symbols   — need to open (new)
        close_symbols  — currently open but no longer in Excel
    """
    excel_set = set(excel_symbols)
    managed_set = set(open_managed.keys())

    keep = excel_set & managed_set
    to_open = excel_set - managed_set
    to_close = managed_set - excel_set

    return keep, to_open, to_close


def sync_tabs(
    browser: BrowserManager,
    excel_symbols: list[str],
    dry_run: bool = False,
) -> dict[str, Page]:
    """
    Core sync operation:
    1. Inspect current browser tabs
    2. Compute keep / open / close
    3. Execute changes (unless dry_run)
    4. Save state
    5. Return final managed tabs dict
    """
    log.info("Inspecting currently open managed tabs...")
    open_managed: dict[str, Page] = browser.get_managed_pages()
    log.info(f"Currently open managed tabs: {len(open_managed)}")

    keep, to_open, to_close = compute_sync_plan(excel_symbols, open_managed)

    log.info(f"Excel symbols:     {len(excel_symbols)}")
    log.info(f"Managed tabs open: {len(open_managed)}")
    log.info(f"  → Keep:          {len(keep)}")
    log.info(f"  → Open (new):    {len(to_open)}")
    log.info(f"  → Close (old):   {len(to_close)}")

    if dry_run:
        _print_dry_run_summary(excel_symbols, open_managed, keep, to_open, to_close)
        return open_managed  # No changes made

    # --- Close old tabs ---
    if to_close:
        log.info(f"Closing {len(to_close)} old managed tabs...")
        for symbol in sorted(to_close):
            page = open_managed.get(symbol)
            if page:
                browser.close_page(page, symbol)
                del open_managed[symbol]
        log.info(f"Closed {len(to_close)} tabs.")

    # --- Open new tabs in batches with interactive confirmation ---
    if to_open:
        symbols_to_open = sorted(to_open)  # deterministic order
        total_new = len(symbols_to_open)

        # Check if a previous partial run left off somewhere.
        # NOTE: The session-verification step leaves a RELIANCE tab open, which can
        # shrink `to_open` by 1 vs the saved pending list. We therefore compare as
        # sets (order-independent) and also allow the saved list to be a superset of
        # the current to_open list (extra entries are already open — no harm skipping).
        saved_offset, saved_pending = load_batch_progress()
        if saved_pending and saved_offset and saved_offset > 0:
            saved_set = set(saved_pending)
            current_set = set(symbols_to_open)
            # Accept resume if the two lists share the vast majority of symbols
            # (differ only by incidental session-check tabs like RELIANCE).
            extra_in_saved = saved_set - current_set   # already open, fine
            extra_in_current = current_set - saved_set  # genuinely new
            if not extra_in_current and len(extra_in_saved) <= 3:
                # Use the saved pending list as the authoritative source so the
                # offset stays valid. Symbols that are now already open will simply
                # be skipped by `compute_sync_plan` having excluded them.
                symbols_to_open = saved_pending
                total_new = len(symbols_to_open)
                start_offset = saved_offset
                log.info(
                    f"Resuming previous batch run from symbol #{start_offset + 1} / {total_new} "
                    f"({total_new - start_offset} remaining)"
                )
            else:
                start_offset = 0
                log.info(
                    f"Symbol list changed significantly since last run — starting fresh batch. "
                    f"(saved={len(saved_set)}, current={len(current_set)}, "
                    f"new={len(extra_in_current)}, gone={len(extra_in_saved)})"
                )
        else:
            start_offset = 0

        log.info(f"Opening {total_new - start_offset} remaining tabs (total {total_new})...")

        opened = 0
        failed = []
        batch_num = 0
        cursor = start_offset          # current position in symbols_to_open
        next_batch_size = BATCH_SIZE   # default; user can override each round

        while cursor < total_new:
            batch_num += 1
            batch = symbols_to_open[cursor: cursor + next_batch_size]
            end_idx = cursor + len(batch)

            print()
            print(f"  {'='*54}")
            print(f"  Batch {batch_num}  —  opening {len(batch)} tabs  "
                  f"(symbols {cursor+1}–{end_idx} of {total_new})")
            print(f"  {'='*54}")
            log.info(f"Batch {batch_num}: {batch}")

            batch_failed_net: list[str] = []   # network failures — retryable
            batch_failed_bad: list[str] = []   # non-network failures — skip
            consecutive_net_fails = 0

            for symbol in batch:
                page, is_net = browser.open_stock_tab(symbol)
                if page:
                    open_managed[symbol] = page
                    opened += 1
                    consecutive_net_fails = 0
                    log.info(f"  ✓ Opened: {symbol}")
                elif is_net:
                    batch_failed_net.append(symbol)
                    consecutive_net_fails += 1
                    log.warning(f"  ✗ Failed (network): {symbol}")
                    # --- Failsafe: pause as soon as we hit the threshold ---
                    if consecutive_net_fails >= CONSECUTIVE_FAIL_THRESHOLD:
                        log.warning(
                            f"  {consecutive_net_fails} consecutive network errors — "
                            "internet appears to be down."
                        )
                        # Abort the rest of this batch; we'll retry after reconnect
                        remaining_batch = batch[batch.index(symbol) + 1:]
                        batch_failed_net.extend(remaining_batch)
                        log.warning(
                            f"  Skipping {len(remaining_batch)} remaining symbols in "
                            "this batch until internet is restored."
                        )
                        break
                else:
                    batch_failed_bad.append(symbol)
                    consecutive_net_fails = 0
                    log.warning(f"  ✗ Failed (symbol/page error): {symbol}")

            # --- Retry network-failed symbols once internet is back ---
            if batch_failed_net:
                log.warning(f"  {len(batch_failed_net)} network failures this batch: {batch_failed_net}")
                reconnected = wait_for_internet()
                if reconnected:
                    print(f"  Retrying {len(batch_failed_net)} network-failed symbols...")
                    log.info(f"Retrying {len(batch_failed_net)} symbols after reconnect: {batch_failed_net}")
                    still_failed: list[str] = []
                    for symbol in batch_failed_net:
                        page, is_net2 = browser.open_stock_tab(symbol)
                        if page:
                            open_managed[symbol] = page
                            opened += 1
                            log.info(f"  ✓ Retry OK: {symbol}")
                        else:
                            still_failed.append(symbol)
                            log.warning(f"  ✗ Retry failed: {symbol} (network={is_net2})")
                    failed.extend(still_failed)
                    if still_failed:
                        log.warning(f"  Gave up on {len(still_failed)} symbols after retry: {still_failed}")
                else:
                    # Internet never came back — treat all as permanently failed
                    log.error("  Internet did not recover — marking network-failed symbols as failed.")
                    failed.extend(batch_failed_net)

            failed.extend(batch_failed_bad)

            cursor = end_idx

            # Save progress after every batch so Ctrl+C is safe
            save_batch_progress(
                managed_symbols=set(open_managed.keys()),
                batch_offset=cursor,
                pending_symbols=symbols_to_open,
            )

            if cursor >= total_new:
                # All done
                clear_batch_progress()
                print()
                print(f"  All {total_new} tabs opened! ✔")
                print()
                break

            # --- Ask user what to do next ---
            remaining = total_new - cursor
            time.sleep(BATCH_DELAY)
            print()
            print(f"  Batch {batch_num} done. ✔  ({remaining} stocks still remaining)")
            print()
            print(f"  Options:")
            print(f"    • Press Enter          → open next {min(next_batch_size, remaining)} tabs (default)")
            print(f"    • Type a number        → open that many tabs next  (e.g. 30)")
            print(f"    • Type 'quit'          → save & stop, re-run to continue")
            print()
            try:
                answer = input("  Your choice: ").strip().lower()
            except EOFError:
                answer = "quit"

            if answer in ("quit", "q", "exit", "stop", "n", "no"):
                log.info(f"User paused after batch {batch_num}. Progress saved at #{cursor}.")
                print()
                print(f"  Progress saved at symbol #{cursor}. Re-run the script to continue from here.")
                print()
                break

            if answer == "" or answer in ("y", "yes", "enter"):
                # Keep current default
                pass
            elif answer.isdigit() and int(answer) > 0:
                next_batch_size = int(answer)
                print(f"  → Next batch will open {next_batch_size} tabs.")
            else:
                print(f"  Unrecognised input '{answer}' — using default {next_batch_size}.")

        log.info(f"Opened: {opened}  |  Failed: {len(failed)}")
        if failed:
            log.warning(f"Failed symbols: {failed}")

    # --- Save state ---
    final_symbols = set(open_managed.keys())
    save_state(final_symbols)
    log.info(f"Final managed tabs: {len(final_symbols)}")

    return open_managed


def _print_dry_run_summary(
    excel_symbols: list[str],
    open_managed: dict,
    keep: set,
    to_open: set,
    to_close: set,
) -> None:
    print()
    print("=" * 50)
    print("  MarketSmith Tab Sync — DRY RUN")
    print("=" * 50)
    print(f"  Excel stocks:          {len(excel_symbols)}")
    print(f"  Existing managed tabs: {len(open_managed)}")
    print()
    print(f"  Keep:   {len(keep)}")
    print(f"  Open:   {len(to_open)}")
    print(f"  Close:  {len(to_close)}")
    print()

    if to_open:
        print("  Tabs to OPEN:")
        for s in sorted(to_open):
            print(f"    + {s}")
        print()

    if to_close:
        print("  Tabs to CLOSE:")
        for s in sorted(to_close):
            print(f"    - {s}")
        print()

    print("  No browser changes were made.")
    print("=" * 50)
    print()