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

## 25 November 2026, local comparison

The comparison covered 00:00–12:54 Europe/Amsterdam time (24 November 23:00 UTC
through 25 November 11:54 UTC). An independent multilingual search was sealed before
either live run. It identified the Red Sea Marine Services allegation and found no
in-window incident with two independent origins. The test used two fresh SQLite
copies of the same 440-record historical workbook and the test key. Both runs used
GPT-6.1 Sol for discovery and verification. No incident name or URL from the control
was in the first prompts. The worker ran once at each allowance, with Telegram and
the scheduler disabled.

The 30-action run used 25 completed web actions and 18 search requests reported by
the provider. Discovery saturated both five-action passes and missed the reference
lead. It saved the ADN Energía allegation as one pending draft with zero qualifying
independent origins. The run preserved the operator and maritime connection and left
the actual event date, affected systems and site unknown. The extra location request
spent an estimated $0.113452 and returned no point. Estimated API cost for the run
was $0.734636. It deferred a proposed Santos recovery update. The public authority
statement was already republished on 24 November, before the selected window.

The 60-action run used 33 completed web actions and 21 provider-reported search
requests. Both ten-action discovery passes reached their cap. The primary pass
identified Red Sea Marine Services and the gap pass identified ADN Energía. The
worker saved the former with zero qualifying independent origins. It deferred
the latter after its verifier cited the company homepage outside the source trace.
The location check cost an estimated $0.080375 and found no qualifying point.
The full run cost an estimated $0.789218. Each isolated database retained its
440 published incidents and had zero publication outbox events.

The comparison found a discovery miss at 30 actions and a validation failure at
60. Neither run verified an incident with two independent origins in the window.
With no confirmed positive in the manual sample, confirmed-incident recall is
undefined. Doubling the allowance produced one extra valid in-window discovery
lead, but no extra stored draft in this comparison. Inspect the original publication
time of recovery updates and prioritize source checks ahead of optional location
research for unconfirmed claims. Costs are calculated from returned usage and
configured standard rates rather than billing records.

Follow-up source checks found corroboration of the *existence of the ADN Energía
claim* and the link to a port operator's historical concession records. They found
no independent confirmation of the underlying attack. Both the manual and worker
results must be read as samples. The manual control omitted this second allegation.

