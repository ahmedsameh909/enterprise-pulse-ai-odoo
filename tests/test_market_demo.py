from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import Callbacks

from ..demo.hypermarket import load
from ..models import market_demo


@tagged('post_install', '-at_install')
class TestMarketDemo(TransactionCase):
    """Exercise the guards and hand-off without importing millions of rows."""

    def setUp(self):
        super().setUp()
        self.admin = self.env.ref('base.user_admin')
        self.wizard = self.env['enterprise.market.demo'].with_user(self.admin)
        self.job = self.env.ref(market_demo.JOB)
        self.db = self.env.cr.dbname

    def test_settings_admin_required(self):
        user = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Market viewer', 'login': 'ep_market_viewer',
            'groups_id': [Command.set([self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(AccessError):
            self.wizard.with_user(user).create({'confirmation': self.db})
        with self.assertRaises(AccessError):
            self.wizard.with_user(user)._status()
        with self.assertRaises(AccessError):
            self.job.with_user(user).write({'stage': 'done'})

    def test_database_confirmation_and_block(self):
        wizard = self.wizard.create({'confirmation': self.db + '_wrong'})
        with self.assertRaises(UserError):
            wizard.action_load()
        wizard.confirmation = self.db
        with patch.object(load, 'is_sandbox', return_value=False):
            self.assertEqual(wizard._status()[0], 'blocked')
            with self.assertRaises(UserError):
                wizard.action_load()

    def test_sandbox_setting_and_conflicting_warehouse(self):
        self.env['ir.config_parameter'].set_param('enterprise_pulse.demo_database', self.db)
        self.assertTrue(load.is_sandbox(self.env))
        self.job.write({'stage': 'idle'})
        self.env['source.dataset'].create({'name': 'HM | unrelated test dataset'})
        with patch.object(load, 'validate_target'):
            state, reason = self.wizard._status()
            self.assertEqual(state, 'blocked')
            self.assertIn('HM1', reason)

    def test_queue_once_after_commit(self):
        wizard = self.wizard.create({'confirmation': self.db})
        self.job.write({'stage': 'idle'})
        with patch.object(load, 'is_sandbox', return_value=True), patch.object(load, 'validate_target'), \
             patch.object(load, 'check_existing', return_value='catalog'), \
             patch.object(self.env.cr, 'postcommit', Callbacks()) as queue, patch.object(market_demo, '_launch') as launch:
            result = wizard.action_load()
            self.assertEqual(result['res_model'], 'enterprise.market.demo')
            self.assertEqual(self.job.stage, 'catalog')
            self.assertEqual(wizard._status()[0], 'running')
            with self.assertRaises(UserError):
                wizard.action_load()
            launch.assert_not_called()
            queue.run()
            launch.assert_called_once_with(self.db, self.admin.id, self.env.company.id)

    def test_legacy_completed_and_resumable_data(self):
        wizard = self.wizard.create({'confirmation': self.db})
        self.job.write({'stage': 'idle'})
        with patch.object(load, 'is_sandbox', return_value=True), patch.object(load, 'validate_target'), \
             patch.object(load, 'check_existing') as existing:
            for step in ('recent', 'history'):
                existing.return_value = step
                self.assertEqual(wizard._status()[0], 'ready')
            existing.return_value = 'done'
            self.assertEqual(wizard._status()[0], 'done')
            with self.assertRaises(UserError):
                wizard.action_load()

    def test_earlier_sales_after_full_return(self):
        """A fully returned item may lack a customer quant when the next stage starts."""
        product = self.env['product.product'].create({'name': 'Returned item', 'is_storable': True})
        store = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1).lot_stock_id
        vendor = self.env.ref('stock.stock_location_suppliers')
        customer = self.env.ref('stock.stock_location_customers')
        cr = self.env.cr
        cr.execute("""CREATE TEMP TABLE h_config ON COMMIT DROP AS
                      SELECT %s cid, %s actor, %s loc, %s vendor_loc, %s customer_loc,
                             current_date last_day, false earlier""",
                   [self.env.company.id, self.env.uid, store.id, vendor.id, customer.id])
        cr.execute("CREATE TEMP TABLE h_item ON COMMIT DROP AS SELECT 1 k, %s pid", [product.id])
        cr.execute("""CREATE TEMP TABLE h_summary ON COMMIT DROP AS
                      SELECT 1 k, now() opened, 1 remaining, 1 incoming, 1 shipped, 1 returned""")
        balances = (load.BASE / 'history.sql').read_text().split('-- @step Stock balances\n')[1].split('-- @step ')[0]

        def quantities():
            cr.execute(balances)
            cr.execute('SELECT location_id, quantity FROM stock_quant WHERE product_id=%s', [product.id])
            return cr.fetchall()

        self.assertCountEqual(quantities(), [(store.id, 1), (vendor.id, -1)])
        cr.execute("UPDATE h_config SET earlier=true")
        cr.execute("UPDATE h_summary SET remaining=0, incoming=3, shipped=3, returned=0")
        self.assertCountEqual(quantities(), [(store.id, 1), (vendor.id, -4), (customer.id, 3)])
