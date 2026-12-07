# Late, edited, and reopened checks

POS data changes after it is first written. A check can be sent open and closed later. A line can be voided after the check is paid. A closed check can be reopened for a correction. A message can arrive a day late. The canonical model keeps current state and history separately so both are correct.

## Two tables, two jobs

- **`check` (and child tables):** current state, one row per key. Changed by AUTO CDC using a sequence key. A later revision replaces an earlier one, and an out-of-order earlier revision is ignored.
- **`pos_event`:** append-only history. Each void, refund, edit, reopen, close, and tender adjustment is one immutable row keyed by `source_event_id`. Replays are deduplicated on that key.

Do not reconstruct history from the current-state table, and do not use `pos_event` as the only current view.

## Sequence keys

The sequence decides which version of a check wins. Use the first option the source supports:

1. `check.source_revision`: a source-supplied, monotonic revision per check. Preferred.
2. `check.event_ts_utc`: the source last-update time in UTC. Use only when the source guarantees that timestamps reflect update order and resolution is adequate.
3. `append_only`: no sequence. Only valid when the source never revises a check. The validator rejects any AUTO CDC mode with this policy.

Never use file modification time, arrival time, or the pipeline's run time as the business sequence. The contract must name the sequence source and say where it comes from.

Add a tie-breaker when the sequence is not unique. For example, `sequence_by` can be a struct of `source_revision` and then `event_ts_utc`. The docs say the first field orders first and later fields break ties. A `NULL` in the sequence column is not supported, so filter or repair those rows before the flow.

## AUTO CDC configuration

[AUTO CDC](https://docs.databricks.com/aws/en/dlt/cdc) is the current API (it replaces `APPLY CHANGES`, which is still available but not recommended). Its key parameters:

- `keys`: the canonical key, for example `check_id`;
- `sequence_by`: the sequence described above;
- `stored_as_scd_type`: `1` keeps current state only; `2` keeps history rows. Choose SCD2 only when the contract states that history is required;
- `apply_as_deletes`: an expression that marks a source delete;
- `except_column_list`: control columns (operation, sequence helper columns) excluded from the target.

Read the [expectations](https://docs.databricks.com/aws/en/dlt/expectations) page before adding quality rules to these flows. Expectations cannot call Python functions or reference other tables, and they are not supported on `AUTO CDC FROM SNAPSHOT` flows.

## Full-snapshot revisions and removed lines

Some sources re-send the whole check on each revision. A line that disappears from revision 4 must become a line-level delete in the canonical model. Two ways to do that:

- the source sends an explicit delete or void marker per line (preferred; map it to `is_voided` or to `apply_as_deletes`);
- the pipeline compares each revision's line set with the previous revision and emits deletes for missing lines. Write that comparison as a reviewed transform. Test it with a line that disappears and one that reappears.

Do not leave removed lines in current state silently.

## Late arrival and business date

A late message for an earlier business date keeps its original key, because `business_date` is part of the natural key. It updates the existing row through AUTO CDC if the sequence is newer, and it is ignored if the sequence is older. Confirm the source's business-date behavior before enabling the flow.

If a source moves a check across a cutover, the same source check number can arrive with a different `business_date`. That creates a second natural key. Decide and document one of these:

- link the two by the source check reference and mark the first as superseded;
- treat the new business date as a new check (`reopen_policy: linked_new_check`).

Do not merge them silently.

## Reopened checks

`reopen_policy` states the behavior:

- `same_check_new_revision`: a reopen is a new revision of the same check. The current-state row changes from closed to open. A `reopen` event goes to `pos_event`.
- `linked_new_check`: a reopen creates a new check that references the original through `original_check_id`.
- `not_supported`: the source never reopens. Any reopen message goes to quarantine.

## Idempotency and replay

- Deduplicate `pos_event` on `source_event_id` before appending.
- A replay of an identical revision is a no-op under AUTO CDC.
- A replay after a mapping change is a reprocessing. It needs an explicit approved plan, and the old and new contract versions must both be recorded.

## Checks to run before enabling a schedule

- An out-of-order pair: revision 6 arrives before revision 5. The final state reflects revision 6.
- A duplicate delivery of revision 6 leaves the state unchanged.
- A void arrives after close. The check becomes `voided` (or the line becomes voided), and the `pos_event` row is added.
- A reopen followed by a close. Both events exist, and current state matches the last revision.
- A late message for an earlier business date updates the correct row.
- A removed line in a full-snapshot revision is deleted from current state.
- Row counts reconcile: source revisions received, events appended, current checks, and quarantined messages.
