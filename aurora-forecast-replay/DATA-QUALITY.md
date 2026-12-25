# Fixed-width date correction

The first replay required six consecutive date digits and silently discarded GFZ WDC dates whose single-digit month or day was space-padded. It parsed only 520 definitive 2025 windows and scored 514, with 18 positives. On that incomplete cohort, Brier scores were 0.02892 for calibrated persistence and 0.02709 for the solar-wind model. The seven-day block interval spanned zero, and the full method missed the preset rule.

The corrected parser uses the documented fixed-width year, month and day columns. A yearly coverage check now rejects an unexpectedly sparse definitive archive. The corrected run reuses the original 2025 cohort and preserves the observation delays, features, model settings, development split, NOAA sampling months and win rule. The complete-year comparisons are a corrected replay after looking at the incomplete result.

The corrected replay scored all 2,920 windows and 156 storm outcomes. The revised Brier comparison was 0.04194 for persistence and 0.03788 for solar wind, with a paired interval of −0.00776 to −0.00062.
