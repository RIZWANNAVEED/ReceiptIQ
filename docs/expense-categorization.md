# Expense categorization

After confirming a receipt, check **Expense categories** in Scan Receipt. The item table shows the selected category, the evidence behind it and any alternatives. Each item has an **Automatic** option and a manual category selector. **Reapply category rules** loads the current local rules and preserves manual decisions for unchanged items. **Reset manual category overrides** restores automatic assignment. JSON export includes the selected categories and summary alongside the reviewed receipt and original OCR evidence.

## Concepts and implementation

| Concept | How it works and why it matters | Example and limitation |
| --- | --- | --- |
| Taxonomy | `category_defaults.json` is the central registry of stable IDs, display labels, descriptions and examples. | The original twelve categories are joined by Household, Personal Care and Travel from the detailed brief. Other covers unresolved items. |
| Keywords and phrases | `Classifier` matches literals on normalized word boundaries. Multiword phrases must occur together and in order. Exact mode matches the whole normalized description. | **Car** cannot match **carpet**. **Printer paper** can match a longer description. Unlisted synonyms may require a new rule. |
| Normalization | `category_rules.normalize` folds Unicode and case, splits punctuation, and applies a short list of aliases for known spacing and plural variations. | **NOTE BOOK** becomes **notebook** for matching. The visible description and OCR evidence are preserved. Arbitrary OCR errors can still prevent a match. |
| Precedence | Item rules rank by tier, then numerical priority, then pattern length in tokens. User item rules rank first, followed by strong default item rules, general item rules, custom merchant fallbacks, default merchant fallbacks and optional approximate matches. Stable rule IDs order equivalent matches. | A correct item-level shampoo rule wins at a supermarket. Equally ranked rules with different categories produce Other with an ambiguity flag and competing evidence. |
| Merchant context | A custom item rule can require a merchant phrase. Merchant-only rules provide fallback when item evidence is absent. | A cafe may make **Chef special** Food & Dining. Broad merchant fallbacks can misclassify an unfamiliar product. |
| Business inventory | Explicit phrases such as **for resale** and **wholesale stock** provide business context. | **Sneakers** are Clothing & Footwear. **Sneakers for resale** are Inventory. Users can override the result when business purpose is known to them. |
| Approximate matching | Opt-in mode allows one Levenshtein edit for default single-word keywords of 6–24 characters. Matches rank below literal and merchant evidence, and the result is flagged for review. | **Detergemt** can match **detergent**. Short or weak patterns are excluded. A plausible typo can still be another word. |
| Explanations | Each match retains rule ID, pattern, provenance, priority tuple and alternatives. Manual overrides retain the automatic category and its matched evidence. | A rule strength orders candidates. It does not measure how often predictions are correct. |
| Custom rules | Settings supports create, edit, disable, delete, preview, and reset. Validation checks size, IDs, types and categories. Local JSON is saved atomically with a check for conflicting edits from another session. | Add an exact rule for an internal supplier code. Enter literal terms instead of executable code or regular expressions. |
| Correction suggestions | After a manual change, the suggestion panel offers a literal exact-item rule. Selecting **Save suggested rule** explicitly writes it to the local ignored rules file. | A frequent unrecognized product can be remembered. Saving its name discloses it in the local rules file, so only save patterns you want to retain. |
| Mixed receipts and amounts | `categorize_receipt` aggregates item counts and known line amounts as Decimal. Missing, invalid, inferred and contradictory item amounts are counted separately and excluded from known totals. | Quantities and unit prices alone never create an amount. The difference from the grand total remains unallocated. Dominance requires a unique positive known leader outside Other and complete amounts. |
| Manual review state | `category_view` identifies rows using description and OCR evidence. Amount edits preserve overrides for the same item. Description edits change its identity. A new receipt, OCR result or reset clears the session classifications. | Identical duplicate rows without independent evidence use occurrence order and group size. Changing the duplicate group can require picking its overrides again. |
| JSON | `categorized_json` augments each item with its category and adds `category_summary`. Amounts are exact decimal strings. | Phase 6 fields remain in the same locations. The export contains private OCR and review data. |

## Evaluation and viva

- **What does accuracy measure?** The fraction of printed item labels predicted correctly. A missed extraction counts as a miss in the OCR arm.
- **What is precision?** Among items predicted as a category, how many really belong there? A supermarket fallback for an unknown product reduces Groceries precision.
- **What is recall?** Among items truly belonging to a category, how many did the engine find? A misspelled detergent item can reduce Household recall.
- **What is F1?** The harmonic mean of precision and recall. Macro F1 gives each supported category equal weight. Weighted F1 uses each category's support.
- **How do you read the confusion matrix?** Rows are known labels, columns are predictions, and off-diagonal counts identify specific mistakes.
- **Why use rules here?** Rules run locally without training data and attach explicit evidence to each result. They need maintenance when products or languages change. A trained system can generalize differently and requires a separate evaluation and explanation strategy.
- **Why can category totals differ from the receipt total?** Discounts, tax, charges and incomplete amounts can create a gap. The application reports that difference directly.

The evaluator uses independently labeled synthetic examples across all 15 categories. It compares basic literal rules, priorities, merchant rules and optional fuzzy matching, using both renderer text and genuine OCR. [Measured classification results](phase7-evaluation.md) · [Confusion matrix](phase7-confusion.md) · [Categorized receipt JSON](phase7-example.json)
