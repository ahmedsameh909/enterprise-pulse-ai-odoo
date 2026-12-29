from odoo import fields, models


class EnterpriseStore(models.Model):
    _name = 'enterprise.store'
    _inherit = 'enterprisepulse.abstract.model'
    _description = 'Store'
    _order = 'name'
    _check_company_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    location_id = fields.Many2one('stock.location', string='Stock Location', check_company=True)
    region = fields.Char()
    city = fields.Char()
    state_id = fields.Many2one('res.country.state', string='State')
    store_type = fields.Char(string='Store Type')
    daily_sale_ids = fields.One2many('store.family.daily.sales', 'store_id', string='Daily Sales')


class EnterpriseProductFamily(models.Model):
    _name = 'enterprise.product.family'
    _inherit = 'enterprisepulse.abstract.model'
    _description = 'Product Family'
    _order = 'name'

    name = fields.Char(required=True)
    description = fields.Text()
    daily_sale_ids = fields.One2many('store.family.daily.sales', 'product_family_id', string='Daily Sales')

    _sql_constraints = [
        ('name_unique', 'unique(name)', 'This product family already exists.'),
    ]
