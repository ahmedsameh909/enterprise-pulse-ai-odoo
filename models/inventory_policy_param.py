from odoo import fields, models


class InventoryPolicyParams(models.Model):
    _name = 'inventory.policy.params'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Inventory Policy Parameters'
    _order = 'effective_from desc, policy_version desc'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    product_id = fields.Many2one('product.product', string='Product', required=True)
    location_id = fields.Many2one('stock.location', string='Location')
    policy_version = fields.Char(string='Policy Version', required=True, default='1.0')
    service_level = fields.Float(string='Target Service Level (e.g. 0.95)')
    review_period_days = fields.Integer(string='Review Period (Days)')
    safety_stock = fields.Float(string='Target Safety Stock')
    reorder_point = fields.Float(string='Reorder Point')
    minimum_stock = fields.Float(string='Minimum Acceptable Stock')
    maximum_stock = fields.Float(string='Maximum Target Stock')
    overstock_threshold = fields.Float(string='Overstock Threshold')
    lead_time_days = fields.Float(string='Assumed Lead Time (Days)')
    effective_from = fields.Date(string='Effective From Date')
    effective_to = fields.Date(string='Effective To Date')

