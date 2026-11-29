# Remaining implementation audit

Authoritative evidence must be checked before closing each item.

- Voice DNA: real report 4 repaired; deterministic structural prose; saved classifications stable. UI visual audit still required.
- Digests: exact rolling UTC windows; page publication metadata filter; source text selection; dedup; explicit empty page; reference title/description used for search. 8 targeted checks passed before topic/UI changes; 34 API/UI checks passed afterward. Live daily collection 5 has one date-verified article; weekly returned no verified articles. Re-run live after reference query improvements still required.
- Research: supplied-source URL enforcement, dedup, source list and Markdown, model recorded. 34 API/UI checks passed. Live research 1 succeeded after title fallback: 7 sources, 3356 Markdown chars, zero unsupported URLs, download HTTP 200. Still audit add-links concurrent idempotency and actual content claims.
- Search/Ask: unified scoped bot search now includes plain posts; Ask filters score <0.35 unless lexical full-query match, deduplicates URLs and appends sources. Two new integrity tests passed; 4 handler/Ask and 6 UI/Ask checks passed. Real Ask verified: address-generator question returns 2 grounded sources; Jupiter-volcano question returns 0 and explicit no-match. Broader relevance calibration still required.
- Cards/provenance/priority explanations: source post list added to link detail, sender/original-message link added to post detail, priority/usefulness explanations added. 19 targeted HTTP/security/UI tests pass; rendered visual audit still required.
- Reliability: shared public_get now validates destination DNS/IP and each redirect for metadata fetch and channel scraper; private/reserved addresses, credentials, nonstandard ports rejected. 8 new security cases pass. DNS validation and connection still separated (DNS rebind gap remains); public hostnames may resolve to proxy service addresses in this local environment and be rejected. Recovery includes processing rows without start time; Celery rejects/requeues worker-lost tasks. Need tests for recovery changes, full suite (session 32693), egress pinning, worker health/nonroot and timeout audit.
- Desktop/mobile: full rendered browser audit still required.
- Hostinger: deployment and Telegram domain/auth checks still outstanding; prior user constraint was local-only during refactor. Reconcile scope before publishing.
- New mechanics (collections, saved views, cleanup, export): not implemented/verified as complete.

Never clear live DB. Test environment is compose.v2.yml; stop test API/worker/beat before destructive fixtures. Live is compose.live.yml. No real secrets in reports/logs. Do not restart a container while a generation is running via docker exec in it.

## Server verification 2026-10-28
- Existing Hostinger deployment updated; old DB/code backed up, local DB restored into separate linkcollector_v2; queue Redis DB 2 and bnb_v2_production.
- Public health 200, login 200, anonymous posts 303; production mode, local autologin disabled.
- Server public fetch of Testsigma succeeds (4000 chars), pinned-IP transport operational with real DNS.
- Server bot polling active; local bot and beat stopped.
- Browser tool explicitly reports disabled in Work settings; visual audit and interactive Telegram login remain unverified.
- Pending new edits after deployed build: Redis health check; nonroot Docker user; beat schedule moved to /tmp. Build/test/deploy still required.

- Additional export fix: CSV/MD now accept current q/tag/area and buttons carry URL query. 10 UI/taxonomy tests passed. This edit is local only pending next deployment.
- Nonroot build completed and services recreated (exec session 92331 completed). Verify UID/Redis health via session 91807.

- Recovery/export integrity: 2 tests pass (filtered CSV/MD + isolation, pending/stale/null timestamps queued, active/done excluded). Export deployment running session 62086; inspect before declaring deployed.
- Server nonroot verified uid 10001 for API/worker, Redis/database health ok.

- Export deployment session 62086 completed successfully.
- Database quality screen /quality implemented with scoped missing-tag/empty/error review, retry, and repeated URL source groups. Three quality/export/recovery tests passed. Current server build session 27775 publishes quality screen; verify completion and running source before claiming deployed.

- Browser-local saved views added to Posts/Links (account+scope keys, safe text rendering, allowlisted routes/filter keys, max30). 8 related quality/UI/export checks pass and JS syntax passes. Team-shared persistence and actual rendered interaction remain incomplete; do not count full saved-view mechanism complete. Local only pending deployment.

