from odoo import models, fields, api, _


class PragatiCustomer(models.Model):
    _name = 'pragati.customer'
    _description = 'Pragati Customer Registration'
    _inherit = ['mail.thread']
    _order = 'name'

    # Basic Details (Mandatory)
    name = fields.Char(string='Customer Name', required=True, tracking=True)
    photo = fields.Image(string='Customer Photo', max_width=1920, max_height=1920, required=True)

    # Primary Contact Details (Mandatory)
    mobile = fields.Char(string='Primary Mobile Number', required=True, tracking=True)
    email = fields.Char(string='Primary Email ID', required=True, tracking=True)
    alternate_email = fields.Char(string='Alternate Email ID', tracking=True)

    # Emergency Contact 1 (Mandatory)
    emergency_name_1 = fields.Char(string='Emergency Contact 1 Name', required=True)
    emergency_number_1 = fields.Char(string='Emergency Contact 1 Number', required=True)

    # Emergency Contact 2 (Optional)
    emergency_name_2 = fields.Char(string='Emergency Contact 2 Name')
    emergency_number_2 = fields.Char(string='Emergency Contact 2 Number')

    # Identification (Mandatory)
    passbook_number = fields.Char(string='Passbook Number', required=True, tracking=True)

    # Addresses (Mandatory)
    permanent_address = fields.Text(string='Permanent Address', required=True)
    is_same_address = fields.Boolean(string='Temporary Address is same as Permanent', default=False)
    temporary_address = fields.Text(string='Temporary Address')

    # Property Selection
    venture_id = fields.Many2one('pragati.venture', string='Venture', tracking=True, required=True)
    property_id = fields.Many2one(
        'pragati.property',
        string='Property Unit',
        domain="[('venture_id', '=', venture_id), ('state', '=', 'available')]",
        tracking=True,
        required=True
    )

    # System Links
    partner_id = fields.Many2one('res.partner', string='Linked Contact', readonly=True, tracking=True)
    user_id = fields.Many2one('res.users', string='Linked Portal User', readonly=True, tracking=True)

    # Status tracking for the registration workflow
    state = fields.Selection([
        ('draft', 'Draft'),
        ('registered', 'Registered')
    ], string='Status', default='draft', tracking=True)

    @api.onchange('is_same_address', 'permanent_address')
    def _onchange_address(self):
        """Automatically copy permanent address to temporary if the checkbox is ticked"""
        if self.is_same_address:
            self.temporary_address = self.permanent_address
        elif not self.is_same_address and self.temporary_address == self.permanent_address:
            self.temporary_address = False

    @api.onchange('venture_id')
    def _onchange_venture_id(self):
        """Clear property selection if the user changes the venture"""
        if self.property_id and self.property_id.venture_id != self.venture_id:
            self.property_id = False

    def action_register(self):
        """Confirm registration, create backend contacts/users, and trigger Rainbow Man"""
        for record in self:
            if record.state == 'registered':
                continue

            # 1. Update the property state to 'sold'
            if record.property_id and record.property_id.state == 'available':
                record.property_id.action_mark_as_sold()

            # 2. Safely create or fetch the Contact (res.partner)
            partner = self.env['res.partner'].sudo().search([('email', '=', record.email)], limit=1)
            if not partner:
                partner = self.env['res.partner'].sudo().create({
                    'name': record.name,
                    'email': record.email,
                    'mobile': record.mobile,
                    'phone': record.mobile,  # Maps mobile to standard phone field as well
                    'company_type': 'person',
                })
            record.partner_id = partner.id

            # 3. Safely create the Portal User (res.users)
            user = self.env['res.users'].sudo().search([('login', '=', record.email)], limit=1)
            if not user:
                # Fetch the portal group and force the user into ONLY this group
                portal_group = self.env.ref('base.group_portal')

                user = self.env['res.users'].sudo().create({
                    'name': record.name,
                    'login': record.email,
                    'email': record.email,
                    'partner_id': partner.id,
                    # (6, 0, [IDs]) completely replaces all default groups with ONLY the portal group
                    'groups_id': [(6, 0, [portal_group.id])],
                })
            record.user_id = user.id

            # 4. Mark status as registered
            record.write({'state': 'registered'})

        # 5. Return ONLY the Rainbow Man effect (Do not mix with ir.actions.client)
        return {
            'effect': {
                'fadeout': 'slow',
                'message': _(
                    '🎉 Spectacular! Customer "%s" is successfully registered, and Portal Access is active! 🏡') % self.name,
                'type': 'rainbow_man',
            }
        }