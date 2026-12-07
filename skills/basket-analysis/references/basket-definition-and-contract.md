# Basket definition and analysis contract

Read this before mapping a source or changing the contract.

## Basket grain

A basket is the unit whose item set is counted together. Pick the grain before counting, because a different grain changes every rate.

| Definition | Use when | Watch for |
|---|---|---|
| `transaction` | One ticket is one purchase decision (inside store, drive-thru, delivery order) | A customer who pays in two tickets appears as two baskets |
| `visit_window` | Pump and inside purchases are separate tickets but one visit | Window too short splits visits; too long merges unrelated purchases |

For a visit window, state:

- the visit key (location, business date, and an approved non-identifying visit group key);
- the window in minutes, from the first ticket to the next (default example: 15 minutes, to be tested);
- how split tenders are linked (pay-at-pump and inside tender on separate tickets);
- the share of fuel visits that split, reported as a data-quality check.

The visit key must not contain a loyalty, card, phone, email, or account identifier. The validator rejects those column names in `basket.visit_key`.

## Item level

| Level | Best for | Risk |
|---|---|---|
| `sku` | Exact pack and size questions | Sparse; many pairs below threshold |
| `item` | Menu items and most inside products | Size and modifier variants fragment counts |
| `category` | First-pass exploration | Hides specific products |
| `menu_family` | QSR combos and families (burgers, chicken, sides) | Needs a maintained item hierarchy |

Start at `menu_family` or `category`, then drill down where counts allow. The hierarchy comes from the item master, not from POS item names.

## Exclusions

Each exclusion is set in the contract. The validator requires voids, refunds, bags and fees, and employee meals to be excluded.

- **Voids and refunds:** remove the line and the reversal. Keep the basket only if other valid lines remain.
- **Bags and fees:** count them in revenue, never as attach items. A bag fee sold with almost every basket will otherwise dominate pairs.
- **Employee meals:** exclude by approved flag or cashier class. Do not identify employees.
- **Fuel lines:** `separate_matrix` keeps fuel in the fuel-only vs fuel-plus-inside matrix and out of item pairs. `exclude` drops fuel from the analysis entirely.
- **Combo headers:** explode combo components into their own lines, keep the components, and exclude the header from pairs. Keep the header for revenue. The contract states this as `exclusions.combo_headers: exclude_from_pairs`, and the validator requires that value. A header counted as an item double-counts the combo.
- **Modifiers:** count a modifier as an add-on line only when the analysis asks about add-ons. Otherwise attach it to its parent item.

## Minimum input columns

The skill needs only these columns. Any equivalent table works.

| Column | Required | Notes |
|---|---|---|
| `basket_id` | yes | The contract's basket key: the transaction id for `transaction` baskets, or the visit key for `visit_window` baskets. `pair_lift.py` reads this column by default. |
| `transaction_id` | for visit windows | Ticket key. Used only for audit (how many tickets a visit splits into). Never the basket key for a visit window. |
| `visit_group_key` | for visit windows | Shared by split tickets |
| `business_date` | yes | Reporting date in the approved time zone |
| `item_id` | yes | Item key at the contract level |
| `line_type` | yes | `fuel`, `food`, `beverage`, `merchandise`, `modifier`, `combo`, `fee` |
| `is_valid_sale` | yes | False for voids and refunds |
| `is_analysis_line` | yes | True only after all exclusions |
| `line_amount` | yes | Extended amount after discounts where applicable |
| `segment_value` | yes for SQL | Value of one approved cut, or `all` |
| `location_id` and cohort | for cuts | From the approved location crosswalk, effective-dated |
| `daypart` | for cuts | From the approved daypart definition |
| `channel` | for cuts | In store, drive-thru, pickup, delivery, fuel visit, store only |
| `loyalty_status` | for cuts | Aggregate only: member or non-member |

Map from the canonical POS model when it exists (`pos-transaction-canonical-model`): the check or transaction header supplies the basket key and business date, the line supplies item, quantity, and amount, the modifier and discount tables supply add-ons and net amounts, and the tender table supplies pay-at-pump vs inside tender. Map item identity through the item master (`menu-item-master-data`). Where those skills are not present, map the same fields from the source POS export and state the gaps.

## Line type mapping

The skill's `line_type` values differ from the canonical POS model in [pos-transaction-canonical-model](../../pos-transaction-canonical-model/SKILL.md). Map each source before counting, and do not rely on a name match:

| Basket `line_type` | Canonical POS `line_type` | Counts as inside (fuel matrix) | Counts as analysis item |
|---|---|---|---|
| `fuel` | `fuel` | no (fuel side of the matrix) | no |
| `food`, `beverage`, `merchandise` | `sale_item` | yes | yes, at the contract item level |
| `modifier` | (modifier table, `line_modifier`) | yes | only for add-on analysis |
| `combo` | `combo_parent` | yes | no (header excluded from pairs) |
| components of a combo | `combo_component` | yes | yes, after explosion |
| `fee` | `fee` | no | no |
| (none) | `other` | map explicitly or exclude; never assumed inside | no |

The canonical model does not split `sale_item` into food, beverage, and merchandise. Until the item master supplies that split, the fuel matrix counts all `sale_item` lines as inside, and the category cuts are not available. Say so in the output.

## Segment cuts

Cuts are approved before analysis. Use only these dimensions unless the contract is revised:

- `location_cohort`: approved grouping of sites (format, region, or franchise group), from an effective-dated crosswalk;
- `region`;
- `daypart`: morning, midday, evening, overnight (definitions approved by the business);
- `channel`;
- `loyalty_status`: aggregate, with `grain` set to `aggregate_segment`;
- `fuel_grade`;
- `order_type`.

Cuts multiply the number of cells. Check the minimum cell size before publishing any cut.

## Date window and time zone

Use the business date from the POS or operations calendar, not the timestamp in UTC. State the time zone. Overnight dayparts cross midnight and must be assigned by the business rule, not by clock time alone.

## Contract validation

Run the validator in draft mode while placeholders are open, then without `--allow-draft` when the owner approves. The validator enforces:

- required fields and allowed enums;
- the basket definition and visit key rules;
- required exclusions (voids, refunds, bags and fees, employee meals);
- thresholds at or above the floors (20 baskets for item and pair counts, 10 for segment pairs, 20 for lift stability);
- loyalty as an aggregate segment and `member_level_output` false;
- the Simpson check enabled;
- recommendations requiring human review and no automated pricing or placement;
- approval fields and no unresolved placeholders when approved.

The validator does not check that the source is correct or that the crosswalk is complete. Those checks are part of the data-quality review.
