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
