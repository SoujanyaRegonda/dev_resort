
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class PatientLabTest(models.Model):
    _inherit = "patient.laboratory.test"

    appointment_id = fields.Many2one(
        'hms.appointment',
        string='Appointment',
        ondelete='restrict'
    )
    treatment_id = fields.Many2one(
        'hms.treatment',
        string='Treatment',
        ondelete='restrict'
    )
