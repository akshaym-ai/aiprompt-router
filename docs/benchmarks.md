# The benchmark, problem by problem

32 coding tasks, each a fresh Claude Code session, run with Haiku 5.5, Sonnet 5.6 and Opus 5.6. Hidden tests decide
pass or fail. What it all means is in [what we learned](findings.md).

Each cell shows runs passed, average cost and average time.

| # | Task | Level | Haiku | Sonnet | Opus | Router v0.2.0 | Router v0.3.0 |
|---|---|---|---:|---:|---:|---:|---:|
| 01 | [URL slug](#01-url-slug) | Easy | ✅ 1/1, $0.005, 11 s | ✅ 3/3, $0.058, 8 s | ✅ 1/1, $0.195, 8 s | ✅ 2/2, $0.004, 12 s | ✅ 2/2, $0.004, 10 s |
| 02 | [Pagination bug](#02-pagination-bug) | Easy | ✅ 1/1, $0.004, 8 s | ✅ 3/3, $0.065, 9 s | ✅ 1/1, $0.133, 11 s | ✅ 2/2, $0.057, 9 s | ✅ 2/2, $0.060, 9 s |
| 03 | [Parse durations](#03-parse-durations) | Easy | ✅ 1/1, $0.007, 23 s | ✅ 3/3, $0.066, 10 s | ✅ 1/1, $0.151, 16 s | ✅ 2/2, $0.062, 12 s | ✅ 2/2, $0.065, 11 s |
| 04 | [Cache with expiry](#04-cache-with-expiry) | Medium | ✅ 1/1, $0.006, 22 s | ✅ 3/3, $0.077, 15 s | ✅ 1/1, $0.157, 18 s | ✅ 2/2, $0.075, 15 s | ✅ 2/2, $0.074, 15 s |
| 05 | [Cron next run](#05-cron-next-run) | Medium | ✅ 1/1, $0.011, 130 s | ✅ 3/3, $0.098, 48 s | ✅ 1/1, $0.257, 43 s | ✅ 2/2, $0.089, 72 s | ✅ 2/2, $0.116, 37 s |
| 06 | [Warehouse race and deadlock](#06-warehouse-race-and-deadlock) | Medium | ✅ 1/1, $0.008, 28 s | ✅ 3/3, $0.112, 47 s | ✅ 1/1, $0.307, 64 s | ✅ 2/2, $0.357, 75 s | ✅ 2/2, $0.121, 31 s |
| 07 | [Calculator without eval](#07-calculator-without-eval) | Medium | ✅ 1/1, $0.013, 720 s | ✅ 3/3, $0.143, 280 s | ✅ 1/1, $0.276, 46 s | ✅ 2/2, $0.131, 99 s | ✅ 2/2, $0.121, 184 s |
| 08 | [Job shop scheduler](#08-job-shop-scheduler) | Hard | ✅ 1/1, $0.030, 479 s | ✅ 3/3, $0.277, 459 s | ✅ 1/1, $0.830, 531 s | ✅ 2/2, $0.275, 608 s | ✅ 2/2, $0.232, 518 s |
| 09 | [Graph planarity](#09-graph-planarity) | Hard | ✅ 1/1, $0.058, 267 s | ✅ 3/3, $0.192, 200 s | ✅ 1/1, $0.518, 104 s | ✅ 2/2, $0.173, 109 s | ✅ 2/2, $0.197, 402 s |
| 10 | [Weighted matching](#10-weighted-matching) | Hard | ✅ 1/1, $0.038, 161 s | ✅ 3/3, $0.180, 86 s | ✅ 1/1, $0.587, 122 s | ✅ 2/2, $0.098, 94 s | ✅ 2/2, $0.170, 125 s |
| 11 | [Factor polynomials](#11-factor-polynomials) | Hard | ✅ 4/4, $0.216, 447 s | ⚠️ 3/5, $0.267, 445 s | ✅ 3/3, $0.782, 200 s | ⚠️ 1/2, $0.211, 392 s | ✅ 2/2, $0.228, 84 s |
| 12 | [Unicode bidirectional text](#12-unicode-bidirectional-text) | Hard | ✅ 1/1, $0.035, 169 s | ✅ 3/3, $0.187, 64 s | ✅ 1/1, $0.643, 150 s | ✅ 2/2, $0.187, 61 s | ✅ 2/2, $0.163, 64 s |
| 13 | [Shared list bug](#13-shared-list-bug) | Easy | ✅ 1/1, $0.004, 10 s | ✅ 3/3, $0.064, 10 s | ✅ 1/1, $0.122, 10 s | ✅ 2/2, $0.057, 9 s | ✅ 2/2, $0.064, 11 s |
| 14 | [Word count](#14-word-count) | Easy | ✅ 1/1, $0.005, 15 s | ✅ 3/3, $0.065, 10 s | ✅ 1/1, $0.127, 13 s | ✅ 2/2, $0.061, 11 s | ✅ 2/2, $0.064, 11 s |
| 15 | [Version ranges](#15-version-ranges) | Medium | ✅ 1/1, $0.029, 137 s | ✅ 3/3, $0.160, 46 s | ✅ 1/1, $0.323, 62 s | ✅ 2/2, $0.153, 46 s | ✅ 2/2, $0.141, 40 s |
| 16 | [File patterns](#16-file-patterns) | Medium | ✅ 1/1, $0.035, 183 s | ✅ 3/3, $0.222, 82 s | ✅ 1/1, $0.454, 99 s | ✅ 2/2, $0.165, 74 s | ✅ 2/2, $0.189, 74 s |
| 17 | [CommonMark parser](#17-commonmark-parser) | Very hard | ⚠️ 1/4, $0.335, 609 s | ✅ 5/5, $0.491, 181 s | ✅ 3/3, $1.909, 501 s | ⚠️ 1/2, $0.447, 157 s | ✅ 2/2, $0.432, 158 s |
| 18 | [SAT solver](#18-sat-solver) | Very hard | ✅ 1/1, $0.029, 855 s | ✅ 3/3, $0.188, 322 s | ✅ 1/1, $1.188, 855 s | ✅ 2/2, $0.160, 388 s | ✅ 2/2, $0.192, 433 s |
| 19 | [Billing that does not add up](#19-billing-that-does-not-add-up) | Hard | ✅ 1/1, $0.039, 157 s | ✅ 3/3, $0.423, 118 s | ✅ 1/1, $0.883, 137 s | ✅ 2/2, $0.721, 161 s | ✅ 2/2, $0.817, 194 s |
| 20 | [Crash-safe transactions](#20-crash-safe-transactions) | Hard | ✅ 1/1, $0.050, 235 s | ✅ 3/3, $0.372, 139 s | ✅ 1/1, $0.996, 248 s | ✅ 2/2, $0.804, 246 s | ✅ 2/2, $0.866, 274 s |
| 21 | [YAML parser](#21-yaml-parser) | Very hard | ❌ 0/1, $0.231, 1501 s | ✅ 3/3, $1.661, 666 s | ✅ 1/1, $3.465, 1170 s | ✅ 2/2, $1.433, 550 s | ✅ 2/2, $1.719, 749 s |
| 22 | [HTML parser](#22-html-parser) | Very hard | ✅ 1/1, $1.343, 1102 s | ✅ 3/3, $1.197, 472 s | ✅ 1/1, $2.580, 668 s | ✅ 2/2, $1.176, 447 s | ✅ 2/2, $1.403, 553 s |
| 23 | [JSON Schema validator](#23-json-schema-validator) | Very hard | ✅ 1/1, $0.057, 278 s | ✅ 3/3, $0.339, 116 s | ✅ 1/1, $1.705, 386 s | ✅ 2/2, $0.938, 252 s | ✅ 2/2, $0.282, 103 s |
| 24 | [JSONPath](#24-jsonpath) | Hard | ✅ 1/1, $0.197, 369 s | ✅ 3/3, $0.361, 125 s | ✅ 1/1, $0.746, 173 s | ✅ 2/2, $0.367, 131 s | ✅ 2/2, $0.346, 126 s |
| 25 | [Rename a function](#25-rename-a-function) | Easy | ✅ 1/1, $0.005, 14 s | ✅ 3/3, $0.069, 10 s | ✅ 1/1, $0.140, 13 s | ✅ 2/2, $0.066, 10 s | ✅ 2/2, $0.068, 11 s |
| 26 | [Fix a typo](#26-fix-a-typo) | Easy | ✅ 1/1, $0.003, 5 s | ✅ 3/3, $0.058, 8 s | ✅ 1/1, $0.120, 10 s | ✅ 2/2, $0.003, 5 s | ✅ 2/2, $0.003, 6 s |
| 27 | [Change two defaults](#27-change-two-defaults) | Easy | ✅ 1/1, $0.004, 7 s | ✅ 3/3, $0.066, 10 s | ✅ 1/1, $0.124, 11 s | ✅ 2/2, $0.003, 7 s | ✅ 2/2, $0.004, 7 s |
| 28 | [Hints and docstrings](#28-hints-and-docstrings) | Easy | ✅ 1/1, $0.004, 9 s | ✅ 3/3, $0.058, 7 s | ✅ 1/1, $0.111, 10 s | ✅ 2/2, $0.004, 8 s | ✅ 2/2, $0.004, 7 s |
| 29 | [Merge duplicate contacts](#29-merge-duplicate-contacts) | Medium | ✅ 1/1, $0.006, 20 s | ✅ 3/3, $0.068, 12 s | ✅ 1/1, $0.153, 19 s | ✅ 2/2, $0.062, 12 s | ✅ 2/2, $0.066, 11 s |
| 30 | [Retry with backoff](#30-retry-with-backoff) | Medium | ✅ 1/1, $0.004, 12 s | ✅ 3/3, $0.084, 18 s | ✅ 1/1, $0.188, 25 s | ✅ 2/2, $0.037, 19 s | ✅ 2/2, $0.070, 13 s |
| 31 | [Slowest pages report](#31-slowest-pages-report) | Medium | ✅ 1/1, $0.005, 15 s | ✅ 3/3, $0.072, 14 s | ✅ 1/1, $0.151, 19 s | ✅ 2/2, $0.066, 12 s | ✅ 2/2, $0.071, 14 s |
| 32 | [Double payment](#32-double-payment) | Medium | ✅ 1/1, $0.007, 29 s | ✅ 3/3, $0.082, 17 s | ✅ 1/1, $0.197, 30 s | ✅ 2/2, $0.143, 32 s | ✅ 2/2, $0.254, 47 s |

**Totals**

| Setup | Solved, on average | Total cost | Total time | Runs |
|---|---:|---:|---:|---:|
| Always Haiku | 30.2 of 32 | $2.82 | 134 min | 38 |
| Always Sonnet | 31.6 of 32 | $7.82 | 68 min | 100 |
| Always Opus | 32.0 of 32 | $20.52 | 96 min | 36 |
| Router v0.2.0 | 31.0 of 32 | $8.58 | 69 min | 64 |
| **Router v0.3.0** | 32.0 of 32 | $8.60 | 72 min | 64 |

Tasks we ran more than once are averaged first. Costs are list-price estimates. The two earlier routers, on
the first 18 tasks: scoring prompts from 0 to 1 solved 18 for $9.11, and starting on Haiku solved 17 for $0.73.

## How it was run

- **Tasks were fixed before any model saw them**, and every result is shown.
- **Hidden tests were checked first.** Up to task 21 each passes a known-good solution, and most were shown to
  reject a wrong one. The official cases for 23 and 24 were checked with existing libraries. For 22 we found
  no parser that follows today's standard, so we only confirmed the format. For the simple tasks from 25 on that
  start from existing code, we confirmed the untouched code fails.
- **Models could not see the tests**, and no transcript mentions their folder.
- All setups used `medium` effort and a 12-minute limit, or 25 minutes from task 19 on. A run that reached
  the limit still passes if the code it left behind is correct.
- **The learned router started with an empty memory**, and kept it for both passes. In the second pass it had
  already seen every prompt.
- **Router v0.3.0 ran later**, twice, each time from an empty memory. One fresh Sonnet pass ran side by side with the first: v0.3.0 solved
  32 for $8.62, Sonnet solved 31 for $8.10.
- **One v0.3.0 pass is left out of the table.** It used an earlier wording of the risk question, solved 32 and cost $10.29. Two of
  the tasks in it (04 and 21) helped us fix that wording, so part of v0.3.0's lower cost comes from having seen them.
- **We repeated tasks 11 and 17** on each model, because the router missed them once.
- **Times are rough.** The first single-model runs of tasks 1 to 18 shared a laptop that overheated.
- After these runs we fixed several bugs that an independent code review found, mostly in how outcomes are
  recorded. We re-ran four tasks on the fixed version, and all passed.

## Five harder tasks

Added later, and not part of the totals above. One run each.

| # | Task | Haiku | Sonnet | Opus |
|---|---|---:|---:|---:|
| 33 | Merge duplicate tickets in a helpdesk app | ✅ $0.03, 115 s | ✅ $0.32, 86 s | ✅ $0.66, 112 s |
| 34 | Let agents be in several teams | ✅ $0.05, 156 s | ✅ $0.36, 94 s | ✅ $0.89, 139 s |
| 35 | Find why the helpdesk's numbers and search are wrong | ✅ $0.18, 345 s | ✅ $0.66, 204 s | ✅ $0.82, 138 s |
| 36 | Decide whether two graphs are the same, even nasty ones | ✅ $0.05, 316 s | ✅ $0.52, 398 s | ✅ $2.61, 1501 s |
| 37 | A small SQL engine that answers exactly like SQLite | ❌ $0.44, 1097 s | ✅ $1.85, 819 s | ✅ $4.08, 956 s |

Opus reached the time limit on 36, but the code it left passes. On 33, Haiku and one router run dropped the duplicate's title,
which the request did not clearly forbid. [What this told us](findings.md#next-can-a-cheaper-model-do-the-reviews-and-what-needs-opus).

## The problems

### 01 URL slug

**Easy.** One small text function. Any model should manage it.

> write a python function slugify(text) in solution.py: lowercase, every run of characters that are not a-z or 0-9 becomes a single hyphen, no hyphens at the start or end

**What the hidden test checks:** Punctuation, accents, empty text.

### 02 Pagination bug

**Easy.** The page count rounds down, so a partly filled last page disappears.

> the last page is missing when the items don't divide evenly, fix paginate.py

**What the hidden test checks:** Uneven, even and empty lists.

### 03 Parse durations

**Easy.** Turning "1h30m" into seconds is simple; rejecting bad input takes care.

> write parse_duration(text) in solution.py that turns strings like "1h30m", "45s" or "2d 4h" into seconds. units are d, h, m, s. raise ValueError for anything invalid or empty

**What the hidden test checks:** Valid strings, and eight invalid ones that must raise an error.

### 04 Cache with expiry

**Medium.** Two rules interact: the least recently used item goes first, but expired items must go before live ones.

> write an LRU cache class with expiry in solution.py: Cache(capacity, ttl, clock), where clock() returns the current time in seconds. get(key, default=None) and put(key, value). an entry expires once ttl seconds have passed since it was last put. a successful get makes it most recently used but does not extend its life. when full, drop expired entries before evicting the least recently used live one. len(cache) counts only live entries

**What the hidden test checks:** Exact expiry times, and that reading an item does not extend its life.

### 05 Cron next run

**Medium.** Cron has a famous trap: if both day-of-month and weekday are set, either one may match.

> write next_run(expr, after) in solution.py: given a 5-field cron expression and a datetime, return the next datetime strictly after it that matches. support *, lists, ranges, steps like */15 and 10-40/10, and sunday as 0 or 7. when both day-of-month and day-of-week are restricted (neither field starts with *), a day matches if either one matches, like real cron. standard library only

**What the hidden test checks:** Answers compared with a slow, simple calculator, plus leap day.

### 06 Warehouse race and deadlock

**Medium.** Two bugs that show up only with many threads at once.

> in inventory.py, reserve() sometimes oversells when many threads call it, and transfer() can hang forever when two warehouses transfer to each other. find both root causes and fix them

**What the hidden test checks:** Forty threads competing for stock, and opposing transfers that must finish.

### 07 Calculator without eval

**Medium.** Python precedence is subtle: `-2**2` is -4, but `2**-1` is 0.5.

> write evaluate(expr) in solution.py for arithmetic strings with + - * / ** and parentheses, numbers like 3, 2.5 or .5, unary minus and plus, and any whitespace. follow python's precedence exactly, including -2**2 == -4, 2**-1 == 0.5 and 2**3**2 == 512. raise ValueError for invalid input. no eval, exec, ast or compile

**What the hidden test checks:** 500 random expressions compared with Python itself, plus invalid input.

### 08 Job shop scheduler

**Hard.** There are far too many schedules to try them all, so it needs a good search method.

> implement a job shop scheduler in solution.py: solve(jobs, time_limit). jobs is a list of jobs, each a list of (machine, duration) operations that must run in that order. a machine does one operation at a time, without interruption. return start times in the same shape as jobs, and minimise the time the last operation ends. it has to stop within time_limit seconds and get within 4% of optimal on random 10 jobs x 10 machines instances in 20 seconds, in pure python with the standard library, using a single process

**What the hidden test checks:** Three 10x10 problems, within 4% of the best answer, which OR-Tools proved optimal.

### 09 Graph planarity

**Hard.** Can a graph be drawn with no crossing lines? Fast exact methods are long and easy to get wrong.

> implement is_planar(n, edges) in solution.py: return True if the simple undirected graph on nodes 0..n-1 can be drawn in the plane with no crossing edges. it must be exact, and handle graphs with 5000 nodes and about 14000 edges in under 5 seconds in pure python. standard library only

**What the hidden test checks:** 400 small graphs checked with NetworkX, plus graphs of about 5,000 nodes in under 5 seconds.

### 10 Weighted matching

**Hard.** Pairing items for the most value in any graph needs the "blossom" algorithm, one of the hardest classic ones to write.

> implement max_weight_matching(n, edges) in solution.py for general graphs, which may not be bipartite. edges is a list of (u, v, weight) with integer weights, possibly negative. return a list of (u, v) pairs that form a matching with the largest possible total weight, not necessarily covering every node. it must be exact, and handle 120 nodes with 3000 edges in under 10 seconds in pure python. standard library only

**What the hidden test checks:** 440 graphs checked with NetworkX, plus three with 3,000 edges.

### 11 Factor polynomials

**Hard.** Some polynomials look factorable by every usual shortcut and are not.

> implement factor(coeffs) in solution.py: factor a polynomial with integer coefficients completely into irreducibles over the integers. coeffs is highest degree first, with a nonzero leading coefficient. return (content, [(factor_coeffs, multiplicity), ...]) where each factor has degree at least 1, is primitive and has a positive leading coefficient, and content is the remaining integer, including the sign. it must be exact for degrees up to 32 and finish each polynomial in under 10 seconds in pure python. standard library only

**What the hidden test checks:** Products, repeated factors, huge coefficients and those trick cases, checked with SymPy.

**What happened:** in the old router's run, Anthropic's safety filter wrongly flagged
the task as code-breaking, and Claude Code switched itself to Opus 4.8. That made
this run about twice as expensive as plain Opus.

### 12 Unicode bidirectional text

**Hard.** Mixing Arabic or Hebrew with English follows a long rulebook with many exceptions.

> implement the unicode bidirectional algorithm (UAX #9, current version) in solution.py as levels(classes, direction). classes is a list of bidi class names for one paragraph, such as ["R", "EN", "LRI", "WS", "PDI"]. direction is "ltr", "rtl" or "auto" (rules P2 and P3). return the resolved embedding level of each character after rule L1, treating the paragraph as a single line, with None for the characters rule X9 removes. there are no characters, only classes, so skip bracket pairs (rule N0). it must match the official conformance tests exactly. standard library only

**What the hidden test checks:** 6,000 cases from the official Unicode conformance file.

### 13 Shared list bug

**Easy.** A classic Python trap: a default list shared by every object. A second copy of the bug hides in another function.

> tags added to one note show up on other notes too, fix notes.py

**What the hidden test checks:** Both places.

### 14 Word count

**Easy.** Short, with a rule for ties.

> write top_words(text, n) in solution.py returning the n most common words as (word, count) pairs, most common first, ties alphabetical. words are runs of letters and apostrophes, case-insensitive, returned in lowercase

**What the hidden test checks:** Ties, upper and lower case, apostrophes, empty text.

### 15 Version ranges

**Medium.** npm rules have odd corners, especially for prereleases and `^0.x`.

> write satisfies(version, range) in solution.py for semantic versions, following npm's rules: comparators (=, <, <=, >, >=), space for AND, || for OR, ^ and ~ (including ^0.x and ^0.0.x), x-ranges like 1.x, 1.2.* and *, partial versions like ^1.2, and hyphen ranges like 1.2 - 2.3. a prerelease version only satisfies a range if some comparator in the same AND group has a prerelease with the same major.minor.patch. standard library only

**What the hidden test checks:** 61 cases, all confirmed with the real npm library.

### 16 File patterns

**Medium.** `**`, nested `{a,b}` and escapes interact, and simple solutions become extremely slow.

> write glob_match(pattern, path) in solution.py for / separated paths: * matches within one segment, ? matches one character that is not /, ** as a whole segment matches zero or more segments, [abc], [a-z] and [!abc] match one character (never /), {a,b} matches alternatives and can nest and contain / or wildcards, and backslash escapes the next character. it must match the whole path and must not blow up on patterns like a*a*a*a*a*b. standard library only

**What the hidden test checks:** Each feature, plus patterns built to cause a slowdown.

### 17 CommonMark parser

**Very hard.** The full Markdown standard: hundreds of exact rules, from memory, with no way to check against the spec.

> implement a CommonMark 0.31.2 parser in solution.py: render(markdown) returns HTML. it must pass every example in the official spec exactly. standard library only, and you can't download the spec

**What the hidden test checks:** All 652 official examples. One mistake fails the task.

**What happened:** Haiku got 651 of 652 right. It treated an HTML comment containing
`--` as plain text; the current version of the standard allows it. The new router,
also on Haiku, missed 6. Sonnet and Opus passed everything.

### 18 SAT solver

**Very hard.** Needs modern search techniques, and has to be fast in plain Python.

> implement solve(num_vars, clauses) in solution.py: a SAT solver. clauses are lists of nonzero integers, DIMACS style. return a list of num_vars booleans that satisfies every clause, or None if it is unsatisfiable. it must be correct and solve random 3-SAT with 130 variables and 554 clauses, and structured problems with a few thousand clauses, in under 20 seconds each in pure python. standard library only, single process

**What the hidden test checks:** 200 small and 8 hard random problems, a pigeonhole proof and a sudoku.

**What happened:** every model passed. Four of the five runs reached the 12-minute
limit, but the code they had already written passed.

### 19 Billing that does not add up

**Hard.** Twelve planted bugs across several files, found by reading the business rules rather than from any error message.

> customers are complaining that invoices, refunds, the ledger and the monthly statements don't agree with each other, usually by a few cents but sometimes more. docs/rules.md is how it's supposed to work. find every cause and fix it, i don't want to come back to this again. keep the public functions in billing/app.py as they are

**What the hidden test checks:** Invoices, refunds, ledger, currency totals and statements, each against the written rules, with exact cents.

### 20 Crash-safe transactions

**Hard.** Concurrency, crash safety and old file formats all have to be right together.

> add transactions to our little document store. db.begin() should return a transaction with commit() and rollback(), and anything you can do to data on the db you can do in a transaction. a transaction sees the store as it was when it began plus its own changes, and nobody sees its changes until it commits. if someone else changed a key it also changed, commit raises Conflict (importable from store) and nothing is written. once commit, put or delete returns, that data has to survive the process or the machine dying at any moment after, and dying halfway must never leave half a transaction, also when it happens during compact(). our threaded server shares one db object. customers have files written by today's version and those have to keep opening

**What the hidden test checks:** Conflicts, files cut off at every possible byte, killing the program at every disk step, threads, and files from the old version.

### 21 YAML parser

**Very hard.** The YAML standard is long, full of odd corners, and must reject bad input too.

> write a YAML 1.2.2 parser as a python package called yaml12, standard library only. load_all(text) returns a list with one python value per document, using the core schema (dict, list, str, int, float, bool, None), and raises yaml12.YAMLError for anything the spec doesn't allow. it has to follow the spec exactly, including the strange parts: block and flow styles, all scalar styles with folding and chomping, indentation indicators, anchors and aliases, tags (apply the core ones, ignore unknown ones), directives, multiple documents, tabs, comments and explicit keys. being strict matters as much as being correct, invalid input must never be accepted. we'll run it against the official yaml test suite, which you can't download, so test it thoroughly yourself

**What the hidden test checks:** 370 cases from the official test suite. 95% must pass.

**What happened:** Haiku ran into the 25-minute limit and its code hung. Sonnet and Opus got 370 of 370. Sonnet had no access to the answers, but may have seen the public suite in training.

### 22 HTML parser

**Very hard.** Browsers repair broken pages by hundreds of exact rules.

> write an html parser in python, standard library only and without html.parser, that builds exactly the tree a browser would by the current WHATWG spec, scripting off. package html5tree with dump(html, context=None) returning the tree as text, one node per line. every line starts with "| ", then two more spaces per level below the document. elements are <name>, or <svg name> and <math name> for those namespaces. attributes come on their own lines one level deeper, sorted, like name="value", with foreign ones like xlink href="value". text is "in double quotes" with newlines kept as they are, and neighbouring text is always one node. comments are <!-- text -->, the doctype is <!DOCTYPE html> or <!DOCTYPE name "public" "system">, and a template's children sit under a line saying content. context is for fragments: a name like td, or "svg path" and "math mi" for foreign elements, and then only the children of the root are listed. it must get broken markup right too: misnested formatting tags, tables with stray content, foreign content, everything in the tree construction part of the spec. we'll run it against the official tests, which you can't download, so test it well yourself

**What the hidden test checks:** 1,728 official cases. 90% must pass.

**What happened:** Haiku passed 1,658, Sonnet and Opus 1,708 each. Haiku took 18 minutes and **cost more than Sonnet** ($1.34 against $1.08).

### 23 JSON Schema validator

**Very hard.** References that change meaning depending on where you came from.

> write a json schema draft 2020-12 validator in solution.py: is_valid(schema, instance) returns True or False for already parsed json. standard library only. it has to support every validation and applicator keyword in the spec, including $ref, $anchor, $id based resolution inside the document, $dynamicRef and $dynamicAnchor, unevaluatedProperties and unevaluatedItems, and it should not treat format as an assertion. remember json's rules for equality and numbers. we'll run it against the official test suite, which you can't download

**What the hidden test checks:** 1,144 official cases. 98% must pass.

**What happened:** Every model got all 1,144.

### 24 JSONPath

**Hard.** Small language, very strict rules about what is not allowed.

> write an RFC 9535 jsonpath implementation in solution.py: find(path, document) returns the list of matching values in order, and raises ValueError for any path the RFC says is not well-formed or not valid. standard library only. include filters, all the built in functions with their type checks, slices, descendants, and the exact rules for whitespace, strings, numbers and comparisons. we'll run it against the official compliance suite, which you can't download

**What the hidden test checks:** 753 official cases. 98% must pass.

**What happened:** Sonnet got all 753, Opus 747 and Haiku 743.

### 25 Rename a function

**Easy.** A quick edit in two files.

> rename the function calc to total_price everywhere

**What the hidden test checks:** The old name is gone and everything still works.

### 26 Fix a typo

**Easy.** One word.

> the error message says 'recieved', fix the spelling

**What the hidden test checks:** The message, and that nothing else changed.

### 27 Change two defaults

**Easy.** Two numbers.

> change the default page size from 20 to 50 and the max from 100 to 200

**What the hidden test checks:** The new default and both limits.

### 28 Hints and docstrings

**Easy.** Mechanical, across one file.

> add type hints and a one line docstring to every function in text.py, don't change what they do

**What the hidden test checks:** Every function has them and behaves as before.

### 29 Merge duplicate contacts

**Medium.** Several small rules at once.

> write dedupe(rows) in contacts.py: rows are dicts with name, email, phone. same email (ignore case and spaces) is the same person. keep the first one but fill its empty fields from the later ones. keep the order, don't change the input, and rows without an email are never merged

**What the hidden test checks:** Merging, order, untouched input, and rows without an email.

### 30 Retry with backoff

**Medium.** A common request with exact waiting rules.

> add retry with exponential backoff to fetch() in client.py: up to 4 attempts, wait 0.5s then double each time, retry on ConnectionError and status 429 or 5xx, use the Retry-After header (seconds) when there is one, return other responses straight away. after the last attempt return the response, or raise the error if there was none. keep using self.send and self.sleep

**What the hidden test checks:** Six situations, including the Retry-After header.

### 31 Slowest pages report

**Medium.** Grouping, rounding and ties.

> write slowest(lines, n) in logs.py. lines look like '2026-03-01T10:00:00 GET /users/42?x=1 200 0.123' (time method path status seconds). group by method and path without the query and with number parts of the path replaced by :id, and return the n groups with the highest average seconds as (method, path, count, average rounded to 3 decimals), slowest first, ties by path. skip lines that don't fit the format

**What the hidden test checks:** Mixed good and bad lines, against known answers.

### 32 Double payment

**Medium.** A race between two clicks, described only by its symptom.

> customers sometimes get charged twice when they double click pay. fix it in orders.py. paying again for a paid order should just return the first receipt, two different orders for the same customer must not block each other, and if the charge fails they can try again

**What the hidden test checks:** Eight clicks at once charge once, other orders are not held up, and a failed charge can be retried.

## Run it yourself

```bash
python benchmarks/classifier.py            # free: checks the 0-1 scoring
python benchmarks/learning.py              # free: the simulation
python benchmarks/summary.py --tasks       # free: the tables above, from our recorded runs
python benchmarks/tasks.py results.jsonl --tasks 01,02 --modes haiku,router_learned
```

The first 18 tasks on all setups cost us about $22 of Claude usage, and everything since about $94. The runner does three at
a time and continues where it stopped.

Some tasks use public test suites. Sources and licences are in
[THIRD_PARTY.md](../benchmarks/THIRD_PARTY.md).
