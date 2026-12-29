from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'
    _description = 'Enterprise Pulse: Sale Order Extension'

    location_id = fields.Many2one(
        'stock.location',
        string='Fulfillment Location'
    )
    order_status = fields.Selection([
        ('draft', 'Draft / Quotation'),
        ('sent', 'Quotation Sent'),
        ('sale', 'Sales Order'),
        ('done', 'Locked'),
        ('cancel', 'Cancelled'),
    ], string='Canonical Order Status', compute='_compute_order_status', store=True, readonly=False)
    shipping_method = fields.Char(string='Shipping Method')
    sales_channel = fields.Char(string='Sales Channel')
    payment_status = fields.Selection([
        ('not_paid', 'Not Paid'),
        ('partial', 'Partially Paid'),
        ('paid', 'Paid'),
    ], string='Payment Status')
    discount_amount = fields.Monetary(string='Order Discount Amount')
    delivery_amount = fields.Monetary(string='Delivery / Shipping Amount')
    is_anonymous = fields.Boolean(
        string='Is Anonymous Sale',
        compute='_compute_is_anonymous',
        store=True,
        readonly=False
    )

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)

    @api.depends('state', 'locked')
    def _compute_order_status(self):
        for order in self:
            order.order_status = 'done' if order.locked and order.state == 'sale' else order.state

    @api.depends('partner_id')
    def _compute_is_anonymous(self):
        for order in self:
            order.is_anonymous = not bool(order.partner_id) or (order.partner_id.name or '').lower() in [
                'walk-in', 'anonymous', 'guest', 'walk-in customer'
            ]
