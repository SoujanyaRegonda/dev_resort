from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from decimal import Decimal


class LedgerPayment(models.Model):
    _inherit = "ledger.payment"

    # Odoo 18: Replaced states dictionary with readonly string expressions
    department_id = fields.Many2one(
        'hr.department',
        string="Department",
    )

    def _get_default_category_id(self):
        company = self.env.company
        category = self.env['approval.category'].search([
            ('name', '=', "Bank Receipt"),
            ('company_id', '=', company.id)
        ], limit=1)

        if not category:
            # Fallback to any company if not found in current
            category = self.env['approval.category'].search([
                ('name', '=', "Bank Receipt")
            ], limit=1)

        return category.id if category else False

    # --- 1. TRACKING FIELDS ---
    l1_done = fields.Boolean(string="Level 1 Approved", default=False, copy=False)
    l2_done = fields.Boolean(string="Level 2 Approved", default=False, copy=False)
    l3_done = fields.Boolean(string="Level 3 Approved", default=False, copy=False)

    # --- APPROVER FIELDS ---
    approval_level_1 = fields.Many2one(
        'res.users', string='Approver Level 1', domain="[('share', '=', False)]",
    )
    approval_level_2 = fields.Many2one(
        'res.users', string='Approver Level 2', domain="[('share', '=', False)]",
    )
    approval_level_3 = fields.Many2one(
        'res.users', string='Approver Level 3', domain="[('share', '=', False)]",
    )

    request_owner_id = fields.Many2one(
        'res.users', string="Request Owner",
        check_company=True, domain="[('company_ids', 'in', company_id)]",
        default=lambda self: self.env.user
    )

    category_id = fields.Many2one('approval.category', string='category', default=_get_default_category_id)
    approve_status = fields.Selection([
        ('pending', 'Pending'),
        ('approve', 'Approved')
    ], string='Approval Status', default='pending')

    is_approval_user = fields.Boolean('Is Approval User', compute="_compute_is_approval_user")
    amount_in_words = fields.Char(string="Amount in Words", compute='_compute_amount_in_words')

    # --- NEW: Auto-fill Approvers from Department ---
    @api.onchange('department_id')
    def _onchange_department_id(self):
        if self.department_id:
            self.approval_level_1 = self.department_id.approver1
            self.approval_level_2 = self.department_id.approver2
            self.approval_level_3 = self.department_id.approver3

    @api.depends('amount', 'currency_id')
    def _compute_amount_in_words(self):
        for order in self:
            if order.amount and order.currency_id:
                amount_words = order.currency_id.amount_to_text(order.amount)
                order.amount_in_words = amount_words.title()
            else:
                order.amount_in_words = ""

    @api.depends('approval_level_1', 'approval_level_2', 'approval_level_3', 'l1_done', 'l2_done', 'l3_done')
    def _compute_is_approval_user(self):
        current_user = self.env.user
        for rec in self:
            can_approve = False
            # Sequential approval logic
            if rec.approval_level_1 == current_user and not rec.l1_done:
                can_approve = True
            elif rec.approval_level_2 == current_user and not rec.l2_done:
                if not rec.approval_level_1 or rec.l1_done:
                    can_approve = True
            elif rec.approval_level_3 == current_user and not rec.l3_done:
                l1_ok = not rec.approval_level_1 or rec.l1_done
                l2_ok = not rec.approval_level_2 or rec.l2_done
                if l1_ok and l2_ok:
                    can_approve = True
            rec.is_approval_user = can_approve

    def approve_bank_receipt(self):
        self.ensure_one()
        current_user = self.env.user

        if self.approval_level_1 == current_user and not self.l1_done:
            self.l1_done = True
        elif self.approval_level_2 == current_user and not self.l2_done:
            if not self.approval_level_1 or self.l1_done:
                self.l2_done = True
        elif self.approval_level_3 == current_user and not self.l3_done:
            if not self.approval_level_2 or self.l2_done:
                self.l3_done = True

        my_activity = self.activity_ids.filtered(lambda a: a.user_id == current_user)
        if my_activity:
            my_activity.action_feedback(feedback="Approved")

        next_user = False
        if self.l1_done and self.approval_level_2 and not self.l2_done:
            next_user = self.approval_level_2
        elif (self.l2_done or not self.approval_level_2) and self.approval_level_3 and not self.l3_done:
            next_user = self.approval_level_3

        if next_user:
            self.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=next_user.id,
                summary=f"Approval Requested: {self.name}",
                note=f"Previous level approved. Now awaiting your approval."
            )
            self.message_post(body=_(f"<b>Step Completed.</b> Assigned to next approver: {next_user.name}"))
        else:
            all_required_done = True
            if self.approval_level_1 and not self.l1_done: all_required_done = False
            if self.approval_level_2 and not self.l2_done: all_required_done = False
            if self.approval_level_3 and not self.l3_done: all_required_done = False

            if all_required_done:
                self.write({'state': 'approve', 'approve_status': 'approve'})
                self.message_post(body=_("<b>FINAL APPROVAL:</b> All levels completed. Document Approved."))
        return True

    def send_for_approval(self):
        self.ensure_one()
        first_user = self.approval_level_1 or self.approval_level_2 or self.approval_level_3
        if not first_user:
            raise UserError(_('Please select a Department.'))

        self.write({'state': 'submit'})
        self.activity_schedule(
            'mail.mail_activity_data_todo',
            user_id=first_user.id,
            summary=f"Approval Requested: {self.name}",
            note=f"Please review and approve payment for {self.amount}."
        )
        return True

    @api.depends('amount')
    def _compute_amount_in_words(self):
        for order in self:
            if order.amount and order.currency_id:
                amount_words = order.currency_id.amount_to_text(order.amount)
                order.amount_in_words = amount_words.title()
            else:
                order.amount_in_words = ""

    # --- 2. UPDATED: Visibility Logic ---
    # This ensures the "Approve" button disappears ONLY for the user who already clicked it.
    @api.depends('approval_level_1', 'approval_level_2', 'approval_level_3', 'l1_done', 'l2_done', 'l3_done')
    def _compute_is_approval_user(self):
        current_user = self.env.user
        for rec in self:
            can_approve = False

            # Logic: You can only approve if:
            # 1. You are assigned
            # 2. You haven't approved yet
            # 3. The PREVIOUS level is done (Sequential enforcement)

            # Level 1: Can approve if assigned & not done
            if rec.approval_level_1 == current_user and not rec.l1_done:
                can_approve = True

            # Level 2: Can approve if assigned & not done AND (Level 1 is done OR Level 1 wasn't assigned)
            elif rec.approval_level_2 == current_user and not rec.l2_done:
                if not rec.approval_level_1 or rec.l1_done:
                    can_approve = True

            # Level 3: Can approve if assigned & not done AND (Level 2 is done...)
            elif rec.approval_level_3 == current_user and not rec.l3_done:
                # Check if previous levels are clear
                l1_ok = not rec.approval_level_1 or rec.l1_done
                l2_ok = not rec.approval_level_2 or rec.l2_done
                if l1_ok and l2_ok:
                    can_approve = True

            rec.is_approval_user = can_approve
    # I have kept your commented code here as you requested not to remove features
    # @api.constrains("amount", "source_acc")
    # def _check_source_account_balance(self):
    #     for record in self:
    #         if record.source_acc and record.amount:
    #             AccountMoveLine = self.env['account.move.line']
    #             domain = [
    #                 ('account_id', '=', record.source_acc.id),
    #                 ('parent_state', '=', 'posted'),
    #             ]
    #             # Odoo 18: aggregates are passed as the 3rd argument, returns a list of tuples
    #             results = AccountMoveLine._read_group(domain, [], ['debit:sum', 'credit:sum'])
    #             # result is [(debit_sum, credit_sum)]
    #             debit_sum, credit_sum = results[0] if results else (0.0, 0.0)
    #
    #             balance = Decimal(str(debit_sum or 0.0)) - Decimal(str(credit_sum or 0.0))
    #             amount = Decimal(str(record.amount))
    #
    #             if balance < amount:
    #                 raise ValidationError(
    #                     _("Insufficient balance in source account '%(acc)s'.\n\n"
    #                       "Current Balance: %(bal).2f\n"
    #                       "Requested Transfer: %(amt).2f",
    #                       acc=record.source_acc.name, bal=balance, amt=amount))
