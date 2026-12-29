from odoo import fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'
    _description = 'Enterprise Pulse: Stock Move Extension'

    movement_notes = fields.Text(string='Movement Notes')
    movement_type = fields.Selection([
        ('receipt', 'Receipt'),
        ('delivery', 'Delivery'),
        ('transfer', 'Internal Transfer'),
        ('adjustment', 'Inventory Adjustment'),
        ('return', 'Return'),
        ('other', 'Other'),
    ], string='Movement Type')

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'
    _description = 'Enterprise Pulse: Stock Move Line Extension'

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)
