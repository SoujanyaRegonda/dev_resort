from datetime import timedelta
from odoo import models, fields

class HrEmployeeBase(models.AbstractModel):
    _inherit = 'hr.employee.base'

    def _compute_newly_hired(self):
        new_hire_field = self._get_new_hire_field()
        new_hire_date = fields.Datetime.now() - timedelta(days=90)
        for employee in self:
            hire_date = employee[new_hire_field]
            if hire_date:
                # Ensure it's a datetime, then convert to date for comparison
                hire_date_obj = fields.Datetime.to_datetime(hire_date).date()
                employee.newly_hired = hire_date_obj > new_hire_date.date()
            else:
                employee.newly_hired = False
