# RSS first-check recovery

A failed RSS check must leave the baseline and last successful poll untouched.
On recovery, the first readable feed establishes the baseline. Only stories first
seen on a later check are new. A valid empty feed or one with no matching stories
counts as a successful check. Existing saved baselines keep their meaning.

## Implementation and verification

1. Distinguish network, HTTP and feed parsing failures from successful reads.
   Test invalid documents, truncated feeds, valid empty RSS/Atom and normal articles.
2. Use the failure-aware reader in the worker. Exercise the real polling loop with
   synthetic responses and a disposable database. Check both saved markers,
   repeated failures, recovery, duplicates and the normal polling interval.
3. Preserve the list-returning interface used by standalone scripts. Run the
   isolated backend suite and record the recovery example.

## Completed verification

All three tasks passed on December 15, 2026. The 12 new regression cases use
synthetic HTTP responses and temporary SQLite databases. The full backend suite
passed 408 tests and 23 subtests, with 12 opt-in skips and 8 warnings.

| Simulated time | Feed result | Saved result |
| --- | --- | --- |
| 10:00 and 10:01 | Timeout, then an HTML error page | No baseline or successful poll |
| 10:02 | Maritime bulletin | Existing story recorded as baseline |
| 10:16 | Worker wakes before next poll is due | No fetch |
| 10:17 | HTTP 502 | Last success stays at 10:02 |
| 10:18 | Maritime bulletin and Shipping update | One existing story, one new candidate |

Replay the cases with `.venv/bin/python -m pytest tests/test_feed_recovery.py -v`.
The fix applies to future checks. The stored markers cannot identify a past failed
check that an older worker already recorded as successful.
