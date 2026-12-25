# Frozen evaluation protocol

**Call.** An episode says the monitored bearing could be among those with documented damage at the run endpoint within the next 24 hours. IMS stopped its laboratory runs after debris accumulated, then inspected the bearings. Use the time of the final recorded snapshot as a proxy for that endpoint. The archive does not date damage onset or provide time-to-failure labels in service.

**Partition.** Fit threshold policies on IMS runs 1 and 2, and score run 3 once with the frozen policies. IMS documents damage on bearings 3 and 4 in run 1, bearing 1 in run 2, and bearing 3 in run 3. All four bearings on a shaft travel together across the split. Run 1 has two axes per bearing. Fit a separate commissioning reference per axis and reduce to a bearing with the maximum axis score.

**Online information.** Use the first 12 elapsed hours as commissioning. Require at least 36 snapshots per channel. Freeze medians from this prefix and then score each complete snapshot in timestamp order. With three or fewer neighboring bearings, use the median of the three synchronized other bearings. There is no look-ahead, future smoothing, or within-run threshold fitting. Use drift in log RMS, log peak-to-peak divided by RMS, and log Pearson kurtosis, each centered on its own commissioning median.

**Policies.**

- RMS: maximum log RMS drift across axes.
- Relative RMS: RMS minus the median RMS drift of the other three bearings on the shaft.
- Sensor fusion: 0.70 × RMS + 0.30 × relative RMS + 0.20 × impulsiveness, where impulsiveness is the per-axis mean of the two shape drifts, reduced by the maximum across axes and clipped to [−0.5, 0.5].

The weights are fixed. All three policies use the same episode logic: enter after three consecutive snapshots at or above threshold, clear after three below, and reset on a gap longer than 30 minutes. The timestamp of the third observation is the alert time. An alert already active at the 24-hour boundary gets no credit for a fresh 24-hour call.

**Threshold selection.** For each policy independently, scan fixed log thresholds 0.05 to 1.20 in steps of 0.05. Among thresholds with at most 0.5 premature or non-target alerts per observed bearing-week in runs 1 and 2, maximize the fraction of damaged bearings called in-window. Break ties by mean lead over all damaged bearings with misses scored zero, then by fewer off-target alert episodes, then by the higher threshold. Include a zero-alert policy if the grid cannot meet budget.

**Burden and missingness.** Count onsets before the 24-hour window as premature for all bearings. Count onsets on the other three bearings during the endpoint window separately as bystander calls, since their future failure status is censored. Compute exposure from observed adjacent intervals of at most 30 minutes prior to the endpoint window. A gap adds no exposure and resets active alarms. Report both burdens and show the individual episode timestamps.

**Decision.** The fusion method wins this replay only if it calls held-out damage within the final 24 hours, provides at least one hour more lead than RMS (a miss is zero), has no more held-out premature alerts per bearing-week than RMS, and produces no more held-out bystander episodes. Report Relative RMS as an ablation. The lone held-out damaged bearing supports a demonstration of method behavior on that run. It cannot establish fleet-level performance.
