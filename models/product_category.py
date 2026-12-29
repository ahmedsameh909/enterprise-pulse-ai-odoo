from odoo import api, fields, models


class ProductCategory(models.Model):
    _inherit = 'product.category'
    _description = 'Enterprise Pulse: Product Category Extension'

    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company
    )
    description = fields.Text()
    level = fields.Integer(
        string='Category Hierarchy Level', compute='_compute_level', recursive=True, store=True,
    )
    source_category_code = fields.Char(string='Source Category Code', index=True, copy=False)

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)

    @api.depends('parent_id.level')
    def _compute_level(self):
        for category in self:
            category.level = category.parent_id.level + 1 if category.parent_id else 1
