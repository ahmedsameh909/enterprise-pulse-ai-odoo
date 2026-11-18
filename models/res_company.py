from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'
    _description = 'Enterprise Pulse: Company Extension'

    # --- Canonical Enterprise Pulse fields ---
    industry = fields.Char(string='Industry / Business Sector')
    description = fields.Text(string='Business Description')

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)
