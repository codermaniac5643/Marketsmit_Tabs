# MarketSmith India Browser Tab Automation — Core Requirement

## Important Clarification

**DO NOT use MarketSmith User Lists/Watchlists for this project.**

MarketSmith India's User Lists have a maximum limit of **50**, while my Python screener can generate **200+ screened stocks**.

Therefore, the MarketSmith User List feature is **not part of the solution**.

The only objective is to automatically create and manage **browser tabs**, with one MarketSmith stock page per tab.

Never create a file, only provide guidence and code.

on top of the code always mention the filelocation to paste the code.

create a new project file structure 

---

# Required Workflow

My existing Python screener independently generˀates:

```text
screened_stocks.xlsx
```

The automation should read this Excel file and extract all screened stock symbols.

For example:

```text
CUPID
INDSWFTLAB
KABRAEXTRU
SETL
ATHERENERG
HFCL
MODISONLTD
KAPSTON
SHILPAMED
...
```

There may be:

```text
10 stocks
50 stocks
100 stocks
200 stocks
300+ stocks
```

The automation must be designed to handle a large number of stocks.

---

# Main Goal

When I run:

```bash
python run_marketsmith.py
```

the program should:

```text
screened_stocks.xlsx
        ↓
Read Excel
        ↓
Extract SYMBOL column
        ↓
Clean / normalize symbols
        ↓
Remove duplicates
        ↓
Validate symbols
        ↓
Open MarketSmith
        ↓
Create one browser tab for each stock
```

Example:

```text
Excel:

CUPID
INDSWFTLAB
KABRAEXTRU
SETL
ATHERENERG
HFCL
```

Browser:

```text
┌─────────┬────────────┬────────────┬─────────┬────────────┬──────┐
│ CUPID   │ INDSWFTLAB│ KABRAEXTRU │ SETL    │ ATHERENERG │ HFCL │
└─────────┴────────────┴────────────┴─────────┴────────────┴──────┘
```

Each tab should point to that stock's actual MarketSmith India stock/evaluation/chart page.

https://marketsmithindia.com/mstool/eval/cupid/evaluation.jsp#/ this is the link for stocks page we can loop the stock names, here cupid is the stock name. if we provide another the page will work

---

# VERY IMPORTANT: No Watchlist

Do NOT:

* Create MarketSmith User Lists
* Split stocks across MarketSmith User Lists
* Synchronize MarketSmith User Lists
* Delete stocks from MarketSmith User Lists
* Use the 50-list limit as part of the architecture

The project is entirely based on **browser tabs**.

---

# Browser Tab Management

The automation must maintain its own set of managed tabs.

For example, today's Excel file contains:

```text
CUPID
TCS
INFY
RELIANCE
HDFCBANK
```

The automation creates:

```text
Tab → CUPID
Tab → TCS
Tab → INFY
Tab → RELIANCE
Tab → HDFCBANK
```

These tabs are considered **managed screener tabs**.

---

# Do Not Touch Other Browser Tabs

I may already have unrelated tabs open:

```text
Gmail
TradingView
Broker
Google
Documentation
Other websites
```

The automation must NEVER close, modify, or navigate these tabs.

or We can create a group in browser for this purpose and modify them as we needed

i will be using brave browser as default

Only tabs created/managed by this automation may be modified or closed.

---

# State Tracking

The automation should maintain a local state file to identify its own tabs.

For example:

```text
marketsmith_state.json
```

Possible structure:

```json
{
    "managed_tabs": {
        "CUPID": {
            "url": "...",
            "status": "open"
        },
        "TCS": {
            "url": "...",
            "status": "open"
        },
        "INFY": {
            "url": "...",
            "status": "open"
        }
    }
}
```

However, do not blindly trust the state file.

The automation should verify that the browser tabs actually exist .

---

# Synchronization Between Runs

This is critical.

### First run

Excel:

```text
CUPID
TCS
INFY
HDFCBANK
```

Browser:

```text
CUPID
TCS
INFY
HDFCBANK
```

### Next run

Excel changes to:

```text
CUPID
TCS
RELIANCE
SBIN
```

The automation should determine:

```text
KEEP:
CUPID
TCS

CLOSE:
INFY
HDFCBANK

OPEN:
RELIANCE
SBIN
```

Final managed tabs:

```text
CUPID
TCS
RELIANCE
SBIN
```

Do NOT close and recreate tabs unnecessarily.

---

# Duplicate Prevention

If a stock is already open as a managed tab:

```text
CUPID
```

and the script runs again, it must reuse the existing CUPID tab.

It must NOT create:

```text
CUPID
CUPID
CUPID
```

