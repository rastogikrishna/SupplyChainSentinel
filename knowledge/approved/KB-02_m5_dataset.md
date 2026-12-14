---
id: KB-02
title: M5 Walmart demand dataset card
type: dataset card
author: SupplyChain Sentinel project team
---
## Source
The inventory module uses the M5 Forecasting Accuracy data released for the M5 competition (Makridakis, Spiliotis and Assimakopoulos, 2022). It holds daily unit sales for Walmart products in ten stores across California, Texas and Wisconsin, together with a calendar (events, SNAP days) and weekly selling prices. The data is downloaded from Kaggle; users must accept the competition rules and confirm their academic use is allowed.

## What M5 does not contain
M5 has no stock-on-hand, no deliveries, no purchase orders and no recorded stock-outs. Any shortage risk shown in this project is therefore a potential shortage under a stated stock assumption, never a claim that Walmart actually ran out of stock.

## Stock assumption used by the dashboard
By default each item is assumed to start the forecast window with 14 days of its recent average sales in stock, a replenishment order takes 7 days to arrive, stock is reviewed every 7 days, and the target service level is 95 percent. The What-If tool lets a manager change every one of these numbers.

## Limitations
Days with zero sales may be real zero demand or an unrecorded stock-out; the data cannot tell them apart. Only one store and its best-selling items are modelled by default to keep training fast.
