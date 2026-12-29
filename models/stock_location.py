from odoo import fields, models


class StockLocation(models.Model):
    _inherit = 'stock.location'
    _description = 'Enterprise Pulse: Stock Location Extension'

    location_type = fields.Char(string='Business Location Type')
    address = fields.Char(string='Street Address')
    market = fields.Char(string='Commercial Market')
    region = fields.Char(string='Region')
    country_id = fields.Many2one('res.country', string='Country')
    state_id = fields.Many2one('res.country.state', string='State / Governorate')
    city = fields.Char(string='City')
    latitude = fields.Float(string='Latitude', digits=(10, 7))
    longitude = fields.Float(string='Longitude', digits=(10, 7))
    source_location_code = fields.Char(string='Source Location Code', index=True, copy=False)

    # --- Inline mixin fields ---
    source_record_id = fields.Char(string='Source Record ID', index=True, copy=False)
    source_dataset_id = fields.Many2one(
        'source.dataset', string='Source Dataset', ondelete='set null'
    )
    is_active = fields.Boolean(string='EP Is Active', default=True)