- Saved views superseded browser-only implementation: users.saved_views and workspaces.saved_views JSONB, GET/POST/DELETE scoped API with row locks and max30, allowlisted navigation and server validation; frontend switched to API. Idempotent script scripts.update_saved_views applied to local live and isolated test DB. Production schema/code NOT updated yet; apply schema script before deploying model changes. Tests session91457.

- Full suite after saved-view schema/API/frontend: 209 passed (2026-10-28). Server pre-saved-view backup created, ALTER script applied successfully, 9 application tables unchanged. Saved-view production build active session87870, log /tmp/bnb-build-saved-views.log. Must verify running code and health after build completes.

- Saved views production build session87870 completed, all services recreated. Need authenticated real API/visual verification.
- Manual collections added using collections.theme=manual with title/description/post_ids, scoped create/edit/list and /collections form selecting saved posts. Digests API/UI exclude manual collections. First access-isolation test passed; recheck test session24854 after API digest exclusion. Local only, not deployed. Collection export and bot entry point still required.

- Manual collections: scoped append endpoint (idempotent, lock, max500), CSV/MD exports include source URLs/tags/nested links; Telegram /collections /collection_create /collection_add with shared service logic. Five collection+handler tests passed. Production build session42427, log /tmp/bnb-build-collections.log; inspect before declaring deployed. Interactive bot collection command + team access test still needed.

- Collection team isolation and bot create/list tests added: 7 targeted checks pass. Full current suite: 213 passed. Server collection route probe session22053; deployment session42427 finishing. Visual and Telegram real human-auth login not yet verified due disabled Browser.

## Explicit user fixes 6 and 9 (2026-10-28)
User accepted items7/8; autonomous broad work paused. Median calculated from saved non-null views (zero included); UI/KPI/API median_views and deterministic insight updated, avg_views retained only for legacy compatibility. Sentence segmentation excludes URLs/email from words, protects common abbreviations/initials/decimals, segments paragraphs/list items/standalone symbol or emoji separator lines. Local reports1-4 recalculated without AI; report4 median4385 (48/50), max sentence average23.5 vs148. Full217 tests passed before final separator case; 17 stylometry tests passed including separator regression afterward. Initial median server deployment succeeded and recomputed4 reports. Final emoji-separator code deployment active session77844, log /tmp/bnb-build-sentence-final.log. Verify completion and report4 server metrics before declaring final deployment done.

- Final server verification for explicit items6/9: report4 median4385, max per-post average sentence length23.5, server health database+queue OK. Final deployment completed and recomputed4 reports. Items7/8 accepted by user. Further broad work remains stopped per audit instruction.

- Explicit channel completion fix: collection status done as soon as scraper finishes; actual total replaces requested limit; API legacy analyzing projected done with independent voice_report_status. History/results available while Voice runs. Recovery queues missing voice reports for completed jobs. Five regression checks pass; broader run session12474. Production existing job7 had186/1000; UPDATE5 completed/analyzing jobs to actual counts. Deployment session75790 log /tmp/bnb-build-completion.log pending verification.

## Item 9: actual sentences, final agreed definition (2026-10-28)
Supersedes paragraph/list splitting above. Sentence boundaries use terminal punctuation (. ! ? …); paragraph breaks, numbered lists and emoji separators alone do not create sentences. Final unpunctuated text counts as one sentence. URLs/email excluded, enumeration markers excluded consistently from post/sentence words, hyphenated compounds count once. Contextual abbreviation protection fixes “руб. Это”; no-space punctuation boundaries supported. Sentence chart remains mean words per sentence within each post; avg_words remains whole-post length. Formula explanation and stored Markdown regenerated without AI. Targeted worker checks25 passed; isolated v2+metric checks90 passed. Local4 reports recomputed; job2 max148 words legitimately retained rather than capped. Server build/recompute session99368 pending final verification.

- Sentence-count deployment completed: production5 saved reports recomputed and verified against fresh calculation, chart arrays and explanatory text. Job2 max148, average whole-post words178.1. Public /health confirms database and queue OK. No source messages altered; no AI regeneration required.

