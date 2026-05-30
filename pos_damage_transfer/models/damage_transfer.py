from odoo import models, fields, api, Command
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    damage_receipt_status = fields.Selection([
        ('not_received', 'Not Received'),
        ('received', 'Received')
    ], string='Receipt Status', default='not_received', tracking=True)


class DamageTransferLine(models.Model):
    _name = 'damage.transfer.line'
    _description = 'Damage Transfer Line'

    transfer_id = fields.Many2one('damage.transfer', string='Transfer Reference', required=True, ondelete='cascade')
    invoice_id = fields.Many2one('account.move', string='Invoice', required=True)

    name = fields.Char(related='invoice_id.name', string='Number', readonly=True)
    invoice_date = fields.Date(related='invoice_id.invoice_date', readonly=True)
    payment_state = fields.Selection(related='invoice_id.payment_state', readonly=True)
    damage_receipt_status = fields.Selection(related='invoice_id.damage_receipt_status', readonly=True)
    damage_remarks = fields.Char(string='Remarks')

    # --- Quantity Tracking ---
    total_qty = fields.Float(compute='_compute_total_qty', string='Total Qty')

    # --- NEW: MRP Tracking ---
    total_mrp_value = fields.Float(compute='_compute_total_mrp_value', string='Total MRP Value', store=True)

    # 2. CHANGE the dependencies.
    # By ONLY depending on 'invoice_id', this calculation runs exactly ONCE
    # when the invoice is added to the screen, and never again.
    @api.depends('invoice_id')
    def _compute_total_mrp_value(self):
        for line in self:
            if line.invoice_id:
                mrp_total = sum(
                    inv_line.quantity * inv_line.mrp_price
                    for inv_line in line.invoice_id.invoice_line_ids
                    if inv_line.display_type == 'product'
                )
                line.total_mrp_value = mrp_total
            else:
                line.total_mrp_value = 0.0

    @api.depends('invoice_id.invoice_line_ids.quantity', 'invoice_id.invoice_line_ids.mrp_price')
    def _compute_total_mrp_value(self):
        for line in self:
            if line.invoice_id:
                # Calculate (Qty * MRP) only for actual product lines (ignoring notes/sections)
                mrp_total = sum(
                    inv_line.quantity * inv_line.mrp_price
                    for inv_line in line.invoice_id.invoice_line_ids
                    if inv_line.display_type == 'product'
                )
                line.total_mrp_value = mrp_total
            else:
                line.total_mrp_value = 0.0

    @api.depends('invoice_id.invoice_line_ids.quantity')
    def _compute_total_qty(self):
        for line in self:
            if line.invoice_id:
                line.total_qty = sum(line.invoice_id.invoice_line_ids.mapped('quantity'))
            else:
                line.total_qty = 0.0

    def action_mark_received(self):
        for line in self:
            if line.transfer_id.state in ['approved', 'confirmed', 'rejected', 'partial']:
                raise UserError(
                    "You cannot modify the receipt status because the associated Damage Transfer is already processed.")

            if not line.transfer_id.is_any_approver:
                raise UserError("Only the designated approvers for this transfer can mark items as Received.")

            line.invoice_id.damage_receipt_status = 'received'
            line.transfer_id.message_post(
                body=f"📦 Receipt Status for Invoice {line.name} changed to Received by {self.env.user.name}.")

    def action_mark_not_received(self):
        for line in self:
            if line.transfer_id.state in ['approved', 'confirmed', 'rejected', 'partial']:
                raise UserError(
                    "You cannot modify the receipt status because the associated Damage Transfer is already processed.")

            if not line.transfer_id.is_any_approver:
                raise UserError("Only the designated approvers for this transfer can mark items as Not Received.")

            line.invoice_id.damage_receipt_status = 'not_received'
            line.transfer_id.message_post(
                body=f"❌ Receipt Status for Invoice {line.name} changed to Not Received by {self.env.user.name}.")

    def action_view_custom_invoice(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': 'Invoice',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.invoice_id.id,
            'target': 'current',
        }

    def action_view_pos_order(self):
        self.ensure_one()
        pos_order = self.env['pos.order'].search([('account_move', '=', self.invoice_id.id)], limit=1)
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
                'params': {'message': 'No POS Order found for this invoice.', 'type': 'warning', 'sticky': False}
            }


