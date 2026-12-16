# Implementation plan

Use the existing database-backed worker state keyed by Telegram subscriber policy. Store a revision with the mode and personal IDs. Serialize competing saves and check the revision transactionally. Keep subscriptions separate from access. Limit the list to 500 IDs per installation for a small team and predictable request size. A separate table and pagination can replace this representation for larger audiences.

Apply the same rule in the bot, both notification queues and their delivery paths. Keep editor destinations and administrator-only connection tests separate from subscriber notifications. Move the Telegram settings out of AI discovery into an administrator-only sidebar page using the existing workspace styling and API permissions. Keep the existing link message format. Existing deployments start open until an administrator explicitly enables the list.

Aggregate sent, retry and failed rows from the publication and AI draft queues for administrators. Surface the latest recorded success, and explain an empty history without claiming an outage. Count each destination separately and exclude manual tests.
