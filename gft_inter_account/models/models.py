from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class InternalTransactions(models.Model):
    _name = 'internal.transaction'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Internal Transaction'
    _order = 'id desc'

    # Fields
    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, tracking=True,
                       default=lambda self: _('New'))

    # Auto-populated date
    date = fields.Date(string="Date", required=True, default=fields.Date.context_today, tracking=True)

    boole = fields.Selection([('send', 'Send'), ('receive', 'Receive')], string="Payment Type", default='send',
                             tracking=True)

    # Made accounts mandatory
    source_acc = fields.Many2one('account.account', string="From Account", required=True, tracking=True,
                                 domain="[('deprecated', '=', False)]")
    dest_acc = fields.Many2one('account.account', string="To Account", required=True, tracking=True,
                               domain="[('deprecated', '=', False)]")

    amount = fields.Float(string="Amount", required=True, tracking=True)

    # Made journal mandatory and restricted to specific accounting types
    journal_id = fields.Many2one(
        'account.journal',
        string="Journal",
        required=True, tracking=True,
        domain="[('type', 'in', ('bank', 'cash', 'general'))]",  # Filters out 'sale' and 'purchase' journals
    )

    transaction_id = fields.Many2one('account.bank.statement.line', string='Trans ID', tracking=True)
    remarks = fields.Text(string='Remarks', tracking=True)
    journal_entries = fields.Integer(string='Journal Entries', compute='_compute_journal_count')
    journal_entry_id = fields.Many2one('account.move', string='Journal Entry', readonly=True, copy=False)

    # Made company readonly
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company, readonly=True)

    state = fields.Selection([('draft', 'Draft'), ('submit', 'Submit'), ('approve', 'Approved'), ('post', 'Posted'),
                              ('cancel', 'Cancelled')], default='draft', tracking=True)

    department_id = fields.Many2one('hr.department', 'Department', tracking=True, required=True)
    approval_level_1 = fields.Many2one('res.users', string='Approver Level 1', domain="[('share', '=', False)]",
                                       readonly=True)
    approval_level_2 = fields.Many2one('res.users', string='Approver Level 2', domain="[('share', '=', False)]",
                                       readonly=True)
    approval_level_3 = fields.Many2one('res.users', string='Approver Level 3', domain="[('share', '=', False)]",
                                       readonly=True)
    approval_id = fields.Many2one('approval.request', string='Approval ID')

    request_owner_id = fields.Many2one('res.users', string="Request Owner",
                                       check_company=True, domain="[('company_ids', 'in', company_id)]",
                                       default=lambda self: self.env.user)

    approve_status = fields.Selection([('pending', 'Pending'), ('approve', 'Approved')],
                                      string='Approval Status', default='pending', tracking=True)

    is_approval_user = fields.Boolean('res.users', compute="_compute_is_approval_user")

    # --- NEW: Constraint to ensure amount is greater than zero ---
    @api.constrains('amount')
    def _check_amount_positive(self):
        for rec in self:
            if rec.amount <= 0:
                raise ValidationError(_("The Amount must be strictly greater than zero."))

    # --- NEW: Automate Journal Selection ---
    @api.onchange('dest_acc')
    def _onchange_dest_acc_auto_journal(self):
        """
        Auto-populate the Journal based on the 'To Account' (dest_acc).
        Searches for an active journal where the default_account_id matches the selected To Account.
        This saves user time by predicting the most likely journal for the transaction.
        """
        if self.dest_acc:
            # Search for a matching journal that also respects our allowed types
            matching_journal = self.env['account.journal'].search([
                ('default_account_id', '=', self.dest_acc.id),
                ('type', 'in', ('bank', 'cash', 'general'))
            ], limit=1)

            # If a match is found, auto-fill the field. The user can still manually change it if needed.
            if matching_journal:
                self.journal_id = matching_journal.id

    @api.depends('approval_level_1', 'approval_level_2', 'approval_level_3', 'state')
    def _compute_is_approval_user(self):
        """Allow any of the assigned approvers to approve the document."""
        for rec in self:
            rec.is_approval_user = False
            if rec.state == 'submit':
                valid_approvers = [
                    rec.approval_level_1.id if rec.approval_level_1 else False,
                    rec.approval_level_2.id if rec.approval_level_2 else False,
                    rec.approval_level_3.id if rec.approval_level_3 else False
                ]
                if self.env.user.id in valid_approvers:
                    rec.is_approval_user = True

    @api.onchange('department_id')
    def _onchange_department_id(self):
        if self.department_id:
            self.approval_level_1 = self.department_id.approver1.id if self.department_id.approver1 else False
            self.approval_level_2 = self.department_id.approver2.id if self.department_id.approver2 else False
            self.approval_level_3 = self.department_id.approver3.id if self.department_id.approver3 else False
        else:
            self.approval_level_1 = False
            self.approval_level_2 = False
            self.approval_level_3 = False

    def approve_contra(self):
        """Approve the transaction and mark associated activities as done."""
        for record in self:
            record.write({'state': 'approve'})

            # --- Close the scheduled activities ---
            # Automatically marks the pending 'To Do' notifications as Done in the chatter
            record.activity_feedback(
                ['mail.mail_activity_data_todo'],
                feedback=_('Transaction Approved')
            )
        return True

    def _compute_journal_count(self):
        """Compute the number of journal entries associated with this transaction."""
        for rec in self:
            count = self.env['account.move'].search_count([('internal_trans_id', '=', rec.id)])
            rec.journal_entries = count

    @api.model_create_multi
    def create(self, values_list):
        """
        Create the record and generate the sequence.
        """
        records = super(InternalTransactions, self).create(values_list)

        for record in records:
            # Generate sequence if name is 'New'
            if record.name == _('New'):
                if record.boole == 'send':
                    sequence = self.env['ir.sequence'].next_by_code('send.sequence')
                    if sequence:
                        record.name = sequence
                    else:
                        raise UserError(_("Send sequence not found."))

                elif record.boole == 'receive':
                    sequence = self.env['ir.sequence'].next_by_code('receive.sequence')
                    if sequence:
                        record.name = sequence
                    else:
                        raise UserError(_("Receive sequence not found."))

        return records

    def _create_journal_entry(self):
        """Helper method to create a draft journal entry. Called during Submit."""
        self.ensure_one()
        account_values = []

        if self.boole == 'receive':
            account_values.append((0, 0, {
                'account_id': self.source_acc.id, 'debit': self.amount, 'credit': 0.0, 'date': self.date,
            }))
            account_values.append((0, 0, {
                'account_id': self.dest_acc.id, 'debit': 0.0, 'credit': self.amount, 'date': self.date,
            }))
        elif self.boole == 'send':
            account_values.append((0, 0, {
                'account_id': self.source_acc.id, 'debit': 0.0, 'credit': self.amount, 'date': self.date,
            }))
            account_values.append((0, 0, {
                'account_id': self.dest_acc.id, 'debit': self.amount, 'credit': 0.0, 'date': self.date,
            }))

        journal_entry = self.env['account.move'].create({
            'date': self.date,
            'ref': self.name,
            'journal_id': self.journal_id.id,
            'internal_trans_id': self.id,
            'state': 'draft',  # Keep the journal entry in draft state
            'line_ids': account_values,
        })
        self.journal_entry_id = journal_entry.id

    def send_for_approval(self):
        """Submit the transaction, validate approvers, generate draft journal, and notify."""
        for record in self:
            approver_list = []
            if record.approval_level_1:
                approver_list.append(record.approval_level_1.id)
            if record.approval_level_2:
                approver_list.append(record.approval_level_2.id)
            if record.approval_level_3:
                approver_list.append(record.approval_level_3.id)

            if not approver_list:
                raise ValidationError(_('Please Assign at least one approver.'))

            # --- Create the draft journal entry ONLY when submitted ---
            if not record.journal_entry_id:
                record._create_journal_entry()

            # --- Schedule Activities for Approvers ---
            # Triggers a notification in the top navbar (Clock icon) for each approver
            for approver_id in approver_list:
                record.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=approver_id,
                    summary=_('Approval Required'),
                    note=_('Please review and approve the internal transaction: %s', record.name)
                )

            # Update the state to submit
            record.write({'state': 'submit'})

        return True

    def action_confirm(self):
        """Confirm the internal transaction and post the journal entry."""
        self.ensure_one()
        self.state = 'post'
        if not self.journal_entry_id:
            raise UserError(_("No linked journal entry found for this transaction."))

        self.journal_entry_id.action_post()
        return True

    def action_internal_journal_entries(self):
        """View the journal entries linked to this transaction."""
        return {
            'name': _('Journal Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'domain': [('internal_trans_id', '=', self.id)],
            'view_mode': 'list,form',
            'target': 'current',
        }

    def write(self, vals):
        """
        Override the standard write method to update the linked journal entry when data changes.
        Using standard 'write' instead of low-level '_write' ensures mail.thread tracking works perfectly.
        """
        result = super(InternalTransactions, self).write(vals)
        fields_changed = set(vals.keys())

        # If key fields change and a journal entry exists, update it.
        if fields_changed & {'date', 'boole', 'source_acc', 'dest_acc', 'amount'}:
            for record in self:
                record.update_journal_entry()

        return result

    def update_journal_entry(self):
        """
        Update the journal entry associated with this internal transaction.
        Correctly wipes old journal lines and writes new ones.
        """
        self.ensure_one()
        # Don't try to update if it's already posted
        if not self.journal_entry_id or self.journal_entry_id.state == 'posted':
            return

        self.journal_entry_id.write({
            'date': self.date,
            'ref': self.name,
            'journal_id': self.journal_id.id,
        })

        account_values = []
        if self.boole == 'receive':
            account_values.append(
                (0, 0, {'account_id': self.source_acc.id, 'debit': self.amount, 'credit': 0.0, 'date': self.date}))
            account_values.append(
                (0, 0, {'account_id': self.dest_acc.id, 'debit': 0.0, 'credit': self.amount, 'date': self.date}))
        else:
            account_values.append(
                (0, 0, {'account_id': self.source_acc.id, 'debit': 0.0, 'credit': self.amount, 'date': self.date}))
            account_values.append(
                (0, 0, {'account_id': self.dest_acc.id, 'debit': self.amount, 'credit': 0.0, 'date': self.date}))

        # (5, 0, 0) is Odoo's ORM command to delete all existing lines before adding the new ones
        self.journal_entry_id.write({
            'line_ids': [(5, 0, 0)] + account_values
        })

    def action_reject(self):
        """Opens the wizard to ask the user for a rejection reason."""
        self.ensure_one()
        return {
            'name': _('Reject Transaction'),
            'type': 'ir.actions.act_window',
            'res_model': 'reject.transaction.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_id': self.id},
        }

    def _process_rejection(self, reason):
        """
        Core logic to cancel the transaction.
        Logs the reason, cancels the journal entry, and clears pending tasks.
        """
        for record in self:
            # 1. Log the beautifully formatted reason directly into the Chatter
            record.message_post(
                body=_("<p><strong>Transaction Canceled / Rejected</strong></p><p>Reason: %s</p>", reason),
                subject="Transaction Rejected"
            )

            # 2. Cancel the linked Draft Journal Entry
            # Note: We use button_cancel() instead of deleting it to preserve audit sequences.
            if record.journal_entry_id and record.journal_entry_id.state == 'draft':
                record.journal_entry_id.button_cancel()

            # 3. Wipe any pending "To Do" notifications from the approvers' clock icons
            record.activity_unlink(['mail.mail_activity_data_todo'])

            # 4. Update the state
            record.write({'state': 'cancel'})
