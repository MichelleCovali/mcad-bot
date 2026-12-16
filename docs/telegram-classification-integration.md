# Telegram classification corrections

An authorized reviewer can change the proposed maritime category or incident
method on an eligible AI draft from the internal Telegram review chat. Saving
the correction leaves the report pending. Publication requires a separate
decision and the usual source checks.

## Configuration

The feature defaults to `ENABLE_TELEGRAM_CLASSIFICATION_ACTIONS=false`.
Keep it disabled in production until the client approves the available choices
and a test succeeds with an isolated bot. For that test, use a separate database
with fictional candidates and configure the following server variables.

```dotenv
TELEGRAM_BOT_TOKEN=<test bot token>
TELEGRAM_REVIEW_CHAT_ID=<numeric test review chat ID>
TELEGRAM_REVIEWER_IDS=<comma-separated numeric reviewer IDs>
ENABLE_BACKGROUND_WORKERS=true
ENABLE_TELEGRAM_POLLING=true
ENABLE_TELEGRAM_CLASSIFICATION_ACTIONS=true
ENABLE_FEED_POLLING=false
ENABLE_AI_SEARCH=false
ENABLE_AI_FEEDBACK=false
```

Stop other long-polling processes for the same test bot before testing.
See [Telegram delivery and review](operations.md#telegram-delivery-and-review)
for draft routing.

## Review procedure

1. Open a supported, pending AI draft delivered to the configured review chat.
   Drafts with a suggested incident or a material update are ineligible.
2. Select **Correct classification** and choose a field and replacement value.
3. Compare the previous and proposed values. Within 15 minutes, choose
   **Save correction (no publication)** or **Cancel**.
4. The service writes the new value to `Candidate.proposed_fields` and appends
   an entry to `Candidate.evidence.classificationReviews`. The entry includes
   the reviewer’s Telegram user ID, field, previous value, new value and UTC time.
5. Check the corrected draft. An eligible **Accept** action publishes immediately
   after the source checks. Use the web queue for further edits, or reject the
   report with an explanation.

| Field | Available choices |
| --- | --- |
| Maritime category (`victimType`) | Vessel, Port, Offshore infrastructure, Undersea infrastructure, Other maritime infrastructure |
| Incident method (`method`) | AIS spoofing, GPS spoofing, GPS jamming, Ransomware, Other / undetermined |

The bot updates the inline keyboard on the original review message. Reviewers
in a group share that visible menu. Only the reviewer who initiated a correction
can confirm it. Use the web editor for classifications outside the menu.

## Safeguards and compatibility

Each callback checks the Telegram user, configured chat, delivered message and
delivery ID. The server binds an expiring confirmation code to the reviewer,
candidate, delivery and chat. On save, it checks that the draft is still eligible
and the selected field still has the expected value. Repeated taps cannot
append the same correction twice.

The feature uses the existing `proposed_fields`, `evidence` and `worker_state`
storage. Apply the repository's [versioned migrations](../mcad/migrations/__init__.py)
in order. The [editorial service](../mcad/editorial.py) enforces publication
requirements separately. A classification correction creates no publication
event. On `main`, the prompt-learning workflow uses explained rejections.
Classification edits are recorded in the draft audit trail.

## Automated tests

```sh
python -m pytest -q tests/test_telegram_classification_integration.py
python -m pytest -q tests
```

The integration tests use temporary SQLite databases and synthetic Telegram
callbacks. They cover authorization, confirmation, expiry, stale changes,
duplicate taps and subsequent approval. A live end-to-end bot check remains
a separate step. See [testing and evaluation](testing.md).
