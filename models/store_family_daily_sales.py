from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StoreFamilyDailySales(models.Model):
    _name = 'store.family.daily.sales'
    _check_company_auto = True
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Store Family Daily Sales'
    _order = 'date desc, store_id, product_family_id'

    store_id = fields.Many2one(
        'enterprise.store', string='Store', index=True, ondelete='restrict', check_company=True,
    )
    product_family_id = fields.Many2one(
        'enterprise.product.family', string='Product Family', index=True, ondelete='restrict',
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    location_id = fields.Many2one('stock.location', string='Store / Location')
    family_name = fields.Char(string='Imported Family Name')
    date = fields.Date(string='Business Date', required=True)
    sales = fields.Float(string='Daily Sales Target / Value', required=True)
    onpromotion = fields.Integer(string='Promotion Indicator / Count')
    oil_price = fields.Float(string='External Oil Price')
    holiday_flag = fields.Boolean(string='Holiday Flag')

    @api.constrains('product_family_id', 'family_name')
    def _check_product_family(self):
        for row in self:
            if not row.product_family_id and not (row.family_name or '').strip():
                raise ValidationError(_('Select a product family or provide the imported family name.'))
