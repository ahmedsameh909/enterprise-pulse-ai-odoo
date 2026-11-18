from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'
    _description = 'Enterprise Pulse: Purchase Order Extension'

    location_id = fields.Many2one(
        'stock.location',
        string='Intended Receiving Location'
    )
    actual_receipt_date = fields.Datetime(string='Actual Receipt Date')
    purchase_status = fields.Selection([
        ('draft', 'RFQ'),
        ('sent', 'RFQ Sent'),
        ('to approve', 'To Approve'),
        ('purchase', 'Purchase Order'),
        ('done', 'Locked'),
        ('cancel', 'Cancelled'),
    ], string='Canonical Purchase Status', compute='_compute_purchase_status', store=True, readonly=False)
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

    @api.depends('state')
    def _compute_purchase_status(self):
        for po in self:
            if not po.purchase_status and po.state:
                po.purchase_status = po.state
