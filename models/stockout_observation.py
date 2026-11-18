from odoo import fields, models


class StockoutObservation(models.Model):
    _name = 'stockout.observation'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Stockout Observation'
    _order = 'observed_at desc'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    product_id = fields.Many2one('product.product', string='Product', required=True)
    location_id = fields.Many2one('stock.location', string='Location', required=True)
    observed_at = fields.Datetime(
        string='Observed Timestamp',
        required=True,
        default=fields.Datetime.now
    )
    stockout_flag = fields.Boolean(string='Stockout Observed', required=True, default=True)
    available_quantity = fields.Float(string='Available Quantity')
    demand_signal = fields.Float(string='Demand Signal / Attempted Sales')
    observation_source = fields.Selection([
        ('sensor', 'Sensor'),
        ('transaction', 'Transaction Failure'),
        ('manual', 'Manual Entry'),
        ('derived', 'Derived Signal'),
        ('other', 'Other'),
    ], string='Observation Source', default='manual')

