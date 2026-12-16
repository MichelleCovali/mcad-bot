# Telegram subscriber access

The requested scope is to identify the notification bot and let site administrators manage which Telegram user IDs can receive subscriber alerts. Turning the restriction on in production is a separate operator decision.

- Existing subscriptions continue in open mode. Administrators can prepare the list, add or remove personal user IDs, inspect current subscriptions and explicitly save restricted mode. In restricted mode an empty list pauses all subscriber alerts. A stale save must fail.
- Allow only canonical positive Telegram user IDs as decimal strings up to 4503599627370495. A group or channel cannot qualify in restricted mode. The bot shows the caller their own ID with /id in private chat. A user still opts in with /subscribe and can always /unsubscribe. Access never grants reviewer rights.
- Apply policy when subscribing, queueing and sending both supported research alerts and approved publications. Block unsent subscriber alerts on revocation. Keep prior messages, subscription preferences, private editorial review and the explicit test destination separate. A message already submitted to Telegram cannot be recalled.
- An explicit admin check identifies the configured bot and checks for a webhook using read-only Telegram calls. Do not fetch updates, expose secrets, send messages, change polling or start research while managing access.

The Telegram controls have their own administrator-only sidebar page in the existing MCAD visual style. Preserve AI discovery and workbook import, separate bot diagnostics from sending a test, and show the audience before saving. Keep the controls usable with a keyboard and on narrow screens.

For the notification diagnosis, distinguish Telegram accepting messages from the bot being configured. Show aggregate delivery outcomes from the two stored alert queues, independent of the test action. These records do not establish that a recipient read a message.
