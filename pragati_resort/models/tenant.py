from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class PragatiTenant(models.Model):
    _name = 'pragati.tenant'
    _description = 'Tenant Details'
    _inherit = ['mail.thread']
    _order = 'name'

    # Basic Details
    name = fields.Char(string='Tenant Name', required=True, tracking=True)
    photo = fields.Image(string='Tenant Photo', max_width=1920, max_height=1920, required=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    # Primary Contact Details
    mobile = fields.Char(string='Primary Mobile Number', required=True, tracking=True)
    email = fields.Char(string='Primary Email ID', required=True, tracking=True)
    alternate_email = fields.Char(string='Alternate Email ID', tracking=True)

    # Secondary & Tertiary Contacts (Replicated from Emergency Contacts)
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
    allowed_person_ids = fields.One2many('pragati.tenant.allowed.person', 'tenant_id', string='Allowed Persons')

    # System Links
    partner_id = fields.Many2one('res.partner', string='Linked Contact', readonly=True, tracking=True)
    user_id = fields.Many2one('res.users', string='Linked Portal User', readonly=True, tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submit', 'Submitted')
    ], string='Status', default='draft', tracking=True)

    @api.onchange('is_same_address', 'permanent_address')
    def _onchange_address(self):
        """Automatically synchronizes addresses if the tenant marks them as the same."""
        if self.is_same_address:
            self.temporary_address = self.permanent_address
        elif not self.is_same_address and self.temporary_address == self.permanent_address:
            self.temporary_address = False

    @api.constrains('allowed_person_ids')
    def _check_allowed_persons_limit(self):
        """Ensures the tenant cannot register more than 5 allowed persons."""
        for record in self:
            if len(record.allowed_person_ids) > 5:
                raise ValidationError(_("You can only add a maximum of 5 allowed persons."))

    def action_submit(self):
        """Creates backend contacts and a portal user for the tenant upon submission."""
        for record in self:
            if record.state == 'submit':
                continue

            # Ensure Contact (res.partner) exists or create one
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

            # Ensure Portal User (res.users) exists or create one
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
                'message': _('Spectacular! Tenant Details Submitted & Portal User Created!'),
                'type': 'rainbow_man',
            }
        }


class PragatiTenantAllowedPerson(models.Model):
    _name = 'pragati.tenant.allowed.person'
    _description = 'Allowed Person for Tenant'

    tenant_id = fields.Many2one('pragati.tenant', string='Tenant Reference', required=True, ondelete='cascade')
    name = fields.Char(string='Name', required=True)
    photo = fields.Image(string='Photo', max_width=1024, max_height=1024, required=True)
    relation = fields.Selection([
        ('family', 'Family Member'),
        ('co_tenant', 'Co-Tenant / Roommate'),
        ('staff', 'Staff / Maid'),
        ('other', 'Other')
    ], string='Relationship', required=True, default='family')
