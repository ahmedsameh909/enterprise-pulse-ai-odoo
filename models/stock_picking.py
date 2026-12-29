from odoo import api, fields, models


class StockPicking(models.Model):
    _inherit = 'stock.picking'
    _description = 'Enterprise Pulse: Stock Picking Extension'

    shipment_number = fields.Char(string='Shipment Number')
    shipping_mode = fields.Selection([
        ('standard', 'Standard'),
        ('express', 'Express'),
        ('same_day', 'Same Day'),
        ('freight', 'Freight'),
        ('other', 'Other'),
    ], string='Shipping Mode')
    shipping_date = fields.Datetime(string='Actual Shipping Date')
    expected_delivery_date = fields.Datetime(string='Expected Delivery Date')
    actual_delivery_date = fields.Datetime(string='Actual Delivery Date')
    days_for_shipment_scheduled = fields.Float(string='Days for Shipment (Scheduled)')
    days_for_shipping_real = fields.Float(string='Days for Shipping (Real)')
    delivery_status = fields.Selection([
        ('draft', 'Draft'),
        ('expected', 'Expected'),
        ('in_transit', 'In Transit'),
        ('delivered', 'Delivered'),
        ('delayed', 'Delayed'),
        ('failed', 'Failed'),
        ('cancelled', 'Cancelled'),
    ], string='Delivery Status')
    carrier_name = fields.Char(string='Carrier Name')
    tracking_number = fields.Char(string='Tracking Number')
    quantity_received = fields.Float(
        string='Quantity Received', compute='_compute_quantity_received', store=True, readonly=False,
        help='Total completed quantities on this receipt, in the units used by its stock moves.',
    )
    delivery_notes = fields.Text(string='Delivery Notes')

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)

    @api.depends('move_ids.quantity', 'move_ids.state', 'move_ids.location_id.usage')
    def _compute_quantity_received(self):
        for picking in self:
            picking.quantity_received = sum(
                move.quantity for move in picking.move_ids
                if move.state == 'done' and move.location_id.usage == 'supplier'
            )
