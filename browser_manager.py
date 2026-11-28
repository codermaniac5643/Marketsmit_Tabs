import re
import socket
import time
from playwright.sync_api import sync_playwright, BrowserContext, Page, Playwright
from config import (
    BROWSER_DATA_DIR,
    BRAVE_EXECUTABLE,
    MARKETSMITH_BASE_URL,
    MARKETSMITH_EVAL_URL,
    MANAGED_URL_PATTERN,
    LOGIN_PAGE_INDICATORS,
    LOGIN_WAIT_TIMEOUT,
    NAV_TIMEOUT,
    CONNECTIVITY_CHECK_HOST,
    CONNECTIVITY_CHECK_PORT,
    CONNECTIVITY_WAIT_TIMEOUT,
    CONNECTIVITY_RETRY_INTERVAL,
    CONSECUTIVE_FAIL_THRESHOLD,
)
from logger import get_logger

log = get_logger()

# Playwright error substrings that indicate a network-level failure
_NETWORK_ERROR_HINTS = (
    "ERR_INTERNET_DISCONNECTED",
    "ERR_NAME_NOT_RESOLVED",
    "ERR_CONNECTION_REFUSED",
    "ERR_CONNECTION_TIMED_OUT",
    "ERR_NETWORK_CHANGED",
    "ERR_ADDRESS_UNREACHABLE",
    "net::ERR_",
)


def is_internet_connected() -> bool:
    """Quick TCP probe to check if internet is reachable."""
    try:
        socket.setdefaulttimeout(5)
        socket.create_connection((CONNECTIVITY_CHECK_HOST, CONNECTIVITY_CHECK_PORT))
        return True
    except OSError:
        return False


def wait_for_internet(timeout: int = CONNECTIVITY_WAIT_TIMEOUT,
                      interval: int = CONNECTIVITY_RETRY_INTERVAL) -> bool:
    """
    Block until internet is reachable again or timeout expires.
    Prints progress messages to the terminal.
    Returns True if connectivity was restored, False on timeout.
    """
    deadline = time.time() + timeout
    last_print = 0.0
    print()
    print("  ⚠  Internet connection lost! Waiting for reconnect...")
    while time.time() < deadline:
        if is_internet_connected():
            print("  ✓  Internet restored — resuming.")
            print()
            log.info("Internet connectivity restored.")
            return True
        remaining = int(deadline - time.time())
        if time.time() - last_print >= 15:
            print(f"  [no internet... {remaining}s before giving up]")
            last_print = time.time()
        time.sleep(interval)
    log.error("Internet did not come back within the wait window.")
    return False


def extract_symbol_from_url(url: str) -> str | None:
    """
    Extract stock symbol from a MarketSmith eval URL.

    Example:
        https://marketsmithindia.com/mstool/eval/cupid/evaluation.jsp#/
        → "CUPID"
    """
    match = re.search(r"/mstool/eval/([^/]+)/evaluation", url, re.IGNORECASE)
    if match:
        return match.group(1).upper()
    return None


def is_managed_tab(url: str) -> bool:
    """Return True if this URL belongs to a managed MarketSmith stock tab."""
    return MANAGED_URL_PATTERN in url and "evaluation.jsp" in url


def build_stock_url(symbol: str) -> str:
    return MARKETSMITH_EVAL_URL.format(symbol=symbol.lower())


def is_login_required(page: Page) -> bool:
    """Check if current page is showing the login/auth screen."""
    url = page.url.lower()

    for indicator in LOGIN_PAGE_INDICATORS:
        if indicator.lower() in url:
            return True

    # If we're just at the bare domain root with no /mstool path
    # and also no login keyword — this can happen with session-based redirects
    bare = MARKETSMITH_BASE_URL.rstrip("/").lower()
    stripped_url = url.rstrip("/").rstrip("#")
    if stripped_url == bare:
        return True

    return False


def _is_authenticated_url(url: str) -> bool:
    """
    Quick URL heuristic: is this a MarketSmith page that is NOT a login page?
    Used as a cheap first-pass filter only — always pair with _dom_session_ok().
    """
    url_lower = url.lower()
    if "marketsmithindia.com" not in url_lower:
        return False
    for indicator in LOGIN_PAGE_INDICATORS:
        if indicator.lower() in url_lower:
            return False
    bare = MARKETSMITH_BASE_URL.rstrip("/").lower()
    stripped = url_lower.rstrip("/").rstrip("#")
    if stripped == bare:
        return False  # bare root — not yet logged in
    return True


def _dom_has_login_form(page: Page) -> bool:
    """
    Return True if the page contains visible login/auth form fields.
    Used to catch cases where a URL looks authenticated but the page
    still shows a login form (e.g. OAuth callback pages, session-expired pages).
    """
    try:
        selectors = [
            'input[type="password"]',
            'input[name*="email"][type="text"]',
            'button[id*="login"]',
            'button[class*="login"]',
            'form[action*="login"]',
            'form[action*="signin"]',
            # NOTE: 'a[href*="/login"]' intentionally omitted —
            # MarketSmith landing.jsp has /login hrefs in its nav even when authenticated.
        ]
        for sel in selectors:
            el = page.query_selector(sel)
            if el and el.is_visible():
                return True
        return False
    except Exception:
        return False  # page may be navigating


