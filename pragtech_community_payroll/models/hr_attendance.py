# -*- coding: utf-8 -*-

from odoo import api, fields, models


class HrAttendance(models.Model):
    """
    This class extends the HR Attendance model to include additional fields
    and functionalities.
    """
    _inherit = 'hr.attendance'

    attendance_date = fields.Date(compute="compute_attendance_date",
                                  store=True,
                                  help="The date of attendance based on the "
                                       "check-in time.")

    @api.depends('check_in')
    def compute_attendance_date(self):
        """Compute function for the attendance date"""
        for rec in self:
            if rec.check_in:
                rec.attendance_date = rec.check_in.date()
