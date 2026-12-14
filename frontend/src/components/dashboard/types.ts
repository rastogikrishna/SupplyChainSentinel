// Shapes of the data returned by the backend API.

export interface ShipKpis {
  label?: string;
  total_orders: number;
  late_orders: number | null;
  late_rate_pct: number | null;
  avg_scheduled_days: number | null;
  avg_actual_days: number | null;
  avg_days_over_when_late: number | null;
  first_order_date?: string;
  last_order_date?: string;
  has_late_data?: boolean;
  note?: string | null;
  is_available?: boolean;
  missing_reason?: string;
}

export interface InvKpis {
  label?: string;
  total_skus: number;
  critical_skus: number | null;
  reorder_skus: number | null;
  ok_skus: number | null;
  avg_days_of_supply: number | null;
  total_stock_value: number | null;
  suggested_units?: number | null;
  has_lead_time?: boolean;
  is_available?: boolean;
  missing_reason?: string;
  needs_columns?: string;
}

export interface ModeRow {
  shipping_mode: string;
  scheduled_days: number | null;
  orders: number;
  late_rate_pct: number | null;
  avg_actual_days: number | null;
}

export interface MonthRow {
  month: string;
  orders: number;
  late_rate_pct: number;
}

export interface Finding {
  type: 'Descriptive' | 'Diagnostic' | 'Predictive' | 'Prescriptive';
  label: string;
  text: string;
}

export interface Overview {
  shipments: ShipKpis;
  inventory: InvKpis;
  high_risk_suppliers: number;
  suppliers_total: number;
  late_by_month: MonthRow[];
  late_by_mode: ModeRow[];
  findings: Finding[];
  capabilities?: Record<string, boolean>;
  missing_capabilities?: string[];
}

export interface DatasetInfo {
  id?: string;
  name: string;
  kind: 'REAL' | 'SYNTHETIC' | 'USER_UPLOAD' | 'HYBRID';
  label: string;
  rows: number;
  unit: string;
  extra_rows?: number;
  extra_unit?: string;
  source: string;
  licence?: string;
  note: string;
  is_builtin?: boolean;
}

export interface Supplier {
  supplier: string;
  total_orders: number;
  late_pct: number | null;
  on_time_pct: number | null;
  avg_lead_days: number | null;
  lead_days_std: number | null;
  avg_days_late: number | null;
  fill_rate_pct: number | null;
  late_part?: number | null;
  shortage_part?: number | null;
  delay_part?: number | null;
  risk_score: number | null;
  risk_level: 'High' | 'Medium' | 'Low' | 'Not available';
  promised_lead_days: number | null;
  critical_skus: number;
  action: { text: string; source: string };
}

export interface SupplierResp {
  label: string;
  suppliers: Supplier[];
  score_formula: string;
  is_available?: boolean;
  missing_reason?: string;
  needs_columns?: string;
}

export interface InvItem {
  sku_id: string;
  product_name: string;
  category: string | null;
  warehouse: string | null;
  supplier: string | null;
  stock_on_hand: number | null;
  avg_daily_demand: number | null;
  days_of_supply: number | null;
  lead_time_days: number | null;
  safety_days?: number | null;
  reorder_point: number | null;
  stock_status: 'Critical' | 'Reorder' | 'OK' | 'Not available';
  suggested_order_qty: number | null;
  stock_value: number | null;
}

export interface InventoryResp {
  label: string;
  kpis: InvKpis;
  items: InvItem[];
  by_supplier: { supplier: string; critical: number; reorder: number; ok: number; lead_time_days: number | null }[];
  by_warehouse: { warehouse: string; critical: number; reorder: number; ok: number }[];
  options: { warehouses: string[]; categories: string[]; suppliers: string[]; statuses: string[] };
  rules: Record<string, string>;
  note?: string | null;
  is_available?: boolean;
  missing_reason?: string;
  needs_columns?: string;
}

