# EnterprisePulse — Canonical Database Schema & Data Dictionary (Sections 1–8)

![Odoo Version](https://img.shields.io/badge/Odoo-18.0-purple.svg)
![Python](https://img.shields.io/badge/Python-3.12%2B-blue.svg)
![License](https://img.shields.io/badge/License-LGPL--3-green.svg)
![Status](https://img.shields.io/badge/Status-Sections_1--8_Implemented-brightgreen.svg)

**EnterprisePulse** implements Sections 1 through 8 of the canonical database schema, data dictionary, and Odoo implementation contract: Shared Business Entities, Operational Transactions, Inventory & Replenishment, Operational Context, Time Series & KPIs, and External Dataset Mapping.

---

## 🏛️ Architecture & Unified UI Pattern

### Unified UI Pattern: "Enterprise Pulse Data Context"
Every extended native model and custom canonical model includes a dedicated `<page string="Enterprise Pulse Data Context">` tab containing:
- **Standard Provenance & Audit Block** (via `enterprisepulse.abstract.model`):
  - `source_dataset_id` (Many2one to `source.dataset`)
  - `source_record_id` (Char)
  - `is_active` (Boolean)
  - `create_date` (Created At)
  - `write_date` (Updated At)
- **Model-Specific Canonical Features**

---

## 📦 Implemented Layers (Sections 1–8)

### Layer 1: Shared Business Entities (Master Data)
- **`companies` (`res.company`)**: `industry`, `description`, plus standard provenance block.
- **`customers` & `suppliers` (`res.partner`)**: `customer_type`, `customer_segment`, `supplier_type`, `lead_time_days`.
- **`product_categories` (`product.category`)**: `company_id`, computed hierarchy `level`, `source_category_code`.
- **`departments` (`enterprise.department`)**: Operational departments, hierarchies (`parent_department_id`), and source codes.
- **`products` (`product.template` / `product.product`)**: `department_id`, canonical `unit_cost`, `unit_price`, `shelf_life_days`, `source_product_code`.
- **`locations` (`stock.location` / `stock.warehouse`)**: `location_type`, `market`, `region`, `country_id`, `state_id`, `city`, `latitude`, `longitude`, `source_location_code`.
- **`time_periods` (`time.period`)**: Canonical calendar dimension across day, week, month, quarter, and year grains with automatic generator.

### Layer 2: Operational Transactions
- **`sales_orders` (`sale.order`)**: `location_id`, `order_status`, `payment_status`, `sales_channel`, `discount_amount`, `delivery_amount`, `is_anonymous`.
- **`sales_order_items` (`sale.order.line`)**: `location_id`, `discount_amount`, `discount_rate`, `revenue`, `cost_amount`, `profit`, `profit_margin`, `tax_amount` (zero-division safe).
- **`shipments` & `supplier_deliveries` (`stock.picking`)**: `shipment_number`, `shipping_mode`, `shipping_date`, `expected_delivery_date`, `actual_delivery_date`, `days_for_shipment_scheduled`, `days_for_shipping_real`, `delivery_status`, `carrier_name`, `tracking_number`, `quantity_received`.
- **`inventory_movements` (`stock.move` / `stock.move.line`)**: `movement_type` (receipt, delivery, internal transfer, adjustment, return).
- **`purchase_orders` & `purchase_order_items` (`purchase.order` / `purchase.order.line`)**: `location_id`, `actual_receipt_date`, `purchase_status`, `expected_receipt_date`.
- **`product_suppliers` (`product.supplier.info`)**: Supplier lead times, unit costs, MOQ, order multiple, and preferred supplier flag.

### Layer 3: Inventory and Operational Context
- **`inventory_stock_snapshots` (`inventory.stock.snapshot`)**: Point-in-time stock levels, available, reserved, incoming/outgoing, reorder point, safety stock, backorder flag, and stockout flag.
- **`stockout_observations` (`stockout.observation`)**: Ground-truth stockout evidence, available stock at observation, and demand signals.
- **`inventory_flow` (`inventory.flow`)**: Normalized operational inventory flow tracking.
- **`inventory_policy_params` (`inventory.policy.params`)**: Service levels, review periods, safety stock, reorder thresholds, and validity windows.
- **`supply_risk_profile` (`supply.risk.profile`)**: Lead time variability, supplier risk scores, and potential stockout risks.
- **`sales_forecast_windows` (`sales.forecast.window`)**: Reusable planning forecast horizons and origins.
- **`weather_context` (`weather.context`)**: Observation and forecast weather features (temperature, precipitation, wind speed).
- **`commercial_context` (`commercial.context`)**: Promotions, marketing campaigns, events, and advance notice tracking.

### Layer 4: Analytics and Time Series
- **`sales_daily_aggregates` (`sales.daily.aggregate`)**: Company × location × product × category daily totals (`sales_amount`, `units_sold`, `order_count`, `profit_amount`).
- **`sales_time_series` (`sales.time.series`)**: Canonical multi-grain time series observations for demand and revenue analysis.
- **`store_family_daily_sales` (`store.family.daily.sales`)**: Store × product family daily sales with promo and external indicator support.
- **`supplier_monthly_kpis` (`supplier.monthly.kpi`)**: Monthly supplier lead time, cost, defect rate, and on-time delivery rates.

### Layer 5: External Data Integration
- **`source_datasets` (`source.dataset`)**: Dataset provenance catalogue (e.g. DataCo, Online Retail II, Rossmann, M5) with status lifecycle.
- **`source_field_mappings` (`source.field.mapping`)**: Canonical mapping dictionary, transformations, and data type specifications.
- **`data_quality_flags` (`data.quality.flag`)**: Automated profiling and validation flag tracker with severity and resolution states.

---

## 🔒 Security & Access Control
Access rules configured in `security/ir.model.access.csv` provide standard access permissions for internal users (`base.group_user`) across all 18 custom models.
