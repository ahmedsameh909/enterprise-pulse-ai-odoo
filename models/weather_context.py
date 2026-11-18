from odoo import fields, models


class WeatherContext(models.Model):
    _name = 'weather.context'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Weather Context'
    _order = 'weather_date desc'

    location_id = fields.Many2one('stock.location', string='Location', required=True)
    weather_date = fields.Datetime(
        string='Observation / Forecast Timestamp',
        required=True
    )
    temperature = fields.Float(string='Temperature (°C)')
    precipitation = fields.Float(string='Precipitation (mm)')
    wind_speed = fields.Float(string='Wind Speed (km/h)')
    weather_condition = fields.Char(string='Weather Condition / Category')
    is_forecast = fields.Boolean(
        string='Is Forecast (vs Observed)',
        required=True,
        default=False
    )
    forecast_issue_time = fields.Datetime(string='Forecast Issue Timestamp')

