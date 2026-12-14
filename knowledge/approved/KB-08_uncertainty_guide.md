---
id: KB-08
title: Calibrated probabilities, risk bands and prediction sets
type: method guide
author: SupplyChain Sentinel project team
---
## Why calibration matters
A raw model score is not automatically a real-world chance. Calibration fits a small mapping on later validation orders so that, for example, orders given 80 percent really turn out late about 80 percent of the time. The dashboard reports the Brier score and the expected calibration error before and after calibration, plus a calibration curve.

## Risk bands
Bands use the calibrated probability: Low below 40 percent, Medium from 40 to 70 percent, High from 70 percent. The model lab shows the real late rate inside each band on the test period, so a manager can see whether the bands really separate risk.

## Alert threshold
The alert threshold is chosen on validation orders to give the lowest expected cost when missing a delay is assumed to cost three times as much as checking an order that turns out fine. Because most DataCo orders are late, this cost rule warns on a large share of orders; the threshold explorer shows the trade-off for other choices.

## Prediction sets (conformal prediction)
A prediction set lists the outcomes that are still plausible at a 90 percent target level. A set containing only late is a confident warning, only on time is a confident all-clear, and both outcomes means the model cannot tell. The guarantee holds only if future orders resemble the calibration period, so the dashboard reports the coverage actually achieved on the test period.
