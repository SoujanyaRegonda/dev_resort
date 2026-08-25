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

    # Registration / Scheme Details (used by staff to locate an owner even
    # when they only recall the scheme name or registration reference)
    scheme = fields.Char(string='Scheme', tracking=True)
    registration_no = fields.Char(string='Registration No.', tracking=True)
    registration_date = fields.Date(string='Registration Date', tracking=True)
    registration_at = fields.Char(
        string='Registration At', tracking=True,
        help="Sub-Registrar Office / place where the sale document was registered.",
    )
    date_of_joining = fields.Date(string='Date of Joining (DOJ)', tracking=True)

    # Addresses
    permanent_address = fields.Text(string='Permanent Address', required=True)
    is_same_address = fields.Boolean(string='Temporary Address is same as Permanent', default=False)
    temporary_address = fields.Text(string='Temporary Address')

    # Allowed Persons (Max 5)
    allowed_person_ids = fields.One2many('pragati.allowed.person', 'customer_id', string='Allowed Persons')
    document_ids = fields.One2many('pragati.customer.document', 'customer_id', string='Documents')
    document_count = fields.Integer(string='Documents', compute='_compute_document_count')

    # Denormalized, stored & searchable list of allowed-person names, so
    # staff (and the AMC Contract search below) can find an owner just by
    # typing a family member's name - front-desk callers very often only
    # remember who they are, not the venture/sector/plot.
    allowed_persons_names = fields.Char(
        string='Allowed Persons (Names)', compute='_compute_allowed_persons_names',
        store=True, help="Auto-generated from the Allowed Persons tab, used for search.",
    )

    # Default QR code for this owner, generated once and shown in the portal
    qr_token = fields.Char(string='Owner QR Token', default=lambda self: str(uuid.uuid4()), readonly=True, copy=False)

    # All AMC Contracts (pragati.property.sale) linked to this owner, keyed
    # off the contract's own owner_customer_id (already computed & stored
    # there from partner_id). This is what lets a single owner record show
    # up under BOTH the "Plot Owners" and "Villa Owners" menus below when
    # they hold a contract of each type - there is still only one owner
    # record; only the menu's domain differs.
    contract_ids = fields.One2many('pragati.property.sale', 'owner_customer_id', string='AMC Contracts')

    # System Links
    partner_id = fields.Many2one('res.partner', string='Linked Contact', readonly=True, tracking=True)
    user_id = fields.Many2one('res.users', string='Linked Portal User', readonly=True, tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('submit', 'Submitted')
    ], string='Status', default='draft', tracking=True)

    _sql_constraints = [
        ('qr_token_uniq', 'unique(qr_token)',
         'This QR token is already assigned to another owner! Please regenerate it.'),
    ]

    # -------------------------------------------------------------
    # Linked Properties / AMC Contracts & Smart Button Logic
    # -------------------------------------------------------------
    contract_count = fields.Integer(
        string='Properties / Contracts',
        compute='_compute_contract_count'
    )

    def _compute_contract_count(self):
        contract_obj = self.env['pragati.property.sale']
        for record in self:
            # Matches either by linked partner_id or direct owner_customer_id
            domain = ['|', ('owner_customer_id', '=', record.id),
                      ('partner_id', '=', record.partner_id.id)] if record.partner_id else [
                ('owner_customer_id', '=', record.id)]
            record.contract_count = contract_obj.search_count(domain)

    def action_view_contracts(self):
        self.ensure_one()
        domain = ['|', ('owner_customer_id', '=', self.id),
                  ('partner_id', '=', self.partner_id.id)] if self.partner_id else [('owner_customer_id', '=', self.id)]
        return {
            'name': _('Linked Properties & Contracts'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.property.sale',
            'view_mode': 'kanban,list,form',
            'domain': domain,
            'context': {
                'default_partner_id': self.partner_id.id if self.partner_id else False,
                'default_owner_customer_id': self.id,
            },
        }

    def _compute_transfer_count(self):
        transfer_obj = self.env['pragati.property.transfer']
        for record in self:
            record.transfer_count = transfer_obj.search_count(
                [('old_partner_id', '=', record.partner_id.id)]
            ) if record.partner_id else 0

    transfer_count = fields.Integer(
        string='Property Transfers', compute='_compute_transfer_count'
    )

    def action_view_property_transfers(self):
        """Opens the Property Ownership Transfer record(s) where this owner
        is the old/current owner being transferred out of a property."""
        self.ensure_one()
        domain = [('old_partner_id', '=', self.partner_id.id)] if self.partner_id else [('id', '=', False)]
        transfers = self.env['pragati.property.transfer'].search(domain)
        action = {
            'name': _('Property Transfer'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.property.transfer',
            'domain': domain,
        }
        if len(transfers) == 1:
            action.update({
                'view_mode': 'form',
                'res_id': transfers.id,
            })
        else:
            action.update({
                'view_mode': 'list,form',
            })
        return action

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

    def _compute_document_count(self):
        for record in self:
            record.document_count = len(record.document_ids)

    @api.depends('allowed_person_ids.name')
    def _compute_allowed_persons_names(self):
        for record in self:
            record.allowed_persons_names = ', '.join(record.allowed_person_ids.mapped('name'))

    def action_view_documents(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('pragati_resort.action_pragati_customer_document')
        action['domain'] = [('customer_id', '=', self.id)]
        action['context'] = {'default_customer_id': self.id}
        return action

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

    _sql_constraints = [
        ('qr_token_uniq', 'unique(qr_token)',
         'This QR token is already assigned to another allowed person! Please regenerate it.'),
    ]

    def action_generate_qr(self):
        """(Re)generates this person's QR access token."""
        for record in self:
            record.qr_token = str(uuid.uuid4())






class PragatiCustomerDocument(models.Model):
    _name = 'pragati.customer.document'
    _description = 'Owner Document'
    _order = 'upload_date desc, id desc'

    customer_id = fields.Many2one('pragati.customer', string='Owner', required=True, ondelete='cascade', index=True)

    name = fields.Char(string='Document Name', required=True)
    document_type = fields.Selection([
        ('id_proof', 'ID Proof'),
        ('agreement', 'Agreement'),
        ('noc', 'NOC'),
        ('other', 'Other'),
    ], string='Document Type', default='other', required=True)

    document = fields.Binary(string='File', required=True, attachment=True)
    document_filename = fields.Char(string='Filename')
    upload_date = fields.Date(string='Upload Date', default=fields.Date.context_today)

    file_icon = fields.Char(string='File Icon', compute='_compute_file_icon')

    def _compute_file_icon(self):
        for doc in self:
            ext = (doc.document_filename or '').lower().rsplit('.', 1)[-1] if doc.document_filename else ''
            if ext == 'pdf':
                doc.file_icon = 'fa-file-pdf-o'
            elif ext in ('jpg', 'jpeg', 'png', 'gif'):
                doc.file_icon = 'fa-file-image-o'
            elif ext in ('doc', 'docx'):
                doc.file_icon = 'fa-file-word-o'
            elif ext in ('xls', 'xlsx'):
                doc.file_icon = 'fa-file-excel-o'
            else:
                doc.file_icon = 'fa-file-o'