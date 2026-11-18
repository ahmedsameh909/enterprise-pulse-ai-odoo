from datetime import date, datetime
from odoo.tests import TransactionCase


class TestEnterprisePulseCanonicalSchema(TransactionCase):

    def setUp(self):
        super().setUp()
        self.company = self.env.company

        # 1. Source Dataset (Layer 5)
        self.dataset = self.env['source.dataset'].create({
            'name': 'Online Retail II Ingestion',
            'source_provider': 'UCI ML Repository',
            'time_grain': 'transaction',
            'file_format': 'csv',
            'status': 'mapped',
        })

        # 2. Shared Master Entities (Layer 1)
        self.department = self.env['enterprise.department'].create({
            'name': 'Electronics',
            'company_id': self.company.id,
            'source_department_code': 'DEP-ELEC',
            'source_dataset_id': self.dataset.id,
        })

        self.category = self.env['product.category'].create({
            'name': 'Consumer Tech',
            'company_id': self.company.id,
            'source_category_code': 'CAT-TECH',
        })

        self.product_tmpl = self.env['product.template'].create({
            'name': 'Smart Sensor Pro',
            'categ_id': self.category.id,
            'department_id': self.department.id,
            'default_code': 'SKU-SS-001',
            'source_product_code': 'EXT-SS-001',
            'shelf_life_days': 365,
            'list_price': 100.0,
            'standard_price': 60.0,
            'source_dataset_id': self.dataset.id,
            'source_record_id': 'prod-001',
        })
        self.product = self.product_tmpl.product_variant_id

        self.customer = self.env['res.partner'].create({
            'name': 'Acme Retail Corp',
            'customer_type': 'corporate',
            'customer_segment': 'Corporate Tech',
            'company_id': self.company.id,
            'source_dataset_id': self.dataset.id,
            'source_record_id': 'cust-001',
        })

        self.supplier = self.env['res.partner'].create({
            'name': 'Global Microchips Inc',
            'supplier_type': 'Component Manufacturer',
            'lead_time_days': 14,
            'company_id': self.company.id,
            'source_dataset_id': self.dataset.id,
            'source_record_id': 'supp-001',
        })

        self.country = self.env.ref('base.eg', raise_if_not_found=False) or self.env['res.country'].search([], limit=1)
        self.state = self.env['res.country.state'].search([('country_id', '=', self.country.id)], limit=1) if self.country else False

        self.location = self.env['stock.location'].create({
            'name': 'Main Storage Node',
            'location_type': 'Distribution Center',
            'market': 'EMEA North',
            'region': 'EMEA',
            'country_id': self.country.id if self.country else False,
            'state_id': self.state.id if self.state else False,
            'city': 'Cairo',
            'latitude': 30.0444,
            'longitude': 31.2357,
            'source_location_code': 'LOC-CAI-01',
            'source_dataset_id': self.dataset.id,
            'source_record_id': 'loc-001',
        })

    def test_01_master_data_provenance_and_hierarchy(self):
        """Test Layer 1: Master Entities and Abstract Model Provenance"""
        self.assertEqual(self.product_tmpl.department_id, self.department)
        self.assertEqual(self.product_tmpl.unit_price, 100.0)
        self.assertEqual(self.product_tmpl.unit_cost, 60.0)
        self.assertEqual(self.product_tmpl.source_record_id, 'prod-001')
        self.assertTrue(self.product_tmpl.is_active)
        self.assertEqual(self.customer.customer_segment, 'Corporate Tech')
        self.assertEqual(self.supplier.lead_time_days, 14)
        self.assertEqual(self.location.city, 'Cairo')
        self.assertEqual(self.location.market, 'EMEA North')
        self.assertEqual(self.category.level, 1)

    def test_02_time_periods_generation(self):
        """Test Layer 1: Canonical Time Periods Generator"""
        time_period_model = self.env['time.period']
        periods = time_period_model.generate_days(date(2026, 1, 1), date(2026, 1, 5))
        self.assertEqual(len(periods), 5)
        day_1 = periods.filtered(lambda p: p.period_start == date(2026, 1, 1))
        self.assertTrue(day_1)
        self.assertEqual(day_1.grain, 'day')
        self.assertEqual(day_1.year, 2026)
        self.assertTrue(day_1.is_active)

    def test_03_operational_transactions_and_profitability(self):
        """Test Layer 2: Sales, Order Lines with Safe Profitability, Shipments, and Purchases"""
        # Sale Order
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'company_id': self.company.id,
            'location_id': self.location.id,
            'sales_channel': 'B2B Portal',
            'payment_status': 'paid',
            'discount_amount': 20.0,
            'delivery_amount': 15.0,
            'source_dataset_id': self.dataset.id,
            'source_record_id': 'so-1001',
        })
        self.assertFalse(order.is_anonymous)
        self.assertEqual(order.sales_channel, 'B2B Portal')

        # Sale Order Line with Profitability Computation
        line = self.env['sale.order.line'].create({
            'order_id': order.id,
            'product_id': self.product.id,
            'product_uom_qty': 5.0,
            'price_unit': 100.0,
            'location_id': self.location.id,
            'discount_amount': 10.0,
        })
        self.assertEqual(line.revenue, 500.0)
        self.assertEqual(line.cost_amount, 300.0)
        self.assertEqual(line.profit, 200.0)
        self.assertAlmostEqual(line.profit_margin, 0.4, places=2)

        # Test safe division with zero revenue
        zero_line = self.env['sale.order.line'].create({
            'order_id': order.id,
            'product_id': self.product.id,
            'product_uom_qty': 0.0,
            'price_unit': 0.0,
        })
        self.assertEqual(zero_line.profit_margin, 0.0)

        # Supplier Info
        supplier_info = self.env['product.supplier.info'].create({
            'product_id': self.product.id,
            'supplier_id': self.supplier.id,
            'company_id': self.company.id,
            'lead_time_days': 10,
            'unit_cost': 55.0,
            'minimum_order_quantity': 25.0,
            'is_preferred': True,
        })
        self.assertEqual(supplier_info.lead_time_days, 10)
        self.assertTrue(supplier_info.is_preferred)

        # Purchase Order
        po = self.env['purchase.order'].create({
            'partner_id': self.supplier.id,
            'company_id': self.company.id,
            'location_id': self.location.id,
            'source_dataset_id': self.dataset.id,
            'source_record_id': 'po-2001',
        })
        self.assertEqual(po.location_id, self.location)

        # Stock Move
        move = self.env['stock.move'].create({
            'name': 'Test Inventory Move',
            'product_id': self.product.id,
            'product_uom_qty': 10.0,
            'product_uom': self.product.uom_id.id,
            'location_id': self.location.id,
            'location_dest_id': self.location.id,
            'movement_type': 'adjustment',
            'source_dataset_id': self.dataset.id,
        })
        self.assertEqual(move.movement_type, 'adjustment')

    def test_04_inventory_and_operational_context(self):
        """Test Layer 3: Inventory Snapshots, Observations, Policy, and External Contexts"""
        snapshot = self.env['inventory.stock.snapshot'].create({
            'company_id': self.company.id,
            'product_id': self.product.id,
            'location_id': self.location.id,
            'snapshot_date': datetime.now(),
            'on_hand_quantity': 600.0,
            'available_quantity': 550.0,
            'reorder_point': 150.0,
            'safety_stock': 80.0,
            'stockout_flag': False,
            'source_dataset_id': self.dataset.id,
        })
        self.assertEqual(snapshot.available_quantity, 550.0)

        obs = self.env['stockout.observation'].create({
            'company_id': self.company.id,
            'product_id': self.product.id,
            'location_id': self.location.id,
            'observed_at': datetime.now(),
            'stockout_flag': True,
            'demand_signal': 15.0,
            'observation_source': 'transaction',
        })
        self.assertTrue(obs.stockout_flag)

        policy = self.env['inventory.policy.params'].create({
            'company_id': self.company.id,
            'product_id': self.product.id,
            'location_id': self.location.id,
            'policy_version': 'v1.0',
            'service_level': 0.98,
            'reorder_point': 200.0,
            'safety_stock': 100.0,
        })
        self.assertEqual(policy.service_level, 0.98)

        risk = self.env['supply.risk.profile'].create({
            'company_id': self.company.id,
            'product_id': self.product.id,
            'supplier_id': self.supplier.id,
            'location_id': self.location.id,
            'lead_time_days': 14.0,
            'supplier_risk_score': 0.12,
            'potential_stockout_risk': 0.05,
        })
        self.assertEqual(risk.supplier_risk_score, 0.12)

        weather = self.env['weather.context'].create({
            'location_id': self.location.id,
            'weather_date': datetime.now(),
            'temperature': 25.0,
            'is_forecast': False,
        })
        self.assertEqual(weather.temperature, 25.0)

        commercial = self.env['commercial.context'].create({
            'company_id': self.company.id,
            'product_id': self.product.id,
            'context_date': date.today(),
            'context_type': 'campaign',
            'discount_rate': 0.10,
            'is_known_in_advance': True,
        })
        self.assertEqual(commercial.discount_rate, 0.10)

    def test_05_time_series_and_aggregates(self):
        """Test Layer 4: Daily Aggregates, Series, and Forecast Windows"""
        aggregate = self.env['sales.daily.aggregate'].create({
            'company_id': self.company.id,
            'location_id': self.location.id,
            'product_id': self.product.id,
            'category_id': self.category.id,
            'date': date.today(),
            'sales_amount': 15000.0,
            'units_sold': 150.0,
            'order_count': 12,
            'profit_amount': 6000.0,
        })
        self.assertEqual(aggregate.units_sold, 150.0)

        series = self.env['sales.time.series'].create({
            'company_id': self.company.id,
            'product_id': self.product.id,
            'location_id': self.location.id,
            'date': date.today(),
            'units_sold': 30.0,
            'revenue': 3000.0,
            'price': 100.0,
        })
        self.assertEqual(series.revenue, 3000.0)

        window = self.env['sales.forecast.window'].create({
            'company_id': self.company.id,
            'product_id': self.product.id,
            'location_id': self.location.id,
            'forecast_origin': datetime.now(),
            'start_date': date(2026, 12, 1),
            'end_date': date(2026, 12, 28),
            'horizon_days': 28,
            'window_type': 'demand',
        })
        self.assertEqual(window.horizon_days, 28)

    def test_06_data_integration_and_quality_flags(self):
        """Test Layer 5: Field Mappings and Data Quality Tracking"""
        mapping = self.env['source.field.mapping'].create({
            'dataset_id': self.dataset.id,
            'source_column_name': 'UnitPrice',
            'canonical_table': 'sales_order_items',
            'canonical_field': 'unit_price',
            'availability': 'available',
            'is_required': True,
            'mapping_version': '1.0',
            'validation_status': 'passed',
        })
        self.assertIn(mapping, self.dataset.mapping_ids)

        flag = self.env['data.quality.flag'].create({
            'dataset_id': self.dataset.id,
            'canonical_table': 'sales_order_items',
            'canonical_field': 'quantity',
            'issue_type': 'outlier',
            'severity': 'warning',
            'description': 'Extreme spike in single-order quantity.',
            'resolution_status': 'open',
        })
        self.assertIn(flag, self.dataset.quality_flag_ids)
