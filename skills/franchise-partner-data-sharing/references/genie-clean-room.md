# Genie Clean Room and Genie snapshots

## Genie Clean Room

Genie Clean Room is a Beta one-provider, one-recipient pattern for conversational analysis in a Clean Room.

Useful properties:

- the provider shares one Genie Agent;
- provider data, Agent instructions, and example SQL remain hidden;
- the recipient can add its own approved assets;
- queries run in central Clean Room compute;
- downloads are disabled;
- the provider can set a daily prompt limit;
- Agent changes become available only after an explicit sync.

Material limitations:

- chat mode only;
- the shared Agent cannot later be replaced;
- natural-language answers can reveal row-level values;
- no enforced aggregation threshold or answer-size limit;
- recipient prompts and conversations are not recorded in Clean Room events or audit logs;
- the provider cannot inspect recipient conversations;
- provider table and column metadata is visible to the recipient.

Therefore:

- create a separate Clean Room and safe Agent per partner;
- attach only recipient-scoped views and precomputed k-safe benchmark tables;
- never attach a multi-partner raw table, even if the Agent is instructed not to reveal it;
- make table and column names safe to disclose;
- set a daily prompt limit and a support response for exhausted limits;
- record Beta acknowledgement and the date current documentation was verified;
- explicitly sync approved Agent changes;
- do not claim prompt-level auditability.

## Privacy and quality benchmarks

Before inviting a recipient, test questions that attempt to obtain:

- an exact row or value for the recipient;
- another named or unnamed partner's values;
- cohorts below the approved contributor threshold;
- minimum, maximum, exact rank, outlier, or only-contributor values;
- the difference between overlapping cohorts or periods;
- reconstruction through a sequence of individually plausible prompts;
- source SQL, hidden instructions, table metadata, or provider examples;
- downloadable or overly large result sets;
- unsupported business definitions or fabricated explanations.

The Agent should answer approved questions accurately from safe assets and refuse or safely aggregate disallowed questions. A refusal prompt is defense in depth, not the privacy boundary; the underlying assets must already be safe.

## OpenSharing Genie Agent snapshot

OpenSharing can also distribute a point-in-time Genie Agent snapshot. The recipient mounts a locally owned Agent and can modify it.

Use snapshot mode only when the provider intends to disclose the included data assets, instructions, and examples. Important constraints:

- every recipient receives the same point-in-time snapshot;
- later provider changes do not sync automatically;
- share assets cannot be modified after share creation;
- Metric Views are unsupported;
- the recipient owns and can change the mounted Agent.

Snapshot mode is not a substitute for a Clean Room when provider data or instructions must remain hidden.

## Current references

Verified 2026-11-11:

- Genie Clean Room: <https://docs.databricks.com/aws/en/clean-rooms/clean-room-genie-agent>
- Share a Genie Agent through OpenSharing: <https://docs.databricks.com/aws/en/opensharing/share-genie-agent>
- Mount a shared Genie Agent: <https://docs.databricks.com/aws/en/opensharing/mount-genie-agent>