---

# Browser Technology

Prefer:

```text
Python + Playwright
```

unless inspection of the existing project gives a strong reason to use Selenium.

Use a persistent browser context/profile where appropriate so MarketSmith authentication can persist.

For example:

```text
browser_data/
```

The user should be able to log into MarketSmith normally.

Do not store MarketSmith credentials in source code.

Do not bypass:

* CAPTCHA
* MFA/2FA
* Authentication
* Anti-bot/security mechanisms

---

# Authentication Flow

First run:

```text
Start browser
      ↓
Open MarketSmith India
      ↓
User logs in manually
      ↓
Automation detects successful login
      ↓
Continue opening stock tabs
```

Later runs:

```text
Start persistent browser
      ↓
Existing session detected
      ↓
Open/update stock tabs
```

If authentication has expired:

```text
Detect login page
      ↓
Pause automation
      ↓
User logs in
      ↓
Continue
```

---

# Finding the Correct MarketSmith Stock Page

DO NOT guess the URL format.

The automation must inspect the actual MarketSmith India website and determine how a stock is opened.

Possible workflow:

```text
MarketSmith
     ↓
Search stock symbol
     ↓
Select correct result
     ↓
Open stock page
```

or, if the website has a stable official stock URL structure, use that structure only after verifying it.

The implementation should not assume that:

```text
https://example.com/RELIANCE
```

or any other guessed URL is valid.

---

# Excel Input

The existing screener produces an Excel file with a structure similar to:

| SYMBOL     | CLOSE_PRICE_x | Monthly_change | Quaterly_change | HI_52_WK | LO_52_WK | RS_Rating | RS_Score | Has_RS_Rating | Strong_Blue_Dot | RS_At_New_High |
| ---------- | ------------: | -------------: | --------------: | -------: | -------: | --------: | -------: | ------------- | --------------- | -------------- |
| CUPID      |        280.46 |          21.61 |          118.51 |   526.95 |    74.60 |        99 |     3.01 | TRUE          | FALSE           | FALSE          |
| INDSWFTLAB |        364.87 |          62.69 |          125.09 |   373.72 |    87.15 |        99 |     1.93 | TRUE          | FALSE           | FALSE          |
| KABRAEXTRU |        600.30 |          51.99 |          160.46 |   625.15 |   180.00 |        99 |     1.48 | TRUE          | FALSE           | FALSE          |

The automation should primarily use:

```text
SYMBOL
```

and ignore the other screening columns unless they are needed for future functionality.

Do not assume the exact Excel filename/path without inspecting the existing project.

---

# Stock Normalization

Create a function such as:

```python
normalize_symbol(symbol)
```

It should handle formats such as:

```text
CUPID
CUPID,
CUPID.NS
NSE:CUPID
```

if they occur.

Do not blindly modify symbols.

Determine the correct format required by the actual MarketSmith India search/page.

---

# Large Number of Tabs

The screener can produce **200+ stocks**.

The implementation must be designed specifically for this.

Do not assume that only 20–50 stocks will be returned.

Consider:

```text
200 stocks
300 stocks
500 stocks
```

when designing the architecture.

Do not necessarily open all pages simultaneously at full speed.

Use controlled creation if needed:

```text
Open tab
    ↓
Navigate
    ↓
Verify stock
    ↓
Next tab
```

or controlled batches.

The goal is reliable completion rather than maximum speed.

---

# Important Browser Consideration

Opening 200+ tabs can consume significant browser memory.

Therefore, investigate how MarketSmith pages behave.

Determine whether each tab needs to fully load all resources.

If possible, optimize page loading without breaking the MarketSmith page.

Do not block required JavaScript/API resources if that causes the stock page to malfunction.

---

# Tab Identification

The automation needs a reliable way to determine:

```text
Which tab belongs to which stock?
```

Possible methods include:

1. URL inspection
2. Page title
3. MarketSmith DOM content
4. Stored metadata
5. Combination of the above

Use the most reliable approach available after inspecting the real website.

Do not rely only on tab position.

User may delete tabs because the stocks may not good

For example:

```text
Tab 1 = stock A
Tab 2 = stock B
```

is unreliable because the user can manually reorder tabs.

---

# Closing Old Tabs

When the Excel output changes, close only managed stock tabs that are no longer present.

Example:

Old:

```text
CUPID
TCS
INFY
HDFCBANK
SBIN
```

New Excel:

```text
CUPID
TCS
RELIANCE
SBIN
```

Close:

```text
INFY
HDFCBANK
```

Keep:

```text
CUPID
TCS
SBIN
```

Open:

```text
RELIANCE
```

