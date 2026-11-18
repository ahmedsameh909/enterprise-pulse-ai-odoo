from odoo import fields, models


class InventoryFlow(models.Model):
    _name = 'inventory.flow'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Inventory Flow'
    _order = 'flow_date desc'

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    product_id = fields.Many2one('product.product', string='Product', required=True)
    location_id = fields.Many2one('stock.location', string='Location', required=True)
    flow_date = fields.Datetime(
        string='Flow Date & Time',
        required=True,
        default=fields.Datetime.now
    )
    movement_type = fields.Selection([
        ('inbound', 'Inbound'),
        ('outbound', 'Outbound'),
        ('transfer', 'Transfer'),
        ('adjustment', 'Adjustment'),
        ('scrap', 'Scrap'),
        ('other', 'Other'),
    ], string='Movement Type', required=True)
    quantity = fields.Float(string='Flow Quantity', required=True)
    unit_of_measure_id = fields.Many2one('uom.uom', string='Unit of Measure')
    demand_units = fields.Float(string='Demand Units')
    unit_cost = fields.Float(string='Cost Per Unit')
    reference_id = fields.Char(string='Movement / Source Reference')