Sources: [Red Sea Marine Services allegation](https://skylancesecurity.com/briefings/ae-2026-11-25-red-sea-marine-services-gentlemen-claim),
[ADN Energía allegation timestamp](https://pulse.kalir.io/en/brief/ransomware-spacebears-publica-a-la-energetica-b46892b4),
[Port of Altamira records](https://puertoaltamira.com.mx/upl/sec/Informe_Consolidado_Ver_Publica.pdf),
[Santos recovery notice](https://www.sindaport.com.br/noticia-interna.php?id=30632),
[Santos notice timestamp](https://www.sindaport.com.br/noticias.php).

## 1 December 2026, 60-action default

The first window covered 1 December 00:00–13:20 CET. The independently sealed sample
found no qualifying new incidents, material developments or clearly in-scope claims.
It found earlier port and operator reports that December 1 publications recirculated.

A second sealed discovery check covered 25 November 13:00 to 1 December 00:00 CET.
It contained the Rotterdam employee data incident reported by the port on November 30,
the Livorno cyber incident from November 22 disclosed publicly on November 26, and the
November 26 coastguard observations of GNSS interference near Åland. The two port
reports had a known operator origin. The broader Åland disturbance had separate
observations, with a specific vessel origin and the reported effects on the coastguard's
equipment still lacking independent corroboration. These cases measure whether the
worker finds and preserves known reports, including reports that require human review.

A diagnostic using 30 November alone reused the Rotterdam case from the sealed
comparison. This checks how a single-day window affects retrieval of a known omission.
It is a targeted diagnostic following the discovery miss, so it is excluded from the
held-out score.

All runs used the saved default from a fresh database and the same 440 historical
workbook records. The initial prompts contained only the respective time bounds and
the worker's normal research and archive context. Neither case list supplied names or
sources to the worker. The separate test key used GPT-6.1 Sol for both phases to match
the earlier benchmark. Test runs left the schedule and Telegram delivery paused.

Reference sources [Rotterdam port notice](https://www.portofrotterdam.com/en/news-and-press-releases/port-rotterdam-authority-investigates-cyber-incident),
[Livorno statement reported by Il Tirreno](https://www.iltirreno.it/livorno/cronaca/2026/11/26/news/livorno-attacco-hacker-ai-sistemi-di-gestione-del-porto-attivate-subito-le-misure-precauzionali-1.100947490),
[Åland coastguard interview](https://alandsradio.ax/nyheter/sjobevakningen-markte-av-gps-storningarna-runt-aland-koppling-till-forsvarsovning-utesluten)
and [independent regional reporting](https://yle.fi/a/7-10109466).

1 December result: 35 completed web actions, 29 search requests reported by the provider
and an estimated $1.020961. The worker saved one pending claim about [HEB Construction](https://pulse.kalir.io/en/brief/ransomware-takahashi-publica-a-la-constructora-7ef90c35),
which the sealed manual sample missed. The company's [port and marine projects](https://www.heb.co.nz/what-we-do/ports-marine/)
establish scope. Independent confirmation of the underlying attack was not available.
The verifier deferred a law-firm claim when a citation was absent from its tool trace.
The location stage also rejected an unsourced point. There were zero new confirmed
incidents.

Multi-day result: both discovery passes completed all ten allocated actions. They surfaced
Livorno among three reference cases, while the other two were absent from both outputs.
The passes returned six grounded leads, including the Livorno case. The five selected
leads were sent to verification. The provider request ended after 180.04 seconds,
consistent with the configured read timeout, and no verification usage or draft was
returned. All six discoveries remained in the queue. The two successful discovery
responses cost an estimated $0.520032. Total cost for this attempt is unknown.

The failed run originally reported only one deferred lead although the queue held six.
Replaying the captured discovery responses with a simulated timeout returned the explicit
timeout message and counted all six retained leads. The replay made no API requests.

30 November diagnostic: the same allowance found Rotterdam, which the multi-day
search had missed. The verifier opened the port's Dutch announcement but cited its
English version, which was absent from the verification trace. The worker retained the
case for retry. It saved the UOVO Art and Burns White allegations for review, both with
zero qualifying independent incident-reporting origins. The run used 37 completed web
actions and 28 provider-reported search requests for an estimated $0.989415.

The three live runs had an estimated $2.530408 in returned usage, excluding any cost
of the failed verification request. Each used a fresh database and the same feature
code. Each finished with the same 440 published records and zero publication outbox
events. No report met the two-independent-origin publication requirement. A single
multi-day run recovered one of the three preselected cases at discovery and timed
out during verification. The subsequent day-only diagnostic retrieved Rotterdam and
exposed a separate citation-validation failure.

## 7 December 2026, timeout isolation

The local integration check used synthetic provider jobs and two test subscribers.
One group stalled, another saved its draft before the first group's deadline, and
the stalled leads remained queued. A transient status read reused the same response
ID. The successful group's estimated usage remained visible after timeout. A
one-origin result produced no subscriber deliveries, and a two-origin result
queued both fixture subscribers. Pausing prevented further research and retained
unfinished leads.

The worker also replayed the captured 1 December discovery and verification
responses through a simulated background status read against a fresh copy of the
440-incident workbook. It saved the HEB Construction allegation for review and
retained one lead for later verification. The archive stayed at 440 incidents and
subscriber deliveries stayed at zero. This exercises the response and persistence
path with real captured tool output. Provider background execution and live discovery
recall still need an independent bounded run.
