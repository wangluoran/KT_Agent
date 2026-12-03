# Memory evidence reliability

This change keeps ELM's immutable event ledger as the source of truth and makes the derived state safer to update and correct.

## Event writes and recovery

- Event reads and the full append transaction share a path-level lock. Sequence and hash-head state is reloaded under that lock, so separate `EventStore` instances in the same process cannot append using stale cached heads.
- A successful event append is followed by an incremental belief update. If snapshot update fails, ELM rebuilds the snapshot from the ledger before returning. If recovery also fails, the caller receives an error while the appended event remains auditable.
- `elm/write_failures.jsonl` stores only timestamp, event ID/type, stage and exception class. `GET /api/elm/summary` reports the count and last diagnostic without including the answer payload.
- The ledger remains a single-process file store; multi-process writes still need a database transaction or an operating-system cross-process lock.

## Misconceptions and item versions

- An option letter such as B is never a cross-question misconception. Automatic misconception facts now require the same explicit misconception ID and explanation on at least two distinct, versioned questions.
- New study and tutor answer events include a content fingerprint, review status, selected option ID/text, and an explicitly authored option-to-misconception mapping when available.
- Legacy answer events without an item fingerprint are not guessed or automatically retracted.
- `POST /api/elm/retract-item-evidence` is teacher-only. It finds that student's versioned answer events for an item that differ from the currently quality-approved version, appends immutable `evidence_retract` events, then deterministically rebuilds beliefs, episodes, facts and the graph. Its reason is an allowlisted code, so notes cannot accidentally copy student data into an audit trail. Chain verification still includes the retraction and original event; effective evidence excludes retracted events.
- If a bank question is edited, its prior AI review becomes stale and it returns to candidate status. Once corrected and reviewed, a teacher can request evidence retraction for a student using the corrected item ID.

## Forgetting and consolidation

- Forgetting a fact stores only its opaque fact ID and timestamp in `forget_rules.json`, scrubs the fact text/provenance from the retired record, and prevents consolidation or rebuild from recreating it.
- Forgetting an episode stores its opaque episode ID as a redaction tombstone. Later writes to the same session cannot repopulate its summary, concepts or provenance.
- Consolidation rechecks evidence when a session receives additional events. Fact provenance makes repeat runs idempotent, and only newly observed event IDs increase evidence counts.
- Full rebuild discards event-derived summaries and replays effective events while keeping manual facts and explicit forget rules.

## Retrieval and limitations

Tutor memory lookup now uses only exact known concept labels found in the question; an unmatched free-form sentence is no longer passed through as though it were a concept name. Callers can pass explicit concepts for exact retrieval.

An AI-authored misconception map is evidence attached to a question version; repeated student selections alone do not establish that the student holds the mapped misconception. The current models can still share a blind spot, and the offline evaluation metrics remain the limits reported in [reports/elm/eval_report.md](reports/elm/eval_report.md). Legacy answers cannot be reliably tied to an old question version, so they stay in history until a reviewer takes an explicit action.