export interface LogisticsResp {
  label: string;
  kpis: ShipKpis;
  by_mode: ModeRow[];
  by_market: { market: string; orders: number; late_rate_pct: number }[];
  by_month: MonthRow[];
  by_region: { order_region: string; orders: number; late_rate_pct: number }[];
  days_over: { bucket: string; orders: number }[];
  options: { markets: string[]; shipping_modes: string[]; years: number[] };
  definition: string;
  is_available?: boolean;
  missing_reason?: string;
}

export interface ModelResult {
  accuracy: number;
  precision?: number;
  recall?: number;
  f1?: number;
  roc_auc: number;
  precision_top10pct?: number;
  confusion?: { true_negative: number; false_positive: number; false_negative: number; true_positive: number };
}

export interface ModelInfo {
  available?: boolean;
  reason?: string;
  rows?: { train: number; validation: number; test: number };
  split?: string;
  chosen_model?: string;
  threshold?: number;
  late_rate_test?: number;
  features?: string[];
  excluded_after_delivery?: string[];
  test_results?: Record<string, ModelResult>;
  validation_roc_auc?: Record<string, number>;
  risk_bands?: { high_from: number; test_summary: Record<string, { orders: number; actual_late_rate: number | null }> };
  feature_importance?: { feature: string; auc_drop: number }[];
  caveats?: string[];
  date_ranges?: { train: string[]; validation: string[]; test: string[] };
}

export interface AlertItem {
  id: string;
  entity_id?: string;
  type: 'inventory' | 'supplier' | 'shipment';
  severity: 'High' | 'Medium';
  title: string;
  detail: string;
  action: string;
  source: string;
  label: string;
}

export interface AlertsResp {
  alerts: AlertItem[];
  counts: Record<string, number>;
  high_risk_shipments_total: number;
  is_available?: boolean;
  missing_reason?: string;
  needs_columns?: string;
  capabilities?: Record<string, boolean>;
  missing_capabilities?: string[];
}

export interface WhatIfOptions {
  shipping_modes: string[];
  mode_days: Record<string, number>;
  regions: { region: string; market: string }[];
  customer_segments: string[];
  payment_types: string[];
  suppliers: string[];
}

export interface ShipWhatIfResp {
  is_available?: boolean;
  missing_reason?: string;
  needs_columns?: string;
  probability?: number;
  level?: string;
  model?: string;
  note?: string;
  compare: { shipping_mode: string; scheduled_days: number | null; probability: number; level: string; historical_late_rate_pct: number }[];
  advice: { text: string; source: string }[];
}

export interface InvWhatIfResp {
  is_available?: boolean;
  missing_reason?: string;
  needs_columns?: string;
  before: Record<string, number>;
  after: Record<string, number>;
  suggested_units_before?: number;
  suggested_units_after?: number;
  changed: {
    sku_id: string;
    product_name: string;
    warehouse: string | null;
    supplier: string | null;
    from: string;
    to: string;
    days_of_supply_before: number | null;
    days_of_supply_after: number | null;
    lead_time_after: number;
    worse: boolean;
  }[];
  changed_total: number;
  advice: { text: string; source: string }[];
  note?: string;
}

export interface ValidationReport {
  valid: boolean;
  filename: string;
  total_rows: number;
  total_cols: number;
  errors: string[];
  warnings: string[];
  detected_columns: Record<string, string>;
  unmapped_columns: string[];
  capabilities: {
    overview: boolean;
    logistics: boolean;
    suppliers: boolean;
    inventory: boolean;
    alerts_whatif: boolean;
    ml_predictive: boolean;
    ml_reason?: string;
  };
  missing_capabilities: string[];
  preview_columns: string[];
  preview_rows: Record<string, any>[];
}

// Version-3 API responses (model lab, explanations, M5, Olist, assistant, decisions).

export interface Metric {
  threshold?: number;
  accuracy: number; precision: number; recall: number; f1: number;
  roc_auc: number; pr_auc: number; brier: number; log_loss?: number; ece?: number;
  precision_top10pct?: number; false_alarms?: number; missed_delays?: number;
  confusion: { true_negative: number; false_positive: number; false_negative: number; true_positive: number };
}

export interface CalBin { bin: string; mean_predicted: number; observed_rate: number; count: number }
export interface ThresholdRow {
  threshold: number; precision: number; recall: number; f1: number; alerts_share: number;
  false_alarms: number; missed_delays: number; cost_per_order: number;
}

