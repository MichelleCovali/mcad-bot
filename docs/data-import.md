# MCAD Excel import

The import preserves original fields, references and data provenance. The source XLSX is read locally without modification; formulas are not executed. The workbook, reports and database must not be committed to Git or placed in `frontend/public`. Use the ignored `data/` directory.

After installing the Python dependencies and configuring `DATABASE_URL`, create the schema and run the import from the project root:

```sh
python -m mcad migrate
python -m mcad.import_workbook /path/to/MCAD.xlsx --report data/import-report.json
```

Add `--dry-run` to validate without connecting to the database. The database address comes from server configuration, not command-line arguments; do not save the connection password in documentation. Historical import always uses `notify=False`: the existing 440 records do not generate Telegram notifications.

## Contents of the validated source

In the version examined on 2026-10-22, the `Database` sheet contains **440 non-empty records**, 33 named fields, nine trailing empty rows and two empty columns. Every record has a title, year and reference number. The source autofilter ends at row 425, but records continue through row 441; the importer reads all non-empty rows regardless of filters.

There are 431 distinct reference numbers: nine numbers are used for two different records. They are not merged. The external identifier is derived from the reference number and the SHA-256 hash of the normalized title; changing row order does not change it. If identical reference numbers and titles appear, a fingerprint of the original values and a sequence number for exact repeats are added. Changing the title itself requires manual matching to the old record: the importer does not guess whether a correction belongs to an earlier incident.

Reimporting a file with the same SHA-256 returns the existing import batch, creates zero records and zero notifications. A different file with the same external identifiers updates the corresponding records. The entire batch is written in one transaction; a database error rolls back the whole batch.

## Fields and relationships

All 33 fields are available as normalized database fields. `Reference URL` is parsed into individual links; `Victim identity`, `Threat Actor` and location are linked through child tables. Composite organization and actor names are not automatically split on commas, which may be part of a name.

`raw_fields` retains the original headers, including spaces, and original values. `_cells` contains cell addresses, Excel types and formats, formula text, cached formula values and ordinary hyperlinks. Differences between `null`, an empty string and whitespace are preserved. `_source` contains SHA-256, source sheet and row; `_country_relations` associates each country with its role and code from the `lists` sheet.

`ImportBatch` metadata preserves all non-empty `lists` rows, source table and validation definitions, named ranges and catalogs. The source contains 249 ISO codes, a separate `Other` value without a code, and a row linking to the catalog's provenance; the last two are preserved as source data and are not converted into countries. The catalogs contain three impact areas, 13 methods and nine victim types. Their values do not restrict import: new and composite categories are retained.

`USA`, `UK`, `UAE` and known name variants are matched to catalog codes. Obvious spelling variants `Ukarine`, `Vietman`, `Libanon` are also normalized, while original spelling remains in `raw_fields`. Unknown values and regions do not receive invented country codes. For example, `Asia Region` and `Geoje-si` remain unresolved values for review.

## Geography and dates

**426 records** have source coordinates; **14** have no map point. One original coordinate pair is separated by spaces rather than a comma; it is parsed without geocoding. Of the 14 records without coordinates, one describes multiple cities, eight contain only a country and five contain neither a country nor a location.

Source points may represent a port, city, capital, region or approximate position. In 152 rows, the location text matches the country name. They are marked `location_precision=source_provided`; this does not confirm the exact attack location. The importer does not request external geocoding, substitute country centers, or swap latitude and longitude. Invalid or missing coordinates are preserved in original fields, and the record stays in the database and list without a marker. The 426 records use 365 distinct numeric points; matching coordinates are not grounds for merging incidents.

Year is stored separately from month and ending year. For 63 records the month is unknown; 13 span multiple years. The source does not specify exact days, so `date_start` remains `null`, and `date_text` and `date_precision` reflect a month, year or range. The last digits of the reference number are not treated as a day. In one case the year in the reference number differs from the `Year` column; the explicit column is used and the discrepancy appears in the report.

## Completeness checks

The report shows counts of source, accepted, quarantined, mapped and unmapped rows, warnings and the batch ID. Each non-empty row must correspond to an incident or a retained source row with a reason for review. A row without a required title is quarantined and retained in `ImportRow`, not discarded. For the source examined: 440 accepted rows, zero quarantined, 426 mapped, 14 unmapped.

Parser, atomicity, quarantine and silent reimport checks:

```sh
python -m pytest tests/test_import_workbook.py
MCAD_TEST_WORKBOOK=/path/to/MCAD.xlsx python -m pytest tests/test_import_workbook.py
```

The first command runs standalone checks; the second additionally checks the actual private source, all 440 records, preservation of the file and reimport into a temporary SQLite database. The source file is not required or published in CI.
