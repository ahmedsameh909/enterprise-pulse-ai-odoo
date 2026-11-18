from odoo import fields, models


class InventoryStockSnapshot(models.Model):
    _name = 'inventory.stock.snapshot'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Inventory Stock Snapshot'
    _order = 'snapshot_date desc, product_id'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    product_id = fields.Many2one('product.product', string='Product', required=True)
    location_id = fields.Many2one('stock.location', string='Location', required=True)
    snapshot_date = fields.Datetime(
        string='Snapshot Date & Time',
        required=True,
        default=fields.Datetime.now
    )
    on_hand_quantity = fields.Float(string='On Hand Quantity')
    reserved_quantity = fields.Float(string='Reserved Quantity')
    available_quantity = fields.Float(string='Available Quantity')
    incoming_quantity = fields.Float(string='Incoming Quantity')
    outgoing_quantity = fields.Float(string='Outgoing Quantity')
    reorder_point = fields.Float(string='Reorder Point')
    safety_stock = fields.Float(string='Safety Stock')
    lead_time_days = fields.Float(string='Expected Lead Time (Days)')
    backorder_flag = fields.Boolean(string='Backorder Flag')
    stockout_flag = fields.Boolean(string='Stockout Observed Flag')