class DamageTransfer(models.Model):
    _name = 'damage.transfer'
    _description = 'Damage Vegetable Transfer'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'

    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, default='New')
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company)
    partner_id = fields.Many2one('res.partner', string='Damage Customer', required=True, tracking=True)
    date = fields.Date(string='Transfer Date', default=fields.Date.context_today, required=True, tracking=True)
    department_id = fields.Many2one('hr.department', string="Department", required=True, tracking=True)
    reject_reason = fields.Text(string="Reject Reason", readonly=True, tracking=True)

    approver_1_id = fields.Many2one('res.users', string="Approver Level 1", tracking=True)
    approver_2_id = fields.Many2one('res.users', string="Approver Level 2", tracking=True)
    approver_3_id = fields.Many2one('res.users', string="Approver Level 3", tracking=True)

    is_current_approver = fields.Boolean(compute='_compute_is_current_approver')
    is_any_approver = fields.Boolean(compute='_compute_is_any_approver')

    transfer_line_ids = fields.One2many('damage.transfer.line', 'transfer_id', string='Fetched Invoices')

    # --- Dashboards & Quantities ---
    received_count = fields.Integer(compute='_compute_counts', string="Received Lines")
    not_received_count = fields.Integer(compute='_compute_counts', string="Not Received Lines")

    total_transfer_qty = fields.Float(compute='_compute_counts', string="Total Requested Qty")
    total_received_qty = fields.Float(compute='_compute_counts', string="Total Approved Qty")

    total_damage_value = fields.Float(compute='_compute_counts', string="Total Lost Value (MRP)")

    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting_1', 'Waiting for Level 1'),
        ('waiting_2', 'Waiting for Level 2'),
        ('waiting_3', 'Waiting for Level 3'),
        ('approved', 'Approved'),
        ('partial', 'Partially Approved'),
        ('confirmed', 'Confirmed'),
        ('rejected', 'Rejected')
    ], string='Status', default='draft', readonly=True, tracking=True)

    @api.depends('transfer_line_ids.total_qty', 'transfer_line_ids.damage_receipt_status')
    def _compute_counts(self):
        for rec in self:
            received_lines = rec.transfer_line_ids.filtered(lambda l: l.damage_receipt_status == 'received')
            not_received_lines = rec.transfer_line_ids.filtered(lambda l: l.damage_receipt_status == 'not_received')

            rec.received_count = len(received_lines)
            rec.not_received_count = len(not_received_lines)

            rec.total_transfer_qty = sum(rec.transfer_line_ids.mapped('total_qty'))
            rec.total_received_qty = sum(received_lines.mapped('total_qty'))
            rec.total_damage_value = sum(rec.transfer_line_ids.mapped('total_mrp_value'))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code('damage.transfer') or 'New'
        return super().create(vals_list)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        self.transfer_line_ids = [Command.clear()]
        if self.partner_id:
            active_transfer_domain = [('state', 'in', ['draft', 'waiting_1', 'waiting_2', 'waiting_3'])]
            if self._origin.id:
                active_transfer_domain.append(('id', '!=', self._origin.id))

            active_transfers = self.env['damage.transfer'].search(active_transfer_domain)
            locked_invoice_ids = active_transfers.mapped('transfer_line_ids.invoice_id.id')

            invoice_domain = [
                ('partner_id', '=', self.partner_id.id),
                ('move_type', '=', 'out_invoice'),
                ('state', '=', 'posted'),
                ('damage_receipt_status', '=', 'not_received')
            ]
            if locked_invoice_ids:
                invoice_domain.append(('id', 'not in', locked_invoice_ids))

            invoices = self.env['account.move'].search(invoice_domain)
            lines = [Command.create({'invoice_id': inv.id, 'damage_remarks': ''}) for inv in invoices]
            self.transfer_line_ids = lines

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
            if not rec.transfer_line_ids:
                raise UserError("You cannot submit an empty transfer. Please select a customer with pending invoices.")

            for line in rec.transfer_line_ids:
                if not line.damage_remarks or not line.damage_remarks.strip():
                    raise UserError(f"Please enter remarks for Invoice {line.name} before submitting.")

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

            # --- NEW SMART STATE LOGIC ---
            def get_final_state():
                if rec.received_count == 0:
                    raise UserError(
                        "You cannot approve a transfer where 0 items are received. Please click Reject instead.")
                if rec.not_received_count > 0:
                    # If there's a mix of received and not received, it's Partial
                    return 'partial'
                # If everything is received, it's a full Approval
                return 'approved'

            # -----------------------------

            if rec.state == 'waiting_1':
                if rec.approver_2_id:
                    rec.state = 'waiting_2'
                    rec._schedule_approval_activity(rec.approver_2_id)
                elif rec.approver_3_id:
                    rec.state = 'waiting_3'
                    rec._schedule_approval_activity(rec.approver_3_id)
                else:
                    rec.state = get_final_state()  # Smart check applied here
            elif rec.state == 'waiting_2':
                if rec.approver_3_id:
                    rec.state = 'waiting_3'
                    rec._schedule_approval_activity(rec.approver_3_id)
                else:
                    rec.state = get_final_state()  # Smart check applied here
            elif rec.state == 'waiting_3':
                rec.state = get_final_state()  # Smart check applied here

    def action_reject(self):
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


class DamageTransferRejectWizard(models.TransientModel):
    _name = 'damage.transfer.reject.wizard'
    _description = 'Damage Transfer Reject Wizard'

    transfer_id = fields.Many2one('damage.transfer', string='Transfer', required=True)
    reason = fields.Text(string='Reject Reason', required=True)

    def action_confirm_reject(self):
        self.ensure_one()
        if not self.transfer_id.is_current_approver:
            raise UserError("You are not authorized to reject at this stage.")

        activities = self.env['mail.activity'].search([
            ('res_model', '=', 'damage.transfer'),
            ('res_id', '=', self.transfer_id.id)
        ])
        activities.unlink()

        # Dynamic State Logic: Partial vs Full Rejection
        transfer = self.transfer_id
        if transfer.received_count > 0 and transfer.not_received_count > 0:
            new_state = 'partial'
            msg = f"⚠️ Transfer Partially Approved by {self.env.user.name}. Reason: {self.reason}"
        else:
            new_state = 'rejected'
            msg = f"🚫 Transfer Fully Rejected by {self.env.user.name}. Reason: {self.reason}"

        transfer.write({'state': new_state, 'reject_reason': self.reason})
        transfer.message_post(body=msg)
