---
name: uk-official-sources
description: Find, verify and preserve UK government publications, underlying tables, historical editions, methods and corrections for a public data audit.
---

# Acquiring UK official statistics

Read the brief. Map each requested period and geography to a named publication or table. Separate reference
period from publication date, financial from calendar years, estimates from outturns and original from revised
figures. Check the acquisition record before downloading. Flag material ambiguities to the Lead.

## Find the publisher

Use the configured Brave search tool with public terms only. Start with the topic, period and geography,
then repeat with the exact series title and terms such as "underlying data", "technical notes", "revisions"
or "correction". Search neighbouring years if the title changed. If search is unavailable, use official
indexes directly. A search snippet is a lead. Verify each item on the publisher's site.
If the publication page builds its links dynamically, use the Playwright skill to inspect it.

- [GOV.UK research and statistics](https://www.gov.uk/search/research-and-statistics) covers departmental
  releases. Follow collection pages to annual editions, attachments and specialist publication services.
  Check update histories. For a live GOV.UK page, insert `/api/content` before its path to inspect the
  [Content API](https://content-api.publishing.service.gov.uk/) metadata and links where supported.
- Search [ONS](https://www.ons.gov.uk/) and its [release calendar](https://www.ons.gov.uk/releasecalendar).
  Follow a bulletin to its datasets, methods and quality information. Check each file's previous versions.
  For the [ONS dataset API](https://developer.ons.gov.uk/), record the dataset ID, edition, version and
  filters. The latest edition may revise older periods. Use the [Open Geography Portal](https://geoportal.statistics.gov.uk/)
  for classifications, boundaries and lookups appropriate to the reference date.
- For devolved statistics check [Scotland](https://www.gov.scot/statistics-and-research/),
  [StatsWales](https://stats.gov.wales/) and [Northern Ireland](https://www.nisra.gov.uk/official-statistics).
  Verify territorial coverage and comparability before combining sources.
- [Data.gov.uk](https://www.data.gov.uk/) can help locate a publisher. For superseded releases search the
  [UK Government Web Archive](https://webarchive.nationalarchives.gov.uk/) by original URL. Check each
  attachment's capture date and destination separately. A captured page can link to a newer or missing file.

## Assemble the evidence

For each period seek the published claim, source tables, field definitions, denominator or boundary files if
applicable, contemporaneous methodology and any correction notices. Mark retrospective series separately.
Record missing originals explicitly when only later versions survive.

Preserve the exact public response bytes in the assigned source directory. Use a fresh temporary path, check
the final URL, HTTP status, file signature and structure, then calculate SHA-256 and byte size before filing.
A successful HTTP response may contain a login page or error. Never execute scripts or macros from
saved evidence. Preserve a workbook or archive intact. Perform any conversions on copies outside the source collection.

Record publisher, title, reference period, geography, edition, release and update dates, landing page, requested
and final download URLs, UTC retrieval time, relative file path, byte count and SHA-256 in the agreed manifest.
Retain failure reasons and any duplicate or superseded relationships. Exclude secrets and private URLs.

Return to the Lead a coverage table by period with paths to claims, data and methods, version caveats, gaps
and the manifest location. Distinguish verified downloads from leads. Leave conclusions about accuracy to
the research teams.
