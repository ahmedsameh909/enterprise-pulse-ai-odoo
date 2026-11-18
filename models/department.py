from odoo import fields, models


class EnterpriseDepartment(models.Model):
    _name = 'enterprise.department'
    _inherit = ['enterprisepulse.abstract.model']
    _description = 'Enterprise Pulse Operational Department'
    _order = 'name'

    name = fields.Char(string='Department Name', required=True)
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company
    )
    parent_department_id = fields.Many2one(
        'enterprise.department',
        string='Parent Department'
    )
    source_department_code = fields.Char(string='Source Department Code')
    description = fields.Text(string='Department Description')

