from datetime import date, timedelta
from odoo import api, fields, models


class TimePeriod(models.Model):
    _name = 'time.period'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Canonical Time Period'
    _order = 'period_start, grain'

    name = fields.Char(compute='_compute_name', store=True)
    grain = fields.Selection([
        ('day', 'Day'),
        ('week', 'Week'),
        ('month', 'Month'),
        ('quarter', 'Quarter'),
        ('year', 'Year'),
    ], string='Grain', required=True)
    period_index = fields.Integer(string='Period Index')
    period_start = fields.Date(string='Period Start Date', required=True)
    period_end = fields.Date(string='Period End Date', required=True)
    year = fields.Integer(string='Calendar Year', required=True)
    month = fields.Integer(string='Calendar Month')
    day = fields.Integer(string='Day of Month')
    day_of_week = fields.Integer(string='Day of Week')
    week_of_year = fields.Integer(string='Week Number')

    _sql_constraints = [
        ('grain_start_uniq', 'unique(grain, period_start)', 'Period already exists for this grain and start date.'),
    ]

    @api.depends('grain', 'period_start')
    def _compute_name(self):
        for r in self:
            r.name = f"{r.grain.title() if r.grain else ''} {r.period_start}"

    @api.model
    def generate_days(self, start, end):
        existing = set(self.search([('grain', '=', 'day')]).mapped('period_start'))
        vals, d, idx = [], start, 0
        while d <= end:
            if d not in existing:
                vals.append({
                    'grain': 'day',
                    'period_index': idx,
                    'period_start': d,
                    'period_end': d,
                    'year': d.year,
                    'month': d.month,
                    'day': d.day,
                    'day_of_week': d.weekday(),
                    'week_of_year': d.isocalendar()[1],
                })
            d += timedelta(days=1)
            idx += 1
        return self.create(vals)

    @api.model
    def action_generate_current_year(self):
        current_year = date.today().year
        self.generate_days(date(current_year, 1, 1), date(current_year, 12, 31))
        return True
