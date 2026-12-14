---
id: KB-07
title: How to read SHAP explanations
type: method guide
author: SupplyChain Sentinel project team
---
## What a SHAP value is
SHAP values split one prediction into parts, one for each input. The parts start from a base value, which is the average predicted risk over a background sample of past orders, and add up exactly to the risk shown for the order. A positive value means the input pushed this order's risk up compared with the average order; a negative value pushed it down.

## How this project computes them
Explanations use interventional SHAP on the calibrated probability. An input is switched off by replacing it with values from forty background orders from the training period. The app uses the permutation method with sixteen forward and reverse orderings, which keeps the parts adding up exactly; the training script also computes exact values over all 8,192 combinations of inputs for a sample of orders and reports how close the two methods are.

## Global and local views
The global view averages the size of each input's contribution over three hundred test orders, showing which inputs matter most overall. The local view explains a single order.

## What SHAP cannot tell you
SHAP describes how inputs move this model's estimate. It does not prove that an input causes delays. For example, in this project the order hour had a strong contribution. Looking closer showed that, in the DataCo data, Same Day orders placed from 12:00 onwards were always late and earlier ones never late. SHAP pointed to the pattern; it did not explain why the pattern exists, and it may be an artefact of how the dataset was produced.

## Stability checks
The training script repeats the explanations with a second, separate background sample and reports how similar the rankings and the individual explanations are, and compares the ranking with permutation importance and with a logistic regression model.
