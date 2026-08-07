import uuid
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PragatiDomesticHelper(models.Model):
    _name = 'pragati.domestic.helper'
    _description = 'Domestic Helper / Driver Access Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Request No.', required=True, copy=False, readonly=True, default=lambda self: _('New'))

    customer_id = fields.Many2one('pragati.customer', string='Owner', required=True, index=True, tracking=True)

    # --- Helper details, as submitted from the portal ---
    helper_name = fields.Char(string='Full Name', required=True, tracking=True)
    helper_type = fields.Selection([
        ('maid', 'Maid'),
        ('cook', 'Cook'),
        ('driver', 'Driver'),
        ('gardener', 'Gardener'),
        ('other', 'Other'),
    ], string='Role', required=True, default='maid', tracking=True)
    mobile = fields.Char(string='Mobile Number', required=True, tracking=True)
    photo = fields.Image(string='Photo', max_width=1024, max_height=1024, required=True)

    id_proof_type = fields.Selection([
        ('aadhaar', 'Aadhaar Card'),
        ('voter_id', 'Voter ID'),
        ('driving_license', 'Driving License'),
        ('pan', 'PAN Card'),
        ('other', 'Other'),
    ], string='ID Proof Type', required=True)
    id_proof_number = fields.Char(string='ID Proof Number', required=True, tracking=True)
    id_proof_document = fields.Binary(string='ID Proof Document', attachment=True)
    id_proof_filename = fields.Char(string='ID Proof Filename')

    # ------------------------------------------------------------
    # APPROVAL - SAME DEPARTMENT-DRIVEN PATTERN AS THE DISCOUNT VOUCHER
    # (hr.department, with Approver 1 / Approver 2 auto-fetched from it)
    # ------------------------------------------------------------
    department_id = fields.Many2one('hr.department', string='Department', tracking=True,
                                     help="Select the department whose configured Approver 1 & Approver 2 "
                                          "will be used for this request's approval flow.")
    approver_1_id = fields.Many2one('res.users', string='Approver 1', compute='_compute_department_approvers',
                                     store=True, readonly=True, tracking=True)
    approver_2_id = fields.Many2one('res.users', string='Approver 2', compute='_compute_department_approvers',
                                     store=True, readonly=True, tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting_approver1', 'Waiting For Approver 1'),
        ('waiting_approver2', 'Waiting For Approver 2'),
        ('approved', 'Approved'),
        ('active', 'Active (QR Generated)'),
        ('rejected_approver1', 'Rejected By Approver 1'),
        ('rejected_approver2', 'Rejected By Approver 2'),
        ('deactivated', 'Deactivated'),
    ], string='Status', default='draft', tracking=True, copy=False)

    reject_reason = fields.Text(string='Reason for Rejection', tracking=True, readonly=True)

    # --- QR pass ---
    # No expiry by design — valid indefinitely until the owner deactivates it.
    qr_token = fields.Char(string='QR Token', readonly=True, copy=False)
    deactivated_date = fields.Datetime(string='Deactivated On', readonly=True, copy=False)

    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('department_id')
    def _compute_department_approvers(self):
        for rec in self:
            rec.approver_1_id = rec.department_id.approver1
            rec.approver_2_id = rec.department_id.approver2

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pragati.domestic.helper') or _('New')
        return super().create(vals_list)

    # ------------------------------------------------------------
    # APPROVAL WORKFLOW - MIRRORS THE DISCOUNT VOUCHER FLOW EXACTLY
    # ------------------------------------------------------------
    def action_submit(self):
        """Sends the request to the department's Approver 1. The Department
        must already be set (by staff, on the backend form) before this can
        be called - it's what determines Approver 1 & Approver 2."""
        for helper in self:
            if helper.state not in ('draft', 'rejected_approver1', 'rejected_approver2'):
                continue
            if not helper.department_id:
                raise UserError(_("Please select a Department so the approvers can be fetched."))
            if not helper.approver_1_id or not helper.approver_2_id:
                raise UserError(_("The selected Department does not have both Approver 1 and Approver 2 configured."))

            helper.write({'state': 'waiting_approver1', 'reject_reason': False})
            helper.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=helper.approver_1_id.id,
                summary=_("Domestic Helper Approval Required (Approver 1): %s") % helper.name,
                note=_("Please review the domestic helper request for %s, requested by %s.") % (
                    helper.helper_name, helper.customer_id.name),
            )

    def action_approve(self):
        for helper in self:
            if helper.state == 'waiting_approver1':
                if self.env.user != helper.approver_1_id:
                    raise UserError(_("Only Approver 1 for this request can approve at this stage."))
                helper.write({'state': 'waiting_approver2'})
                helper.activity_feedback(['mail.mail_activity_data_todo'])
                helper.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=helper.approver_2_id.id,
                    summary=_("Domestic Helper Approval Required (Approver 2): %s") % helper.name,
                    note=_("Please review the domestic helper request for %s, requested by %s.") % (
                        helper.helper_name, helper.customer_id.name),
                )
            elif helper.state == 'waiting_approver2':
                if self.env.user != helper.approver_2_id:
                    raise UserError(_("Only Approver 2 for this request can approve at this stage."))
                helper.write({'state': 'approved'})
                helper.activity_feedback(['mail.mail_activity_data_todo'])
            else:
                raise UserError(_("This request is not currently waiting for approval."))

    def action_reject_wizard(self):
        self.ensure_one()
        return {
            'name': _('Reason for Rejection'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.domestic.helper.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_helper_id': self.id},
        }

    def action_reset_to_draft(self):
        self.write({'state': 'draft', 'reject_reason': False})

    # ------------------------------------------------------------
    # QR PASS LIFECYCLE - UNCHANGED
    # ------------------------------------------------------------
    def action_generate_qr(self):
        """Customer-triggered, only once every approver has signed off.
        The resulting token never expires on its own — it's valid until the
        owner explicitly deactivates it."""
        for helper in self:
            if helper.state != 'approved':
                raise UserError(_('This request must be fully approved before a QR pass can be generated.'))
            helper.write({
                'qr_token': str(uuid.uuid4()),
                'state': 'active',
            })

    def action_deactivate(self):
        """Permanently retires this pass. To bring on a replacement helper,
        the owner submits a brand new request instead of reactivating this one."""
        for helper in self:
            if helper.state != 'active':
                continue
            helper.write({
                'state': 'deactivated',
                'deactivated_date': fields.Datetime.now(),
            })


# =========================================================================
# WIZARD: REJECTION REASON POPUP (SAME PATTERN AS THE VOUCHER WIZARD)
# =========================================================================
class PragatiDomesticHelperRejectWizard(models.TransientModel):
    _name = 'pragati.domestic.helper.reject.wizard'
    _description = 'Domestic Helper Request Rejection Wizard'

    helper_id = fields.Many2one('pragati.domestic.helper', required=True)
    reason = fields.Text(string='Reason for Rejection', required=True)

    def action_confirm_reject(self):
        helper = self.helper_id
        if helper.state == 'waiting_approver1':
            new_state = 'rejected_approver1'
        elif helper.state == 'waiting_approver2':
            new_state = 'rejected_approver2'
        else:
            new_state = 'rejected_approver1'  # fallback safety net

        helper.write({'state': new_state, 'reject_reason': self.reason})
        helper.activity_feedback(['mail.mail_activity_data_todo'])