def _verify_session_via_navigation(context: BrowserContext) -> bool:
    """
    Gold-standard session check: open a throwaway tab and navigate to a known
    protected stock page. If the session is valid, the page stays on the eval URL.
    If not, MarketSmith redirects to login.

    Uses a fresh tab so we never disrupt the user's active page.
    """
    test_url = "https://marketsmithindia.com/mstool/eval/reliance/evaluation.jsp#/"
    probe_page = None
    try:
        log.info("Verifying session via protected page (probe tab)...")
        probe_page = context.new_page()
        probe_page.goto(test_url, timeout=20_000, wait_until="domcontentloaded")
        # Wait briefly for any JS redirect
        time.sleep(2)
        final_url = probe_page.url.lower()
        log.info(f"Probe tab landed on: {probe_page.url}")
        if "/mstool/eval/" in final_url:
            log.info(f"Session verified ✓")
            return True
        log.info(f"Session check failed — not authenticated (redirected to: {probe_page.url})")
        return False
    except Exception as e:
        log.info(f"Session navigation check failed: {e}")
        return False
    finally:
        if probe_page is not None:
            try:
                probe_page.close()
            except Exception:
                pass


def wait_for_login(context: BrowserContext) -> bool:
    """
    Wait for the user to complete login (including OAuth flows).

    Detection strategy:
    1. Every 2 s — scan all pages for a MarketSmith URL that looks
       post-login AND has no visible login form in the DOM.
    2. Once such a page is found — run the navigation-based session check
       to eliminate false positives (e.g. public MS pages, OAuth callbacks).
    3. Print a heartbeat every 15 s so the terminal shows the script is alive.
    """
    log.info("=" * 50)
    log.info("LOGIN REQUIRED — Please log into MarketSmith in the browser window.")
    log.info(f"Waiting up to {LOGIN_WAIT_TIMEOUT} seconds...")
    log.info("(Supports password login AND OAuth / Google login)")
    log.info("=" * 50)

    deadline = time.time() + LOGIN_WAIT_TIMEOUT
    last_heartbeat = time.time()

    while time.time() < deadline:
        time.sleep(2)

        # Heartbeat: let the user know the script is still alive
        if time.time() - last_heartbeat >= 15:
            remaining = int(deadline - time.time())
            print(f"  [waiting for login... {remaining}s remaining]")
            last_heartbeat = time.time()

        try:
            candidate = None
            all_urls = [p.url for p in context.pages]
            log.debug(f"Open pages: {all_urls}")
            for p in context.pages:
                url = p.url
                # Skip non-MS pages (e.g. Google OAuth, other tabs)
                if not _is_authenticated_url(url):
                    continue
                # Quick DOM check — if a login form is visible, skip
                if _dom_has_login_form(p):
                    log.info(f"MS page has login form, still waiting: {url}")
                    continue
                candidate = p
                break

            if candidate is not None:
                log.info(f"Candidate authenticated page: {candidate.url}")
                # Gold-standard check: open a probe tab to a protected page
                if _verify_session_via_navigation(context):
                    log.info("Login confirmed — continuing.")
                    return True
                else:
                    log.info("Session probe failed — still waiting for valid session...")

        except Exception as e:
            log.debug(f"Login detection loop error: {e}")  # context briefly unavailable

    log.error("Login wait timed out.")
    return False


