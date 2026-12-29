-- Keep the public Odoo tables as the source of truth. Names in this schema
-- follow the Enterprise Pulse diagram, including the two native name clashes.
CREATE SCHEMA IF NOT EXISTS enterprise_pulse;

CREATE OR REPLACE VIEW enterprise_pulse.companies AS
SELECT id AS company_id, name, industry, description, create_date AS created_at
FROM res_company;

CREATE OR REPLACE VIEW enterprise_pulse.locations AS
SELECT l.id AS location_id, l.company_id, l.name, COALESCE(l.location_type, l.usage) AS type,
       l.address, l.city, l.region, c.name->>'en_US' AS country, l.latitude, l.longitude
FROM stock_location l
LEFT JOIN res_country c ON c.id = l.country_id;

CREATE OR REPLACE VIEW enterprise_pulse.product_categories AS
SELECT id AS category_id, name, parent_id AS parent_category_id, description
FROM product_category;

CREATE OR REPLACE VIEW enterprise_pulse.products AS
SELECT p.id AS product_id, t.company_id, t.categ_id AS category_id, t.name->>'en_US' AS name,
       p.default_code AS sku, t.description->>'en_US' AS description, t.list_price AS unit_price,
       COALESCE((p.standard_price->>COALESCE(t.company_id, (SELECT min(id) FROM res_company))::text)::numeric, 0) AS cost_price,
       COALESCE(p.weight, 0) AS weight, (p.active AND t.active AND p.is_active AND t.is_active) AS is_active
FROM product_product p
JOIN product_template t ON t.id = p.product_tmpl_id;

-- A contact can have both roles. Include partners on draft/imported orders too.
CREATE OR REPLACE VIEW enterprise_pulse.customers AS
SELECT p.id AS customer_id, p.name, p.email, p.phone, COALESCE(p.customer_segment, p.segment) AS segment,
       p.create_date AS created_at
FROM res_partner p
WHERE p.customer_rank > 0 OR p.customer_type IS NOT NULL OR p.customer_segment IS NOT NULL
   OR p.segment IS NOT NULL OR EXISTS (SELECT 1 FROM sale_order o WHERE o.partner_id = p.id);

CREATE OR REPLACE VIEW enterprise_pulse.suppliers AS
SELECT p.id AS supplier_id, p.name, p.contact_person, p.email, p.phone, c.name->>'en_US' AS country,
       (p.active AND p.is_active) AS is_active
FROM res_partner p
LEFT JOIN res_country c ON c.id = p.country_id
WHERE p.supplier_rank > 0 OR p.supplier_type IS NOT NULL OR p.contact_person IS NOT NULL
   OR EXISTS (SELECT 1 FROM purchase_order o WHERE o.partner_id = p.id);

CREATE OR REPLACE VIEW enterprise_pulse.purchase_orders AS
SELECT id AS po_id, partner_id AS supplier_id, company_id, date_order AS order_date,
       date_planned AS expected_delivery_date, state AS status, amount_total AS total_amount
FROM purchase_order;

CREATE OR REPLACE VIEW enterprise_pulse.purchase_order_items AS
SELECT id AS po_item_id, order_id AS po_id, product_id, product_qty AS quantity,
       price_unit AS unit_cost, price_subtotal AS total_cost
FROM purchase_order_line
WHERE display_type IS NULL AND product_id IS NOT NULL;

-- One receipt can contain lines from several POs. Use the first move of
-- each receipt/PO pair as its unique key and count only completed quantities.
CREATE OR REPLACE VIEW enterprise_pulse.supplier_deliveries AS
SELECT min(m.id) AS delivery_id, po.id AS po_id, po.partner_id AS supplier_id,
       COALESCE(p.actual_delivery_date, p.date_done) AS delivery_date,
       sum(CASE WHEN m.state = 'done' THEN m.quantity ELSE 0 END) AS received_quantity,
       COALESCE(p.delivery_status, p.state) AS status
FROM stock_picking p
JOIN stock_move m ON m.picking_id = p.id
JOIN stock_location src ON src.id = m.location_id AND src.usage = 'supplier'
JOIN purchase_order_line l ON l.id = m.purchase_line_id
JOIN purchase_order po ON po.id = l.order_id
GROUP BY p.id, po.id;

