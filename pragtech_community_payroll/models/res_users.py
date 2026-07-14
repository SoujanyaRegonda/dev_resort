from odoo import models, api

class ResUsers(models.Model):
    _inherit = 'res.users'

    @api.model
    def is_hr_manager(self):
        return self.env.user.has_group('hr.group_hr_manager')

