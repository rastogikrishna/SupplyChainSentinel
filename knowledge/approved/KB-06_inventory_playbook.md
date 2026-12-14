---
id: KB-06
title: Inventory shortage response playbook
type: project guidance
author: SupplyChain Sentinel project team (guidance written for this project, not external evidence)
---
## Status rules
An item is Critical when its assumed stock covers fewer days than the replenishment lead time, meaning it could run out before a new order arrives. It is Reorder when stock is at or below the reorder point, which is the forecast demand during the lead time plus safety stock for the chosen service level. Otherwise it is OK.

## Critical items
Place a replenishment order now for the suggested quantity and ask whether faster delivery is possible. If another location holds spare stock, consider a transfer.

## Reorder items
Place the next replenishment order for the suggested quantity, which tops stock up to the forecast demand over the lead time plus the review period plus safety stock.

## Always verify the stock count first
M5 has no real stock data, so the stock figure is an assumption. Before acting on a shortage warning, check the real stock count in the inventory system. If the real stock differs, enter it in the What-If tool and re-check the status.

## Uncertainty
The shortage probability uses the spread of past forecast errors. A probability near 50 percent means the item is close to the edge and a small change in demand could tip it either way.
