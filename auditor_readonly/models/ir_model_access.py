from odoo import models, api
from odoo.exceptions import AccessError


class IrModelAccess(models.Model):
    _inherit = 'ir.model.access'

    @api.model
    def check(self, model, mode='read', raise_exception=True):
        if self.env.su:
            return super().check(model, mode=mode, raise_exception=raise_exception)

        if mode in ['write', 'create', 'unlink']:
            if self.env.user.is_auditor_readonly:
                if raise_exception:
                    raise AccessError("Auditors have read-only access and cannot modify data.")
                return False

        return super().check(model, mode=mode, raise_exception=raise_exception)