from odoo import models, fields, api, _
from odoo.exceptions import UserError
import uuid


# =========================================================================
# CUSTOMER PROPERTY OWNERSHIP REQUEST
# =========================================================================
class PragatiPropertyRequest(models.Model):
    _name = 'pragati.property.request'
    _description = 'Customer Property Ownership Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default=lambda self: _('New'), copy=False, readonly=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    request_date = fields.Date(string='Request Date', default=fields.Date.context_today, tracking=True)

    # Lets an anonymous (not-yet-portal) customer check their request status
    # later via a secure link, without needing to log in. Generated once on
    # creation and never exposed anywhere except that link.
    access_token = fields.Char(string='Access Token', copy=False, default=lambda self: uuid.uuid4().hex, index=True)

    # ------------------------------------------------------------
    # REQUESTING CUSTOMER
    # ------------------------------------------------------------
    partner_id = fields.Many2one('res.partner', string='Requesting Customer', required=True, tracking=True)
    customer_name = fields.Char(string='Full Name', required=True, tracking=True)
    customer_email = fields.Char(string='Email', required=True, tracking=True)
    customer_mobile = fields.Char(string='Mobile Number', required=True, tracking=True)

    # ------------------------------------------------------------
    # PROPERTY BEING CLAIMED
    # ------------------------------------------------------------
    venture_id = fields.Many2one('pragati.venture', string='Venture', required=True, tracking=True)
    property_id = fields.Many2one('pragati.property', string='Property Unit', required=True, tracking=True,
                                   domain="[('venture_id', '=', venture_id)]")
    property_type = fields.Selection(related='property_id.property_type', string='Property Type', store=True)

    # ------------------------------------------------------------
    # SUPPORTING DOCUMENT
    # ------------------------------------------------------------
    agreement_document = fields.Binary(string='Agreement Document', attachment=True)
    agreement_filename = fields.Char(string='Document Filename')

    # ------------------------------------------------------------
    # APPROVAL - SAME DEPARTMENT-DRIVEN PATTERN AS THE DISCOUNT VOUCHER
    # ------------------------------------------------------------
    department_id = fields.Many2one('hr.department', string='Department', tracking=True,
                                     help="Select the department whose configured Approver 1 & Approver 2 "
                                          "will be used for this request's approval flow.")
    approver_1_id = fields.Many2one('res.users', string='Approver 1', compute='_compute_department_approvers',
                                     store=True, readonly=True, tracking=True)
    approver_2_id = fields.Many2one('res.users', string='Approver 2', compute='_compute_department_approvers',
                                     store=True, readonly=True, tracking=True)

    state = fields.Selection([
        ('new', 'New Request'),
        ('waiting_approver1', 'Waiting For Approver 1'),
        ('waiting_approver2', 'Waiting For Approver 2'),
        ('approved', 'Approved'),
        ('rejected_approver1', 'Rejected By Approver 1'),
        ('rejected_approver2', 'Rejected By Approver 2'),
    ], string='Status', default='new', tracking=True)

    reject_reason = fields.Text(string='Reason for Rejection', tracking=True, readonly=True)
    approved_date = fields.Date(string='Approved On', readonly=True, tracking=True)

    # ------------------------------------------------------------
    # COMPUTE / ONCHANGE
    # ------------------------------------------------------------
    @api.depends('department_id')
    def _compute_department_approvers(self):
        for rec in self:
            rec.approver_1_id = rec.department_id.approver1
            rec.approver_2_id = rec.department_id.approver2

    @api.onchange('venture_id')
    def _onchange_venture_id(self):
        if self.venture_id and self.property_id.venture_id != self.venture_id:
            self.property_id = False

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            self.customer_name = self.customer_name or self.partner_id.name
            self.customer_email = self.customer_email or self.partner_id.email
            self.customer_mobile = self.customer_mobile or self.partner_id.mobile or self.partner_id.phone

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pragati.property.request') or _('New')
        return super().create(vals_list)

    @api.model
    def _find_or_create_customer_partner(self, name, email, mobile):
        """Used by the public submission form. Matches an existing Contact by
        email if one exists, otherwise creates a plain Contact record - never
        a portal user. Portal access is granted separately by staff, later,
        once the request is approved (see the note on the form)."""
        Partner = self.env['res.partner'].sudo()
        partner = Partner.search([('email', '=ilike', email)], limit=1) if email else Partner.browse()
        if not partner:
            partner = Partner.create({
                'name': name,
                'email': email,
                'mobile': mobile,
                'company_type': 'person',
            })
        return partner

    # ------------------------------------------------------------
    # APPROVAL WORKFLOW - MIRRORS THE DISCOUNT VOUCHER FLOW EXACTLY
    # ------------------------------------------------------------
    def action_request_approval(self):
        for rec in self:
            if not rec.department_id:
                raise UserError(_("Please select a Department so the approvers can be fetched."))
            if not rec.approver_1_id or not rec.approver_2_id:
                raise UserError(_("The selected Department does not have both Approver 1 and Approver 2 configured."))

            rec.write({'state': 'waiting_approver1', 'reject_reason': False})
            rec.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=rec.approver_1_id.id,
                summary=_("Property Request Approval Required (Approver 1): %s") % rec.name,
                note=_("Please review the property ownership request from %s for %s.") % (
                    rec.customer_name, rec.property_id.name),
            )

    def action_approve(self):
        for rec in self:
            if rec.state == 'waiting_approver1':
                if self.env.user != rec.approver_1_id:
                    raise UserError(_("Only Approver 1 for this request can approve at this stage."))
                rec.write({'state': 'waiting_approver2'})
                rec.activity_feedback(['mail.mail_activity_data_todo'])
                rec.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=rec.approver_2_id.id,
                    summary=_("Property Request Approval Required (Approver 2): %s") % rec.name,
                    note=_("Please review the property ownership request from %s for %s.") % (
                        rec.customer_name, rec.property_id.name),
                )
            elif rec.state == 'waiting_approver2':
                if self.env.user != rec.approver_2_id:
                    raise UserError(_("Only Approver 2 for this request can approve at this stage."))
                rec.write({'state': 'approved', 'approved_date': fields.Date.context_today(rec)})
                rec.activity_feedback(['mail.mail_activity_data_todo'])
            else:
                raise UserError(_("This request is not currently waiting for approval."))

    def action_reject_wizard(self):
        self.ensure_one()
        return {
            'name': _('Reason for Rejection'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.property.request.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_request_id': self.id},
        }

    def action_reset_new(self):
        self.write({'state': 'new', 'reject_reason': False})


# =========================================================================
# WIZARD: REJECTION REASON POPUP (SAME PATTERN AS THE VOUCHER WIZARD)
# =========================================================================
class PragatiPropertyRequestRejectWizard(models.TransientModel):
    _name = 'pragati.property.request.reject.wizard'
    _description = 'Property Ownership Request Rejection Wizard'

    request_id = fields.Many2one('pragati.property.request', required=True)
    reason = fields.Text(string='Reason for Rejection', required=True)

    def action_confirm_reject(self):
        req = self.request_id
        if req.state == 'waiting_approver1':
            new_state = 'rejected_approver1'
        elif req.state == 'waiting_approver2':
            new_state = 'rejected_approver2'
        else:
            new_state = 'rejected_approver1'  # fallback safety net

        req.write({'state': new_state, 'reject_reason': self.reason})
        req.activity_feedback(['mail.mail_activity_data_todo'])