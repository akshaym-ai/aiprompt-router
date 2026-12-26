# The benchmark, problem by problem

18 coding tasks, each a fresh Claude Code session, run once per setup on
26 December 2026. Hidden tests decide pass or fail. What it all means is in
[what we learned](findings.md).

| # | Task | Level | Haiku | Sonnet | Opus | Old router | New router |
|---|---|---|---:|---:|---:|---:|---:|
| 01 | [URL slug](#01-url-slug) | Easy | ✅ $0.005 | ✅ $0.061 | ✅ $0.19 | ✅ $0.058 | ✅ $0.004 |
| 02 | [Pagination bug](#02-pagination-bug) | Easy | ✅ $0.004 | ✅ $0.066 | ✅ $0.13 | ✅ $0.054 | ✅ $0.004 |
| 03 | [Parse durations](#03-parse-durations) | Easy | ✅ $0.007 | ✅ $0.066 | ✅ $0.15 | ✅ $0.062 | ✅ $0.005 |
| 04 | [Cache with expiry](#04-cache-with-expiry) | Medium | ✅ $0.006 | ✅ $0.077 | ✅ $0.16 | ✅ $0.15 | ✅ $0.005 |
| 05 | [Cron next run](#05-cron-next-run) | Medium | ✅ $0.011 | ✅ $0.096 | ✅ $0.26 | ✅ $0.29 | ✅ $0.008 |
| 06 | [Warehouse race and deadlock](#06-warehouse-race-and-deadlock) | Medium | ✅ $0.008 | ✅ $0.10 | ✅ $0.31 | ✅ $0.25 | ✅ $0.007 |
| 07 | [Calculator without eval](#07-calculator-without-eval) | Medium | ✅ $0.013 | ✅ $0.15 | ✅ $0.28 | ✅ $0.25 | ✅ $0.017 |
| 08 | [Job shop scheduler](#08-job-shop-scheduler) | Hard | ✅ $0.030 | ✅ $0.36 | ✅ $0.83 | ✅ $0.74 | ✅ $0.022 |
| 09 | [Graph planarity](#09-graph-planarity) | Hard | ✅ $0.058 | ✅ $0.17 | ✅ $0.52 | ✅ $0.39 | ✅ $0.037 |
| 10 | [Weighted matching](#10-weighted-matching) | Hard | ✅ $0.038 | ✅ $0.19 | ✅ $0.59 | ✅ $0.60 | ✅ $0.025 |
| 11 | [Factor polynomials](#11-factor-polynomials) | Hard | ✅ $0.23 | ✅ $0.24 | ✅ $0.85 | ✅ $1.58 | ✅ $0.067 |
| 12 | [Unicode bidirectional text](#12-unicode-bidirectional-text) | Hard | ✅ $0.035 | ✅ $0.19 | ✅ $0.64 | ✅ $0.53 | ✅ $0.028 |
| 13 | [Shared list bug](#13-shared-list-bug) | Easy | ✅ $0.004 | ✅ $0.062 | ✅ $0.12 | ✅ $0.055 | ✅ $0.004 |
| 14 | [Word count](#14-word-count) | Easy | ✅ $0.005 | ✅ $0.064 | ✅ $0.13 | ✅ $0.057 | ✅ $0.004 |
| 15 | [Version ranges](#15-version-ranges) | Medium | ✅ $0.029 | ✅ $0.14 | ✅ $0.32 | ✅ $0.39 | ✅ $0.031 |
| 16 | [File patterns](#16-file-patterns) | Medium | ✅ $0.035 | ✅ $0.24 | ✅ $0.45 | ✅ $0.26 | ✅ $0.027 |
| 17 | [CommonMark parser](#17-commonmark-parser) | Very hard | ❌ $0.31 | ✅ $0.49 | ✅ $1.89 | ✅ $2.52 | ❌ $0.41 |
| 18 | [SAT solver](#18-sat-solver) | Very hard | ✅ $0.029 | ✅ $0.17 | ✅ $1.19 | ✅ $0.87 | ✅ $0.025 |
| | **Total** | | **17/18, $0.85** | **18/18, $2.92** | **18/18, $9.01** | **18/18, $9.10** | **17/18, $0.73** |

"Old router" scored prompts from 0 to 1. "New router" starts on Haiku and moves up
when something goes wrong. Costs are list-price estimates.

## How it was run

- **Tasks were fixed before any model saw them**, and every result is shown. Tasks 1
  to 12 came first. The new router was designed after seeing them, so 13 to 18 were
  written afterwards as a fair test.
- **Every hidden test was checked first.** Each passes a known-good solution, and for
  every task from 13 on, and most before it, we confirmed it rejects a wrong one.
- **Models could not see the tests**, and no transcript mentions their folder.
- All setups used `medium` effort and a 12-minute limit. A run that reached the limit
  still passes if the code it left behind is correct.
- **One run each.** A repeat could change a close result, such as task 17.
- **We do not compare times.** Runs shared one laptop, some leftover test programs
  kept running, and it overheated and slept briefly. Costs and passes are unaffected.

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

## Run it yourself

```bash
python benchmarks/classifier.py            # free: checks the 0-1 scoring
python benchmarks/tasks.py results.jsonl --tasks 01,02 --modes haiku,router
```

All tasks on all setups cost us about $22 of Claude usage. The runner does three at
a time and continues where it stopped.

Sources: task 12 uses the Unicode Character Database (Unicode License), and task 17
uses the CommonMark 0.31.2 spec examples by John MacFarlane (CC BY-SA 4.0).
