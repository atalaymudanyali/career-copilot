# Which CV pieces are relevant to a job ad?

Written before any search was run. An AI (Claude) wrote the made-up CVs, the job ads and the
answer key in `jobs_*.json`.

**Relevant:** the piece shows the candidate already did something the ad asks for, even if it uses
other words ("Moved updates to Kafka" for "design event pipelines").

**Not relevant:**
- It only shares a general theme or one tool name with the ad.
- It would need guessing ("taught children, so probably good with customers").
- It is the skills list. That piece fits nearly every ad, so it is never in the key. It can still
  take up a place in the search results, as in real use.

A job context line ("Payment company for small shops") is relevant only when the ad asks for
experience in that field.
