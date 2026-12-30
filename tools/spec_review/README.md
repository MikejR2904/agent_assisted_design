# Specification review

An agent of the SDK reads the whole specification and says what is missing for a product. It has three
reading tools and no others. The product is in `targets/`. The one there is invented, to ask a hard question.

    python -m tools.spec_review.review --model deepseek/deepseek-v4.1-flash --work FOLDER --checklist

It needs `OPENROUTER_API_KEY` and costs one to nine cents a run. `FOLDER` receives the full record.

**What is checked without a model.** Every line of every document was read, every need and question was
judged, and each quotation stands in the file it names. A failed check goes back to the agent with the reason.
Whether a finding is right is for a person to say.

## What 20 runs showed (30 December 2026, $0.71)

| | Without checklist | With checklist |
|---|---|---|
| Known gaps found for the product, of 16 | 12 in each of 4 runs | 15 or 16 in each of 4 runs |
| Requirements taken out, noticed | 1 of 18 (3 runs) | 18 of 36 (6 runs) |

- Without the checklist the four missed gaps were the four that the product's needs do not hint at: external
  memory, port list, interrupts, memory protection.
- Of the omissions, reset and clock were noticed 6 of 6 times, rounding 4, waiting of the core 2, and what
  happens after a bus error and old cache data never. **A clean review does not mean a complete specification.**
- `expected.yaml` was written before the first run. The answers were compared with it by hand, by its author.
- The first checklist runs were refused by a fault of the check: it wanted `N1` where models wrote
  `N1 process: ...`. The table uses the first readable answer of each, judged again by the corrected check, and
  two planted runs made after the correction. One planted run without the checklist gave no accepted answer.
- In the runs without the checklist the numbers of the removed requirements left holes, and two models saw
  them. The holes are closed now, and what they saw does not count above.

The answers are in `results/`.
