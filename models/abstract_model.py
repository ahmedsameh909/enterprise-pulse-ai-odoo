from odoo import fields, models


class EnterprisePulseAbstractModel(models.AbstractModel):
    _name = 'enterprisepulse.abstract.model'
    _description = 'Enterprise Pulse Shared Provenance and Audit Mixin'

    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset',
        string='Source Dataset',
        ondelete='set null'
    )
    is_active = fields.Boolean(string='Is Active', default=True)