export interface ModelLab {
  label: string;
  model_version: string;
  trained_at: string;
  rows: { train: number; validation: number; test: number };
  split: string;
  split_detail: Record<string, { rows: number; start: string; end: string; late_rate: number }>;
  features: string[];
  feature_labels: Record<string, string>;
  excluded_after_delivery: string[];
  models_compared: string[];
  model_availability: Record<string, { available: boolean; detail: string }>;
  selection_rule: string;
  validation_scores: Record<string, { roc_auc: number; pr_auc: number; brier: number }>;
  chosen_model: string;
  decision: { threshold: number; cost_missed_delay: number; cost_false_alarm: number; f1_best_threshold_validation: number; rule: string };
  late_rate_test: number;
  test_results: Record<string, Metric>;
  chosen_model_test: { raw_at_0_5: Metric; calibrated_at_0_5: Metric; calibrated_at_chosen_threshold: Metric };
  curves: Record<string, { roc: number[][]; pr: number[][] }>;
  calibration: {
    method: string; brier_validation_b: Record<string, number>; raw: CalBin[]; calibrated: CalBin[];
    brier_raw: number; brier_calibrated: number; ece_raw: number; ece_calibrated: number;
  };
  threshold_curve_validation: ThresholdRow[];
  threshold_curve_test: ThresholdRow[];
  risk_bands: { high_from: number; medium_from: number; test_summary: Record<string, { orders: number; actual_late_rate: number | null; mean_predicted: number | null }> };
  conformal: {
    target_coverage: number; observed_coverage: number; q: number;
    set_share: Record<string, number>; accuracy_when_confident: Record<string, number | null>;
  };
  early_warning: {
    note: string; warned_orders: number; avg_days_of_notice: number | null; false_alarms: number; missed_delays: number;
    alert_budget: { review_share: number; orders_reviewed: number; delays_caught: number; precision: number; share_of_all_delays: number; rule_delays_caught: number }[];
  };
  monitoring: {
    by_month: { month: string; orders: number; actual_late_rate: number; mean_predicted: number; roc_auc: number | null; brier: number; psi_shipping_mode: number; psi_order_sales: number }[];
    feature_drift_train_vs_test: { feature: string; label: string; psi: number }[];
    rule_of_thumb: string; note: string;
  };
  ml_vs_rule: {
    bootstrap_auc_difference_vs_rule: { mean_difference: number; ci95: number[]; share_above_zero: number; resamples: number };
    bootstrap_auc_difference_vs_logistic: { mean_difference: number; ci95: number[]; share_above_zero: number } | null;
    within_mode_roc_auc: { shipping_mode: string; orders: number; late_rate: number; roc_auc_within_mode: number | null }[];
    shipping_mode_audit: { shipping_mode: string; orders: number; late_rate: number; scheduled_days: number; min_actual: number; max_actual: number }[];
  };
  experiments: {
    historical_reproduction: { protocol: string; reported_before: Record<string, number>; reproduced_now: Record<string, number>; matches: boolean };
    feature_ablation: { model: string; rows: { feature_set: string; n_features: number; validation_roc_auc: number; test_roc_auc: number }[] };
    rule_with_noon_cutoff?: { description: string; same_day_train_late_rate_before_noon: number | null; same_day_train_late_rate_after_noon: number | null; rule_test_roc_auc: number; model_test_roc_auc: number; bootstrap_model_minus_rule: { mean_difference: number; ci95: number[]; share_above_zero: number } };
    full_dataset_check?: { orders: number; train: number; test: number; rule_test_roc_auc: number; model_test_roc_auc: number; note: string; error?: string };
  };
  caveats: string[];
}

