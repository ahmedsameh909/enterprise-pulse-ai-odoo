def migrate(cr, version):
    # Keep imported names, locations and explicitly recorded receipt quantities.
    cr.execute("""
        UPDATE product_category SET level = array_length(string_to_array(trim(both '/' FROM parent_path), '/'), 1)
        WHERE parent_path IS NOT NULL AND COALESCE(level, 0) = 0;

        UPDATE stock_picking p SET quantity_received = receipt.quantity
        FROM (
            SELECT m.picking_id, sum(m.quantity) AS quantity
            FROM stock_move m
            JOIN stock_location src ON src.id = m.location_id
            WHERE m.state = 'done' AND src.usage = 'supplier'
            GROUP BY m.picking_id
        ) receipt
        WHERE receipt.picking_id = p.id AND p.quantity_received IS NULL;

        INSERT INTO enterprise_product_family (name, is_active, create_date, write_date)
        SELECT DISTINCT family_name, true, (now() AT TIME ZONE 'UTC'), (now() AT TIME ZONE 'UTC')
        FROM store_family_daily_sales
        WHERE product_family_id IS NULL AND trim(family_name) <> ''
        ON CONFLICT (name) DO NOTHING;

        UPDATE store_family_daily_sales s SET product_family_id = f.id
        FROM enterprise_product_family f
        WHERE s.product_family_id IS NULL AND s.family_name = f.name;

        INSERT INTO enterprise_store
            (name, company_id, location_id, region, city, state_id, store_type, is_active, create_date, write_date)
        SELECT DISTINCT l.name, s.company_id, l.id, l.region, l.city, l.state_id, l.location_type,
                        true, (now() AT TIME ZONE 'UTC'), (now() AT TIME ZONE 'UTC')
        FROM store_family_daily_sales s
        JOIN stock_location l ON l.id = s.location_id
        WHERE s.store_id IS NULL AND NOT EXISTS (
            SELECT 1 FROM enterprise_store st WHERE st.location_id = l.id
                AND st.company_id IS NOT DISTINCT FROM s.company_id
        );

        UPDATE store_family_daily_sales s SET store_id = st.id
        FROM enterprise_store st
        WHERE s.store_id IS NULL AND s.location_id = st.location_id
            AND s.company_id IS NOT DISTINCT FROM st.company_id;
    """)
