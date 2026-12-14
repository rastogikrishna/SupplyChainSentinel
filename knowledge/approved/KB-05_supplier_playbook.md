---
id: KB-05
title: Supplier risk response playbook
type: project guidance
author: SupplyChain Sentinel project team (guidance written for this project, not external evidence)
---
## High-risk vendors (score 60 or more)
Ask the vendor (seller) for updated shipping dates on open orders and a written recovery plan. Check whether an alternative qualified supplier exists for the products this vendor supplies, especially products with no second source. Do not switch suppliers on the score alone; a score summarises past deliveries and may reflect a period that has ended.

## Medium-risk vendors (score 35 to 59.9)
Add a time buffer to the vendor's promised lead time, for example the vendor's typical days late, when planning orders. Review performance again after the next deliveries.

## Low-risk vendors (score below 35)
Keep normal monitoring.

## Small vendors
Vendors with very few deliveries have uncertain late rates. The scorecard shrinks their late rate towards the overall average so that a single late order does not make a vendor look high risk. Sellers with fewer than twenty shipments are listed but not ranked.

## How the score is built
The supplier risk score combines the smoothed late rate (weight 0.5), the expected days late per shipment (weight 0.3) and the variability of the time from order to carrier hand-over (weight 0.2), each capped at 1 and scaled to 100. The weights are a documented choice; the dashboard shows how much the ranking changes under other weights.