export interface ShapGlobal {
  model: string; explained_output: string; method: string; base_value: number; rows_explained: number;
  global_importance: { feature: string; label: string; mean_abs_shap: number }[];
  beeswarm: Record<string, { shap: number; value: string | number; norm: number }[]>;
  permutation_importance: { feature: string; label: string; auc_drop: number }[];
  stability: {
    background_swap_rank_spearman: number; background_swap_local_cosine_mean: number | null;
    background_swap_top_feature_agreement: number; shap_vs_permutation_importance_spearman: number;
    logistic_regression_comparison: { spearman_with_chosen: number; top3: string[] } | null;
    exact_vs_permutation: { rows: number; max_abs_difference: number; mean_of_max_abs_difference: number; note: string } | null;
  };
  additivity_max_error: number; caution: string;
}

export interface Contribution { feature: string; label: string; value: string | number; contribution: number; direction: string }
export interface Explanation {
  base_value: number; prediction: number; contributions: Contribution[]; top: Contribution[];
  method: string; sentence: string; caution: string;
}
export interface Prediction {
  raw_probability: number; probability: number; band: 'Low' | 'Medium' | 'High';
  prediction_set: 'late' | 'on_time' | 'uncertain' | 'empty'; prediction_set_text: string;
  alert: boolean; threshold: number; model: string; model_version: string;
  bands: { medium_min: number; high_min: number };
  explanation?: Explanation;
}

export interface Recommendation {
  code: string; text: string; source: string; evidence: Record<string, unknown>; docs: string[]; priority: number; note: string;
}

export interface Decision {
  id: number; created_at: string; dataset_id?: string; entity_type: string; entity_id: string; recommendation_code: string;
  recommendation_text: string; recommendation_source: string; evidence: Record<string, unknown>;
  model_version: string | null; risk_probability: number | null; decision: 'accepted' | 'rejected' | 'modified';
  final_action: string | null; reason: string | null; decided_by: string | null; decided_at: string;
  outcome: string | null; outcome_note: string | null; outcome_recorded_at: string | null;
}

export interface UploadModelLab {
  available: boolean;
  dataset_id?: string;
  label?: string;
  reason?: string;
  needed_columns?: {
    target: string[];
    or_derive_from?: { actual_days: string[]; scheduled_days: string[] };
    features?: string[];
  };
  chosen_model?: string;
  features?: string[];
  split?: string;
  split_type?: string;
  train_rows?: number;
  test_rows?: number;
  late_rate_test?: number;
  models_compared?: string[];
  test_results?: Record<string, Metric>;
  curves?: Record<string, { roc: number[][]; pr: number[][] }>;
  top_features?: { feature: string; auc_drop: number }[];
}

export interface AtRiskOrder {
  order_id: number; order_date: string; shipping_mode: string; scheduled_days: number; market: string; order_region: string;
  order_sales: number; actually_late: number; risk_probability: number; risk_level: string;
  raw_probability?: number; prediction_set?: string; top_factor?: string | null;
}

export interface ShipmentDetail {
  order: Record<string, string | number | boolean> & { order_id: number; in_test_period: boolean; shipping_mode: string };
  prediction: Prediction; recommendations: Recommendation[]; decisions: Decision[]; outcome_note: string;
}

export interface Unavailable { is_available: false; reason?: string; how_to?: string; data_installed?: boolean }

