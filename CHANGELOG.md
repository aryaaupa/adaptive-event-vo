# Changelog

## 0.9.0

The follow-up to the initial adaptive-window study adds whole-clip availability and common-support diagnostics, a development-calibrated work-budget policy, and a cadence-only ablation. It evaluates new temporal intervals without refitting against their trajectory errors.

The research note distinguishes existing adaptive-slicing work from this project's contribution. Release files include citation metadata, source hashes, a wheel, source archives and a short presentation. Installation is checked in an isolated environment outside the checkout.

Original 0.5.0 measurements remain unchanged. The new results retain tracking gaps, forecast failures and budget overruns; reduced processing cost is not treated as an accuracy improvement when support differs.

## 0.5.0

Added causal event windows, calibrated two-view/map-PnP odometry, ATE/RPE evaluation, and the first seven-policy real-data comparison. The density/motion policy increased compute and reduced supported coverage relative to fixed 25 ms on the selected clips.

## 0.2.0

Added fixed-window motion baselines, known-displacement validation and a real DAVIS clip.

## 0.1.0

Added validated event loading, count images and a deterministic ingestion demo.
