from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'
    _description = 'Enterprise Pulse: Sale Order Line Extension'

    location_id = fields.Many2one(
        'stock.location',
        string='Line Location'
    )
    returned_quantity = fields.Float(
        string='Returned Quantity', digits='Product Unit of Measure',
        compute='_compute_returned_quantity', store=True, copy=False,
        help='Completed customer returns in the unit of measure of the order line.',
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
        compute='_compute_cost_amount',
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

    @api.depends(
        'product_id', 'product_uom', 'move_ids.state', 'move_ids.quantity',
        'move_ids.product_id', 'move_ids.product_uom', 'move_ids.scrapped',
        'move_ids.location_id.usage', 'move_ids.location_dest_id.usage',
    )
    def _compute_returned_quantity(self):
        for line in self:
            line.returned_quantity = sum(
                move.product_uom._compute_quantity(move.quantity, line.product_uom, rounding_method='HALF-UP')
                for move in line.move_ids
                if move.state == 'done' and not move.scrapped
                and move.product_id == line.product_id and move.location_id.usage == 'customer'
                and move.location_dest_id.usage != 'customer'
            )

    @api.depends('product_id', 'product_uom', 'product_uom_qty', 'company_id', 'currency_id')
    def _compute_cost_amount(self):
        for line in self:
            product = line.product_id.with_company(line.company_id)
            if not product or line.display_type:
                line.cost_amount = 0
                continue
            unit_cost = product.uom_id._compute_price(product.standard_price, line.product_uom)
            line.cost_amount = line._convert_to_sol_currency(
                unit_cost * line.product_uom_qty, product.cost_currency_id,
            )

    @api.depends('price_subtotal', 'cost_amount')
    def _compute_profitability(self):
        for line in self:
            line.revenue = line.price_subtotal
            line.profit = line.revenue - line.cost_amount
            line.profit_margin = line.profit / line.revenue if line.revenue else 0.0