class BrowserManager:
    def __init__(self):
        self._playwright: Playwright | None = None
        self._context: BrowserContext | None = None

    def start(self) -> BrowserContext:
        """Launch Brave with a persistent profile and return the context."""
        BROWSER_DATA_DIR.mkdir(parents=True, exist_ok=True)

        log.info(f"Launching Brave browser with persistent profile: {BROWSER_DATA_DIR}")

        self._playwright = sync_playwright().start()

        self._context = self._playwright.chromium.launch_persistent_context(
            user_data_dir=str(BROWSER_DATA_DIR),
            executable_path=BRAVE_EXECUTABLE,
            headless=False,           # Must be visible for manual login
            no_viewport=True,         # Use native window size
            args=[
                "--start-maximized",
                "--disable-blink-features=AutomationControlled",  # Reduce bot detection
            ],
        )

        log.info("Browser launched.")
        return self._context

    def stop(self) -> None:
        """Close the browser context cleanly."""
        if self._context:
            self._context.close()
        if self._playwright:
            self._playwright.stop()
        log.info("Browser closed.")

    def get_all_pages(self) -> list[Page]:
        """Return all currently open pages/tabs."""
        if not self._context:
            raise RuntimeError("BrowserManager not started.")
        return self._context.pages

    def get_managed_pages(self) -> dict[str, Page]:
        """
        Return a dict of {SYMBOL: Page} for all currently open managed stock tabs.
        Identified by URL pattern.
        """
        result = {}
        for page in self.get_all_pages():
            url = page.url
            if is_managed_tab(url):
                symbol = extract_symbol_from_url(url)
                if symbol:
                    result[symbol] = page
        return result

    def ensure_authenticated(self) -> bool:
        """
        Auto-verify session first. If that fails (or times out), ask the user
        whether they are logged in. If the user confirms yes, proceed
        unconditionally — no extra navigation that could timeout.
        Returns True if authenticated, False on timeout / user abort.
        """
        pages = self.get_all_pages()

        # Give restored session tabs a moment to finish loading
        if pages:
            time.sleep(2)
            pages = self.get_all_pages()

        # ── Step 1: Try automatic session verification ──────────────────────
        log.info("Checking MarketSmith session automatically...")

        # Fast-path: any open tab already on an authenticated MS page?
        for p in pages:
            if _is_authenticated_url(p.url) and not _dom_has_login_form(p):
                if _verify_session_via_navigation(self._context):
                    log.info("MarketSmith session active — no login needed.")
                    return True

        # Try opening a probe tab to verify (catches cold-start with no MS tabs)
        try:
            if _verify_session_via_navigation(self._context):
                log.info("Session verified automatically — continuing.")
                return True
        except Exception as e:
            log.debug(f"Auto session check raised: {e}")

        # ── Step 2: Auto-verify failed — ask the user ───────────────────────
        print()
        print("  " + "=" * 58)
        print("  Could not auto-verify your MarketSmith session.")
        print("  Are you already logged in to MarketSmith?")
        print("  Enter  y  (yes — skip login, go straight to tabs)")
        print("         n  (no  — open login page and wait for me)")
        print("  " + "=" * 58)
        while True:
            try:
                answer = input("  Your choice [y/n]: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                answer = "n"
            if answer in ("y", "yes"):
                already_logged_in = True
                break
            elif answer in ("n", "no"):
                already_logged_in = False
                break
            else:
                print("  Please enter 'y' or 'n'.")
        print()

        if already_logged_in:
            # User confirms they're logged in — trust them unconditionally.
            # Do NOT navigate again (that's what caused the previous timeout).
            log.info("User confirmed login — proceeding to stock tabs.")
            return True
        else:
            # Open MarketSmith and wait for the user to complete login
            ms_page = None
            for p in self.get_all_pages():
                if "marketsmithindia.com" in p.url.lower():
                    ms_page = p
                    break

            if ms_page is None:
                log.info("Opening MarketSmith login page...")
                ms_page = self._context.new_page()
                ms_page.goto(MARKETSMITH_BASE_URL, timeout=NAV_TIMEOUT)

            return wait_for_login(self._context)

    def open_stock_tab(self, symbol: str) -> tuple["Page | None", bool]:
        """
        Open a new tab for the given stock symbol and auto-expand the chart view.

        Returns:
            (page, is_network_error)
            • page             — the opened Page, or None on failure
            • is_network_error — True when the failure was clearly a connectivity
                                 problem (ERR_INTERNET_DISCONNECTED etc.), meaning
                                 the symbol should be retried once internet is back.
        """
        url = build_stock_url(symbol)
        page = None
        try:
            page = self._context.new_page()
            log.debug(f"Navigating to {symbol}: {url}")
            page.goto(url, timeout=NAV_TIMEOUT, wait_until="domcontentloaded")

            # Auto-expand the chart: click the expand button if it appears.
            # The button is rendered by JS so we wait up to 8 s for it.
            try:
                page.wait_for_selector(
                    "#enlargeBtnClick",
                    state="visible",
                    timeout=8_000,
                )
                page.click("#enlargeBtnClick")
                log.debug(f"Chart expanded for {symbol}")
                # Wait for the expanded panel to render, then hide the chevron-left
                try:
                    page.wait_for_selector(
                        ".glyphicon-chevron-left",
                        state="attached",
                        timeout=4_000,
                    )
                    page.evaluate(
                        """
                        document.querySelectorAll('.glyphicon-chevron-left').forEach(el => {
                            // Hide the nearest clickable ancestor (a/button) if present,
                            // otherwise just hide the icon itself.
                            const btn = el.closest('a, button');
                            (btn || el).style.display = 'none';
                        });
                        """
                    )
                    log.debug(f"Chevron-left hidden for {symbol}")
                except Exception:
                    log.debug(f"Chevron-left not found for {symbol} — skipping.")
            except Exception:
                # Button didn't appear (stock not found, different layout, etc.)
                log.debug(f"Expand button not found for {symbol} — skipping.")

            return page, False
        except Exception as e:
            err_str = str(e)
            is_net = any(hint in err_str for hint in _NETWORK_ERROR_HINTS)
            log.error(f"Failed to open tab for {symbol}: {e}")
            try:
                if page:
                    page.close()
            except Exception:
                pass
            return None, is_net


    def close_page(self, page: Page, symbol: str) -> None:
        """Close a specific page/tab."""
        try:
            page.close()
            log.debug(f"Closed tab: {symbol}")
        except Exception as e:
            log.warning(f"Could not close tab for {symbol}: {e}")