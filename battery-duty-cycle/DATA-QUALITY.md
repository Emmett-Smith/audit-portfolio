# Temperature quality correction

The first archive replay used all finite temperature samples. Full-recharge leave-one-cell-out MAE for ridge was 572.45 mAh, including 2,197.5 mAh on RW3. RW3 had recent time-weighted temperatures as low as −4,094.10 °C. The same first pass yielded 40.98 mAh ridge and 58.55 mAh throughput MAE on the four variable-recharge cells. Those scores were inspected during diagnosis.

The revised extractor treats an interval as usable for temperature only if both endpoints lie in [−40 °C, 85 °C]. These generous bounds apply equally across all cells. Current follows its original integration path. If no valid temperature is available over the two past intervals, the model uses 25 °C, consistent with a room-temperature experiment. Forecast features, partition, baseline selection, regularization grid and win rule otherwise follow the original protocol. The revised holdout result reuses the same cells and must be read as a corrected replay after the first look.

Revised scores: full-recharge validation was 33.60 mAh for ridge versus 42.08 mAh for throughput. On the same four held-out cells, ridge scored 80.44 mAh and lost to throughput on all four.
