from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = 'product.category'
    _description = 'Enterprise Pulse: Product Category Extension'

    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company
    )
    level = fields.Integer(string='Category Hierarchy Level', default=0)
    source_category_code = fields.Char(string='Source Category Code', index=True, copy=False)

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)
