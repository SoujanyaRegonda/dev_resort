from odoo import models, fields, api, Command
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    damage_receipt_status = fields.Selection([
        ('not_received', 'Not Received'),
        ('received', 'Received')
    ], string='Receipt Status', default='not_received', tracking=True)
    damage_remarks = fields.Char(string='Remarks', tracking=True)

    def action_mark_received(self):
        for move in self:
            transfers = self.env['damage.transfer'].search([('invoice_ids', 'in', move.id)])
            if transfers:
                is_authorized = any(
                    self.env.user in [t.approver_1_id, t.approver_2_id, t.approver_3_id] for t in transfers)
                if not is_authorized:
                    raise UserError("Only the designated approvers for this transfer can mark items as Received.")

            move.damage_receipt_status = 'received'

            for t in transfers:
                t.message_post(
                    body=f"📦 Receipt Status for Invoice {move.name} changed to Received by {self.env.user.name}.")

    def action_mark_not_received(self):
        for move in self:
            transfers = self.env['damage.transfer'].search([('invoice_ids', 'in', move.id)])
            if transfers:
                is_authorized = any(
                    self.env.user in [t.approver_1_id, t.approver_2_id, t.approver_3_id] for t in transfers)
                if not is_authorized:
                    raise UserError("Only the designated approvers for this transfer can mark items as Not Received.")

            move.damage_receipt_status = 'not_received'

            for t in transfers:
                t.message_post(
                    body=f"❌ Receipt Status for Invoice {move.name} changed to Not Received by {self.env.user.name}.")

    def action_view_custom_invoice(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Invoice',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'current',
        }

    def action_view_pos_order(self):
        self.ensure_one()
        pos_order = self.env['pos.order'].search([('account_move', '=', self.id)], limit=1)
        if pos_order:
            return {
                'type': 'ir.actions.act_window',
                'name': 'POS Order',
                'res_model': 'pos.order',
                'view_mode': 'form',
                'res_id': pos_order.id,
                'target': 'current',
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': 'No POS Order found for this invoice.',
                    'type': 'warning',
                    'sticky': False,
                }
            }