export interface M5Item {
  item_id: string; dept_id: string; cat_id: string; recent_daily_sales: number; forecast_daily: number; assumed_on_hand: number;
  days_of_cover: number; lead_time_demand: number; lead_time_sd: number; shortage_probability: number; reorder_point: number;
  status: 'Critical' | 'Reorder' | 'OK'; suggested_order_qty: number; actual_lead_time_demand: number;
  realised_shortage_in_lead_time: boolean; first_shortage_day: number | null; unit_price: number | null;
  longrun_daily_sales?: number; sales_stopped_flag?: boolean;
}
export interface M5Scores { mae: number; rmse: number; wape: number; rmsse: number; bias: number }
export interface M5Assumptions { stock_cover_days: number; lead_time_days: number; review_period_days: number; service_level: number; note: string }
export interface WarningQuality {
  warnings: number; realised_shortages: number; true_warnings: number; false_alarms: number; missed_shortages: number;
  precision: number | null; recall: number | null; median_days_of_notice: number | null;
}
export interface InventoryV3 {
  is_available: true; label: string;
  summary: {
    data: { store: string; state: string; items: number; days: number; first_date: string; last_date: string; sales_file: string };
    horizon_days: number; folds: (Record<string, M5Scores> & { origin_day: number; origin_date: string })[];
    mean_scores: Record<string, M5Scores>; chosen_forecast: string; evaluation: string; assumptions: M5Assumptions;
    last_window: { origin_day: number; origin_date: string };
    warning_quality: { model: WarningQuality; moving_average: WarningQuality; meaning: string };
    sales_stopped_items?: number;
    sensitivity: { stock_cover_days: number; lead_time_days: number; critical: number; reorder: number; mean_shortage_probability: number }[];
    limitations: string[];
  };
  kpis: { items: number; critical: number; reorder: number; ok: number; avg_days_of_cover: number; mean_shortage_probability: number; suggested_units: number };
  items: M5Item[];
  by_dept: { dept_id: string; items: number; critical: number; reorder: number; ok: number }[];
  options: { depts: string[]; statuses: string[] };
}
export interface M5ItemDetail {
  item: M5Item; assumptions: M5Assumptions; recommendations: Recommendation[]; decisions: Decision[];
  forecast: { date: string; day: number; sales: number; f_snaive: number; f_ma28: number; f_gbm: number }[];
  history: { date: string; day: number; sales: number }[];
}
export interface InvWhatIfV3 {
  is_available: boolean; assumptions: M5Assumptions; demand_change_pct: number;
  before: Record<string, number>; after: Record<string, number>;
  suggested_units_before: number; suggested_units_after: number; mean_shortage_probability_after: number;
  changed: { item_id: string; status_before: string; status_after: string; days_of_cover_before: number; days_of_cover_after: number;
    shortage_probability_before: number; shortage_probability_after: number; suggested_order_qty: number; worse: boolean }[];
  changed_total: number; advice: { text: string; source: string; doc?: string }[]; note: string;
}

export interface Vendor {
  vendor: string; seller_id: string; seller_state?: string; orders: number; late_orders: number; late_pct: number; avg_days_late_when_late: number | null;
  median_lead_time_days: number | null; lead_time_cv: number | null; countries: number | null; total_value_usd: number | null;
  last_delivery: string; smoothed_late_rate: number; late_part: number; severity_part: number; variability_part: number;
  risk_score: number; risk_level: 'High' | 'Medium' | 'Low'; ranked: boolean; action?: Recommendation;
}
export interface PatternRow { group: string | number; lines: number; late_rate: number; avg_days_late: number }
export interface SuppliersV3 {
  is_available: true; label: string;
  dataset?: string;
  kpis: { lines: number; late_rate_pct: number; vendors_total: number; vendors_ranked: number; high_risk_vendors: number;
    median_days_late_when_late: number | null; customer_late_rate_pct: number | null;
    customer_late_rate_when_seller_late_pct?: number | null; customer_late_rate_when_seller_on_time_pct?: number | null };
  data: { rows_used: number; first_order: string; last_order: string; overall_late_rate: number; vendors: number };
  definition: string;
  score_formula: { text: string; weights: Record<string, number> };
  weight_sensitivity: { weights: Record<string, number>; rank_spearman_vs_default: number | null; top10_overlap: number }[];
  delay_model: { available: boolean; reason?: string; chosen_model?: string; test_results?: Record<string, Metric>;
    validation_roc_auc?: Record<string, number>; test_period?: string[]; rows?: Record<string, number>; late_rate_test?: number;
    curves?: Record<string, { roc: number[][]; pr: number[][] }> };
  patterns: Record<string, PatternRow[]>;
  limitations: string[];
  vendors: Vendor[];
}
export interface VendorDetail {
  vendor: Vendor; score_formula: string; recommendations: Recommendation[]; decisions: Decision[];
  test_period_lines: { vendor: string; customer_state?: string; product_category_name?: string; po_date: string; scheduled_date: string; is_late: number; days_late: number; late_probability: number }[];
}