CREATE OR REPLACE VIEW enterprise_pulse.sales_orders AS
SELECT id AS order_id, partner_id AS customer_id, company_id, location_id, date_order AS order_date,
       state AS status, amount_total AS total_amount, shipping_method,
       commitment_date AS promised_delivery_date, effective_date AS actual_delivery_date,
       COALESCE(discount_amount, 0) AS discount_amount, note AS notes
FROM sale_order;

CREATE OR REPLACE VIEW enterprise_pulse.sales_order_items AS
SELECT id AS order_item_id, order_id, product_id, product_uom_qty AS quantity, price_unit AS unit_price,
       discount, revenue, cost_amount AS cost, profit, returned_quantity
FROM sale_order_line
WHERE display_type IS NULL AND product_id IS NOT NULL;

-- Use the most recent active snapshot for each product and location.
CREATE OR REPLACE VIEW enterprise_pulse.inventory_stock AS
SELECT DISTINCT ON (product_id, location_id)
       id AS stock_id, product_id, location_id, on_hand_quantity AS quantity_on_hand,
       reserved_quantity, reorder_point AS reorder_level, snapshot_date AS last_updated
FROM inventory_stock_snapshot
WHERE is_active
ORDER BY product_id, location_id, snapshot_date DESC, id DESC;

CREATE OR REPLACE VIEW enterprise_pulse.inventory_movements AS
SELECT m.id AS movement_id, m.product_id,
       CASE WHEN src.usage = 'internal' THEN m.location_id ELSE m.location_dest_id END AS location_id,
       COALESCE(m.movement_type, CASE
           WHEN m.origin_returned_move_id IS NOT NULL OR src.usage = 'customer' THEN 'return'
           WHEN m.is_inventory OR 'inventory' IN (src.usage, dst.usage) THEN 'adjustment'
           WHEN src.usage = 'supplier' THEN 'receipt'
           WHEN dst.usage = 'customer' THEN 'delivery'
           ELSE 'transfer' END) AS movement_type,
       m.quantity, m.date AS movement_date, m.reference AS reference_id, m.movement_notes AS notes
FROM stock_move m
JOIN stock_location src ON src.id = m.location_id
JOIN stock_location dst ON dst.id = m.location_dest_id
WHERE m.state = 'done';

CREATE OR REPLACE VIEW enterprise_pulse.sales_daily_aggregates AS
SELECT id AS agg_id, date, product_id, location_id, sales_amount, units_sold, order_count AS orders_count
FROM sales_daily_aggregate;

CREATE OR REPLACE VIEW enterprise_pulse.sales_time_series AS
SELECT id AS ts_id, date, product_id, location_id, sales_amount, units_sold, revenue, price, seasonal_indicator
FROM public.sales_time_series;

CREATE OR REPLACE VIEW enterprise_pulse.stores AS
SELECT s.id AS store_id, s.name, s.region, s.city, state.name AS state, s.store_type AS type
FROM enterprise_store s
LEFT JOIN res_country_state state ON state.id = s.state_id;

CREATE OR REPLACE VIEW enterprise_pulse.product_family AS
SELECT id AS family_id, name, description
FROM enterprise_product_family;

CREATE OR REPLACE VIEW enterprise_pulse.store_family_daily_sales AS
SELECT id AS sf_id, date, store_id, product_family_id, sales, onpromotion AS on_promotion, oil_price, holiday_flag
FROM public.store_family_daily_sales;

CREATE OR REPLACE VIEW enterprise_pulse.source_datasets AS
SELECT id AS dataset_id, name, description, source_type,
       COALESCE(NULLIF(concat_ws(' / ', to_char(time_start, 'YYYY-MM-DD'), to_char(time_end, 'YYYY-MM-DD')), ''), time_grain) AS time_period,
       file_path, status
FROM source_dataset;

CREATE OR REPLACE VIEW enterprise_pulse.source_field_mappings AS
SELECT id AS mapping_id, dataset_id, source_column_name AS source_column, canonical_field, transformation_rule, is_required
FROM source_field_mapping;