## Item 10: metric help (2026-10-29)
Added curated help to all5 KPI tiles, all13 charts, Dominant template and Rhythm analysis. English metric labels retained; explanations in Russian. Explicit Calculated / AI-assisted / AI estimate sources, actual formulas, denominator definitions, examples and heuristic/emoji limitations. Shared Jinja macro and registry, viewport-clamped responsive popup, hover/focus/touch pinning, Escape/outside/scroll dismissal. Chart headings and fixed plot wrappers retain responsive canvas sizing. API/worker regression set27 passed; DOM interaction checks passed (hover/touch/keyboard/dismissal/viewport). Actual local job2 HTTP renders20 help buttons and13 charts. Browser GUI explicitly disabled in Work settings, so visual audit unavailable. Production deployment session23728 in progress; no DB changes/recomputation.

- Item10 deployed successfully: API healthy, database/queue OK; public JS and CSS match local files byte-for-byte; production Jinja renders20 accessible help definitions. No schema or saved metrics changed.

## Item13: integer persona marker counts (2026-10-29)
Replaced fractional share-of-marker-assignments values with number of posts having each AI-classified marker (one count per post/marker). Dataset Posts with marker; axis Posts with integer ticks; heading Persona markers (posts). Updated help distinguishes post counts from pronoun occurrences and explains multi-label totals. New targeted update script rebuilds only persona chart from saved classifications, preserving all other report data; no AI regeneration.3 targeted tests passed, including duplicated markers and unlabeled posts. Local4 reports updated. Server backup/build/recompute session31084 pending verification.

## Item13 cancelled: preserve percentage persona chart (2026-10-29)
User explicitly accepted fractional percentages and requested previous behavior. Reverted count dataset, integer-axis options, heading and help to original percentage-of-marker-assignments logic. Removed new count update script/test. Local4 saved charts restored to percentages. Integer production deploy had already completed5 charts before stop could reach it; immediately restoring percentage data and rebuilding original source in session53881. Only persona charts touched; no AI calls.

- Percentage rollback deployment53881 completed. Verified running source, help and all5 production reports use original percentage-of-marker-assignments calculations.

## Item17: remove Tested UI (2026-10-29)
User requested removal of Tested entirely from visible link workflow. Removed list column/checkbox, inline editor field, legacy editor field, sort option and UI action; regular edits no longer implicitly overwrite stored is_tested. Nine-column table layout and editor colspan aligned. Saved-view validation no longer offers tested sorting. Legacy JSON/API field retained for compatibility; no DB deletion/migration.12 relevant UI/taxonomy/saved-view tests passed; local Links HTTP confirms no Tested checkbox/header/sort. Production deployment99967 pending verification. Post Link behavior not changed in this request.

- Tested removal deployed successfully; production template checks passed and public health database/queue OK.

## Item18: remove Sources blocks (2026-10-29)
Removed duplicate Sources heading/list on link page, Sources details in reusable link detail fragment and legacy UI source expander. Research report retained. Five existing UI regression tests passed. Production deployment44202 pending verification. Stored provenance unchanged; no DB migration.

- Sources removal deployed and verified in running production templates; public health database/queue OK.

## Item26 — completed (2026-10-29)
Проверка актуальности новостей в дневном дайджесте: выполнено по подтверждению пользователя. Дополнительная проверка и изменения кода в рамках этого подтверждения не выполнялись.

## Item30: scoped channel statistics (2026-10-29)
Shared statistics service now powers bot Stats and /api/stats. Preserves separate saved-post/link totals and adds channel counts, unique external links and publications in rolling7 days by publication timestamp. Repeated parse runs deduplicate channel+message_id, taking latest saved version; channel names casefolded. Ownership/team filter applied to parse jobs. Saved7-day count explicitly labelled by save time; tags explicitly saved-post tags.35 tests passed including channel dedup and owner isolation. Deployment43186 pending verification.

- Item30 deployed and verified against production: kyloai50 unique publications,8 links,5 published in last7 days; nara_loka186/72/1. Other owner sees no channel rows. Public health database/queue OK. Interrupted deployment completed with explicit compose up.

