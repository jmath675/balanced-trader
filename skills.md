# Manager workflow: Opus plans, Sonnet/Haiku build, GitHub runs

How research rounds in this repo are run with the fewest Claude credits. One Opus session is the manager; cheaper models write
code; GitHub Actions does all heavy computing. Paper and live trading are never touched by a research round.

## Roles

| Who | Does | Does not |
|---|---|---|
| Opus (manager) | Reads results, decides what to test, writes the preregistration, writes the spec for workers, reviews diffs, judges verdicts, reports to the user | Write long code, run backtests, read big CSVs line by line |
| Sonnet (worker) | Implements one spec: script, tests, `research/run.sh` queue; runs `python3 run_tests.py`; commits without pushing | Change the preregistered rules, push, touch paper/live code |
| Haiku (helper) | Mechanical jobs: summarising a report file, renaming, formatting tables, small doc edits | Anything that needs judgement about results |
| GitHub Actions | Every backtest that needs the price caches (`research backtests` workflow, triggered by pushing `research/run.sh`) | Download macro or index data inside a research job when `data/` already has it (the nightly `market data` job refreshes `data/`) |

## Manager commands (the loop)

1. **Orient cheaply.** `git log --oneline -10`, `tail -40 STATUS.md`, the last `## Results of Addendum N` in
   `skills/balanced-backtest/PREREGISTERED.md`, and the relevant `trader/research/*/verdict.txt`. Use `grep -n "^def "` on scripts instead of
   reading them whole. Open PRs: `gh api 'repos/jmath675/balanced-trader/pulls?state=open'`. If the work builds on unmerged PRs, branch from
   (or merge) those branches first.
2. **Preregister before any run.** Append `## Addendum N` to `PREREGISTERED.md`: lines tested, windows, pass rule, luck check (DSR trial
   count, placebo seed). Commit and push it on its own so the timestamp proves it came first.
3. **Delegate the code.** One `Agent` call, `model: "sonnet"`, `subagent_type: "general-purpose"`, with: the repo path and branch, "read the
   Addendum N section, it is binding", the exact functions to reuse, deliverables (script, `test_*.py`, `run.sh` queue), "run
   `python3 run_tests.py`, commit, do not push", and "reply in under 200 words". Use `model: "haiku"` for mechanical chores.
4. **Review the diff, not the whole file.** `git show --stat HEAD`, then read only the new command functions. Check that rules match the
   preregistration and that imported helpers exist.
5. **Offload the run.** `git push -u origin <branch>`. The `research backtests` workflow runs because `research/run.sh` changed, then commits
   results into `trader/research/` on the branch. Do not poll in a loop: end the turn and check back later (or schedule a wake-up).
   Watch: `gh api 'repos/jmath675/balanced-trader/actions/runs?branch=<branch>&per_page=3' --jq '.workflow_runs[]|"\(.id) \(.status) \(.conclusion)"'`.
   Logs of a failed job: `gh api repos/jmath675/balanced-trader/actions/jobs/<job_id>/logs | tail -60`.
   Cancel an accidental run: `gh api -X POST repos/jmath675/balanced-trader/actions/runs/<id>/cancel`.
6. **Judge and record.** `git pull`, read `verdict.txt` and `report.txt` only. Write `## Results of Addendum N` (verdict first, numbers that
   matter, what it means) and a short `STATUS.md` entry. Commit, push, open or update the PR.
7. **Report** to the user in plain words: outcome first, then the few numbers behind it.

## Credit rules

- Opus thinks, Sonnet types. A new script or a change of more than ~30 lines goes to a worker. Small edits (a few lines, a doc fix, a
  one-function patch) are cheaper done directly, because every worker starts cold and needs a full brief.
- One worker per spec, with everything it needs in the prompt, so it does not have to explore. Ask for short replies.
- Never run price backtests in the Claude container (no price cache there, and CPU time is credits). Unit tests with synthetic data only.
- Reuse existing modules (`envregime.py`, `regime_sleeves.py`, `grid2.py`, `dips.py`) instead of new frameworks.
- Read summaries (`verdict.txt`, `report.txt`, `data/SUMMARY.md`), not `equity.csv`, `regimes.csv` or the CSVs in `data/`.
- Market data comes from the committed cache in `data/` (S&P 500 since 1927, indexes, ETFs, FRED macro series; see the README). Read it
  with `marketdata.py` instead of downloading. FRED works from the Claude container; from GitHub's runners it needs the `FRED_API_KEY` secret.
- Pushing a new branch can trigger the research job on the old queue: if the queue is not ready, cancel that run.
- No polling loops or `sleep` waits inside a turn.
- Keep related work in one thread while it is short: each new thread re-reads the repo and old PRs from scratch. But every turn re-sends
  the whole conversation, so once a thread gets long, write a short handoff in `STATUS.md` and continue in a fresh thread.
- Batch every idea of a round into one preregistration, one worker spec and one GitHub job.
- Near misses go to paper tracking, not another backtest round. If an idea misses for the same reason twice (usually too few
  drawdowns or episodes), stop retesting it.
- **Debate subagents (research design).** Opus runs debates to pick research techniques, not to judge results. Spawn 2 to 3 Haiku or
  Sonnet subagents, each arguing one position from the same short brief: the cached data summary plus the question, never raw files. Cap
  each reply at 200 words, with one rebuttal round at most. Opus reads only the final replies and records the decision and its reason in
  STATUS.md. Any number a debater needs comes from a GitHub job first, never from computing inside the subagent.
- Dry-run before the full job: a short window or one line through every step (data fetch, run, judge) catches rate limits, blocked
  sources and scoring bugs before a long run.
- Close finished threads, and don't ask for status checks: threads post when results land.

## Guard rails

- Research only: never edit `paper.py`, `orders.py`, `auto.py`, the daily workflow, or live settings during a research round.
- The live pack bans ETFs: sector-fund results are references; only stock versions can become candidates.
- Pass rules come from the preregistration; a result that fails is recorded as a failure, not re-tuned.
- Every survivor gets the luck check (deflated Sharpe, placebo). A survivor earns only a forward paper test in a later addendum.
