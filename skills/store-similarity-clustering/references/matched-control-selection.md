# Matched-control selection

Read this before choosing control stores for a pilot, test, or remodel evaluation. The goal is a control group that resembles the treated stores before the change, chosen without looking at the outcome.

## Preconditions

- A named treatment, start date, and primary outcome are approved before selection.
- The treated set is fixed. Adding a treated store later requires re-selecting controls and recording a new version.
- The pre-period is defined as complete business dates before the start date, with its length approved.
- Stores that receive any other concurrent change (remodel, relocation, menu change, pricing test, closure) are excluded from both groups or handled as a documented covariate.

## Candidate pool

Start from stores with complete structural features and the required history. Exclude:

- treated stores and stores that could be treated in the same window;
- stores with a remodel, relocation, opening, or closure in the pre-period or the test window;
- stores with missing required history or a blank required feature;
- stores with recent data-quality exceptions, as defined in the pipeline runbook.

Choose a candidate pool size large enough to find good matches. Record it.

## Matching

Two patterns, which can be combined:

1. **Peer matching.** For each treated store, take the top-k Gower peers from the candidate pool using the structural feature contract (see [methods-and-validation.md](methods-and-validation.md)). Keep a control only once, or allow reuse with a documented weight.
2. **Balance-constrained selection.** Choose controls to minimize the imbalance on the balance variables, for example greedy nearest-neighbor matching on the structural features plus pre-period trend, with calipers.

Use the **pre-period** outcome trend as a balance variable, not a selection signal for who looks better. Do not match on the post-period outcome. Do not drop candidate controls because their pre-period sales look inconvenient.

## Balance checks

Compute the balance of each variable between treated and control groups **before the treatment starts**:

- standardized mean difference (SMD) for each numeric variable, and category shares for each categorical variable;
- the pre-period outcome trend, compared over the last several complete weeks or the approved window;
- the share of stores in each format, urbanicity, and tier.

The analytics owner sets the acceptance threshold. An SMD threshold near 0.1 is a common starting point in applied practice, but it is a convention to be confirmed, not a rule this skill enforces.

Report:

- the balance table before and after matching;
- the number of treated stores with an acceptable control and any treated store left without one;
- the excluded candidates and reasons.

## When balance is poor

Do not keep re-running selection until the balance looks good on the outcome. If balance cannot be reached with the available pool:

- restrict the treated scope to stores that have good matches;
- collect more candidate controls;
- switch to a randomized holdout (stores or market-days randomly assigned) if the business can accept it;
- report the pilot as observational and limit the claim.

## Estimating the effect

Matching does not establish causality. A difference-in-differences comparison using the approved pre-period and test window is the usual analysis, and it assumes parallel trends that the pre-period checks only partly support. Report association, uncertainty, and the assumptions. Do not call a matched comparison a causal effect without an experiment or a design the analytics owner has approved.

Do not use control stores selected here for a retrospective claim about another initiative without re-running the balance checks for that initiative.

## Record keeping

Store, for every selection run:

- the treated set, treatment start, pre-period, and test window;
- the feature contract version, the matching method, parameters, and random seed if any;
- each control's assignment, its balance contribution, and whether it was reused;
- the pre-period balance report and the post-period evaluation plan, dated before the outcome is seen.

The selection record is an audit artifact. Keep it with the pilot decision so a later reviewer can reproduce the controls.

## Interpretation for decision makers

Present controls as "stores that looked most like the pilot stores before the pilot", never as "stores that would have performed the same way". State the number of treated stores with weak matches and the size of the remaining imbalance.
