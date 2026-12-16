# MCAD roadmap

## Verified baseline

The [16 December release audit](release-audit.md) compares the GitHub and Railway revisions observed that day. The reviewed main branch includes RSS recovery, version-checked incident edits, searchable published records and attributed revision history. The [testing report](testing.md) separates verified application behavior from live discovery performance.

## Next milestones

| Priority | Work | Evidence of completion |
| --- | --- | --- |
| 1. Restore deployment from main | Verify the source and GitHub App access before enabling deployment on push. | The active revision matches the approved commit. A subsequent approved push creates its own deployment and passes readiness checks. |
| 2. Integrate discovery reliability changes | Reconcile the draft PR with the redesigned dashboard. Check migration order before integrating the queue that preserves work across restarts. | Upgrade both database histories, interrupt a real worker process, recover accepted requests and account for every signal, draft, delivery and usage entry. Run the combined checks on the final merge candidate. |
| 3. Measure search quality and cost | Compare 15, 30 and 60 actions on the same previously unseen periods, then test schedule frequency separately. | Record which reference events were discovered, verified, missed or deferred. Report cost per supported incident where the denominator is positive, plus unknown costs, false confirmations and duplicate alerts. |
| 4. Validate feedback and operations | Compare prompt versions on held-out feedback cases and observe scheduled operation in an authorized test environment. | Verify explicit activation, pause, rollback, access controls, queue age, failed-run visibility, spending warnings and the intended Telegram recipients. |

## Decisions still open

- Agree on the evaluation sample, acceptable error rates and a spending threshold with the project owner. The historical trials are too small to set an accuracy target.
- Decide whether subscribers should receive a separate notification for material updates and how to suppress repeats. Reviewed updates currently preserve the original event without a new-incident alert.
- Confirm the scope of historical backfills, restoration from revisions and editing of fields beyond the seven text fields in the current review workflow.

The [review checklist](specs/incident-review/tasks.md) and [research log](specs/discovery-coverage/tasks.md) contain dated implementation evidence. Entries describe the version tested at the time.
