# Supabase key migration — 2026-12-30

## Verified live

- GitHub Actions `SUPABASE_SECRET_KEY` is already `sb_secret_…`. Read-only checks of `telegram_api_cache`, `analytics_snapshots`, and `telegram_jobs` returned HTTP 200. No table data or key values were printed. Run: https://github.com/Ekaterina11098/scheduled-worker/actions/runs/52687763784
- All 31 deployed Edge Functions were inspected. The initial pass migrated `ozon-analytics-daily` to version 9. A follow-up external-connection audit found three additional legacy-first selections in `label-catalog`, `content-photo-clock`, and `content-photo-google-auth`; those were corrected and deployed as versions 5, 3 and 4.
- The authenticated, read-only Ozon probe returned `key_type=new_secret`, `read_http=200`. It does not claim a collection lease, call Ozon, or write report data. Caller authentication remains unchanged.
- Existing database schedules use their own bridge tokens from Vault. Their schedules and authentication have not been changed.
- Current private VESCHI_AI database clients already handle the modern server key. No source pins were changed.

## Compatibility changes

Server REST requests retain `apikey`. A modern `sb_secret_…` key is no longer sent as a JWT in `Authorization`. The legacy Bearer path remains available for rollback. Changes cover report scheduling/execution and old manual utilities, without executing those utilities. User JWTs and credentials for WB, MoySklad, GitHub and other services are unchanged.

Ozon source and offline authentication tests are in `supabase/functions/ozon-analytics-daily/`. To test: `node supabase/functions/ozon-analytics-daily/test-auth.mjs`.

## Checks and boundaries

- 41 OOO report tests and 20 China cloud tests passed offline.
- Changed Python bodies were parsed and compared to their originals with only the key header transformation excluded; business logic was unchanged. Each transformed header was evaluated with both modern and legacy fake keys.
- No report replays, Telegram sends, paid model calls, marketplace writes or old one-off workflow runs were requested for this migration. Publish with `[skip actions]` to prevent historical push-triggered jobs from running merely because their workflow files were edited. Normal schedules remain unchanged.
- The initial read-only canary used a nonexistent table name and failed with 404 after two successful reads. It was corrected to `telegram_jobs`; the second run passed. This was a probe error, not a production database outage.
- After the external audit and explicit owner confirmation, legacy anon/service_role API keys were disabled. The UI now offers Re-enable JWT-based API keys. Supabase specifies that this disables their use in the apikey header; they remain valid as JWTs. Signing keys and user sessions were not rotated. Source fallbacks and retired 404/410 functions remain.
- Previous Ozon collection timeouts observed on December 29 predate this deployment. This change verifies database authentication, not Ozon source availability or missing paid analytics metrics.

Follow-up external audit: Google Apps Script uses Google identity tokens, and the published Streamlit app was verified with a modern-key HTTP 200 read. The owner subsequently explicitly confirmed deactivation; legacy API keys are now disabled. Post-disable tests passed for the desktop client, report/job tables, label device, Ozon readers and stock journal validate_only, the Ozon analytics probe, published Streamlit reads and the ChatGPT OAuth connection. See the private VESCHI_AI external audit for details.

Post-disable GitHub Actions verification: SUCCESS, https://github.com/Ekaterina11098/scheduled-worker/actions/runs/52692850913. No marketplace mutations, Telegram sends or report replays were used for verification.
