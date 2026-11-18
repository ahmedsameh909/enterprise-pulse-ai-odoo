from odoo import fields, models


class SalesForecastWindow(models.Model):
    _name = 'sales.forecast.window'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Sales Forecast Window'
    _order = 'forecast_origin desc, start_date desc'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    product_id = fields.Many2one('product.product', string='Product')
    location_id = fields.Many2one('stock.location', string='Location')
    forecast_origin = fields.Datetime(
        string='Forecast Origin Timestamp',
        required=True,
        default=fields.Datetime.now
    )
    start_date = fields.Date(string='Window Start Date', required=True)
    end_date = fields.Date(string='Window End Date', required=True)
    horizon_days = fields.Integer(string='Forecast Horizon (Days)', required=True)
    window_type = fields.Selection([
        ('revenue', 'Revenue'),
        ('demand', 'Demand'),
        ('replenishment', 'Replenishment'),
        ('inventory', 'Inventory'),
        ('store_sales', 'Store Sales'),
        ('other', 'Other'),
    ], string='Forecast Window Type', required=True, default='demand')

