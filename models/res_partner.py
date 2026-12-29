from odoo import fields, models


# --- Mixin field snippet (inline, to avoid list-inherit Many2many conflicts) ---
_EP_MIXIN_FIELDS = {}  # Fields declared directly on each class below


class ResPartner(models.Model):
    _inherit = 'res.partner'
    _description = 'Enterprise Pulse: Partner Extension'

    customer_type = fields.Selection([
        ('individual', 'Individual'),
        ('business', 'Business'),
        ('consumer', 'Consumer'),
        ('corporate', 'Corporate'),
        ('other', 'Other'),
    ], string='Customer Type')
    customer_segment = fields.Char(
        string='Customer Segment',
        help='Business-defined segment, e.g. Consumer, Corporate, Home Office'
    )
    contact_person = fields.Char(string='Supplier Contact')
    supplier_type = fields.Char(string='Supplier Type / Classification')
    lead_time_days = fields.Integer(string='Procurement Lead Time (Days)')
    segment = fields.Selection([
        ('consumer', 'Consumer'),
        ('corporate', 'Corporate'),
        ('home_office', 'Home Office'),
        ('other', 'Other')
    ], string='Segment Selection', help='Compatibility selection for customer segment')

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)
