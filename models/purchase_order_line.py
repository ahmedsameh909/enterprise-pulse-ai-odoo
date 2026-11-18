from odoo import fields, models


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'
    _description = 'Enterprise Pulse: Purchase Order Line Extension'

    expected_receipt_date = fields.Datetime(
        string='Expected Receipt Date',
        related='date_planned',
        readonly=False,
        store=True
    )

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)
