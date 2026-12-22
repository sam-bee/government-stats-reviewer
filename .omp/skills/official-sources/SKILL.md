---
name: official-sources
description: Find, verify and preserve government publications, underlying tables, historical editions, methods and corrections for a public data audit.
---

# Acquiring official statistics

Read the brief. Map each requested period and geography to a named publication or table. Separate reference
period from publication date, financial from calendar years, estimates from outturns and original from revised
figures. Check the acquisition record before downloading. Flag material ambiguities to the Lead.

## Find the publisher

When searching, start with the topic, period and geography, then repeat with the exact series title and
the publisher's terms for underlying data, technical notes, revisions and corrections. Search neighbouring
years if the title changed. Verify each item on the publisher's site.
If the publication page builds its links dynamically, use the Playwright skill to inspect it.

- Follow collection pages to annual editions, attachments and specialist publication services.
  Check update histories and API metadata where available.
- Search the publisher's site and release calendar.
  Follow a bulletin to its datasets, methods and quality information. Check each file's previous versions.
  For dataset APIs, record the dataset ID, edition, version and filters. The latest edition may revise older periods.
- Use classifications, boundaries and lookups appropriate to the reference date.
  Verify territorial coverage and comparability before combining sources.
- For superseded releases search web archives by original URL. Check each
  attachment's capture date and destination separately. A captured page can link to a newer or missing file.

## Assemble the evidence

For each period seek the published claim, source tables, field definitions, denominator or boundary files if
applicable, contemporaneous methodology and any correction notices. Mark retrospective series separately.
Record missing originals explicitly when only later versions survive.

Use fetch_official to preserve originals. Check the final URL and inspect the content. A successful
response may contain a login page or error. Never execute scripts or macros from saved evidence.
Perform conversions on copies outside the source collection.

Record publisher, title, reference period, geography, edition, release and update dates and landing page.
Link each entry to the automatic download receipt.
Retain failure reasons and any duplicate or superseded relationships. Exclude secrets and private URLs.

Return to the Lead a coverage table by period with paths to claims, data and methods, version caveats, gaps
and the manifest location. Distinguish verified downloads from leads. Leave conclusions about accuracy to
the research teams.
