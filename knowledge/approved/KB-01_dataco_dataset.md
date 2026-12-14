---
id: KB-01
title: DataCo shipment dataset card
type: dataset card
author: SupplyChain Sentinel project team
---
## Source and licence
The shipment module uses the DataCo Smart Supply Chain for Big Data Analysis dataset by Constante, Silva and Pereira (2019), published on Mendeley Data with DOI 10.17632/8gx2fvg2k6.5 under the CC BY 4.0 licence. It is real public data from an unnamed company. Attribution is required whenever the data or results are shared.

## What one row means
The raw file has one row per order item (180,519 rows, 53 columns). The project groups items into one row per order and removes orders whose shipping was cancelled, then takes a fixed random sample of 10,000 orders (seed 42). Customer names, e-mails, passwords and street addresses are never loaded.

## Definition of a late order
An order is late when the real shipping days are more than the scheduled shipping days. The column Late_delivery_risk in the raw data matches this rule for every order in the sample.

## Inputs the model may use
Only facts known when the order is placed: shipping mode, scheduled days, market, order region, customer segment, payment type, items in the order, total quantity, order value, discount rate, and the month, weekday and hour of the order. Actual shipping days and delivery status are known only after delivery, so they are never model inputs (this prevents data leakage).

## Known dataset patterns and limitations
Every First Class order in the data is late: it is scheduled for 1 day and always takes 2 days. Inside each shipping mode the actual shipping days look evenly spread. These look like artefacts of how the dataset was produced, so results may not carry over to real operations. In the 10,000-order sample, the newest orders used for testing (July 2017 to January 2018) come only from Europe (July to November 2017) and then only from Pacific Asia (November 2017 to January 2018), while the training orders cover five markets. Orders date from 2015 to 2018, so the dashboard shows a replay of history, not live monitoring.
