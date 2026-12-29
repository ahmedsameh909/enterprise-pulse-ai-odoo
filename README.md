# EnterprisePulse — Canonical Database Schema & Data Dictionary (Sections 1–8)

![Odoo Version](https://img.shields.io/badge/Odoo-18.0-purple.svg)
![Python](https://img.shields.io/badge/Python-3.12%2B-blue.svg)
![License](https://img.shields.io/badge/License-LGPL--3-green.svg)
![Status](https://img.shields.io/badge/Status-Sections_1--8_Implemented-brightgreen.svg)

**EnterprisePulse** implements Sections 1 through 8 of the canonical database schema, data dictionary, and Odoo implementation contract: Shared Business Entities, Operational Transactions, Inventory & Replenishment, Operational Context, Time Series & KPIs, and External Dataset Mapping.

---

## 🏛️ Architecture & Unified UI Pattern

### Business overview

After upgrading to `18.0.1.4.0`, open **EnterprisePulse → Dashboard** or **Dashboards → EnterprisePulse**. The overview uses the current company and Odoo sales permissions. It leaves the standard spreadsheet dashboards available.

![EnterprisePulse business overview](docs/Enterprise-Pulse-Dashboard.png)

- The initial selection covers 30 days ending on the latest confirmed order in the warehouse with the most orders. Choose another warehouse, all warehouses or a custom range up to three years. The comparison covers the immediately preceding period in the user's time zone. **All history** spans confirmed sales, purchases, completed transfers and stock snapshots, including procurement before the first sale. It has no prior comparison.
- The overview includes confirmed orders in company currency. Revenue is the untaxed order amount after discounts. Gross profit sums the profit on sales lines. Average order value divides revenue by order count. These figures describe orders, including those awaiting invoicing.
- Switch the chart metric or compare channels by revenue or order count. Select a card, channel, product or stock status to open its records. Users with export permission can download daily sales as CSV.
- Stock uses the latest snapshot batch for each warehouse's main location through the selected end date. Low stock means positive availability at or below the reorder point. Out of stock means zero or negative availability. Counts represent product and location pairs.

### Exploring the dashboard

The expand button beside Refresh hides Odoo's navigation for presentations. The expand button on an individual chart enlarges that chart. Press Escape to return. The dashboard only loads detailed reports when requested and refreshes them when you change filters.

| Tab | What you can explore |
| --- | --- |
| Sales & products | Product, department, day, channel and warehouse. [Example department chart](docs/Enterprise-Pulse-Departments.png) |
| Customers | Active and repeat customers, loyalty segments and walk-in orders. Repeat customers have at least two orders during the selected period. |
| Inventory | Available, reserved and on-hand quantities, reorder gaps, stockout risk, low or depleted stock and dated snapshots. Historical totals use the snapshots recorded that day. |
| Purchasing | Confirmed purchases by order date, supplier spend, lead time and receipt punctuality. |
| Fulfillment | Deliveries, late arrivals, customer returns, returned products and supplier receipts by completion date. A delivery is late when it finishes after its expected delivery time. The sales overview attributes returned units to the original order date. |
| All reports | Search the EnterprisePulse menus available to your account. These open native Odoo lists with their own filters. |

Select a metric and choose **Top 8**, **Current page** or **All results** on ranked charts. Search across all rows, sort by column, or choose a page size. A row or data point opens its underlying Odoo records. **Export** downloads the entire filtered table as CSV, including rows beyond the visible page. The overview exports daily sales. Purchasing, transfers and exports depend on the user's access rights.

### Loading the demo market

A Settings administrator can open **EnterprisePulse → Dashboard → Load Demo Market Data** in a dedicated training database. Verify the displayed company and database, type the database name, then press **Load Demo Market Data**. Installation and upgrades leave the market data untouched. This operation generates synthetic records in the current database. It changes sales, stock and valuation totals and needs several GB of storage.

The window shows the current stage. You can close it while the import runs and reopen it to check progress. After completion, select **El Midan Hypermarket (HM1)** and **Last 3 years**. The [training guide](demo/hypermarket/README.md) explains how to designate a sandbox, resume interrupted work and check the results.

### Enterprise Pulse fields on the main form
Enterprise Pulse fields appear directly on the form sheet, below the existing content. They stay visible when users switch tabs.

- Extended Odoo forms show model-specific fields alongside source and audit details.
- Custom forms show the source dataset, source record ID and active status alongside the creation and update dates.
- Source datasets, field mappings and data quality flags show only the two dates in the audit section.

### Sales module reporting schema

Install or upgrade the module to 18.0.1.2.0 or later to create 20 PostgreSQL views under `enterprise_pulse`. The definitions in [reporting_views.sql](data/reporting_views.sql) follow the non-prediction sections of the ER diagram. Odoo keeps its existing tables, primary keys and foreign keys. The reporting views expose the corresponding IDs under the diagram's column names.

| Area | Views |
| --- | --- |
| Master data | `companies`, `locations`, `product_categories`, `products`, `customers` |
| Purchasing | `suppliers`, `purchase_orders`, `purchase_order_items`, `supplier_deliveries` |
| Sales | `sales_orders`, `sales_order_items` |
| Inventory | `inventory_stock`, `inventory_movements` |
| Store sales | `stores`, `product_family`, `store_family_daily_sales`, `sales_daily_aggregates`, `sales_time_series` |
| Data integration | `source_datasets`, `source_field_mappings` |

Use Odoo to edit records. A reporting query can join orders to their products directly.

```sql
SELECT o.order_id, o.order_date, p.sku, i.quantity, i.revenue, i.cost, i.profit, i.returned_quantity
FROM enterprise_pulse.sales_orders o
JOIN enterprise_pulse.sales_order_items i USING (order_id)
JOIN enterprise_pulse.products p USING (product_id)
WHERE o.status = 'sale'
ORDER BY o.order_date DESC, i.order_item_id
LIMIT 50;
```

- Products use variant IDs and template list prices. Shared products use the standard cost of the first company by ID. Customer and supplier roles can overlap.
- Order status follows native Odoo state, including drafts and cancellations. Line discounts are percentages. Costs and revenues are line totals in the order currency. Amounts exclude tax at line level and include it at order level. Sections and notes are excluded from item counts.
- Promised delivery uses the sales commitment date. Actual delivery uses the first completed customer delivery. Returned quantity counts completed physical returns in the line unit of measure. Returns are separate from the original sales amounts.
- Supplier deliveries group stock moves by receipt and purchase order. The first move ID identifies the pair. Received quantity sums completed move quantities in their recorded units.
- Stock uses the latest active snapshot for each product and location. Inventory movements use completed moves. Create or import snapshots under **Inventory → Inventory Stock**.
- **Time Series & Store Sales** contains Stores, Product Families and Store-Family Daily Sales. Upgrades link existing location and family data to these dimensions, retaining imported values. Rows without an original location can be assigned a store manually.
- Source file paths are metadata. The reporting period uses the date range when available and otherwise the time grain.

---

## 📦 Implemented Layers (Sections 1–8)

### Layer 1: Shared Business Entities (Master Data)
- **`companies` (`res.company`)**: `industry`, `description`, plus standard provenance block.
- **`customers` & `suppliers` (`res.partner`)**: `customer_type`, `customer_segment`, `supplier_type`, `contact_person`, `lead_time_days`.
- **`product_categories` (`product.category`)**: `company_id`, computed hierarchy `level`, `description`, `source_category_code`.
- **`departments` (`enterprise.department`)**: Operational departments, hierarchies (`parent_department_id`), and source codes.
- **`products` (`product.template` / `product.product`)**: `department_id`, canonical `unit_cost`, `unit_price`, `shelf_life_days`, `source_product_code`.
- **`locations` (`stock.location` / `stock.warehouse`)**: `location_type`, `market`, `region`, `country_id`, `state_id`, `city`, `latitude`, `longitude`, `source_location_code`.
- **`time_periods` (`time.period`)**: Canonical calendar dimension across day, week, month, quarter, and year grains with automatic generator.

### Layer 2: Operational Transactions
- **`sales_orders` (`sale.order`)**: `location_id`, `order_status`, `shipping_method`, `payment_status`, `sales_channel`, `discount_amount`, `delivery_amount`, `is_anonymous`.
- **`sales_order_items` (`sale.order.line`)**: `location_id`, `discount_amount`, `discount_rate`, `revenue`, `cost_amount`, `profit`, `profit_margin`, `tax_amount`, `returned_quantity`.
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
Access rules configured in `security/ir.model.access.csv` provide standard access permissions for internal users (`base.group_user`) across all 20 custom models. SQL reporting operates outside Odoo record rules. Use a dedicated read-only database role for reporting and limit its access to the intended data.
