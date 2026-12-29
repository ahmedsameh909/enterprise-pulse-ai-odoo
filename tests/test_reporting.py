from datetime import date

from odoo.tests import TransactionCase


class TestEnterprisePulseReporting(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env['res.partner'].create({'name': 'Retail partner'})
        cls.product = cls.env['product.product'].create({
            'name': 'Tea', 'default_code': 'TEA-01', 'standard_price': 12, 'list_price': 20,
        })
        cls.stock = cls.env.ref('stock.stock_location_stock')

    def test_reporting_columns(self):
        expected = {
            'companies': 'company_id name industry description created_at',
            'locations': 'location_id company_id name type address city region country latitude longitude',
            'product_categories': 'category_id name parent_category_id description',
            'products': 'product_id company_id category_id name sku description unit_price cost_price weight is_active',
            'customers': 'customer_id name email phone segment created_at',
            'suppliers': 'supplier_id name contact_person email phone country is_active',
            'purchase_orders': 'po_id supplier_id company_id order_date expected_delivery_date status total_amount',
            'purchase_order_items': 'po_item_id po_id product_id quantity unit_cost total_cost',
            'supplier_deliveries': 'delivery_id po_id supplier_id delivery_date received_quantity status',
            'sales_orders': ('order_id customer_id company_id location_id order_date status total_amount shipping_method '
                             'promised_delivery_date actual_delivery_date discount_amount notes'),
            'sales_order_items': 'order_item_id order_id product_id quantity unit_price discount revenue cost profit returned_quantity',
            'inventory_stock': 'stock_id product_id location_id quantity_on_hand reserved_quantity reorder_level last_updated',
            'inventory_movements': 'movement_id product_id location_id movement_type quantity movement_date reference_id notes',
            'sales_daily_aggregates': 'agg_id date product_id location_id sales_amount units_sold orders_count',
            'sales_time_series': 'ts_id date product_id location_id sales_amount units_sold revenue price seasonal_indicator',
            'stores': 'store_id name region city state type',
            'product_family': 'family_id name description',
            'store_family_daily_sales': 'sf_id date store_id product_family_id sales on_promotion oil_price holiday_flag',
            'source_datasets': 'dataset_id name description source_type time_period file_path status',
            'source_field_mappings': 'mapping_id dataset_id source_column canonical_field transformation_rule is_required',
        }
        self.env.cr.execute("""
            SELECT table_name, string_agg(column_name, ' ' ORDER BY ordinal_position)
            FROM information_schema.columns WHERE table_schema = 'enterprise_pulse'
            GROUP BY table_name
        """)
        actual = dict(self.env.cr.fetchall())
        for table, columns in expected.items():
            with self.subTest(table=table):
                self.assertEqual(actual.get(table), columns)

    def test_sale_amounts_and_physical_returns(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'location_id': self.stock.id, 'shipping_method': 'Express',
        })
        line = self.env['sale.order.line'].create({
            'order_id': order.id, 'product_id': self.product.id,
            'product_uom_qty': 2, 'price_unit': 20, 'discount': 10, 'tax_id': False,
        })
        self.env['sale.order.line'].create({
            'order_id': order.id, 'display_type': 'line_note', 'name': 'No packaging',
        })
        self.assertEqual(line.cost_amount, 24)
        line.product_uom_qty = 4
        self.assertEqual((line.revenue, line.cost_amount, line.profit), (72, 48, 24))
        order.action_confirm()
        self.assertEqual(order.order_status, 'done' if order.locked else 'sale')
        delivery = order.picking_ids
        delivery.move_ids.quantity = 4
        delivery.button_validate()
        self.assertTrue(order.effective_date)
        wizard = self.env['stock.return.picking'].with_context(
            active_model='stock.picking', active_id=delivery.id, active_ids=delivery.ids,
        ).create({})
        wizard.product_return_moves.quantity = 1
        returned = wizard._create_return()
        self.assertEqual(line.returned_quantity, 0)
        returned.move_ids.quantity = 1
        returned.button_validate()
        self.assertEqual(line.returned_quantity, 1)
        self.env.flush_all()
        self.env.cr.execute("""
            SELECT o.shipping_method, c.customer_id, i.quantity, i.cost, i.profit, i.returned_quantity, p.sku
            FROM enterprise_pulse.sales_orders o
            JOIN enterprise_pulse.customers c USING (customer_id)
            JOIN enterprise_pulse.sales_order_items i USING (order_id)
            JOIN enterprise_pulse.products p USING (product_id)
            WHERE o.order_id = %s
        """, [order.id])
        self.assertEqual(self.env.cr.fetchall(), [('Express', self.partner.id, 4, 48, 24, 1, 'TEA-01')])
        self.env.cr.execute("""
            SELECT movement_type, location_id FROM enterprise_pulse.inventory_movements WHERE movement_id = %s
        """, [returned.move_ids.id])
        self.assertEqual(self.env.cr.fetchone(), ('return', self.stock.id))

    def test_purchase_delivery(self):
        order = self.env['purchase.order'].create({'partner_id': self.partner.id})
        self.env['purchase.order.line'].create({
            'order_id': order.id, 'product_id': self.product.id, 'product_qty': 8,
            'price_unit': 12, 'taxes_id': False,
        })
        order.button_confirm()
        receipt = order.picking_ids
        self.assertEqual(receipt.quantity_received, 0)
        receipt.move_ids.quantity = 8
        receipt.button_validate()
        self.assertEqual(receipt.quantity_received, 8)
        self.env.flush_all()
        self.env.cr.execute("""
            SELECT s.supplier_id, l.total_cost, d.received_quantity, d.delivery_date
            FROM enterprise_pulse.purchase_orders p
            JOIN enterprise_pulse.purchase_order_items l USING (po_id)
            JOIN enterprise_pulse.supplier_deliveries d USING (po_id, supplier_id)
            JOIN enterprise_pulse.suppliers s USING (supplier_id)
            WHERE p.po_id = %s
        """, [order.id])
        self.assertEqual(self.env.cr.fetchone(), (self.partner.id, 96, 8, receipt.date_done))

    def test_store_family_and_stock(self):
        store = self.env['enterprise.store'].create({'name': 'North', 'location_id': self.stock.id})
        family = self.env['enterprise.product.family'].create({'name': 'Reporting test products'})
        sale = self.env['store.family.daily.sales'].create({
            'date': date.today(), 'store_id': store.id, 'product_family_id': family.id,
            'sales': 400, 'onpromotion': 2,
        })
        self.assertIn(sale, store.daily_sale_ids)
        self.assertIn(sale, family.daily_sale_ids)
        for qty in (30, 24):
            latest = self.env['inventory.stock.snapshot'].create({
                'product_id': self.product.id, 'location_id': self.stock.id, 'on_hand_quantity': qty,
            })
        self.env.flush_all()
        self.env.cr.execute("""
            SELECT s.name, f.name, d.on_promotion
            FROM enterprise_pulse.store_family_daily_sales d
            JOIN enterprise_pulse.stores s USING (store_id)
            JOIN enterprise_pulse.product_family f ON f.family_id = d.product_family_id
            WHERE d.sf_id = %s
        """, [sale.id])
        self.assertEqual(self.env.cr.fetchone(), (store.name, family.name, 2))
        self.env.cr.execute("""
            SELECT stock_id, quantity_on_hand FROM enterprise_pulse.inventory_stock
            WHERE product_id = %s AND location_id = %s
        """, [self.product.id, self.stock.id])
        self.assertEqual(self.env.cr.fetchall(), [(latest.id, 24)])

    def test_dataset_mapping(self):
        dataset = self.env['source.dataset'].create({
            'name': 'Store sales', 'source_type': 'ERP', 'file_path': 'store/sales.csv',
            'time_start': '2026-05-01', 'time_end': '2026-05-31',
        })
        mapping = self.env['source.field.mapping'].create({
            'dataset_id': dataset.id, 'source_column_name': 'sold_qty',
            'canonical_table': 'sales_order_items', 'canonical_field': 'quantity', 'is_required': True,
        })
        self.env.flush_all()
        self.env.cr.execute("""
            SELECT d.source_type, d.file_path, d.time_period, m.source_column, m.canonical_field
            FROM enterprise_pulse.source_datasets d
            JOIN enterprise_pulse.source_field_mappings m USING (dataset_id)
            WHERE m.mapping_id = %s
        """, [mapping.id])
        self.assertEqual(self.env.cr.fetchone(), (
            'ERP', 'store/sales.csv', '2026-05-01 / 2026-05-31', 'sold_qty', 'quantity',
        ))
