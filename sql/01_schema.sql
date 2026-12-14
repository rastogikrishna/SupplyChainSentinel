-- ============================================================================
-- SupplyChain Sentinel (simple version) - TABLES
-- Creates a NEW database. Your old database "supplychain_sentinel" is NOT touched.
--
-- Two groups of tables that are NEVER joined together:
--   A) SHIPMENTS   (real DataCo data)      : shipments, shipment_risk_scores
--   B) DECISIONS   (human review log)      : decision_log
-- ============================================================================
CREATE DATABASE IF NOT EXISTS `supplychain_sentinel`
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `supplychain_sentinel`;

-- ---------- A) SHIPMENTS : one row = one customer order (DataCo, real) ------
CREATE TABLE IF NOT EXISTS `shipments` (
  `order_id`          INT           NOT NULL,
  `order_date`        DATETIME      NOT NULL,
  `shipping_mode`     VARCHAR(20)   NOT NULL,   -- Same Day / First Class / Second Class / Standard Class
  `scheduled_days`    TINYINT       NOT NULL,   -- days PROMISED for shipping
  `actual_days`       TINYINT       NOT NULL,   -- days it REALLY took
  `is_late`           TINYINT(1)    NOT NULL,   -- 1 = late, 0 = on time or early
  `delivery_status`   VARCHAR(20)   NOT NULL,   -- Late delivery / Shipping on time / Advance shipping
  `market`            VARCHAR(20)   NOT NULL,
  `order_region`      VARCHAR(40)   NOT NULL,
  `order_country`     VARCHAR(60)   NOT NULL,
  `customer_segment`  VARCHAR(20)   NOT NULL,
  `payment_type`      VARCHAR(20)   NOT NULL,
  `items_in_order`    SMALLINT      NOT NULL,
  `total_quantity`    INT           NOT NULL,
  `order_sales`       DECIMAL(12,2) NOT NULL,
  `avg_discount_rate` DECIMAL(6,4)  NOT NULL,
  PRIMARY KEY (`order_id`),
  KEY `idx_ship_mode` (`shipping_mode`),
  KEY `idx_ship_market` (`market`),
  KEY `idx_ship_date` (`order_date`)
) ENGINE=InnoDB;

-- ML predictions (filled by python/train_model.py). Only TEST-period orders are
-- stored, because the model never saw them during training.
CREATE TABLE IF NOT EXISTS `shipment_risk_scores` (
  `order_id`         INT          NOT NULL,
  `risk_probability` DECIMAL(6,4) NOT NULL,   -- CALIBRATED model estimate, 0 to 1
  `risk_level`       VARCHAR(10)  NOT NULL,   -- Low / Medium / High (calibrated probability bands)
  `model_name`       VARCHAR(60)  NOT NULL,
  `raw_probability`  DECIMAL(6,4) NULL,       -- model score before calibration
  `prediction_set`   VARCHAR(12)  NULL,       -- conformal set: late / on_time / uncertain
  `top_factor`       VARCHAR(80)  NULL,       -- strongest SHAP factor (riskiest orders only)
  PRIMARY KEY (`order_id`),
  CONSTRAINT `fk_score_order` FOREIGN KEY (`order_id`) REFERENCES `shipments`(`order_id`)
) ENGINE=InnoDB;

-- ---------- B) HUMAN DECISION LOG (audit trail) ------------------------------
-- Every recommendation a manager accepts, rejects or modifies is stored here,
-- with the evidence shown at that moment and (later) the real outcome.
CREATE TABLE IF NOT EXISTS `decision_log` (
  `id`                   INT           NOT NULL AUTO_INCREMENT,
  `created_at`           DATETIME      NOT NULL,
  `dataset_id`           VARCHAR(80)   NOT NULL DEFAULT 'builtin',
  `entity_type`          VARCHAR(20)   NOT NULL,   -- shipment / supplier / inventory
  `entity_id`            VARCHAR(60)   NOT NULL,   -- order id, vendor name or item id
  `recommendation_code`  VARCHAR(40)   NOT NULL,
  `recommendation_text`  VARCHAR(500)  NOT NULL,
  `recommendation_source` VARCHAR(40)  NOT NULL,   -- RULE / ML MODEL / LLM
  `evidence_json`        TEXT          NULL,       -- numbers + document ids shown to the manager
  `model_version`        VARCHAR(200)  NULL,
  `risk_probability`     DECIMAL(6,4)  NULL,
  `decision`             VARCHAR(12)   NOT NULL,   -- accepted / rejected / modified
  `final_action`         VARCHAR(500)  NULL,       -- the action actually chosen (edited text if modified)
  `reason`               VARCHAR(500)  NULL,
  `decided_by`           VARCHAR(60)   NULL,
  `decided_at`           DATETIME      NOT NULL,
  `outcome`              VARCHAR(30)   NULL,       -- e.g. delay_avoided / delay_happened / no_issue / unknown
  `outcome_note`         VARCHAR(500)  NULL,
  `outcome_recorded_at`  DATETIME      NULL,
  PRIMARY KEY (`id`),
  KEY `idx_decision_entity` (`entity_type`, `entity_id`)
) ENGINE=InnoDB;

-- NOTE: Inventory uses M5 Walmart (real) and suppliers use the Olist
-- marketplace seller data (real). Their results are produced by
-- python/m5_forecast.py and python/supplier_olist.py and served by the API.
