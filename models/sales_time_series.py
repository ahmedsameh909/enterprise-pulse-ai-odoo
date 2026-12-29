from odoo import fields, models


class SalesTimeSeries(models.Model):
    _name = 'sales.time.series'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Sales Time Series'
    _order = 'date desc, product_id'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    product_id = fields.Many2one('product.product', string='Product')
    location_id = fields.Many2one('stock.location', string='Location')
    category_id = fields.Many2one('product.category', string='Category')
    date = fields.Date(string='Observation Date', required=True)
    units_sold = fields.Float(string='Actual Units Sold')
    sales_amount = fields.Float(string='Sales Amount')
    revenue = fields.Float(string='Actual Revenue')
    price = fields.Float(string='Selling Price')
    promotion_indicator = fields.Boolean(string='Promotion Indicator')
    seasonal_indicator = fields.Char(string='Seasonal / Event Indicator')

