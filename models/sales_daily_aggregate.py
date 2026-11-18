from odoo import fields, models


class SalesDailyAggregate(models.Model):
    _name = 'sales.daily.aggregate'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Sales Daily Aggregates'
    _order = 'date desc, company_id'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    location_id = fields.Many2one('stock.location', string='Store / Location')
    product_id = fields.Many2one('product.product', string='Product')
    category_id = fields.Many2one('product.category', string='Category')
    date = fields.Date(string='Business Date', required=True)
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        default=lambda self: self.env.company.currency_id
    )
    sales_amount = fields.Monetary(string='Sales Amount (Revenue)')
    units_sold = fields.Float(string='Total Units Sold', required=True, default=0.0)
    order_count = fields.Integer(string='Distinct Orders Count')
    customer_count = fields.Integer(string='Distinct Customers Count')
    discount_amount = fields.Monetary(string='Total Discount Amount')
    profit_amount = fields.Monetary(string='Total Profit Amount')

    _sql_constraints = [
        ('grain_uniq',
         'unique(company_id, location_id, product_id, category_id, date)',
         'A daily aggregate record already exists for this dimension combination and date.'),
    ]

