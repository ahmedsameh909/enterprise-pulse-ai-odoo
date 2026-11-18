from odoo import fields, models


class SourceFieldMapping(models.Model):
    _name = 'source.field.mapping'
    _description = 'Enterprise Pulse Source Field Mapping'
    _order = 'dataset_id, canonical_table, canonical_field'

    dataset_id = fields.Many2one(
        'source.dataset',
        string='Source Dataset',
        required=True,
        ondelete='cascade'
    )
    source_column_name = fields.Char(string='Source Column Name', required=True)
    canonical_table = fields.Char(string='Canonical Table', required=True)
    canonical_field = fields.Char(string='Canonical Field', required=True)
    transformation_rule = fields.Text(string='Transformation Rule')
    source_data_type = fields.Char(string='Source Data Type')
    canonical_data_type = fields.Char(string='Canonical Data Type')
    availability = fields.Selection([
        ('available', 'Available'),
        ('missing', 'Missing'),
        ('derived', 'Derived'),
        ('not_applicable', 'Not Applicable'),
    ], string='Availability', required=True, default='available')
    is_required = fields.Boolean(string='Is Required', default=False)
    mapping_version = fields.Char(string='Mapping Version', required=True, default='1.0')
    validation_status = fields.Selection([
        ('pending', 'Pending'),
        ('passed', 'Passed'),
        ('failed', 'Failed'),
    ], string='Validation Status', default='pending')

