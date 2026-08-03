import uuid
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError

class PragatiCustomer(models.Model):
    _name = 'pragati.customer'
    _description = 'Owner Details'
    _inherit = ['mail.thread']
    _order = 'name'

    # Basic Details
    name = fields.Char(string='Owner Name', required=True, tracking=True)
    photo = fields.Image(string='Owner Photo', max_width=1920, max_height=1920, required=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    # Primary Contact Details
    mobile = fields.Char(string='Primary Mobile Number', required=True, tracking=True)
    email = fields.Char(string='Primary Email ID', required=True, tracking=True)
    alternate_email = fields.Char(string='Alternate Email ID', tracking=True)

    # Emergency Contacts
    emergency_name_1 = fields.Char(string='Secondary Contact Name', required=True)
    emergency_number_1 = fields.Char(string='Secondary Contact Number', required=True)
    emergency_name_2 = fields.Char(string='Tertiary Contact Name')
    emergency_number_2 = fields.Char(string='Tertiary Contact Number')

    # Identification
    passbook_number = fields.Char(string='Passbook Number', required=True, tracking=True)

    # Addresses
    permanent_address = fields.Text(string='Permanent Address', required=True)
    is_same_address = fields.Boolean(string='Temporary Address is same as Permanent', default=False)
    temporary_address = fields.Text(string='Temporary Address')

    # Allowed Persons (Max 5)
    allowed_person_ids = fields.One2many('pragati.allowed.person', 'customer_id', string='Allowed Persons')

    # Default QR code for this owner, generated once and shown in the portal
    qr_token = fields.Char(string='Owner QR Token', default=lambda self: str(uuid.uuid4()), readonly=True, copy=False)

    # System Links
    partner_id = fields.Many2one('res.partner', string='Linked Contact', readonly=True, tracking=True)
    user_id = fields.Many2one('res.users', string='Linked Portal User', readonly=True, tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submit', 'Submitted')
    ], string='Status', default='draft', tracking=True)

    @api.onchange('is_same_address', 'permanent_address')
    def _onchange_address(self):
        if self.is_same_address:
            self.temporary_address = self.permanent_address
        elif not self.is_same_address and self.temporary_address == self.permanent_address:
            self.temporary_address = False

    @api.constrains('allowed_person_ids')
    def _check_allowed_persons_limit(self):
        for record in self:
            if len(record.allowed_person_ids) > 5:
                raise ValidationError(_("You can only add a maximum of 5 allowed persons."))

    def action_generate_qr(self):
        """(Re)generates this owner's QR access token. Safe to call again
        later if the code ever needs to be invalidated/reissued."""
        for record in self:
            record.qr_token = str(uuid.uuid4())

    def action_submit(self):
        """Creates backend contacts and portal user on Submit"""
        for record in self:
            if record.state == 'submit':
                continue

            partner = self.env['res.partner'].sudo().search([('email', '=', record.email)], limit=1)
            if not partner:
                partner = self.env['res.partner'].sudo().create({
                    'name': record.name,
                    'email': record.email,
                    'mobile': record.mobile,
                    'phone': record.mobile,
                    'company_type': 'person',
                })
            record.partner_id = partner.id

            user = self.env['res.users'].sudo().search([('login', '=', record.email)], limit=1)
            if not user:
                portal_group = self.env.ref('base.group_portal')
                user = self.env['res.users'].sudo().create({
                    'name': record.name,
                    'login': record.email,
                    'email': record.email,
                    'partner_id': partner.id,
                    'groups_id': [(6, 0, [portal_group.id])],
                })
            record.user_id = user.id

            record.write({'state': 'submit'})

        return {
            'effect': {
                'fadeout': 'slow',
                'message': _('Spectacular! Owner Details Submitted & Portal User Created!'),
                'type': 'rainbow_man',
            }
        }


class PragatiAllowedPerson(models.Model):
    _name = 'pragati.allowed.person'
    _description = 'Allowed Person in Property'

    customer_id = fields.Many2one('pragati.customer', string='Owner Reference', required=True, ondelete='cascade')
    name = fields.Char(string='Name', required=True)
    photo = fields.Image(string='Photo', max_width=1024, max_height=1024, required=True)
    relation = fields.Selection([
        ('wife', 'Wife'),
        ('husband', 'Husband'),
        ('son', 'Son'),
        ('daughter', 'Daughter'),
        ('father', 'Father'),
        ('mother', 'Mother'),
        ('brother', 'Brother'),
        ('sister', 'Sister'),
        ('friend', 'Friend'),
        ('other', 'Other'),
    ], string='Relationship', required=True)

    # Default QR code for this allowed person, generated once and shown in the portal
    qr_token = fields.Char(string='QR Token', default=lambda self: str(uuid.uuid4()), readonly=True, copy=False)

    def action_generate_qr(self):
        """(Re)generates this person's QR access token."""
        for record in self:
            record.qr_token = str(uuid.uuid4())