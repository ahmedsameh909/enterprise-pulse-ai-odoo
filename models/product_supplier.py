from odoo import fields, models


class ProductSupplierInfo(models.Model):
    _name = 'product.supplier.info'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Product Supplier Information'
    _order = 'supplier_id, product_id'

    company_id = fields.Many2one(
        'res.company',
        string='Buying Company',
        default=lambda self: self.env.company
    )
    product_id = fields.Many2one('product.product', string='Product', required=True)
    supplier_id = fields.Many2one('res.partner', string='Supplier', required=True)
    supplier_product_code = fields.Char(string='Supplier Product Code')
    lead_time_days = fields.Integer(string='Supplier Lead Time (Days)')
    unit_cost = fields.Float(string='Purchase Unit Cost')
    minimum_order_quantity = fields.Float(string='Minimum Order Quantity', default=1.0)
    order_multiple = fields.Float(string='Order Multiple', default=1.0)
    is_preferred = fields.Boolean(string='Is Preferred Supplier')
    valid_from = fields.Date(string='Valid From')
    valid_to = fields.Date(string='Valid To')

