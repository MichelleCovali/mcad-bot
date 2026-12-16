# Importing the MCAD Excel archive

The importer reads the `Database` and `lists` worksheets in an XLSX workbook.
It preserves the original fields, links and source metadata. It opens the file
read-only and reads stored formula results without executing formulas.

**Accepted historical rows become published incidents.** The import uses
`notify=False`, so it generates no Telegram alerts. Published incident details
include raw workbook fields and provenance. Review the content before importing.
Keep the workbook, reports and local databases in the ignored `data/` directory
or another private location outside the public frontend.

## Run an import

Administrators can upload a workbook of up to 10 MiB under **AI discovery →
Historical workbook import** in `/admin`. The server removes the temporary file
after processing. The database retains the imported content.

To inspect the workbook from the command line, install the
[Python dependencies](hosting.md#local-development) and run this from the
repository root. The dry run writes a report without connecting to a database.

```sh
python -m mcad.import_workbook /path/to/MCAD.xlsx --dry-run --report data/import-preview.json
```

Check the totals and warnings in the report. Before writing records, confirm
the target `DATABASE_URL` in the server environment and back up the target
database. Keep connection credentials out of command arguments.

```sh
python -m mcad migrate
python -m mcad.import_workbook /path/to/MCAD.xlsx --report data/import-report.json
```

A batch commits in one transaction. A database error rolls back the batch.
An identical SHA-256 file digest reuses the previous batch and creates zero
records and zero alerts. A changed workbook updates records with matching
external IDs and preserves records omitted from the new file. On `main`, changes
to existing records are attributed to the importer in revision history.

## Reference workbook

The workbook inspected on 22 October 2026 contained 440 nonblank data rows,
33 named columns, nine trailing blank rows and two blank columns. Every record
had a title, year and reference number. The autofilter ended at row 425, but
the data continued through row 441. The importer reads every nonblank row.

| Check | Result for that workbook |
| --- | ---: |
| Accepted rows | 440 |
| Quarantined rows | 0 |
| Distinct reference numbers | 431 |
| Distinct incident identities | 440 |
| Records with coordinates | 426 |
| Unique coordinate pairs | 365 |
| Records without coordinates | 14 |
| Alerts on initial import or replay | 0 |

Nine reference numbers each occurred on two distinct rows. External IDs combine
the reference number and a SHA-256 digest of the normalized title. Reordering
rows preserves identity. If both fields repeat within one workbook, a digest of
the source values and an occurrence counter distinguish the rows. A title
change can produce a new identity. Reconcile title changes with the previous
record before importing a revised workbook.

## Fields and provenance

The [importer](../mcad/import_workbook.py) defines all 33 expected headers
in `SOURCE_FIELDS`. It validates the headers, maps data to database fields and
extracts individual URLs from `Reference URL`. Related tables store sources,
victim organisations, threat actors and locations. Commas in an organisation
or actor name can be part of the name, so the importer preserves compound names.

- `raw_fields` retains original headers, whitespace and source values, including
  distinctions between null, an empty string and spaces.
- `_cells` records cell addresses, Excel types and formats, formula text, cached
  results and hyperlinks. `_source` records the file digest, sheet and row.
- `_country_relations` links countries to their role and the relevant code in
  `lists`. Aliases such as `USA`, `UK` and `UAE` and spellings such as
  `Ukarine`, `Vietman` and `Libanon` resolve to catalogue entries. The original
  strings survive. Unresolved regions or place names such as `Asia Region`
  and `Geoje-si` remain available for review without an inferred country code.
- `ImportBatch` metadata preserves nonblank `lists` rows, source tables, data
  validation rules, named ranges and catalogues. The reference workbook had
  249 ISO codes, three impact areas, 13 methods and nine victim types. The
  uncoded `Other` entry and the catalogue attribution row remain source data.
  Additional and compound categories are retained.

## Geography and dates

The original coordinates may identify a port, city, capital, region or approximate
position. In 152 records the location text matched the country name. A valid
pair receives `location_precision=source_provided`, which records where the
coordinates came from and leaves their accuracy unspecified. Shared coordinates
do not combine incidents.

One pair used whitespace instead of a comma. The parser handled it locally.
The importer preserves the latitude/longitude order and makes no geocoding
requests. Invalid or missing coordinates stay in the raw fields. The record
remains searchable in the list without a marker. Of the 14 unmapped rows, one
listed several cities, eight supplied only a country and five supplied neither
a country nor a location.

The importer stores the year, month and end year separately. In the reference
file, 63 records lacked a month and 13 spanned multiple years. The file supplied
no exact days. The importer leaves `date_start` null and represents available
precision in `date_text` and `date_precision`. It never derives a day from the
reference number. One reference year conflicted with the `Year` column. The
explicit column took precedence and the report recorded a warning.

## Verify the result

Check that `source_rows = accepted_rows + quarantined_rows` and that the mapped
and unmapped totals add up to the accepted count. A missing title places the
row in quarantine with a reason. The batch retains the original `ImportRow`
without an incident ID. The write report also includes the batch ID, warnings,
the number of new records and the notification count.

```sh
python -m pytest -q tests/test_import_workbook.py
MCAD_TEST_WORKBOOK=/path/to/MCAD.xlsx python -m pytest -q tests/test_import_workbook.py
```

The first command runs isolated parser, transaction, quarantine and replay tests.
The second adds checks against the private reference file, including the 440-row
count, file integrity and repeat import into temporary SQLite. CI uses synthetic
fixtures and requires no private workbook.
