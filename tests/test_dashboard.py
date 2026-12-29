from datetime import date

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase


class TestPulseDashboard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sales = cls.env['sale.order'].with_context(tz='Africa/Cairo')
        cls.wh = cls.env['stock.warehouse'].create({'name': 'Pulse test', 'code': 'EPT'})
        cls.item = cls.env['product.product'].create({
            'name': 'Green tea', 'standard_price': 5, 'list_price': 12,
        })
        order = cls.sales.create({
            'warehouse_id': cls.wh.id,
            'partner_id': cls.env.user.partner_id.id,
            'sales_channel': 'Online',
            'order_line': [(0, 0, {'product_id': cls.item.id, 'product_uom_qty': 2,
                                   'price_unit': 12, 'tax_id': False})],
        })
        order.copy()  # a draft in the same warehouse
        order.action_confirm()
        # At 00:15 local time in Cairo on leap day.
        order.date_order = '2024-02-28 22:15:00'
        cls.order = order
        cls.env['inventory.stock.snapshot'].create([
            {'product_id': cls.item.id, 'location_id': cls.wh.lot_stock_id.id,
             'snapshot_date': stamp, 'available_quantity': qty, 'reorder_point': 5}
            for stamp, qty in [('2024-02-28 15:00:00', 8), ('2024-02-29 15:00:00', 4),
                               ('2024-03-01 15:00:00', 0)]
        ])

    def test_day_boundaries_and_drilldowns(self):
        result = self.sales.get_ep_dashboard('custom', self.wh.id, '2024-02-29', '2024-02-29')
        self.assertEqual(self.sales.search(result['order_domain']), self.order)
        self.assertEqual(result['daily'], {'2024-02-29': {'orders': 1, 'revenue': 24, 'profit': 14}})
        self.assertEqual(result['channels'], [{'name': 'Online', 'orders': 1, 'revenue': 24}])
        self.assertEqual(result['products'][0]['units'], 2)
        stock = result['inventory']
        self.assertEqual(stock['available'], 4)
        self.assertEqual(stock['total'], 1)
        self.assertEqual(self.env['inventory.stock.snapshot'].search(stock['domain']).ids,
                         stock['low_ids'])

    def test_periods(self):
        start, end, previous = self.sales._ep_dates('3y', date(2026, 12, 19), None, None)
        self.assertEqual(start, date(2023, 12, 20))
        self.assertEqual(previous, date(2020, 12, 20))
        result = self.sales.get_ep_dashboard('7d', self.wh.id)
        self.assertEqual(result['end'], date(2024, 2, 29))
        self.assertEqual(result['start'], date(2024, 2, 23))
        empty = self.sales.get_ep_dashboard('custom', self.wh.id, '2024-02-28', '2024-02-28')
        self.assertFalse(empty['daily'])
        self.assertFalse(empty['products'])
        self.assertEqual(empty['inventory']['available'], 8)

    def test_access_and_validation(self):
        with self.assertRaises(AccessError):
            self.sales.with_user(self.env.ref('base.public_user')).get_ep_dashboard()
        with self.assertRaises(ValidationError):
            self.sales.get_ep_dashboard('custom', self.wh.id, '2024-03-01', '2024-02-29')
        with self.assertRaises(ValidationError):
            self.sales.get_ep_dashboard('30d', -1)

    def test_product_customer_and_stock_breakdowns(self):
        def section(key):
            return self.sales.get_ep_section(key, self.wh.id, '2024-02-29', '2024-02-29')

        product, = section('products')['products']
        self.assertEqual((product['id'], product['units'], product['revenue'], product['profit']),
                         (self.item.id, 2, 24, 14))
        account, = section('customers')['customers']
        self.assertEqual((account['id'], account['orders'], account['revenue']),
                         (self.order.partner_id.id, 1, 24))
        details = section('inventory')
        self.assertEqual([r['available'] for r in details['levels']], [4])
        self.assertEqual([r['available'] for r in details['balances']], [4])
        empty = self.sales.get_ep_section('inventory', self.wh.id, '2023-01-01', '2023-01-02')
        self.assertFalse(empty['levels'])
        self.assertFalse(empty['balances'])

    def test_operations_and_late_transfer_domain(self):
        transfer = self.order.picking_ids
        transfer.move_ids.quantity = 2
        transfer.button_validate()
        transfer.write({
            'expected_delivery_date': '2024-02-29 09:00:00',
            'date_done': '2024-02-29 10:00:00',
        })
        self.assertTrue(transfer.ep_late)
        po = self.env['purchase.order'].create({
            'partner_id': self.order.partner_id.id, 'picking_type_id': self.wh.in_type_id.id,
            'order_line': [(0, 0, {'product_id': self.item.id, 'product_qty': 8,
                                   'price_unit': 12, 'taxes_id': False})],
        })
        po.button_confirm()
        po.date_order = '2024-02-20 08:00:00'
        result = self.sales.get_ep_dashboard('all', self.wh.id)
        self.assertEqual(result['start'], date(2024, 2, 20))
        ops = self.sales.get_ep_section('operations', self.wh.id, '2024-02-20', '2024-02-29')
        self.assertEqual(ops['purchasing']['vendors'][0]['spend'], 96)
        delivery = ops['delivery']
        self.assertEqual(delivery['carriers'][0]['late'], 1)
        late = delivery['deliveries'] + [('ep_late', '=', True)]
        self.assertEqual(transfer.search(late), transfer)
        transfer.expected_delivery_date = transfer.date_done
        self.assertFalse(transfer.search(late))

    def test_section_access_and_filters(self):
        args = (self.wh.id, '2024-02-29', '2024-02-29')
        with self.assertRaises(AccessError):
            self.sales.with_user(self.env.ref('base.public_user')).get_ep_section('customers', *args)
        with self.assertRaises(ValidationError):
            self.sales.get_ep_section('unknown', *args)
        with self.assertRaises(ValidationError):
            self.sales.get_ep_section('products', -1, args[1], args[2])
