# Adaptive Event VO — talk outline

## Can accumulation save work without losing the map?

Arya Upadhyay · Adaptive Event VO · v0.9.0

Event cameras offer asynchronous measurements. Accumulating fewer, longer representations can reduce frontend work, but changes correspondences and map survival.

Question: can a causal window policy reduce processing while preserving a usable monocular trajectory?

Result: less measured work on two intervals, with lower output availability. Preserved accuracy remains unproven.

## A bounded policy around a common estimator

Events → polarity count images → forward/backward LK → calibrated two-view initialization → landmark/PnP tracking.

The experimental controller adds a 40 Hz representation limit and a development-fitted nonnegative cost model. It predicts the next window using completed-window event rate, tracks and map size.

Target: processing at most half of recording time. Duration is capped at 50 ms; infeasible forecasts are logged. A cadence-only ablation isolates the simple rate limit.

Adaptive slicing is established prior work (ABMOF, Liu and Delbruck, 2018). This contribution is an inspectable work-budget policy and failure-aware evaluation.

## Freeze the policy, then change the interval

Development: shapes_rotation [5, 7) s. Original tests: boxes_translation and boxes_6dof [5, 9) s.

Follow-up: the same two sequences [15, 19) s, selected before running the new controller. This is temporal transfer within known sequences, not unseen-scene generalization.

Seven policies, shared estimator, three isolated timing repetitions, all events accounted for. No follow-up error enters the model fit or estimator.

One-thread OpenCV on AMD EPYC; timed stages exclude loading, warm-up, waiting and scoring. No energy measurement.

## Less processing, weaker pose availability

Against fixed 25 ms: 39% / 22% less timed work; pose availability falls from 73% / 81% to 51% / 66%. Fixed 50 ms remains competitive on work.

![Processing and tracking-support comparison](../results/figures/budget_comparison.png)

## A low fragment error can hide a lost map

The three main primary maps share zero query timestamps on either clip. Their fragment ATE values cannot establish accuracy on the same motion. Full-clip state lanes show the missing output.

![Full-clip pose availability](../results/figures/budget_availability.png)

## What to improve next

- Investigate geometric map loss even when image flow is accepted. Improve long-map tracking on development data before another policy search.
- Extend to independent scenes and longer intervals; compare an established event-VO implementation and measure power.
- Current contribution: causal policy code, a development-only fit, cadence ablation and audited negative/partial results. No claim of novel adaptive slicing or preserved accuracy.

Primary sources: Liu and Delbruck (ABMOF, 2018); Kueng et al. (event-track VO, IROS 2016); Gallego et al. (survey, TPAMI 2022); Mueggler et al. (DAVIS dataset, IJRR 2017). Full references and reproduction commands accompany the research note.
