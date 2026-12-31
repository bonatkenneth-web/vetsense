Read AGENTS.md and everything in docs/. Then do Phase 1 only (local database).

1. Check the versions of python3 and sqlite3.
2. Copy db/vetsense_starter.db to data/vetsense.db and compare it with db/schema.sql.
3. Write seed.py that adds a few PLACEHOLDER sources and 3 PLACEHOLDER lessons, all with status draft.
4. Write search.py that lists and searches only the approved_knowledge view.
5. Write tests proving draft content never appears in search results.
6. Check this gap: content can be marked approved with no review record, and stays
   approved after an edit. Suggest a fix and wait for my yes before changing the schema.

Show me your plan first, before creating or changing any file.
