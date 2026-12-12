# Where this project fits

Adaptive event accumulation is established work. The contribution here is a small, inspectable study of its interaction with a particular monocular VO baseline, including failed tracking and the cost of producing more representations. It is not a claim to have invented adaptive slicing or event-based odometry.

## Event representations and scheduling

Liu and Delbruck's **ABMOF** accumulates events into slices and adjusts when it closes each slice using event activity and optical-flow feedback. Its displacement feedback keeps matching within a useful search range. This is the closest conceptual precedent for the original density/motion controller in this repository. Our use of feedback to change accumulation duration is therefore not novel by itself. The follow-up policy adds an explicit representation-rate ceiling and a development-calibrated processing-cost constraint; the experiments test that design, rather than claim an unprecedented control principle. [Paper and source abstract](https://arxiv.org/abs/1805.03988).

Gallego et al.'s survey places accumulation-based methods alongside more directly asynchronous processing. That distinction matters here: the input is an asynchronous event stream, but the estimator operates on accumulated count images. Sensor timestamp resolution does not make this pipeline a microsecond-latency estimator. [Survey](https://arxiv.org/abs/1904.08405), [published article](https://doi.org/10.1109/TPAMI.2020.3008413).

## Event-based odometry

Kueng et al. detect features in conventional DAVIS grayscale frames, track them with events, and combine those tracks with pose optimization and probabilistic mapping. This repository instead detects/tracks on count images and uses a much smaller triangulation/PnP map. It does not reproduce that paper, inherit its performance, or use its intensity-frame frontend. The comparison makes a concrete limitation visible: simple image accumulation and pairwise LK are a convenient baseline, but do not establish robust event-feature tracking. [Authors' paper](https://rpg.ifi.uzh.ch/docs/IROS16_Kueng.pdf), [research page](https://rpg.ifi.uzh.ch/research_dvs.html).

## Dataset and evaluation

Mueggler et al. provide DAVIS recordings, calibration, images, IMU measurements and motion-capture ground truth. This study uses the events, supplied calibration and ground truth for scoring; it does not claim physical camera operation or independent calibration. New time intervals within the same sequences are temporal holdouts, not new environments. [Dataset paper](https://arxiv.org/abs/1610.08336), [data and license](https://rpg.ifi.uzh.ch/davis_data.html).

## Scope of the contribution

- A causal implementation whose decisions can be checked against completed-window traces.
- A controlled comparison of fixed duration, count-triggered, density/motion and cost-constrained policies.
- Evaluation that distinguishes pose availability, the longest supported segment and genuinely common time support.
- A documented negative result: reducing a per-window event target can increase total work and reduce map survival.

These are engineering and empirical contributions. A stronger algorithmic novelty claim would require a broader literature review and comparisons against specialist event-tracking/odometry systems. No paper submission, peer review or state-of-the-art result is claimed.

Bibliographic entries are in [references.bib](../references.bib). The review uses the primary paper abstracts/methods and the authors' project pages; it is a focused comparison, not a systematic review.
