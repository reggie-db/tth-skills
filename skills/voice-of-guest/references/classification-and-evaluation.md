# Classification and evaluation

Read this reference before generating production enrichment SQL or changing the taxonomy.

## Processing stages

1. Select the current, non-deleted source version.
2. Apply deterministic text normalization without changing the guest's meaning.
3. Produce the approved masked analysis text.
4. Reuse a prior result when text hash, taxonomy version, instruction version, and function version match.
5. Run sentiment, topic, severity, and optional extraction functions.
6. Persist raw responses, parsed fields, stable errors, versions, and processing time.
7. Route required cases to review.
8. Publish reviewed and unreviewed fields distinctly.

Do not correct grammar before classification unless evaluation demonstrates that it improves quality without changing meaning. Preserve the original text regardless.

## Function selection

Use `ai_analyze_sentiment` for the supported sentiment labels.

Use `ai_classify` for topics and severity. Supply descriptions for every label. Topics may be multilabel. Severity should be a separate call with a small mutually exclusive label set. Keep the instruction text versioned.

Use `ai_extract` version 2.1 only for structured evidence that downstream workflows need. Enable citations and confidence scores for fields that can trigger review. Do not treat a confidence score as proof that the extracted statement is true.

Use `ai_mask` only on the broader analysis copy. Retain the restricted original according to the approved policy.

## Review routing

Require human review for:

- critical severity or a safety, injury, discrimination, fraud, threat, or legal indicator;
- AI Function error or null output on non-null input;
- labels outside the approved taxonomy;
- contradictory sentiment, rating, topic, or severity combinations selected by policy;
- unsupported language or unreadable content;
- proposed new themes before taxonomy adoption;
- records selected for ongoing quality sampling.

Human review may confirm, correct, or reject AI output. Store the reviewer decision separately from the original result.

Every AI-derived label starts as `review_status = 'AI_DERIVED_UNREVIEWED'` (or the approved equivalent). A reviewer decision changes the status through the review history, never by overwriting the AI result. Treat an unreviewed label as a queue item, not as a fact or a root cause.

## Evaluation set

Build the labeled set from approved real samples when possible. Stratify by source, channel, language, rating band, location type, topic, severity, text length, and time. Deduplicate or group near-duplicates before splitting so equivalent text does not leak into train and test partitions.

When approved real samples are unavailable, generate synthetic records with the bundled script for local evaluation or use `databricks-synthetic-data-gen` for workspace-scale data. Synthetic evaluation tests pipeline behavior and known scenarios; it does not establish production model quality.

Keep a held-out set and report:

- per-topic precision, recall, and F1;
- micro and macro multilabel F1;
- sentiment agreement and confusion matrix;
- severity confusion matrix and critical-event recall;
- function error, null, and review-routing rates;
- metrics by source, channel, language, rating band, and text length;
- cost and throughput per processed record.

Set acceptance thresholds with the taxonomy and operations owners. Report sample counts with every metric and mark sparse slices.

## Drift and reprocessing

Monitor topic mix, sentiment mix, severity mix, function errors, text length, language, source coverage, review disagreement, and new-theme volume. Investigate changes before attributing them to guest behavior because source changes, campaigns, outages, or taxonomy changes can shift the distribution.

Reprocess only when the user approves the taxonomy, instruction, or function-version change and the cost boundary. Preserve the previous result and compare versions before promotion.
