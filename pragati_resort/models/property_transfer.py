from odoo import models, fields, api, _
from odoo.exceptions import UserError


# =========================================================================
# PROPERTY OWNERSHIP TRANSFER
# Staff capture the new owner's details against an already-owned property,
# route it through the same department-driven Approver 1 / Approver 2 flow
# as the Discount Voucher, and on completion this automatically creates the
# new owner's portal account (reusing the standard Owner Details flow) and
# a new Plot/Villa contract on the same property.
# =========================================================================
class PragatiPropertyTransfer(models.Model):
    _name = 'pragati.property.transfer'
    _description = 'Property Ownership Transfer'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default=lambda self: _('New'), copy=False, readonly=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    request_date = fields.Date(string='Request Date', default=fields.Date.context_today, tracking=True)

    # ------------------------------------------------------------
    # PROPERTY BEING TRANSFERRED
    # ------------------------------------------------------------
    property_id = fields.Many2one('pragati.property', string='Property Unit', required=True, tracking=True)
    venture_id = fields.Many2one('pragati.venture', related='property_id.venture_id', store=True, readonly=True)
    sector_id = fields.Many2one('pragati.sector', related='property_id.sector_id', store=True, readonly=True)
    plot_area_sqyd = fields.Float(related='property_id.plot_area_sqyd', readonly=True,
                                  string='Plot Area (Sq. Yards)')

    # ------------------------------------------------------------
    # CURRENT (OLD) OWNER - auto-detected from the property's existing
    # contract, the same model the AMC Due List already links dues to.
    # ------------------------------------------------------------
    old_contract_id = fields.Many2one('pragati.property.sale', string='Current Contract',
                                      compute='_compute_old_owner', store=True, readonly=True)
    old_partner_id = fields.Many2one('res.partner', string='Current Owner',
                                     compute='_compute_old_owner', store=True, readonly=True, tracking=True)

    @api.depends('property_id')
    def _compute_old_owner(self):
        Sale = self.env['pragati.property.sale'].sudo()
        for rec in self:
            contract = Sale.search([('property_id', '=', rec.property_id.id)], order='id desc', limit=1) \
                if rec.property_id else Sale.browse()
            rec.old_contract_id = contract.id if contract else False
            rec.old_partner_id = contract.partner_id.id if contract else False

    # ------------------------------------------------------------
    # NEW OWNER DETAILS - the same information captured by the standard
    # Owner Details (pragati.customer) onboarding screen, so filling this
    # in feels identical to that existing flow.
    # ------------------------------------------------------------
    new_owner_name = fields.Char(string='New Owner Name', required=True, tracking=True)
    new_owner_photo = fields.Image(string='New Owner Photo', max_width=1920, max_height=1920)
    new_owner_mobile = fields.Char(string='Primary Mobile Number', required=True, tracking=True)
    new_owner_email = fields.Char(string='Primary Email ID', required=True, tracking=True)
    new_owner_alternate_email = fields.Char(string='Alternate Email ID')

    new_owner_emergency_name_1 = fields.Char(string='Secondary Contact Name', required=True)
    new_owner_emergency_number_1 = fields.Char(string='Secondary Contact Number', required=True)
    new_owner_emergency_name_2 = fields.Char(string='Tertiary Contact Name')
    new_owner_emergency_number_2 = fields.Char(string='Tertiary Contact Number')

    new_owner_passbook_number = fields.Char(string='Passbook Number', required=True, tracking=True)

    new_owner_permanent_address = fields.Text(string='Permanent Address', required=True)
    new_owner_is_same_address = fields.Boolean(string='Temporary Address is same as Permanent', default=False)
    new_owner_temporary_address = fields.Text(string='Temporary Address')

    @api.onchange('new_owner_is_same_address', 'new_owner_permanent_address')
    def _onchange_new_owner_address(self):
        if self.new_owner_is_same_address:
            self.new_owner_temporary_address = self.new_owner_permanent_address
        elif not self.new_owner_is_same_address and \
                self.new_owner_temporary_address == self.new_owner_permanent_address:
            self.new_owner_temporary_address = False

    transfer_reason = fields.Selection([
        ('sale', 'Sale'),
        ('gift', 'Gift'),
        ('inheritance', 'Inheritance'),
        ('other', 'Other'),
    ], string='Reason for Transfer', required=True, default='sale', tracking=True)
    transfer_notes = fields.Text(string='Additional Notes')

    document_ids = fields.One2many('pragati.property.transfer.document', 'transfer_id',
                                   string='Supporting Documents')

    # ------------------------------------------------------------
    # APPROVAL - SAME DEPARTMENT-DRIVEN PATTERN AS THE DISCOUNT VOUCHER
    # ------------------------------------------------------------
    department_id = fields.Many2one('hr.department', string='Department', tracking=True,
                                    help="Select the department whose configured Approver 1 & Approver 2 "
                                         "will be used for this transfer's approval flow.")
    approver_1_id = fields.Many2one('res.users', string='Approver 1', compute='_compute_department_approvers',
                                    store=True, readonly=True, tracking=True)
    approver_2_id = fields.Many2one('res.users', string='Approver 2', compute='_compute_department_approvers',
                                    store=True, readonly=True, tracking=True)

    @api.depends('department_id')
    def _compute_department_approvers(self):
        for rec in self:
            rec.approver_1_id = rec.department_id.approver1
            rec.approver_2_id = rec.department_id.approver2

    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting_approver1', 'Waiting For Approver 1'),
        ('waiting_approver2', 'Waiting For Approver 2'),
        ('approved', 'Approved'),
        ('rejected_approver1', 'Rejected By Approver 1'),
        ('rejected_approver2', 'Rejected By Approver 2'),
        ('transferred', 'Ownership Transferred'),
    ], string='Status', default='draft', required=True, tracking=True)

    reject_reason = fields.Text(string='Reason for Rejection', tracking=True, readonly=True)
    transfer_date = fields.Date(string='Transferred On', readonly=True, copy=False)

    # ------------------------------------------------------------
    # RESULT OF A COMPLETED TRANSFER
    # ------------------------------------------------------------
    new_customer_id = fields.Many2one('pragati.customer', string='New Owner Record', readonly=True, copy=False)
    new_partner_id = fields.Many2one('res.partner', string='New Owner Contact', readonly=True, copy=False)
    new_contract_id = fields.Many2one('pragati.property.sale', string='New Contract', readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pragati.property.transfer') or _('New')
        return super().create(vals_list)

    # ------------------------------------------------------------
    # APPROVAL WORKFLOW - MIRRORS THE DISCOUNT VOUCHER FLOW EXACTLY
    # ------------------------------------------------------------
    def action_request_approval(self):
        for rec in self:
            if not rec.department_id:
                raise UserError(_("Please select a Department so the approvers can be fetched."))
            if not rec.approver_1_id or not rec.approver_2_id:
                raise UserError(_("The selected Department does not have both Approver 1 and Approver 2 configured."))
            if not rec.old_partner_id:
                raise UserError(_("No existing contract/owner was found for this property - "
                                   "please double-check the Property Unit selected."))

            rec.write({'state': 'waiting_approver1', 'reject_reason': False})
            rec.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=rec.approver_1_id.id,
                summary=_("Property Transfer Approval Required (Approver 1): %s") % rec.name,
                note=_("Please review the ownership transfer of %s from %s to %s.") % (
                    rec.property_id.name, rec.old_partner_id.name, rec.new_owner_name),
            )

    def action_approve(self):
        for rec in self:
            if rec.state == 'waiting_approver1':
                if self.env.user != rec.approver_1_id:
                    raise UserError(_("Only Approver 1 for this transfer can approve at this stage."))
                rec.write({'state': 'waiting_approver2'})
                rec.activity_feedback(['mail.mail_activity_data_todo'])
                rec.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=rec.approver_2_id.id,
                    summary=_("Property Transfer Approval Required (Approver 2): %s") % rec.name,
                    note=_("Please review the ownership transfer of %s from %s to %s.") % (
                        rec.property_id.name, rec.old_partner_id.name, rec.new_owner_name),
                )
            elif rec.state == 'waiting_approver2':
                if self.env.user != rec.approver_2_id:
                    raise UserError(_("Only Approver 2 for this transfer can approve at this stage."))
                rec.write({'state': 'approved'})
                rec.activity_feedback(['mail.mail_activity_data_todo'])
            else:
                raise UserError(_("This transfer is not currently waiting for approval."))

    def action_reject_wizard(self):
        self.ensure_one()
        return {
            'name': _('Reason for Rejection'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.property.transfer.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_transfer_id': self.id},
        }

    def action_reset_draft(self):
        self.write({'state': 'draft', 'reject_reason': False})

    # ------------------------------------------------------------
    # FINALIZE - creates the new owner's portal account and a new
    # Plot/Villa contract, once Approved.
    # ------------------------------------------------------------
    def action_complete_transfer(self):
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(_("This transfer must be Approved before it can be completed."))

        # 1. Create the new owner exactly the same way the standard Owner
        # Details screen does - reusing that model's own action_submit()
        # so the portal user gets created identically everywhere in the
        # system, not via a second copy of that logic here.
        customer = self.env['pragati.customer'].sudo().create({
            'name': self.new_owner_name,
            'photo': self.new_owner_photo,
            'mobile': self.new_owner_mobile,
            'email': self.new_owner_email,
            'alternate_email': self.new_owner_alternate_email,
            'emergency_name_1': self.new_owner_emergency_name_1,
            'emergency_number_1': self.new_owner_emergency_number_1,
            'emergency_name_2': self.new_owner_emergency_name_2,
            'emergency_number_2': self.new_owner_emergency_number_2,
            'passbook_number': self.new_owner_passbook_number,
            'permanent_address': self.new_owner_permanent_address,
            'is_same_address': self.new_owner_is_same_address,
            'temporary_address': self.new_owner_temporary_address,
        })
        customer.action_submit()  # creates res.partner + portal res.users

        # 2. New Plot/Villa contract for the new owner on the SAME
        # property. Only property_id + partner_id are set here, since
        # that's all this codebase's AMC Due List code tells us
        # pragati.property.sale needs. If that model has other required
        # fields (sale date, agreement number, plot/villa type, price,
        # etc.) this create() will need those added.
        new_contract = self.env['pragati.property.sale'].sudo().create({
            'property_id': self.property_id.id,
            'partner_id': customer.partner_id.id,
        })

        # 3. Best-effort: close out the OLD contract on this property, if
        # that model has an 'active' flag to archive it with.
        if self.old_contract_id and 'active' in self.old_contract_id._fields:
            self.old_contract_id.sudo().write({'active': False})

        self.write({
            'state': 'transferred',
            'transfer_date': fields.Date.context_today(self),
            'new_customer_id': customer.id,
            'new_partner_id': customer.partner_id.id,
            'new_contract_id': new_contract.id,
        })


class PragatiPropertyTransferDocument(models.Model):
    _name = 'pragati.property.transfer.document'
    _description = 'Property Transfer Supporting Document'
    _order = 'id desc'

    transfer_id = fields.Many2one('pragati.property.transfer', string='Transfer', required=True,
                                  ondelete='cascade')
    name = fields.Char(string='Document Name', required=True)
    document_type = fields.Selection([
        ('sale_deed', 'Sale Deed'),
        ('noc', 'NOC'),
        ('id_proof', 'ID Proof of New Owner'),
        ('other', 'Other'),
    ], string='Document Type', default='other', required=True)
    document = fields.Binary(string='File', required=True, attachment=True)
    document_filename = fields.Char(string='Filename')


# =========================================================================
# WIZARD: REJECTION REASON POPUP (SAME PATTERN AS THE VOUCHER WIZARD)
# =========================================================================
class PragatiPropertyTransferRejectWizard(models.TransientModel):
    _name = 'pragati.property.transfer.reject.wizard'
    _description = 'Property Transfer Rejection Wizard'

    transfer_id = fields.Many2one('pragati.property.transfer', required=True)
    reason = fields.Text(string='Reason for Rejection', required=True)

    def action_confirm_reject(self):
        transfer = self.transfer_id
        if transfer.state == 'waiting_approver1':
            new_state = 'rejected_approver1'
        elif transfer.state == 'waiting_approver2':
            new_state = 'rejected_approver2'
        else:
            new_state = 'rejected_approver1'  # fallback safety net

        transfer.write({'state': new_state, 'reject_reason': self.reason})
        transfer.activity_feedback(['mail.mail_activity_data_todo'])