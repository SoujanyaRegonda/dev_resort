from odoo import models, fields, api
from odoo.exceptions import ValidationError, UserError
import logging

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # ============================================
    # FIELDS
    # ============================================

    # Workflow fields
    approver_1 = fields.Many2one(
        "res.users",
        string="Approver 1",
        readonly=True,
        help="First approver for vendor approval workflow (Vendors only)"
    )
    approver_2 = fields.Many2one(
        "res.users",
        string="Approver 2",
        readonly=True,
        help="Second approver for vendor approval workflow (Vendors only)"
    )

    is_current_user_approver = fields.Boolean(
        compute="_compute_is_current_user_approver",
        store=False,
        help="Used in XML views to hide/show Approve/Reject buttons based on the logged-in user."
    )

    state = fields.Selection([
        ('waiting_approval', 'Waiting Approval'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
    ], default='waiting_approval', readonly=True, string="Approval Status",
        help="Tracks the custom workflow state for vendors. Customers default to this but bypass the UI.")

    # Tax & Identification fields
    l10n_in_pan = fields.Char(
        help="PAN number for Indian vendors. Uniqueness and requirement are enforced via constraints."
    )

    # OVERRIDE: Remove the strict 'liability_payable' domain from the base account module.
    # Odoo will automatically keep company_dependent=True and the string labels from the base module.
    # We only restrict 'deprecated' accounts so users don't select archived ones.
    property_account_payable_id = fields.Many2one(
        'account.account',
        domain="[('deprecated', '=', False)]"
    )

    # GST Certificate Upload
    gst_certificate = fields.Binary(
        string="GST Certificate",
        attachment=True,
        help="Binary file storage for the vendor's GST certificate."
    )
    gst_certificate_name = fields.Char(
        string="GST Certificate Filename",
        tracking=True  # Tracking the filename safely logs the upload/change activity in the chatter
    )

    # ============================================
    # OVERRIDDEN BASE METHODS
    # ============================================

    @api.model
    def default_get(self, fields_list):
        """
        Overrides default_get to pre-fill the Approver fields in the UI the moment
        the user clicks the 'New' button to create a vendor.
        """
        vals = super().default_get(fields_list)

        # Prevent default payable accounts from attaching before workflow completion
        if 'property_account_payable_id' in fields_list:
            if not self.env.context.get('default_property_account_payable_id'):
                vals['property_account_payable_id'] = False

        # Identify if the user is opening the 'Vendor' form (not Customer)
        is_vendor = self.env.context.get('default_supplier_rank', 0) > 0 or self.env.context.get(
            'res_partner_search_mode') == 'supplier'

        # If it's a vendor, fetch and pre-fill the default approvers
        if is_vendor:
            approver_1 = self.env['res.users'].search([('login', '=', "chandukishore@pragatibiopharma.com")], limit=1)
            approver_2 = self.env['res.users'].search([('login', '=', "hanumantharao.p@pragatigroup.com")], limit=1)

            if approver_1 and 'approver_1' in fields_list:
                vals['approver_1'] = approver_1.id
            if approver_2 and 'approver_2' in fields_list:
                vals['approver_2'] = approver_2.id

        return vals

    @api.model_create_multi
    def create(self, vals_list):
        """
        Overrides the bulk create method to inject our approval workflow logic.
        Validates duplicates, formats PAN, assigns approvers, and archives vendors
        until they are approved.
        """
        # Fetch approvers once to use across the whole bulk creation list
        approver_1 = self.env['res.users'].search([('login', '=', "chandukishore@pragatibiopharma.com")], limit=1)
        approver_2 = self.env['res.users'].search([('login', '=', "hanumantharao.p@pragatigroup.com")], limit=1)

        # STEP 1: Pre-process the dictionaries before record creation
        for vals in vals_list:
            # Block exact duplicate vendor names
            if vals.get('name'):
                existing_vendor = self.search([
                    ('name', '=', vals['name']),
                    ('supplier_rank', '>', 0)  # Only check vendors, not customers
                ], limit=1)
                if existing_vendor:
                    raise ValidationError(
                        f"Vendor with name '{vals['name']}' already exists. Please use a unique vendor name."
                    )

            # Standardize PAN formatting
            if 'l10n_in_pan' in vals and vals['l10n_in_pan']:
                vals['l10n_in_pan'] = vals['l10n_in_pan'].replace(' ', '').upper()

            # Determine if this specific dictionary represents a vendor
            is_vendor = vals.get('supplier_rank', 0) > 0 or self.env.context.get('default_supplier_rank', 0) > 0

            if is_vendor:
                # Failsafe: Ensure approvers are assigned even if default_get UI was bypassed (e.g., API/Excel import)
                if not vals.get('approver_1'):
                    vals['approver_1'] = approver_1.id if approver_1 else False
                if not vals.get('approver_2'):
                    vals['approver_2'] = approver_2.id if approver_2 else False

                vals['state'] = 'waiting_approval'
                vals['active'] = False  # Keep them archived so they can't be used in Purchase Orders yet
                _logger.info(f"✓ Vendor '{vals.get('name')}' created in WAITING APPROVAL (archived)")
            else:
                # Standard customers are created as active instantly
                vals['active'] = True
                _logger.info(f"✓ Customer '{vals.get('name')}' created")

        # STEP 2: Let Odoo physically create the records in the database
        partners = super(ResPartner, self).create(vals_list)

        # STEP 3: Post-creation actions (Accounts and Mail Activities)
        for i, partner in enumerate(partners):
            # ODOO 18 FIX: We check the original `vals_list` for supplier_rank instead of `partner.supplier_rank`
            # because Odoo's aggressive record cache sometimes delays populating context-injected default fields.
            is_vendor = vals_list[i].get('supplier_rank', 0) > 0 or self.env.context.get('default_supplier_rank', 0) > 0

            if is_vendor:
                # Generate their unique Chart of Account
                partner._create_partner_payable_account()

                # Generate To-Do notifications for both approvers
                for approver in [partner.approver_1, partner.approver_2]:
                    if approver:
                        self.env['mail.activity'].create({
                            'res_model_id': self.env['ir.model']._get_id('res.partner'),
                            'res_id': partner.id,
                            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
                            'summary': f"Vendor Approval: {partner.name}",
                            'note': f"<p>Please review and approve vendor: <strong>{partner.name}</strong></p>",
                            'user_id': approver.id,
                        })
                        _logger.info(f"✓ Activity created for {approver.name}")

        return partners

    def write(self, vals):
        """
        Overrides the write method to auto-format PANs on edit, and enforce the 
        strict lock that prevents editing rejected vendors.
        """
        # Auto-format PAN during edits
        if 'l10n_in_pan' in vals and vals['l10n_in_pan']:
            vals['l10n_in_pan'] = vals['l10n_in_pan'].replace(' ', '').upper()

        # Block direct editing of rejected vendors unless bypassed by system context
        if not self.env.context.get('bypass_vendor_lock'):
            for rec in self:
                if rec.supplier_rank > 0 and rec.state == 'rejected':
                    if any(f in vals for f in ['name', 'l10n_in_pan']):
                        raise UserError("Cannot edit rejected vendors.")

        return super(ResPartner, self).write(vals)

    # ============================================
    # COMPUTE METHODS
    # ============================================

    @api.depends()
    def _compute_is_current_user_approver(self):
        """
        Checks if the currently logged-in user matches Approver 1 or Approver 2.
        Used primarily by the XML view to hide the Approve/Reject buttons from normal users.
        """
        user = self.env.user
        for rec in self:
            if rec.supplier_rank > 0:
                rec.is_current_user_approver = user in (rec.approver_1 | rec.approver_2)
            else:
                rec.is_current_user_approver = False

    # ============================================
    # VALIDATION METHODS
    # ============================================

    def _check_is_vendor(self):
        """Helper to ensure actions are only run on vendors."""
        self.ensure_one()
        if self.supplier_rank <= 0:
            raise UserError("Action only available for vendors.")

    def _check_is_approver(self):
        """Helper to ensure the user has rights to approve/reject."""
        self.ensure_one()
        if self.env.user not in (self.approver_1 | self.approver_2):
            raise UserError("You are not allowed to approve/reject.")

    # ============================================
    # APPROVAL WORKFLOW ACTIONS
    # ============================================

    def action_approve(self):
        """
        Triggered by the 'Approve' button.
        Unarchives the partner, marks To-Do activities as done, and un-deprecates
        their associated payable account so it can be used in transactions.
        """
        self.ensure_one()
        self._check_is_vendor()
        self._check_is_approver()

        if self.state != 'waiting_approval':
            raise UserError("Can only approve vendors waiting for approval.")

        # Mark pending activities as completed
        if self.activity_ids:
            self.activity_ids.action_done()

        # 1. Unarchive the Partner & Set State to Approved
        vals = {
            'active': True,
            'state': 'approved'
        }

        # 2. Enable the backend accounting (Make it usable)
        if self.property_account_payable_id:
            # Sudo is required because standard approvers might not have 'Advisor' accounting rights
            self.property_account_payable_id.sudo().write({'deprecated': False})
            _logger.info(f"✓ Account {self.property_account_payable_id.code} is now ACTIVE")

        # Use bypass context to avoid our own write restrictions
        self.with_context(bypass_vendor_lock=True).write(vals)

        # Commit immediately so UI reflects changes instantly
        self.env.cr.commit()

        _logger.info(f"✓ Vendor '{self.name}' APPROVED and unarchived")

        # Return a rainbow success notification to the UI
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Approved',
                'message': f"Vendor '{self.name}' and Account Active!",
                'type': 'success',
                'sticky': False,
            }
        }

    def action_reject(self):
        """
        Triggered by the 'Reject' button.
        Leaves the partner archived, marks To-Do activities as done, and physically 
        deletes the generated payable account to keep the Chart of Accounts clean.
        """
        self.ensure_one()
        self._check_is_vendor()
        self._check_is_approver()

        if self.state in ('approved', 'rejected'):
            raise UserError("Already processed.")

        # Mark pending activities as completed
        if self.activity_ids:
            self.activity_ids.action_done()

        # Delete the unused payable account to prevent CoA clutter
        if self.property_account_payable_id:
            try:
                self.property_account_payable_id.sudo().unlink()
                _logger.info(f"✓ Payable account deleted for rejected vendor")
            except Exception as e:
                _logger.warning(f"Could not delete account: {str(e)}")

        self.with_context(bypass_vendor_lock=True).write({
            'state': 'rejected',
            'property_account_payable_id': False
        })

        _logger.info(f"✓ Vendor '{self.name}' REJECTED")

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Rejected',
                'message': f"Vendor '{self.name}' has been rejected.",
                'type': 'info',
                'sticky': False,
            }
        }

    # ============================================
    # PAYABLE ACCOUNT CREATION
    # ============================================

    def _create_partner_payable_account(self):
        """
        Automatically generates a unique 'liability_current' Chart of Account 
        for the vendor. Iterates sequentially to find the next available free code.
        """
        self.ensure_one()
        company = self.company_id or self.env.company

        # ODOO 18 FIX: Search using 'company_ids' (Many2many) instead of 'company_id'
        # We look for the last created 'liability_current' account to base our next number on.
        last_account = self.env['account.account'].search(
            [('company_ids', 'in', company.id), ('account_type', '=', 'liability_current')],
            order='code desc',
            limit=1
        )

        # Extract the digits from the code to increment, or default to 211001
        if last_account and ''.join(filter(str.isdigit, last_account.code)):
            base_code = ''.join(filter(str.isdigit, last_account.code))
            next_code_num = int(base_code) + 1
        else:
            next_code_num = 211001

        attempts = 0
        max_attempts = 1000  # Massive limit to guarantee creation while protecting the server from infinite loops

        while attempts < max_attempts:
            attempts += 1
            next_code = str(next_code_num).zfill(6)

            # [FIXED] Check if this exact code is used by ANY company in the database.
            # We use sudo() and active_test=False to ensure we check archived
            # accounts in other companies that the current user might not have access to.
            existing = self.env['account.account'].sudo().with_context(active_test=False).search([
                ('code', '=', next_code)
            ], limit=1)

            # If the code is totally free, create the account and stop
            if not existing:
                payable_account = self.env['account.account'].sudo().create({
                    'code': next_code,
                    'name': self.name,
                    'account_type': 'liability_current',
                    'reconcile': True,
                    'company_ids': [(6, 0, [company.id])],
                    'deprecated': True,  # Keep it archived until the vendor is officially approved
                })

                # Attach the new account to the partner record
                self.with_company(company).sudo().write({'property_account_payable_id': payable_account.id})
                _logger.info(
                    f"✓ Found free code and created deprecated liability_current account {next_code} for {self.name}")
                return

            # If taken, increment and try again
            next_code_num += 1

        # Failsafe if 1,000 consecutive numbers are somehow taken
        raise UserError(
            f"The system could not automatically complete the backend configuration for vendor '{self.name}'. "
            f"Please contact the Accounts department or IT support for assistance."
        )

    # ============================================
    # CONSTRAINTS (PAN & GST)
    # ============================================

    @api.constrains('l10n_in_pan', 'supplier_rank')
    def _check_pan_unique_and_required(self):
        """
        Database-level constraint ensuring PAN is unique, and strictly mandatory for vendors.
        Using a backend constraint prevents POS crashes for normal customers.
        """
        for rec in self:
            # 1. Enforce requirement only for Vendors
            if rec.supplier_rank > 0 and not rec.l10n_in_pan:
                raise ValidationError("PAN Number is strictly required for Vendors.")

            # 2. Check for duplicates across the entire database
            if rec.l10n_in_pan:
                pan = rec.l10n_in_pan.replace(' ', '').upper()
                dup = self.search([('l10n_in_pan', '=', pan), ('id', '!=', rec.id)], limit=1)
                if dup:
                    raise ValidationError(f'PAN already exists on: {dup.name}')

    @api.constrains('gst_certificate', 'supplier_rank')
    def _check_gst_certificate_required(self):
        """Ensure GST certificate binary file is attached for all vendors."""
        for rec in self:
            if rec.supplier_rank > 0 and not rec.gst_certificate:
                raise ValidationError(
                    "A GST Certificate must be attached before a Vendor can be saved and sent for approval.")

    # ============================================
    # FILE OPENER METHOD
    # ============================================

    def action_open_certificate(self):
        """
        Triggered by the UI 'View Document' button.
        Generates a dynamic URL to open the GST Certificate in a new browser tab.
        """
        self.ensure_one()

        # Check if the record is brand new and hasn't been committed to the database yet.
        # We need an actual database ID to generate the download URL.
        if isinstance(self.id, models.NewId) or not self.id:
            raise UserError("Please save the vendor record first to view the uploaded certificate.")

        if not self.gst_certificate:
            raise UserError("No certificate is attached.")

        # Return a URL action pointing to Odoo's internal web content controller
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content?model=res.partner&id={self.id}&field=gst_certificate&filename_field=gst_certificate_name',
            'target': 'new',
        }
