from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'
    _description = 'Enterprise Pulse: Product Template Extension'

    department_id = fields.Many2one(
        'enterprise.department',
        string='Department'
    )
    source_product_code = fields.Char(string='Source Product Code')
    shelf_life_days = fields.Integer(string='Expected Shelf Life (Days)')
    unit_cost = fields.Float(
        string='Canonical Unit Cost',
        related='standard_price',
        readonly=False,
        store=True
    )
    unit_price = fields.Float(
        string='Canonical Unit Price',
        related='list_price',
        readonly=False,
        store=True
    )

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)


class ProductProduct(models.Model):
    _inherit = 'product.product'
    _description = 'Enterprise Pulse: Product Variant Extension'

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)
