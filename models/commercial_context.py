from odoo import fields, models


class CommercialContext(models.Model):
    _name = 'commercial.context'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Commercial Context'
    _order = 'context_date desc'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    product_id = fields.Many2one('product.product', string='Product')
    location_id = fields.Many2one('stock.location', string='Location')
    context_date = fields.Date(string='Context Date', required=True)
    context_type = fields.Selection([
        ('promotion', 'Promotion'),
        ('campaign', 'Marketing Campaign'),
        ('commercial_event', 'Commercial Event'),
        ('holiday', 'Holiday'),
        ('clearance', 'Clearance'),
        ('seasonal', 'Seasonal Event'),
        ('other', 'Other'),
    ], string='Context Type', required=True, default='promotion')
    discount_rate = fields.Float(string='Planned / Applied Discount Rate')
    promotion_flag = fields.Boolean(string='Promotion Active Flag', default=True)
    campaign_id = fields.Char(string='Campaign Reference')
    is_known_in_advance = fields.Boolean(
        string='Known In Advance (Before Prediction)',
        required=True,
        default=True
    )
    available_at = fields.Datetime(string='Timestamp When Info Became Available')

