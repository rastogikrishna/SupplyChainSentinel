---
id: KB-09
title: Limitations, ethics and human responsibility
type: project guidance
author: SupplyChain Sentinel project team
---
## Separate datasets
The three datasets come from different organisations and are never joined. A DataCo order, an M5 product and an Olist seller are not part of the same business, and the dashboard never links them.

## No synthetic data in results
Earlier versions of the project used generated inventory and supplier tables. These were quarantined and later removed in the cleanup; kept in git history (commit before cleanup-v3), and are not used for training, testing or findings.

## Assistant answers
The assistant answers only from the project database, the model outputs and these approved documents. Every statement should carry a source tag. If no evidence is found, it should say so instead of guessing. Language-model text can still be wrong, so important facts should be checked in the linked source.

## Decisions stay with people
The system suggests; managers decide. Every accepted, rejected or modified suggestion is stored with the reason, the evidence shown and the model version, so decisions can be audited later.

## Claims
Results describe performance on the selected historical test data. They do not show that the system reduces delays or stock-outs in real operations, which would need a live trial.
