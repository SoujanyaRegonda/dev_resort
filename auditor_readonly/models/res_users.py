from odoo import models, fields


class ResUsers(models.Model):
    _inherit = 'res.users'

    is_auditor_readonly = fields.Boolean(string="Is Read-Only Auditor", default=False)