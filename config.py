import os
from pathlib import Path

BASE_DIR = Path(__file__).parent

# --- Input ---
EXCEL_PATH = Path("/Users/kushalkr/Desktop/CodeManiac/stock_screener/data/processed/Screened_Stocks.xlsx")
SYMBOL_COLUMN = "Symbol"

# --- Browser ---
BROWSER_DATA_DIR = BASE_DIR / "browser_data"
BRAVE_EXECUTABLE = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"  # Linux default
# BRAVE_EXECUTABLE = "C:/Program Files/BraveSoftware/Brave-Browser/Application/brave.exe"  # Windows

# --- MarketSmith ---
MARKETSMITH_BASE_URL = "https://marketsmithindia.com"
MARKETSMITH_EVAL_URL = "https://marketsmithindia.com/mstool/eval/{symbol}/evaluation.jsp#/"
MARKETSMITH_LOGIN_URL = "https://marketsmithindia.com"

# URL pattern to identify managed tabs
MANAGED_URL_PATTERN = "/mstool/eval/"

# --- State ---
STATE_FILE = BASE_DIR / "marketsmith_state.json"

# --- Logs ---
LOG_DIR = BASE_DIR / "logs"

# --- Batching ---
BATCH_SIZE = 2      # Open N tabs at a time (user confirms each batch)
BATCH_DELAY = 2.0        # Seconds between batches
NAV_TIMEOUT = 30_000     # ms — page navigation timeout
LOGIN_WAIT_TIMEOUT = 300 # seconds — how long to wait for manual login

# --- Login detection ---
# After login, MarketSmith redirects away from login page.
# We detect login by checking the URL no longer contains these strings.
LOGIN_PAGE_INDICATORS = ["/login", "/signin", "login.jsp", "signin.jsp"]
# Also check for a URL that IS the base domain (pre-auth landing)
POST_LOGIN_INDICATOR = "/mstool"  # Present in all post-login URLs

# --- Network Failsafe ---
# TCP host/port used to probe internet connectivity (8.8.8.8:53 = Google DNS)
CONNECTIVITY_CHECK_HOST = "8.8.8.8"
CONNECTIVITY_CHECK_PORT = 53
# How long (seconds) to wait for internet to come back before giving up
CONNECTIVITY_WAIT_TIMEOUT = 600    # 10 minutes
# Seconds between connectivity retries while waiting for internet
CONNECTIVITY_RETRY_INTERVAL = 5
# After this many consecutive network failures, assume internet is down and pause
CONSECUTIVE_FAIL_THRESHOLD = 3