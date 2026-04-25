from odoo import api, fields, models, _
from datetime import datetime, date, timedelta
from odoo.exceptions import UserError

class OtBooking(models.Model):
    _name = 'acs.ot.booking'
    _description = "OT Booking"
    _inherit = ['mail.thread', 'mail.activity.mixin']

    @api.model
    def _get_end_date(self):
        return fields.Datetime.now() + timedelta(hours=2)

    name = fields.Char(string="Name", required=True, readonly=True, default='New', copy=False)
    patient_id = fields.Many2one('hms.patient', 'Patient', required=True, tracking=True)
    image_128 = fields.Binary(related='patient_id.image_128', string='Image', readonly=True)

    start_date = fields.Datetime('Start Date', default=fields.Datetime.now)
    end_date = fields.Datetime('End Date', default=_get_end_date)

    hospitalization_id = fields.Many2one('acs.hospitalization', string='Hospitalization')
    # surgery_template_id = fields.Many2one('hms.surgery.template', string='Surgery Template')
    # surgery_id = fields.Many2one('hms.surgery', string='Surgery', copy=False)

    note = fields.Text('Note')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirm', 'Confirmed'),
        ('cancel', 'Cancelled')], string='Status', default='draft', tracking=True)

    ot_id = fields.Many2one('acs.hospital.ot', 'Operation Theater', required=True)
    treatment_id = fields.Many2one('hms.treatment', string='Treatment', copy=False)

    def unlink(self):
        for data in self:
            if data.state == 'confirm':
                raise UserError(_('You can not delete record in confirmed state'))
        return super(OtBooking, self).unlink()

    def button_confirm(self):
        self.state = 'confirm'
        # Note: surgery_template_id is commented out in field definitions above.
        # Ensure it is uncommented if you use this logic.
        if hasattr(self, 'surgery_template_id') and not self.surgery_template_id:
            raise UserError(_('Please set Surgery First.'))

        if self.name == 'New':
            self.name = self.env['ir.sequence'].next_by_code('acs.ot.booking') or 'New'

    def button_cancel(self):
        self.state = 'cancel'

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
