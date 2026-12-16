# MCAD operations workspace

The public site and the private `/admin` workspace share the same API.
The public map and list show published records and support combined text,
incident type, country and year filters. The list also includes incidents
without coordinates. The workflow below follows the repository's `main`
branch. Check the [release audit](release-audit.md) for deployment status.

## First sign-in

1. Back up the target database and apply the release's migrations. The
   [production image](../Dockerfile) runs them at startup. For a local
   installation, use `python -m mcad migrate`.
2. Run `python -m mcad create-admin --email name@example.com` in an interactive
   shell on the target service. Enter a unique password of at least 12
   characters at the masked prompts. To recover an account, run
   `python -m mcad reset-password --email name@example.com`. This revokes
   previous sessions.
3. Sign in at `/admin` and open **Team access**. Enter the person's email,
   choose a role and create an invitation. Share the single-use link directly.
   MCAD does not send an invitation email. An administrator can revoke a
   pending invitation. Unused links expire after 72 hours.

| Role | Access |
| --- | --- |
| Reviewer | Overview, review queue, publication decisions, updates and rejections |
| Administrator | Reviewer actions plus published incident editing and history, imports, AI discovery, Telegram status and tests, prompts, and team access |

Site accounts grant access to MCAD only. Manage Railway project membership
and GitHub repository permissions separately. For infrastructure access,
invite operators to the relevant Railway project and check the role's scope.
Use a separate test project for operators who should only manage test resources.

## Review and edit incidents

1. Open **Review queue** and check the proposed fields, reporting dates and
   source passages. Confirm that at least two independent reporting origins
   support the facts to publish. Copies of one report count as one origin.
2. For a new event, edit the proposed fields and approve publication.
   A possible duplicate or update requires a separate-event decision with a
   reason before the reviewer can publish it as a new incident.
3. For an update, choose the existing incident and compare the proposed change
   with the saved record. Select the sources to add, confirm the facts and
   give a reason. New factual claims require independent corroboration.
   A source-only addition can preserve the current text.
4. To reject a draft, choose a reason and enter an explanation. The decision
   stays in the review history. A stale browser cannot approve a rejected draft.

Administrators can use **Published incidents** to search by title, year,
country or reference. Open the record, choose the field to edit, compare the
draft with the saved text and check the supporting sources. Confirm the
two-source check before saving. If another editor saved a change in the
meantime, choose **Compare with latest version**, review the differences and
confirm again. **Edit history** shows the recorded changes and their authors.
An edit to an already published record does not resend a publication alert.

## Telegram delivery and review

The subscriber feed and internal review chat serve different audiences.
Publication alerts go to eligible active subscribers. Recipients who already
received a research alert about the same candidate are excluded when it is
published. The default alert format is a link.

On `main`, the destination of a newly created AI draft depends on review mode.

| Configuration | Destination for a new pending AI draft with a usable source URL |
| --- | --- |
| Internal review enabled | The configured review chat receives the draft, including uncertain or potentially related reports. Subscribers wait for publication. |
| Internal review disabled | Active subscribers can receive a research alert for a supported new event. Uncertain and possibly related reports stay in the web queue. |

To enable internal review, configure the bot token, set
`TELEGRAM_REVIEW_CHAT_ID` to a private chat or internal group ID and set
`TELEGRAM_REVIEWER_IDS` to the comma-separated numeric Telegram user IDs
authorized to moderate there. Add the bot to the chat. Enable background
workers and Telegram polling. Reviewers receive a description and sources.

**Accept** publishes the eligible draft. **Apply update** adds a corroborated
development to the suggested incident when the action is available. If the
evidence or match needs more work, use the web queue. To reject a draft, reply
to the delivered message with `/reject` followed by an explanation.
[Classification corrections](telegram-classification-integration.md) are
optional and require a separate switch.

Under **AI discovery → Telegram notifications**, administrators can inspect
the bot configuration and pending deliveries. **Send Telegram test notification**
sends a real message to `TELEGRAM_CHAT_ID`, which also seeds an initial
subscriber. Confirm the destination before testing. The test makes no AI calls
and publishes no incident.

## Discovery costs and feedback

**AI discovery** shows the monitor state, recent runs, tokens, tool calls and
screened leads. Search priorities guide open-web discovery. Enter the rates
applicable to the configured models and set a daily warning. The warning
flags spend on the dashboard while the configured run and action allowances
limit requests. The estimate per approval divides the estimated cost of priced
runs started that UTC day by the number of approved candidates tied to those
runs. Use provider billing to reconcile charges. [Search configuration](ai-monitor.md)
and [evaluation results](testing.md) explain the limits and measurements.

An editorial rejection saves the report title, source URL, summary, decision
and explanation as a confirmed regression case. With `ENABLE_AI_FEEDBACK=true`,
a project key and background workers, the server batches new rejections into
prompt drafts. Administrators can request a draft and run evaluations in
**Feedback and prompts**. Replay uses saved evidence and moderator notes
without web searches. The model calls can still incur charges. A version
requires all confirmed cases to pass and an administrator to activate it.
Previous versions and the built-in prompt are available for rollback.
`ENABLE_AI_FEEDBACK` and `ENABLE_AI_SEARCH` control separate paid features.

## Optional admin hostname

The same service can host the workspace at an address such as
`admin.example.com`. Add the custom domain to the web service in Railway
and install the DNS records Railway supplies. Set the build variables
`VITE_ADMIN_HOST=admin.example.com` and
`VITE_PUBLIC_ORIGIN=https://mcad.example.com` using the actual hostnames,
then rebuild. The API remains on the same origin as the workspace and sessions
stay host-only. The original `/admin` URL remains available.

## Test environments

Use a sanitized copy or a separate logical database with independent credentials
for workflow tests. The application image migrates its configured database at
startup. A second application pointed at the production database can change
live records and consume pending deliveries. Give the test environment its own
bot and API project credentials when needed. Start with background workers and
both paid AI switches disabled. See [local setup](hosting.md#local-development)
and [isolated checks](ci.md).
