# Backup fingerprint observation

Enabled only for the regular review approval and approved-publication backup paths via `REVIEW_BACKUP_OBSERVE_INDEX=1`.

Full encrypted snapshots, their envelope format, schedules and retention remain unchanged. The index never skips a snapshot, deletes a backup, changes a queue or authorizes a publication.

Each completed encrypted snapshot has an optional adjacent `*.aes.index.json`. The index is overwritten atomically for the current snapshot and contains only technical hashes and run metadata. A failure is reported as a sanitized warning and cannot prevent the full backup from being written.

Each workflow also uploads this same tiny sidecar separately as `backup-observation-index-approval` or `backup-observation-index-token_N`. Later audits can download these small index artifacts without downloading full encrypted snapshots. Index upload failures are advisory and cannot prevent the original full artifact upload.

`data_sha256` hashes the validated six-table manifest with a versioned domain. The producer's stable row ordering is retained. The snapshot point and code commit are excluded. All captured table columns, including row timestamps and deletions, remain significant. A distinct snapshot format also has a distinct identity.

`plaintext_sha256` retains the existing complete JSON identity. `encrypted_file_sha256` binds the index to the exact uploaded encrypted file; collectors must reject stale or mismatched sidecars. No table payloads, per-row hashes or business counts are exposed by the index.

The workflow acceptance step independently checks the encrypted file hash. It is advisory so an index failure cannot block delivery. Both the index and encrypted snapshot must be present for an observation to be usable. Zero available snapshots is reported as zero, never as a verified observation.

This index is unauthenticated observation metadata, not sufficient evidence for deletion. Before future deduplication, verify candidate payload identity and a usable independent recovery copy. Before any delta-only strategy, prove complete restoration, including row removals. Historical snapshots have no retroactive data index and are not changed by this deployment.

Tests: `python -m unittest test_backup_observation_index test_persistent_backup`.