class DamageTransfer(models.Model):
    _name = 'damage.transfer'
    _description = 'Damage Vegetable Transfer'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                 default=lambda self: self.env.company)

    partner_id = fields.Many2one('res.partner', string='Damage Customer', required=True, tracking=True)
    date = fields.Date(string='Transfer Date', default=fields.Date.context_today, required=True, tracking=True)

    department_id = fields.Many2one('hr.department', string="Department", required=True, tracking=True)

    # New Field for the Reject Reason
    reject_reason = fields.Text(string="Reject Reason", readonly=True, tracking=True)

    approver_1_id = fields.Many2one('res.users', string="Approver Level 1", tracking=True)
    approver_2_id = fields.Many2one('res.users', string="Approver Level 2", tracking=True)
    approver_3_id = fields.Many2one('res.users', string="Approver Level 3", tracking=True)

    is_current_approver = fields.Boolean(compute='_compute_is_current_approver')
    is_any_approver = fields.Boolean(compute='_compute_is_any_approver')

    invoice_ids = fields.Many2many(
        'account.move',
        string='Damaged Invoices',
        domain="[('move_type', '=', 'out_invoice'), ('state', '=', 'posted')]"
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting_1', 'Waiting for Level 1'),
        ('waiting_2', 'Waiting for Level 2'),
        ('waiting_3', 'Waiting for Level 3'),
        ('approved', 'Approved'),
        ('confirmed', 'Confirmed'),
        ('rejected', 'Rejected')
    ], string='Status', default='draft', readonly=True, tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('damage.transfer') or 'New'
        return super().create(vals_list)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            invoices = self.env['account.move'].search([
                ('partner_id', '=', self.partner_id.id),
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('damage_receipt_status', '=', 'not_received')
            ])
            self.invoice_ids = [Command.set(invoices.ids)]
        else:
            self.invoice_ids = [Command.clear()]

    @api.onchange('department_id')
    def _onchange_department_id(self):
        if self.department_id:
            self.approver_1_id = self.department_id.approver1.id if hasattr(self.department_id, 'approver1') else False
            self.approver_2_id = self.department_id.approver2.id if hasattr(self.department_id, 'approver2') else False
            self.approver_3_id = self.department_id.approver3.id if hasattr(self.department_id, 'approver3') else False
        else:
            self.approver_1_id = False
            self.approver_2_id = False
            self.approver_3_id = False

    @api.depends('state', 'approver_1_id', 'approver_2_id', 'approver_3_id')
    def _compute_is_current_approver(self):
        for rec in self:
            rec.is_current_approver = False
            if rec.state == 'waiting_1' and rec.approver_1_id == self.env.user:
                rec.is_current_approver = True
            elif rec.state == 'waiting_2' and rec.approver_2_id == self.env.user:
                rec.is_current_approver = True
            elif rec.state == 'waiting_3' and rec.approver_3_id == self.env.user:
                rec.is_current_approver = True

    @api.depends('approver_1_id', 'approver_2_id', 'approver_3_id')
    def _compute_is_any_approver(self):
        for rec in self:
            rec.is_any_approver = self.env.user in [rec.approver_1_id, rec.approver_2_id, rec.approver_3_id]

    def _schedule_approval_activity(self, user_id):
        self.ensure_one()
        if user_id:
            self.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=user_id.id,
                summary=f'Approval Required: Damage Transfer {self.name}'
            )

    def _mark_current_user_activity_done(self):
        self.ensure_one()
        activities = self.env['mail.activity'].search([
            ('res_model', '=', 'damage.transfer'),
            ('res_id', '=', self.id),
            ('user_id', '=', self.env.user.id)
        ])
        activities.action_done()

    def action_submit(self):
        for rec in self:
            if rec.approver_1_id:
                rec.state = 'waiting_1'
                rec._schedule_approval_activity(rec.approver_1_id)
            elif rec.approver_2_id:
                rec.state = 'waiting_2'
                rec._schedule_approval_activity(rec.approver_2_id)
            elif rec.approver_3_id:
                rec.state = 'waiting_3'
                rec._schedule_approval_activity(rec.approver_3_id)
            else:
                rec.state = 'approved'

    def action_approve(self):
        for rec in self:
            if not rec.is_current_approver:
                raise UserError("You are not authorized to approve at this stage.")

            rec._mark_current_user_activity_done()

            if rec.state == 'waiting_1':
                if rec.approver_2_id:
                    rec.state = 'waiting_2'
                    rec._schedule_approval_activity(rec.approver_2_id)
                elif rec.approver_3_id:
                    rec.state = 'waiting_3'
                    rec._schedule_approval_activity(rec.approver_3_id)
                else:
                    rec.state = 'approved'
            elif rec.state == 'waiting_2':
                if rec.approver_3_id:
                    rec.state = 'waiting_3'
                    rec._schedule_approval_activity(rec.approver_3_id)
                else:
                    rec.state = 'approved'
            elif rec.state == 'waiting_3':
                rec.state = 'approved'

    def action_reject(self):
        """Instead of rejecting immediately, open the reject reason wizard."""
        self.ensure_one()
        if not self.is_current_approver:
            raise UserError("You are not authorized to reject at this stage.")

        return {
            'name': 'Provide Reject Reason',
            'type': 'ir.actions.act_window',
            'res_model': 'damage.transfer.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_transfer_id': self.id}
        }

    def action_confirm(self):
        for rec in self:
            rec.state = 'confirmed'


# --- NEW WIZARD CLASS ADDED HERE ---
class DamageTransferRejectWizard(models.TransientModel):
    _name = 'damage.transfer.reject.wizard'
    _description = 'Damage Transfer Reject Wizard'

    transfer_id = fields.Many2one('damage.transfer', string='Transfer', required=True)
    reason = fields.Text(string='Reject Reason', required=True)

    def action_confirm_reject(self):
        self.ensure_one()

        # Security Check
        if not self.transfer_id.is_current_approver:
            raise UserError("You are not authorized to reject at this stage.")

        # Delete any pending activities since the record is rejected
        activities = self.env['mail.activity'].search([
            ('res_model', '=', 'damage.transfer'),
            ('res_id', '=', self.transfer_id.id)
        ])
        activities.unlink()

        # Update the main record with the state and reason
        self.transfer_id.write({
            'state': 'rejected',
            'reject_reason': self.reason
        })

        # Post an explicit message in the chatter
        self.transfer_id.message_post(
            body=f"🚫 Transfer Rejected by {self.env.user.name}. Reason: {self.reason}"
        )