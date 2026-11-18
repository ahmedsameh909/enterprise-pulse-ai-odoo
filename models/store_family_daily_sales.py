from odoo import fields, models


class StoreFamilyDailySales(models.Model):
    _name = 'store.family.daily.sales'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Store Family Daily Sales'
    _order = 'date desc, location_id, family_name'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    location_id = fields.Many2one('stock.location', string='Store / Location')
    family_name = fields.Char(string='Product Family / Category', required=True)
    date = fields.Date(string='Business Date', required=True)
    sales = fields.Float(string='Daily Sales Target / Value', required=True)
    onpromotion = fields.Integer(string='Promotion Indicator / Count')
    oil_price = fields.Float(string='External Oil Price')
    holiday_flag = fields.Boolean(string='Holiday Flag')