export interface EvidenceItem {
  id: string; kind: 'F' | 'P' | 'D' | 'R'; kind_label: string; text: string; source?: string;
  doc_id?: string; title?: string; section?: string; score?: number | null; code?: string;
}
export interface AskResp {
  question: string; answer: string; mode: string; note: string | null; retrieval_used: boolean;
  evidence: EvidenceItem[]; recommendations: Recommendation[];
  checks: { citations_used: string[]; invalid_citations: string[]; unsupported_numbers: string[]; sentences_without_citation: number; grounded: boolean };
  abstained: boolean; seconds: number;
}
export interface AssistantStatus {
  dataset_id?: string;
  llm: { provider: string; model: string; ready: boolean };
  documents: { doc_id: string; title: string; type: string; path: string; sections: string[] }[];
  sections: number; mode_explained: string; examples: string[];
}
export interface SystemStatus {
  database: boolean;
  shipment_model: { ready: boolean; name?: string; version?: string; reason?: string };
  inventory_m5: { available: boolean; reason?: string; how_to?: string };
  suppliers: { available: boolean; reason?: string; how_to?: string };
  assistant: { llm: { provider: string; model: string; ready: boolean }; knowledge_sections: number };
  decision_log: boolean;
}
export interface OverviewV3 {
  shipments: { label: string; total_orders: number; late_orders: number; late_rate_pct: number; avg_scheduled_days: number; avg_actual_days: number; first_order_date?: string; last_order_date?: string };
  inventory: { label: string; is_available: boolean; items?: number; critical?: number; reorder?: number; ok?: number; missing_reason?: string; how_to?: string };
  suppliers: { label: string; is_available: boolean; lines?: number; late_rate_pct?: number; high_risk_vendors?: number; vendors_ranked?: number; missing_reason?: string; how_to?: string };
  model: { name: string; version: string; test_roc_auc: number; rule_roc_auc: number; threshold: number; brier_calibrated: number };
  late_by_month: { month: string; orders: number; late_rate_pct: number }[];
  late_by_mode: { shipping_mode: string; scheduled_days: number; orders: number; late_rate_pct: number }[];
  findings: { type: 'Descriptive' | 'Diagnostic' | 'Predictive' | 'Prescriptive'; label: string; text: string; data_kind: string; module: string }[];
}

export interface UploadOrder {
  order_id: string;
  order_date: string;
  shipping_mode: string;
  order_region: string;
  market?: string;
  scheduled_days?: number | null;
  order_sales?: number | null;
  actually_late?: number | null;
  risk_probability: number;
  risk_pct: number;
  risk_level: 'High' | 'Medium' | 'Low';
  reasons: string[];
  top_factor?: string | null;
}

export interface UploadAtRiskResp {
  is_available: boolean;
  label: string;
  data_kind: string;
  method: 'model' | 'rule' | null;
  model_name?: string;
  band: string;
  band_counts: Record<string, number>;
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  sort_by?: string;
  sort_dir?: 'asc' | 'desc';
  orders: UploadOrder[];
  note?: string;
  missing_reason?: string;
  needs_columns?: string;
}

export interface UploadShipmentDetail {
  label: string;
  data_kind: string;
  order: {
    order_id: string;
    order_date: string;
    shipping_mode: string;
    order_region: string;
    market: string;
    scheduled_days: number | null;
    actual_days: number | null;
    order_sales: number | null;
    actually_late: number | null;
    in_test_period: boolean;
  };
  prediction: Prediction & { method?: 'model' | 'rule' };
  recommendations: Recommendation[];
  decisions: Decision[];
  outcome_note: string;
}

export interface UploadItemDetail {
  label: string;
  data_kind: string;
  item: InvItem & { reorder_point?: number; safety_days?: number };
  rules: Record<string, string>;
  recommendations: Recommendation[];
  decisions: Decision[];
}

export interface UploadVendorDetail {
  label: string;
  data_kind: string;
  vendor: Supplier;
  score_formula: string;
  recommendations: Recommendation[];
  decisions: Decision[];
  recent_orders: {
    order_id: string;
    order_date: string;
    shipping_mode: string;
    actual_lead_days: number | null;
    promised_lead_days: number | null;
    is_late: number | null;
  }[];
}
