# Historical V1 database tests

These tests describe the removed 21-table schema and old numeric Link API. They
are preserved here, including the existing local authentication/digest test
changes, as references rather than assertions about V2. They are not collected.

V2 replacements are in `tests/v2`: ownership and access, ingestion, idempotency,
partial retries, concurrency, link projections and edits, research, retrieval,
channel jobs, Voice DNA, digests, exports, Telegram callback verification and
the migration reset guard. Schema-independent tests remain active in the other
test directories. Run the active suite with `pytest` after applying migrations
to the isolated V2 test database.
