---
id: KB-03
title: Olist seller (supplier) dataset card
type: dataset card
author: SupplyChain Sentinel project team
---
## Source
The supplier module uses the Brazilian E-Commerce Public Dataset by Olist, published on Kaggle under the CC BY-NC-SA 4.0 licence. It holds about one hundred thousand real, anonymised orders placed on the Olist marketplace in Brazil between 2016 and 2018, with the seller of every order item, the seller's shipping deadline, and the dates the carrier received and the customer received the goods.

## Definition of a late seller shipment
Each order item has a shipping limit date, the latest time the seller must hand the goods to the carrier. A seller shipment is late when the carrier received the goods after that deadline. This measures what the supplier controls, not the carrier's transport time.

## One row per order and seller
Order items are grouped into one row per order. Orders with more than one seller are excluded, because the date the carrier received the goods is recorded for the whole order, not for each seller.

## Anonymised sellers
Seller names are not published. The dashboard shows each seller by the first eight characters of its id plus its city and state, for example Seller 3442f8d4 (Sao Paulo, SP).

## Why it replaced the USAID and CEU data
The CEU Supplier Disruptions Survey is only published as aggregated tables, and the USAID SCMS delivery history was no longer reachable at its official address. Olist is freely downloadable, real, and records a supplier deadline and the actual hand-over date for every shipment.

## Limitations
The data covers one marketplace of small and medium sellers in one country over 2016 to 2018, so patterns may differ for industrial suppliers. Seller risk scores describe past shipping behaviour only.
