# Segment patterns for c-store and QSR

Read this when the analysis is specific to one segment. Both segments share the same metrics and checks; the patterns differ in basket definition, item grain, and the questions that matter.

## C-store

### Fuel-only vs fuel-plus-inside matrix

The core c-store question is pump-to-store conversion: of visits that buy fuel, how many also buy inside, and what is in the basket.

Use a visit-window basket so that a pump ticket and an inside ticket from the same visit are counted once. Classify each visit:

| Visit type | Definition |
|---|---|
| Fuel-only | Fuel line, no inside line |
| Fuel-plus-inside | Fuel line and at least one inside line |
| Inside-only | Inside line, no fuel |

Report counts, the fuel attach rate (fuel-plus-inside divided by fuel visits), and average visit value for each type, by approved cut. `scripts/basket_matrix.sql` produces these counts.

Notes:

- Inside lines are merchandise, food, beverage, and modifier lines that are valid sales. Bags and fees do not count as inside lines.
- A fuel-plus-inside visit that splits across two tickets is correct only when the visit key links them within the window. Measure the split share and report it.
- Pay-at-pump and inside tender are a cut, not a basket definition. Tender can explain where a purchase was recorded, not whether the visit was a conversion. Do not report a pay-at-pump-only share as a conversion rate.
- Fuel grade and fuel quantity are separate measures. Do not average gallons into a basket value without saying so.

### Attach by grade and daypart

Cut the fuel-plus-inside rate by grade (regular, midgrade, premium, diesel) and by daypart. Grade can be confounded with location and fuel price, so check the cohort mix before reading a grade effect. Morning and evening can show different attach profiles (for example coffee in the morning, energy drinks in the evening). Test whether such a difference exists in the data; do not assume it.

### Inside attach by item family

For inside items, look at pairs at the category or menu-family level first: hot beverage with hot food, cold beverage with snacks, prepared food with cold beverage. Use item-level pairs only where counts allow. The synthetic sample in `scripts/generate_synthetic_transactions.py` plants a coffee-to-roller-grill association to exercise these checks.

### Loyalty

Loyalty appears only as an aggregate status (member and non-member), at or above the published cell size. Do not output member identifiers, member-level baskets, or any per-member list. A member lift that differs from non-member lift is a hypothesis about program design, not a targeting instruction.

## QSR

### Combo vs a-la-carte

Combo sales hide their components unless the POS line is exploded. Before counting:

- explode each combo into its component lines and attach the combo identifier to each component;
- exclude the combo header from pair counts (keep it for revenue);
- report combo penetration (baskets with a combo divided by all baskets) and a-la-carte penetration of the same components.

A high combo rate with high lift between the main and the side is expected when the combo is designed that way. The interesting question is whether a-la-carte buyers add the combo's side or drink at a lower rate than combo buyers, and whether that changes by channel or daypart.

### Add-on and modifier attach

Modifiers (extra cheese, extra patty, no sauce, upsize) are lines of their own. Two questions:

- **Add-on attach:** how often a modifier or add-on (for example, an extra item or a size upgrade) follows a main item, by item family.
- **Modifier pattern:** which modifiers commonly appear together on the same item. Report these as item-to-modifier pairs, not as separate items.

Do not treat a required modifier (a sauce or a cook level that the POS forces) as an attach. Exclude required modifiers unless they carry a real choice. Check the modifier master for each item before counting.

### Channel differences

Drive-thru, in-store, pickup, and delivery often differ in basket size and composition. Report each channel separately and compare with the same item level. Delivery platform fees and delivery-only bundles can make delivery baskets look different without a real change in guest behavior. Exclude platform fees, and report delivery discounts separately.

### Daypart and limited-time offers

Breakfast and late-night dayparts have different menus. Compare like with like: pairs within a daypart, not across dayparts. Limited-time offers change the menu mid-period. Either split the analysis at the LTO boundary or include a menu-period cut, and do not read a new item's attach as a stable pattern until it has run for a full cycle.

## Confounders to check in both segments

| Confounder | Check |
|---|---|
| Location mix | Compare overall and within each location cohort (Simpson check) |
| Daypart mix | Stratify by daypart |
| Promotions | Mark promoted items and periods; report with and without promotions |
| Price changes | Split the period at the change; compare volume and attach separately |
| Stock-outs and menu changes | Exclude periods where an item was unavailable |
| Weather, events, fuel prices | Use the cut that controls for the event, or report it as context only |

## Out of scope in this skill

- Prices, price elasticity, and promotion depth decisions. Those need their own approved analysis and a human owner.
- Guest feedback and complaint analysis. Use `voice-of-guest`.
- Employee performance. Do not attribute attach to a cashier or crew member.
