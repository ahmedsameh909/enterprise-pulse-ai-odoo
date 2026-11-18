from odoo import fields, models


class SupplyRiskProfile(models.Model):
    _name = 'supply.risk.profile'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Supply Risk Profile'
    _order = 'risk_profile_date desc'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    product_id = fields.Many2one('product.product', string='Affected Product', required=True)
    supplier_id = fields.Many2one('res.partner', string='Supplier')
    location_id = fields.Many2one('stock.location', string='Affected Location')
    snapshot_id = fields.Many2one('inventory.stock.snapshot', string='Stock Snapshot')
    lead_time_days = fields.Float(string='Expected Lead Time (Days)')
    lead_time_variability = fields.Float(string='Lead Time Variability')
    supplier_risk_score = fields.Float(string='Supplier Risk Score')
    potential_stockout_risk = fields.Float(string='Potential Stockout Risk')
    risk_profile_date = fields.Date(
        string='Profile Calculation Date',
        required=True,
        default=fields.Date.context_today
    )