## Ask fix (2026-10-29)
User concrete repro: “Кто ты?” retrieved unrelated person. Added deterministic self-description before any embedding/retrieval/AI for identity/capability questions. Also fixed raw-text availability (without embeddings and when embedding API unavailable), passing original post text, lexical+semantic retrieval, scoped channel publications and sources. Header explicitly Ask. Search/UI8 tests passed; search4 tests including no-AI identity passed. Production final build169 pending verification (session logged in chat). No conversational memory added.

- Ask final deployment90150 completed. Production “Кто ты?” returns BNB Links identity with zero retrieved links; health database/queue OK. Local HTTP /api/ask verified too.

## Item20: manual link creation (2026-10-29)
Reproduced bare-domain input saved as plain text (no link), malformed URLs causing unhelpful failure, and committed post returning HTTP failure when enqueue fails. Links form now trims and validates a single HTTP(S) URL, supplies HTTPS for domains, rejects credentials/malformed input with explanatory422. Post enqueue publishes without retry and failures are logged without undoing saved data; existing minute recovery picks up pending posts.36 tests passed including form, broker outage and API/UI regressions. Production deployment pending final live check. Original user URL still not supplied; do not claim identical original exception reproduced.

- Item20 deployed (session94088). Production handler test with a bare-domain example.com URL returned HTTP200, created one embedded link; live worker completed post9 and link with title and no error. Temporary verification post9 removed after completion; no user records removed. Health database/queue OK. This verifies creation and live processing; original unspecified URL/error remains unreproduced.

## Active goal: finish remaining items EXCEPT14 (2026-10-29)
User authorizes12,15,17,21,23,25,29,31,32 and verification20; do NOT alter design system14. Local changes NOT YET deployed: Post link now stable internal post href independent of render context; Priority aria/title explanation. shared/material_search literal search across saved posts, links and scoped dedup channel publications; /search template plus separate header Search and Ask; bot search shares pool. Compound emoji regex groups ZWJ, flags, skin tone and keycaps; help updated. Digest production path caps daily1/weekly7 and generates source-grounded detailed descriptions from fetched raw_text, explicit missing-source fallback; test mode skips generation. format_digest_text no longer truncates, shared/text_chunks.py splits messages for scheduled and bot menu delivery. Saved-at/Last-saved labels clarified but full last-saved summary+publication dates still TODO.94 v2+stylometry tests passed;9 search/UI checks passed. Need stronger digest tests for real(non-test) branch, grounded output verification and long Telegram chunk tests; emoji further tag-sequence coverage and report recompute; full filter/mobile QA; deployment and actual source/publication date metadata. Browser inventory now native apps available (Dia, Edge), browser control explicitly disabled; native GUI path may be available with computer-use skill. No new production deployment yet for these changes. Goal remains active.

## Goal continuation verification (2026-10-29)
240 full tests passed before final date OOB update; targeted date/link/search/digest7 passed afterward; node polling and tooltip tests passed. Real local weekly generation collection6:1 fetched/date-verified article,694-character description; daily had no fresh date-verified matches (correct empty outcome). Native Dia CUA available: at400% zoom (narrow CSS viewport) actual Search submission returned Posts+Links, Add post form saved local post6 via HTMX and visible status. Channels/history/report navigated and tooltip opened. Mobile tooltip showed too little height at anchor; patched position <=520 to viewport top/maxheight; KPI1-column at520. Layout-only CSS, no design-system/token changes14. Saved date metadata added SourceDocument.published_at from original forwarded date or message.date; unknown old data labelled unknown. Header Last saved timestamp scoped independent of filters; OOB+polling updates added.101 subset tests passed incl dates; subsequent OOB targeted7 passed.
Production main deploy86059 completed,recomputed5 reports; server unified KyloAI search30 results and bot t.me sources verified, composite emoji4 sequence check passed. Followup date build88208 completed. Final mobile build session in chat pending. Need final server health/source/date+post link handler checks and fresh source-based live digest; full mobile account/digest/filter visuals still pending. No goal completion claimed.

