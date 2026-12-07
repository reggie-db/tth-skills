# Weather rules and OSHA guidance

Use this reference to build and maintain the store-action rules matrix. Every threshold in the matrix must trace to an official source recorded in the rule. This skill does not set thresholds from memory, from a vendor default, or from a generic "hot day" rule.

## What the matrix does

The matrix maps an observed or forecast condition to recommended actions for a named human. It is decision support for store and operations managers. It does not:

- close a store, pause sales, or change operating hours;
- discipline or schedule staff;
- replace a local emergency plan, employer heat illness prevention program, or an official NWS product;
- certify compliance with OSHA or any state rule.

Every rule carries `human_review_required: true` and `auto_close_allowed: false`. The validator rejects any action that closes, disciplines, terminates, suspends, or automates.

## Heat index bands

Source: the NWS heat index categories, published on the NWS heat tools material and the heat index chart page. The categories are:

| Category | Heat index (F) | General risk, as published |
|---|---|---|
| Caution | 80 to 90 | Fatigue possible with prolonged exposure or physical activity |
| Extreme Caution | 90 to 103 | Heat cramps, heat exhaustion, or heat stroke possible |
| Danger | 103 to 124 | Heat cramps or heat exhaustion likely; heat stroke possible |
| Extreme Danger | 125 or higher | Heat stroke highly likely |

Bands in the matrix are half-open: `min_inclusive` is included and `max_exclusive` is excluded. The integer categories therefore map to `[80,90)`, `[90,103)`, `[103,125)`, and `[125,)`.

Two cautions:

- These are heat index categories, not NWS alert products. An NWS Heat Advisory or Warning is issued by a local office under local criteria, which can differ from the chart categories. Keep the two rule groups separate.
- The heat index is apparent temperature from air temperature and humidity. It is not the air temperature, and the NWS notes that direct sun can raise the value substantially (up to about 15 F in the NWS example). Do not treat a shaded forecast value as a direct-sun reading.

## NWS heat alerts

NWS heat criteria are set by each local forecast office. The Wilmington, NC office page lists Heat Advisory at 105 to 109 F and Extreme Heat Warning at 110 F or higher, generally over about 2 hours. Those numbers are that one office's local criteria, shown here as an example only:

- They are not a national threshold, and they are not a store escalation or closure threshold.
- Do not copy them into a rule for any other area, and do not use them as a trigger for a store action. Another office may use different values.
- The matrix sets no numeric heat advisory level. The NWS alert event, issued for the store's forecast zone, is what triggers the NWS heat rules.
- The only escalation in the heat index rows is the NWS Extreme Danger category (125 F or higher), cited to the NWS heat index chart. An escalation level such as 110 F needs a rule owner, a cited source, and an approved row. Until then, do not propose one.

Rules must therefore match on the issued alert `event` name, not on a national number. Before approval:

1. Confirm the exact event strings in the NWS alert catalog. This skill lists `Heat Advisory`, `Extreme Heat Warning`, and the legacy `Excessive Heat Warning` for the heat rule. Verify them and retire the name that is not used.
2. Record the office criteria the store's forecast zone depends on, if the owner wants a local explanation.

## WBGT and OSHA

OSHA's heat hazard recognition page gives WBGT action limits and threshold limit values adapted from NIOSH 2016. For a moderate workload, the action limit for unacclimatized workers is 25 C (77 F), and the acclimatized threshold limit value is 28 C (82.4 F). Other workload categories are listed in the same table.

WBGT is measured on site with a meter. It is not the same measure as the NWS heat index, and the matrix must not convert one into the other. The matrix includes only the moderate-workload, unacclimatized action limit, applied to an on-site WBGT reading. Add other workloads, or the acclimatized limit, only after the owner approves the population and workload mapping.

The OSHA page does not give a numeric heat index threshold for work and rest cycles. Do not invent one. Work and rest schedules belong to the employer's heat illness prevention program and the owner's decision.

## Recommended actions from OSHA guidance

OSHA's heat exposure pages recommend water, rest, and shade as prevention and treatment, and they describe:

- adequate fluids and encouraging workers to drink;
- frequent breaks, shorter shifts for new or returning workers, and scheduling physical work for cooler hours where possible;
- rest breaks in shade or away from heat sources;
- monitoring with an on-site WBGT meter, or individual physiological monitoring;
- training supervisors and workers on symptoms and first aid;
- engineering controls such as air conditioning and airflow, and reducing work speed;
- for suspected heat stroke, cooling the worker immediately and calling 911.

Action IDs in the matrix map to these recommendations: `provide_water_and_rest`, `increase_break_monitoring`, `review_shade_and_cooling`, `monitor_onsite_wbgt`, and `escalate_to_safety_owner` for the extreme band. The heat stroke instruction is a standing procedure, not a matrix action. Put it in the store's emergency procedure and cite OSHA.

## Other hazards: status

| Hazard | Matrix status | Why |
|---|---|---|
| Wind Chill Warning, Winter Storm Warning | `pending_source_verification` | Event names need catalog confirmation. No temperature or snowfall threshold has been verified, so none is set. |
| High Wind Warning | `pending_source_verification` | Event name needs confirmation. No wind speed threshold is set. |
| Flood and Flash Flood Warning | `pending_source_verification` | Event names need confirmation. Site access and shutdown plans are owner decisions. |
| Air quality (AQI) | `pending_source_verification` | AirNow needs a registered API key. EPA AQI breakpoints have not been verified for this matrix, so no band is set. |

Pending rules are allowed in a draft and blocked in a deployable matrix. Move one to `active` only after its event names or breakpoints are cited, dated, and approved by the rule owner.

## Effective dating and versions

- `effective_from` is inclusive and `effective_to` is exclusive. A null `effective_to` is open-ended.
- A changed threshold is a new rule version with a new `effective_from`. The earlier version gets an `effective_to` at the change date, so no two versions of the same rule are in force together.
- Each alert row records the `matrix_version` and rule version in force when it was generated, so past actions can be explained.
- Re-verify each source at least on the owner's review cadence. Record `source_verified_on` for every active rule.

## Ownership

Every matrix names a rule owner (a role, not a person's email). Food safety and store operations approve thresholds jointly. The validator requires `owner`, `approved_by`, and `verified_on` before a matrix is deployable.
