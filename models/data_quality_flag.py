from odoo import fields, models


class DataQualityFlag(models.Model):
    _name = 'data.quality.flag'
    _description = 'Enterprise Pulse Data Quality Flag'
    _order = 'detected_at desc, severity desc'

    dataset_id = fields.Many2one(
        'source.dataset',
        string='Source Dataset',
        ondelete='cascade'
    )
    canonical_table = fields.Char(string='Canonical Table')
    canonical_field = fields.Char(string='Canonical Field')
    source_record_id = fields.Char(string='Source Record ID')
    issue_type = fields.Selection([
        ('missing_value', 'Missing Value'),
        ('duplicate', 'Duplicate'),
        ('invalid_date', 'Invalid Date'),
        ('bad_join', 'Bad Join'),
        ('outlier', 'Outlier'),
        ('schema_mismatch', 'Schema Mismatch'),
        ('other', 'Other'),
    ], string='Issue Type', required=True)
    severity = fields.Selection([
        ('info', 'Informational'),
        ('warning', 'Warning'),
        ('critical', 'Critical'),
    ], string='Severity', required=True, default='warning')
    description = fields.Text(string='Description / Explanation', required=True)
    detected_at = fields.Datetime(
        string='Detection Timestamp',
        required=True,
        default=fields.Datetime.now
    )
    resolution_status = fields.Selection([
        ('open', 'Open'),
        ('resolved', 'Resolved'),
        ('accepted', 'Accepted'),
        ('ignored', 'Ignored'),
    ], string='Resolution Status', required=True, default='open')
    resolution_notes = fields.Text(string='Resolution Notes')

