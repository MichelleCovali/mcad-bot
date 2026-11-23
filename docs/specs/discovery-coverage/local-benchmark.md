# Manual control versus local worker

User-requested validation, 23 November 2026. Main remains frozen and the feature PR
stays in draft. Collect today's control sample independently before running the worker.

1. Define the reporting day in Europe/Amsterdam: 22 November 23:00 UTC through
   23 November 16:43:20 UTC, a fixed partial-day cutoff. Separate new incidents,
   material developments, unconfirmed claims, scope-boundary cases and old reposts.
2. Save and hash the control sample before the paid run. Do not pass its titles,
   entities, URLs or expected results to the worker. A company website establishes
   maritime relevance, not independent confirmation of an attacker allegation.
3. Import the historical archive into a fresh isolated local database. Do not inherit
   recent AI candidates, runs or deferred queues. Keep Telegram and background workers
   disabled for this accuracy benchmark; use only the separate test OpenAI key.
4. Run the existing Responses worker with the same exact reporting bounds and its
   current Sol/Sol test configuration. Retain all prompts, raw responses, source traces,
   estimates and returned usage privately. Production routes/default behavior are unchanged.
5. Compare discovery, verification and stored drafts separately against the sealed
   control. Report missed leads, copied-source inflation, incorrect dates, false
   confirmations, limits and duplicates. When the sample contains no confirmed
   positives, confirmed-incident recall is undefined, never 100%.
6. Any tuning and rerun on this same sample is a regression check, not independent
   evidence of general recall. Do not merge or deploy based on this experiment.

The manual sample is an independently searched reference set, not a complete catalogue
of everything that happened worldwide today. Private artifacts stay under ignored data/.