---

# Browser Restart Handling

The automation should consider what happens if the browser is closed and reopened.

On startup:

```text
Open persistent browser
       ↓
Inspect existing tabs
       ↓
Identify MarketSmith stock tabs
       ↓
Compare with screened_stocks.xlsx
       ↓
Reuse matching tabs
       ↓
Close old managed tabs
       ↓
Open missing tabs
```

The system should not depend entirely on an in-memory Python variable because the program may have been stopped previously.

---

# Dry Run

Provide:

```bash
python run_marketsmith.py --dry-run
```

Example output:

```text
========================================
 MarketSmith Browser Tab Preview
========================================

Excel stocks: 237

Existing managed tabs: 221

Keep: 198
Open: 39
Close: 23

No browser changes will be made.
========================================
```

---

# Logging

Create detailed logs:

```text
logs/
marketsmith_2026-09-11.log
```

Log:

* Excel loading
* Number of rows
* Number of symbols
* Duplicates
* Invalid symbols
* Login status
* Existing tabs
* Matched tabs
* New tabs
* Closed tabs
* Navigation errors
* Stock-not-found errors
* Timeouts
* Final count

Example:

```text
[16:30:01] Loading screened_stocks.xlsx
[16:30:02] Found 237 rows
[16:30:02] Found 234 unique symbols

[16:30:05] MarketSmith session detected
[16:30:07] Existing managed tabs: 221

[16:30:08] Tabs to keep: 198
[16:30:08] Tabs to open: 36
[16:30:08] Tabs to close: 23

[16:31:45] Opened 36 new stock tabs
[16:31:47] Closed 23 old stock tabs

[16:31:47] Final managed stock tabs: 234

[16:31:47] Synchronization complete
```

---

# Error Handling

Handle:

### Excel

* Missing file
* Empty file
* Missing SYMBOL column
* Blank symbols
* Duplicate symbols
* Invalid symbols

### MarketSmith

* Login required
* Stock not found
* Search failure
* Navigation timeout
* Website unavailable
* Page load failure
* Unexpected popup

### Browser

* Browser crash
* Context closed
* Tab closed manually
* Network failure
* Timeout

Never silently ignore errors.

---

# Existing Screener Must Remain Separate

The MarketSmith automation is a **separate project/component**.

The existing screener should remain untouched unless there is a clear integration requirement.

The relationship is simply:

```text
EXISTING SCREENER
       ↓
screened_stocks.xlsx
       ↓
MARKETSMITH AUTOMATION
```

The automation reads the Excel output.

It should not modify the screener's filtering logic.

---

# Project Inspection Before Coding

Before writing any automation code:

1. Inspect `screened_stocks.xlsx`.
2. Confirm the actual Excel structure.
3. Confirm the exact symbol column.
4. Inspect the current MarketSmith India UI.
5. Determine how stock pages are opened.
6. Determine how login behaves.
7. Determine reliable methods to identify a stock tab.
8. Determine how browser sessions can persist.
9. Determine the safest Playwright architecture.

Then provide:

```text
1. Existing screener architecture
2. Excel input analysis
3. MarketSmith browser workflow
4. Proposed automation architecture
5. Tab identification strategy
6. Synchronization strategy
7. Large-tab handling strategy
8. Authentication strategy
9. Risks/limitations
10. Implementation plan
```

**Do not start coding until this analysis is complete.**

---

# Files

Always remember:

**Do not create files for me.**

Only provide:

* Python code
* Configuration examples
* Terminal commands
* Installation instructions
* Clear explanations

I will create the files myself.

Do not generate downloadable project files.

---

# Final Objective

The final system should provide this workflow:

```text
                EXISTING PYTHON SCREENER
                         │
                         ▼
                screened_stocks.xlsx
                         │
                         ▼
                  Excel Parser
                         │
                         ▼
                Symbol Normalizer
                         │
                         ▼
                  Sync Manager
                         │
             ┌───────────┴───────────┐
             ▼                       ▼
      Existing Tabs              New Stocks
             │                       │
             ▼                       ▼
       Keep Matching            Open New Tabs
             │                       │
             └───────────┬───────────┘
                         ▼
                  Close Old Managed
                         │
                         ▼
              Final MarketSmith Tabs
                         │
                         ▼
              200+ Screened Stocks
```

The end result should be:

**Every stock in ********`screened_stocks.xlsx`******** has its own MarketSmith browser tab, while old managed stock tabs that are no longer in the Excel file are closed. Unrelated browser tabs are never touched.**

The solution must scale beyond 200 stocks and must not depend on MarketSmith's 50 User List limitation.
