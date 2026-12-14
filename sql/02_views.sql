-- ============================================================================
-- SupplyChain Sentinel (simple version) - VIEWS (business KPIs in SQL)
-- Safe to run many times: CREATE OR REPLACE only touches these views.
-- ============================================================================
USE `supplychain_sentinel`;

-- ===================== A) SHIPMENT KPIs (real DataCo data) ==================
-- "Late" means: actual shipping days > scheduled shipping days.
CREATE OR REPLACE VIEW `vw_shipment_kpis` AS
SELECT
  COUNT(*)                                             AS total_orders,
  SUM(is_late)                                         AS late_orders,
  ROUND(100.0 * SUM(is_late) / COUNT(*), 1)              AS late_rate_pct,
  ROUND(AVG(scheduled_days), 2)                        AS avg_scheduled_days,
  ROUND(AVG(actual_days), 2)                           AS avg_actual_days,
  ROUND(AVG(CASE WHEN is_late = 1 THEN actual_days - scheduled_days END), 2) AS avg_days_over_when_late,
  MIN(order_date)                                      AS first_order_date,
  MAX(order_date)                                      AS last_order_date
FROM shipments;

CREATE OR REPLACE VIEW `vw_late_by_shipping_mode` AS
SELECT shipping_mode,
       MAX(scheduled_days)                             AS scheduled_days,
       COUNT(*)                                        AS orders,
       SUM(is_late)                                    AS late_orders,
       ROUND(100.0 * SUM(is_late) / COUNT(*), 1)         AS late_rate_pct,
       ROUND(AVG(actual_days), 2)                      AS avg_actual_days
FROM shipments
GROUP BY shipping_mode;

CREATE OR REPLACE VIEW `vw_late_by_market` AS
SELECT market,
       COUNT(*)                                        AS orders,
       SUM(is_late)                                    AS late_orders,
       ROUND(100.0 * SUM(is_late) / COUNT(*), 1)         AS late_rate_pct
FROM shipments
GROUP BY market;

CREATE OR REPLACE VIEW `vw_late_by_month` AS
SELECT DATE_FORMAT(order_date, '%Y-%m')                AS month,
       COUNT(*)                                        AS orders,
       SUM(is_late)                                    AS late_orders,
       ROUND(100.0 * SUM(is_late) / COUNT(*), 1)         AS late_rate_pct
FROM shipments
GROUP BY DATE_FORMAT(order_date, '%Y-%m');

-- ML-scored orders that the model thinks are risky (test period only).
CREATE OR REPLACE VIEW `vw_high_risk_shipments` AS
SELECT s.order_id, s.order_date, s.shipping_mode, s.scheduled_days, s.market, s.order_region,
       s.order_sales, s.is_late AS actually_late,
       r.risk_probability, r.risk_level, r.model_name,
       r.raw_probability, r.prediction_set, r.top_factor
FROM shipment_risk_scores r
JOIN shipments s ON s.order_id = r.order_id;

-- Additional inventory and supplier analytics are served directly by the backend API.
