from odoo import fields, models


class SupplierMonthlyKpi(models.Model):
    _name = 'supplier.monthly.kpi'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Supplier Monthly KPIs'
    _order = 'period_start desc, supplier_id'

    company_id = fields.Many2one(
        'res.company',
        string='Buying Company',
        default=lambda self: self.env.company
    )
    supplier_id = fields.Many2one('res.partner', string='Supplier', required=True)
    period_start = fields.Date(string='Reporting Month Start', required=True)
    total_cost = fields.Float(string='Total Recorded Purchase Cost')
    total_quantity = fields.Float(string='Total Quantity')
    average_lead_time_days = fields.Float(string='Average Actual Lead Time (Days)')
    on_time_delivery_rate = fields.Float(string='On-Time Delivery Rate (0.0 - 1.0)')
    defect_rate = fields.Float(string='Defect Rate (0.0 - 1.0)')