## Final audit progress (2026-10-29)
Main/last-date/mobile deployments completed, public health OK and metric-help public JS matches source. All240 Python tests + tooltip/polling JS checks passed before additional filter regression below. Live server daily collection6 generated ONE fetched/date-verified article with2067-character detailed body; independently refetched source4000chars and publication window valid, sampled numeric/topic evidence present. A too-early deploy interrupted weekly validation (exit137); retry after deploy completed yielded weekly collection7 with2 fetched/date-verified articles,847/665-character summaries. No final restart while these generators active.
Native Dia at400%: Posts save test6 done, common search returns posts+links, channels/history/report accessible, tooltip viewport layout readable and scrollable, new close button added and interaction-tested. Weekly digest read to actual final sentence/footer, no truncation. Account/profile inspected. Zoom restored100%. Actual multi-tag UI selected testing+data, returned one matching link. Changing Priority to High preserved View post but revealed tag URLs lost current filters after partial render; fixed render context from same-origin HX-Current-URL and added regression.12 UI/taxonomy/context tests passed. Followup deployment filter-context running (session in chat). Need final full241 test run, server context+latest-source/health verification, native close/filter post-fix and requirement audit before marking complete. Item14 untouched (no token/color/font/design-system work); only functional/responsive changes.

## Final completion audit (2026-10-29)
Full suite241 passed, both JS checks passed. Final filter-context deployment76681 complete. Running production27 file hash matches verified local; runtime audit72344 passed filter-context+Post link+independent dates+channel search+all5 stored emoji metrics+live daily6/weekly7. Public health database/queue OK. Native post-fix Priority returned Normal and retained selected testing+data filter URLs and View post. Mobile/digest flows verified with narrow CSS viewport via native Dia400%; physical phone and new real human Telegram message not tested (explicit limits). Source-based daily6 2067 chars and weekly7 two articles847/665 chars generated on production; date/fact spot-check daily source passed. Report ../deliverables/remaining-fixes-completion-2026-10-29.md records requirement-by-requirement results and limits. No further work required for agreed remaining fixes; design14 excluded. No automation for new daily channel polling introduced (outside date correction scope).


## 2026-10-29 — item 14: design system

Applied original Bots and Bones tokens, fonts and Light/Night themes to shared application components. See DESIGN_SYSTEM.md. Validation: 244 tests passed plus theme/chart/help JavaScript checks. Items 15, 20 and 32 excluded at user request.


## 2026-10-29 — group ingestion acknowledgement

Group handler replies to each newly stored post with its ID and team database context. Duplicate deliveries do not produce repeat acknowledgements. Save precedes acknowledgement. Six Telegram handler integration tests passed, including a new test for team persistence and single reply on redelivery.


## 2026-10-29 — English application interface

Translated database scope labels, login/test UI, Voice DNA disclaimer and all metric-help explanations, legacy UI feedback, Telegram welcome/help/command descriptions, save/access/collection/statistics replies, search and Ask fallback replies, digest period/fallback text and research source heading. Russian input matching and user content retained. Review artifact remains Russian at user request. Existing generated reports are stored content and were not regenerated.


## 2026-10-30 — bot captures only posts containing links

Private/group handlers require extracted URLs before creating posts. Hidden Telegram text_link and media-caption URLs use the existing extractor. Private messages without URLs receive an English explanation; groups skip them silently. Commands and pending Ask/Search bypass the capture filter. Edited messages with newly added URLs can be captured; existing captured posts remain editable if links are removed (no deletion). Website manual text-post creation is unchanged. Nine handler tests passed, including hidden links, no-link filtering, idempotency and edit transitions.


## 2026-10-30 — scheme-less Telegram URLs

Production logs confirmed LinkDocument rejected github.com/nikitaCodeSave/Rich-Studio from Telegram URL entities because the original URL lacked a scheme. documents_for_urls now supplies HTTPS before validation and normalized deduplication for any scheme-less address, preserving existing HTTP(S) schemes and original post text. Private and group save failures send an English retry message instead of remaining silent. 41 storage/API/Telegram tests passed, including exact bare-domain repro and multiple unrelated domains.

## 2026-10-30 — Telegram rich messages

Added structured rich_message extraction for nested text, URL entities and URL buttons. Private and group guards accept rich messages; stored post text is readable and source.rich_message preserves the original structure, including edits. Scheme-less URLs use existing HTTPS normalization and duplicate links collapse. Verified 14 handler tests and 44 bot/API tests, including typed aiogram RichMessage with GitHub text + button and exclusion of media metadata. Live user resend remains necessary to confirm the original Telegram example.
