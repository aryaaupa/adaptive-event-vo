# What the error table leaves out

The first study produced short, disconnected maps. Its ATE values were correctly labelled as fragment errors, but those numbers still invite an unfair comparison when the fragments cover different motion. The follow-up audit makes the missing support explicit.

## Three different coverage measures

**Pose availability** is the sum of window durations whose current state has a valid pose, divided by the entire clip duration. Waiting, reset and lost states count as unavailable. A bootstrap anchor recorded retrospectively does not fill an earlier output gap. This measures event-time output availability in buffered replay, not hardware latency.

**Primary-map support** is the supported time in the longest independently initialized segment. Consecutive pose intervals over 100 ms do not count. A method may have high pose availability but low primary-map support because it repeatedly starts new maps. These are not interchangeable notions of successful tracking.

**Common support** is the intersection of valid pose samples on a shared 20 ms grid. Each method retains its original primary-segment Sim(3); alignment is not refitted on the selected intersection. Interpolation rejects gaps over 100 ms and extrapolation. A common error needs at least 0.5 s of support. Whole-clip comparison additionally needs 70% common support and 70% primary support for each method.

For the original five-policy comparison, neither test clip has any timestamp supported by all five primary maps. The correct common-support result is missing, not zero. Individual fragment ATE/RPE values remain available, but do not establish a ranking on the same motion.

## Failure accounting

The audit checks contiguous positive-duration windows, the exclusive recording endpoint, actual event-index ownership, summary totals and feedback times. With `--data-dir`, it reloads the hashed input and checks every window's consumed index range, including count-triggered timestamp ties. It records state durations, longest gaps, losses with otherwise valid image flow, and cost-forecast errors when present.

On the original clips, fixed 25 ms has 74%/89% pose availability but only 23%/51% primary-map support. The original adaptive policy has 41 losses on `boxes_translation`, all despite accepted image flow. This points to a gap between local correspondence confidence and usable geometry/map survival. It is a diagnostic association, not a causal proof that one threshold caused the failures.

```bash
adaptive-event-vo audit --benchmark-dir outputs/research_test \
  --data-dir data/research --output-dir outputs/baseline_audit

adaptive-event-vo audit --benchmark-dir outputs/budget_study \
  --data-dir data/budget_study --output-dir outputs/budget_audit \
  --methods fixed_25ms adaptive budgeted
```

The original worker code and result hashes stay in the source reports; the audit separately records its analysis-code fingerprint. Reanalysis does not relabel historical runs as measurements from the new estimator version.

See [the audit JSON](../results/tables/baseline_audit.json) and [failure CSV](../results/tables/baseline_failures.csv). The [availability figure](../results/figures/baseline_availability.png) shows the complete clip rather than selected successful fragments.

## Follow-up outcome

On the new intervals, fixed 25 ms has 73%/81% availability and 6%/18% primary support. The cost-budget policy has 51%/66% availability and 9%/14% primary support. Fixed 25 ms, density/motion and cost-budget have zero common primary-map queries on both clips. The [new audit](../results/tables/budget_audit.json) therefore reports common errors as null, rather than comparing unrelated fragments.

Cost-budget forecast MAE is 10.26/7.22 ms. Its first timing pass exceeds the measured 0.5 compute-fraction target on 50%/62.7% of windows, despite much lower total work than the original adaptive policy. Average work and per-window deadlines are different quantities.
