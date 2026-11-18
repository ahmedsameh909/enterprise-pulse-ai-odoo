from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'
    _description = 'Enterprise Pulse: Sale Order Line Extension'

    location_id = fields.Many2one(
        'stock.location',
        string='Line Location'
    )
    discount_amount = fields.Monetary(string='Line Discount Amount')
    discount_rate = fields.Float(
        string='Discount Rate',
        related='discount',
        readonly=False,
        store=True
    )
    tax_amount = fields.Float(
        string='Tax Amount',
        related='price_tax',
        readonly=True
    )
    revenue = fields.Monetary(
        string='Recognized Revenue',
        compute='_compute_profitability',
        store=True,
        readonly=False
    )
    cost_amount = fields.Monetary(
        string='Cost Amount',
        compute='_compute_profitability',
        store=True,
        readonly=False
    )
    profit = fields.Monetary(
        string='Profit',
        compute='_compute_profitability',
        store=True,
        readonly=False
    )
    profit_margin = fields.Float(
        string='Profit Margin',
        compute='_compute_profitability',
        store=True,
        readonly=False
    )

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)

    @api.depends('price_subtotal', 'product_id', 'product_uom_qty', 'cost_amount')
    def _compute_profitability(self):
        for line in self:
            rev = float(line.price_subtotal or 0.0)
            line.revenue = rev
            if not line.cost_amount and line.product_id:
                line.cost_amount = float(line.product_id.standard_price or 0.0) * float(line.product_uom_qty or 0.0)
            cost = float(line.cost_amount or 0.0)
            profit = rev - cost
            line.profit = profit
            line.profit_margin = (profit / rev) if rev != 0.0 else 0.0
