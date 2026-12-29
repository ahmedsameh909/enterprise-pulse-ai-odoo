from odoo import fields, models


class SourceDataset(models.Model):
    _name = 'source.dataset'
    _description = 'Enterprise Pulse Source Dataset'
    _order = 'name'

    name = fields.Char(string='Dataset Name', required=True)
    source_type = fields.Char(string='Source Type', help='For example, ERP, website, survey or public dataset.')
    file_path = fields.Char(string='File Path', help='Reference to the original file. Odoo does not open this path.')
    source_provider = fields.Char(string='Publisher / Provider')
    source_url = fields.Char(string='Source URL')
    description = fields.Text(string='Dataset Description')
    time_grain = fields.Selection([
        ('transaction', 'Transaction-level'),
        ('hourly', 'Hourly'),
        ('daily', 'Daily'),
        ('weekly', 'Weekly'),
        ('monthly', 'Monthly'),
        ('quarterly', 'Quarterly'),
        ('yearly', 'Yearly'),
        ('other', 'Other'),
    ], string='Time Grain')
    time_start = fields.Date(string='Earliest Covered Date')
    time_end = fields.Date(string='Latest Covered Date')
    record_count = fields.Integer(string='Record Count')
    file_format = fields.Selection([
        ('csv', 'CSV'),
        ('xlsx', 'XLSX'),
        ('parquet', 'Parquet'),
        ('json', 'JSON'),
        ('sql', 'SQL Database'),
        ('other', 'Other'),
    ], string='File Format')
    license = fields.Char(string='License / Usage Restrictions')
    status = fields.Selection([
        ('registered', 'Registered'),
        ('ingested', 'Ingested'),
        ('profiled', 'Profiled'),
        ('mapped', 'Mapped'),
        ('rejected', 'Rejected'),
    ], string='Status', required=True, default='registered')
    active = fields.Boolean(default=True)

    mapping_ids = fields.One2many(
        'source.field.mapping',
        'dataset_id',
        string='Field Mappings'
    )
    quality_flag_ids = fields.One2many(
        'data.quality.flag',
        'dataset_id',
        string='Data Quality Flags'
    )
