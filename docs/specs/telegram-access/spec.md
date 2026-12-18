# Telegram subscriber access

The requested scope is to identify the notification bot and let site administrators manage which Telegram user IDs can receive subscriber alerts. Turning the restriction on in production is a separate operator decision.

- Existing subscriptions continue in open mode. Administrators can prepare the list, add or remove personal user IDs, inspect current subscriptions and explicitly save restricted mode. In restricted mode an empty list pauses all subscriber alerts. A stale save must fail.
- Allow only canonical positive Telegram user IDs as decimal strings up to 4503599627370495. A group or channel cannot qualify in restricted mode. The bot shows the caller their own ID with /id in private chat. A user still opts in with /subscribe and can always /unsubscribe. By default access never grants reviewer rights. The explicit listed editor setting below changes this rule.
- Apply policy when subscribing, queueing and sending both supported research alerts and approved publications. Block unsent subscriber alerts on revocation. Keep prior messages, subscription preferences, private editorial review and the explicit test destination separate. A message already submitted to Telegram cannot be recalled.
- An explicit admin check identifies the configured bot and checks for a webhook using read-only Telegram calls. Do not fetch updates, expose secrets, send messages, change polling or start research while managing access.

The Telegram controls have their own administrator-only sidebar page in the existing MCAD visual style. Preserve AI discovery and workbook import, separate bot diagnostics from sending a test, and show the audience before saving. Keep the controls usable with a keyboard and on narrow screens.

For the notification diagnosis, distinguish Telegram accepting messages from the bot being configured. Show aggregate delivery outcomes from the two stored alert queues, independent of the test action. These records do not establish that a recipient read a message.

## Bot menu and missed reports

The requested Telegram keyboard provides access to alerts, latest incident,
map, help and **Send missed events** in English. A private sender can submit a
public article link after choosing that item. Save the link for later review
only. Never open it, run AI, create a candidate, publish or broadcast it.
Support cancellation and preserve existing commands and subscriber choices.

Show **Accept** and **Reject** together on new editorial cards. Accept publishes
an eligible new report through the authenticated existing decision path. For a
draft missing corroboration or requiring a relationship decision, the visible
locked action explains the missing condition and cannot publish. Keep **Apply
update** for eligible updates. Preserve explained rejection and web review.
The screenshot shows a draft with a single source. The two-source requirement
continues to apply. Ordinary subscription does not confer editorial rights.

### Listed editors

The operator requested publishing rights for each ID explicitly added to the
administrative list. Provide a server-enabled listed reviewer mode. When enabled,
send review cards in separate private chats to listed, subscribed people. Verify
membership, subscription, sender and exact delivery again at each decision.
A subscription alone grants no review permissions. Removing an ID must revoke
review actions and future private deliveries. Keep ordinary subscriptions in
open mode. Other subscribers receive publications after review. Make this
distinction visible before administrators change the list. Retain the single
editorial chat option for installations that use it.


### Read-only administration inbox

Administrators can inspect the saved links under **Telegram → Missed event
links**. The authenticated list is paginated, newest first, and exposes only
the link, submission time and row ID. It omits the Telegram sender information.
The UI shows URL text with an explicit copy action, rather than automatically
opening a link or showing a remote preview. This is not a candidate queue:
reading or copying a link does not perform research, send alerts, publish,
or mark the link reviewed. A future status or candidate-promotion workflow
requires a separately agreed scope.
