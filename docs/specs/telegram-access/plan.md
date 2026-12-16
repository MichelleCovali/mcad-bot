# Implementation plan

Use the existing database-backed worker state keyed by Telegram subscriber policy. Store a revision with the mode and personal IDs. Serialize competing saves and check the revision transactionally. Keep subscriptions separate from access. Limit the list to 500 IDs per installation for a small team and predictable request size. A separate table and pagination can replace this representation for larger audiences.

Apply the same rule in the bot, both notification queues and their delivery paths. Keep editor destinations and administrator-only connection tests separate from subscriber notifications. Move the Telegram settings out of AI discovery into an administrator-only sidebar page using the existing workspace styling and API permissions. Keep the existing link message format. Existing deployments start open until an administrator explicitly enables the list.

Aggregate sent, retry and failed rows from the publication and AI draft queues for administrators. Surface the latest recorded success, and explain an empty history without claiming an outage. Count each destination separately and exclude manual tests.

Use a Telegram reply keyboard for private chat navigation, plus inline controls
bound to each review delivery. Store an expiring pending link request per sender
in worker state, and save validated links in a dedicated table with a versioned
migration and duplicate protection. Keep them out of the public incident tables.
Use existing review permissions and distinguish blocked acceptance callbacks
from real acceptance so that an old card cannot become an unreviewed approval.

Use TELEGRAM_REVIEW_LISTED_USERS to select listed private reviewers independently
of open subscriber access. Snapshot eligible reviewers at enqueue time and store
one private delivery for each. Check the current authorization on every delivery
and callback. Keep the existing event-per-draft and publication suppression keys.

When a previously blocked listed report first gains sufficient sources, queue
a fresh card for its original active reviewers. Bind decisions to the card's
content and reject stale callbacks. Keep the source requirement unchanged.

Require an explicit publishing-rights confirmation on both the settings form
and its API when a new ID would become an editor. An older browser that still
shows only subscriber access must not silently grant editorial permissions.

Concurrent Telegram updates must create the initial offset safely. Claim each
update once, lock the shared offset row and advance it monotonically in the
same transaction as the decision. Test two simultaneous accepts on PostgreSQL.
