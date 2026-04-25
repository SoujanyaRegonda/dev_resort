from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.osv import expression
from datetime import datetime


class ACSPatient(models.Model):
    _name = 'hms.patient'
    _description = 'Patient'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'acs.hms.mixin', 'acs.documnt.mixin']
    _inherits = {
        'res.partner': 'partner_id',
    }
    # Odoo 18: _rec_names_search defines which fields the default search logic uses
    _rec_names_search = ['name', 'code', 'mobile']

    @api.depends('partner_id')
    def _rec_count(self):
        Invoice = self.env['account.move']
        for rec in self:
            # Count invoices related to the partner
            rec.invoice_count = Invoice.sudo().search_count([('partner_id', '=', rec.partner_id.id)])

    vat_number = fields.Char(string='GST NO.', related='partner_id.vat', readonly=False)
    partner_id = fields.Many2one('res.partner', required=True, ondelete='restrict', auto_join=True,
                                 string='Related Partner', help='Partner-related data of the Patient')
    gov_code = fields.Char(string='Government Identity', copy=False, tracking=True)
    marital_status = fields.Selection([
        ('single', 'Single'),
        ('married', 'Married'),
        ('divorced', 'Divorced'),
        ('widow', 'Widow')], string='Marital Status', default="single")
    spouse_name = fields.Char("Spouse's Name")
    spouse_edu = fields.Char("Spouse's Education")
    spouse_business = fields.Char("Spouse's Business")
    education = fields.Char("Patient Education")
    is_corpo_tieup = fields.Boolean(string='Corporate Tie-Up',
                                    help="If not checked, these Corporate Tie-Up Group will not be visible at all.")
    corpo_company_id = fields.Many2one('res.partner', string='Corporate Company',
                                       domain="[('is_company', '=', True), ('customer_rank', '>', 0)]",
                                       ondelete='restrict')
    emp_code = fields.Char(string='Employee Code')
    user_id = fields.Many2one('res.users', string='Related User', ondelete='cascade',
                              help='User-related data of the patient')
    primary_physician_id = fields.Many2one('hms.physician', 'Primary Care Doctor')
    acs_tag_ids = fields.Many2many('hms.patient.tag', 'patient_tag_hms_rel', 'tag_id', 'patient_tag_id',
                                   string="HMS Tags")

    invoice_count = fields.Integer(compute='_rec_count', string='# Invoices')
    occupation = fields.Char("Occupation")
    acs_religion_id = fields.Many2one('acs.religion', string="Religion")
    religion = fields.Char("Old Religion")
    caste = fields.Char("Tribe")
    nationality_id = fields.Many2one("res.country", string="Nationality")
    passport = fields.Char("Passport Number")
    active = fields.Boolean(string="Active", default=True)
    location_url = fields.Text()

    # Odoo 18: name_get() is removed. Logic is moved here.
    @api.depends('name', 'title.shortcut')
    def _compute_display_name(self):
        for rec in self:
            name = rec.name or ""
            if rec.title and rec.title.shortcut:
                name = f"{rec.title.shortcut} {name}"
            rec.display_name = name.strip()

    @api.onchange('partner_id')
    def onchange_patient(self):
        if self.partner_id:
            self.vat_number = self.partner_id.vat

    def check_gov_code(self, gov_code):
        patient = self.search([('gov_code', '=', gov_code)], limit=1)
        if patient:
            raise ValidationError(_('Patient already exists with Government Identity: %s.') % (gov_code))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('code', '/') == '/':
                vals['code'] = self.env['ir.sequence'].next_by_code('hms.patient') or ''

            # Context-aware company check
            company = self.env.company
            if vals.get('company_id'):
                company = self.env['res.company'].sudo().browse(vals.get('company_id'))

            if company.unique_gov_code and vals.get('gov_code'):
                self.check_gov_code(vals.get('gov_code'))

            # Ensure the partner is ranked as a customer
            vals['customer_rank'] = True
        return super().create(vals_list)

    def write(self, values):
        company = self.company_id or self.env.company
        if company.unique_gov_code and values.get('gov_code'):
            self.check_gov_code(values.get('gov_code'))
        return super(ACSPatient, self).write(values)

    def view_invoices(self):
        invoices = self.env['account.move'].search([
            ('partner_id', '=', self.partner_id.id),
            ('move_type', 'in', ('out_invoice', 'out_refund'))
        ])
        action = self.with_context(acs_open_blank_list=True).acs_action_view_invoice(invoices)
        action['context'].update({
            'default_partner_id': self.partner_id.id,
            'default_patient_id': self.id,
        })
        return action

    @api.model
    def send_birthday_email(self):
        wish_template_id = self.env.ref('acs_hms_base.email_template_birthday_wish', raise_if_not_found=False)
        today = datetime.now()
        # Search for patients born on this month/day
        today_month_day = today.strftime('-%m-%d')
        patient_ids = self.search([('birthday', 'like', today_month_day)])
        for patient in patient_ids:
            if patient.email:
                template = patient.company_id.birthday_mail_template_id or wish_template_id
                if template:
                    template.sudo().send_mail(patient.id, force_send=True)

    @api.onchange('mobile')
    def _onchange_mobile_warning(self):
        if not self.mobile:
            return

        domain = [('mobile', '=', self.mobile)]
        if self._origin and self._origin.id:
            domain += [('id', '!=', self._origin.id)]

        duplicate_patients = self.sudo().search(domain)
        if duplicate_patients:
            patient = duplicate_patients[0]
            message = _(
                '\nThe Mobile number is already registered with another Patient: %s, Government Identity: %s, DOB: %s.'
                '\n\n Are you sure you want to continue?'
            ) % (patient.name, patient.gov_code, patient.birthday)

            return {
                'warning': {
                    'title': _("Warning for Mobile Duplication"),
                    'message': message,
                }
            }
