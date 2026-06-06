from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class LedgerPaymentBillWiseAdjustments(models.Model):
    _name = 'ledger.payment.bill.wise.adjustments'
    _description = 'Ledger Payment Bill Wise Adjustments'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    # Define fields

    date = fields.Date(string="Date", default=fields.datetime.now())
    boole = fields.Selection([('send', 'Send'), ('receive', 'Receive')], string="Payment Type", default='send')
    source_acc = fields.Many2one('account.account', string="Customer Account")
    dest_acc = fields.Many2one('account.account', string="To Account")
    amount = fields.Float(string="Amount", store=True)
    amount_paid = fields.Float(string="Amount paid")
    journal_id = fields.Many2one(
        'account.journal',
        string="Journal",
        readonly=False,
    )
    is_complete_trans = fields.Boolean(string='Complete Transaction', default=False)
    transaction_id = fields.Many2one('account.bank.statement.line', string='Trans ID')
    remarks = fields.Text(string='Remarks')
    name = fields.Char(string='Reference', required=True, copy=False, readonly=True, tracking=True,
                       default=lambda self: _('New'))
    journal_entries = fields.Integer(string='Journal Entries', compute='_compute_journal_count')

    journal_entry_id = fields.Many2one('account.move', string='Journal Entry', readonly=True, copy=False)

    bank_manual_line_bwa_ids = fields.One2many('bank.account.manual.line.in.bwa', 'ledger_pay_bwa_id',
                                               string='Bank Manual Line BWA Ids', store=True, readonly=False)

    account_move_ids = fields.One2many('account.move', 'ledger_pay_bwa_id', string='Account Move Ids',
                                       compute='_compute_account_move_ids', store=True, readonly=False)

    # ****************************************************************

    reconciled_amount = fields.Float(string='Reconciled Amount', compute='_compute_amount', store=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('post', 'Posted'), ('recocile', 'Reconciled'), ('cancel', 'Cancelled')], default='draft')

    ledger_or_bill = fields.Selection([('ledger', 'Ledger'), ('bill', 'Bill')], default='bill')
    jv_list = fields.Many2many('account.move', string='Journal Voucher')

    def _compute_journal_count(self):
        for rec in self:
            count = self.env['account.move'].search_count([('ledger_payment_bwa_id', '=', rec.id)])
            rec.journal_entries = count
            print("LLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLL", rec.journal_entries)


    @api.model_create_multi
    def create(self, values_list):
        records = super(LedgerPaymentBillWiseAdjustments, self).create(values_list)

        for record in records:

            if record.name == _('New'):
                if record.boole == 'send' and record.ledger_or_bill == 'ledger':
                    sequence = self.env['ir.sequence'].next_by_code('ledger.payment.ledger')
                    if sequence:
                        record.name = sequence
                    else:
                        raise UserError(_("Send sequence not found."))
                elif record.boole == 'send' and record.ledger_or_bill == 'bill':
                    sequence = self.env['ir.sequence'].next_by_code('ledger.payment.bill')
                    if sequence:
                        record.name = sequence
                        print("JJJJJJJJJJJJJJJJJJJJJJJJJJJJJJ", sequence)
                    else:
                        raise UserError(_("Send sequence not found."))


                elif record.boole == 'receive':
                    sequence = self.env['ir.sequence'].next_by_code('ledger.payment.ledger')
                    if sequence:
                        record.name = sequence
                    else:
                        raise UserError(_("Receive sequence not found."))

            journal_entry = self.env['account.move'].create({
                'date': record.date,
                'ref': record.name,
                'journal_id': record.journal_id.id,
                'ledger_payment_bwa_id': record.id,
                'state': 'draft',
            })
            print("LLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLLkkkkkkkkkkkkkkkkkk", journal_entry)

            account_values = []

            if record.boole == 'receive':

                account_values.append((0, 0, {
                    'account_id': record.source_acc.id,
                    'debit': record.amount,
                    'credit': 0.0,
                    'date': record.date,
                }))

                account_values.append((0, 0, {
                    'account_id': record.dest_acc.id,
                    'debit': 0.0,
                    'credit': record.amount,
                    'date': record.date,
                }))
            elif record.boole == 'send':

                account_values.append((0, 0, {
                    'account_id': record.source_acc.id,
                    'debit': 0.0,
                    'credit': record.amount,
                    'date': record.date,
                }))

                account_values.append((0, 0, {
                    'account_id': record.dest_acc.id,
                    'debit': record.amount,
                    'credit': 0.0,
                    'date': record.date,
                }))

            journal_entry.write({
                'line_ids': account_values,
            })

            # Link the journal entry to the ledger payment
            record.journal_entry_id = journal_entry.id
            print("xxxxxxxxxxxxxxxxxxxxxxxxxx", record.journal_entry_id)

        return records

    @api.onchange('jv_list')
    def _onchange_jv_list_automation(self):
        """
        AUTOMATION: Auto-fetch, auto-select, and auto-calculate commissions
        based strictly on the selected Bank Receipt (Journal Voucher).
        """
        if not self.jv_list:
            self.bank_manual_line_bwa_ids = [(5, 0, 0)]
            self.amount = 0.0
            return

        # 1. SMART LOOKUP: Find the original Bank Receipt(s)
        bank_receipts = self.env['ledger.payment'].search([
            ('journal_entry_id', 'in', self.jv_list.ids)
        ])

        if not bank_receipts:
            self.bank_manual_line_bwa_ids = [(5, 0, 0)]
            self.amount = 0.0
            return

        # Auto-fill Customer Account
        if not self.source_acc and bank_receipts:
            self.source_acc = bank_receipts[0].source_acc.id

        bank_manual_values = []
        total_auto_commission = 0.0

        for br in bank_receipts:
            # 2. Check every line from the original Bank Receipt
            for line in br.bank_manual_line_ids:
                invoice = line.invoice_id

                # 3. The true leftover commission is stored on the Invoice itself!
                if invoice and invoice.manual_reconcile_amount > 0:
                    commission_left = invoice.manual_reconcile_amount

                    bank_manual_values.append((0, 0, {
                        'name': invoice.name,
                        'date': invoice.date,
                        'amount': invoice.amount_total_signed,
                        'customer_name': invoice.partner_id.name if invoice.partner_id else '',

                        # AUTO-SELECT: Automatically check the toggle box
                        'is_manual_reconcile': True,

                        'invoice_id': invoice.id,
                        'provider_reference': line.provider_reference,

                        # AUTO-FILL: Bring over the exact commission
                        'manual_reconcile_amount': commission_left,
                    }))

                    total_auto_commission += commission_left

        # Apply lines to UI
        self.bank_manual_line_bwa_ids = bank_manual_values

        # HEADER AUTO-FILL: Set total commission
        if total_auto_commission > 0:
            self.amount = total_auto_commission


    def action_confirm(self):
        self.ensure_one()

        if not self.journal_entry_id:
            raise UserError(_("No linked journal entry found for this transaction."))

        self.journal_entry_id.action_post()

        self.is_complete_trans = True
        self.state = 'post'

        return True

    def action_internal_journal_entries(self):
        return {
            'name': _('Journal Entries'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'domain': [('ledger_payment_bwa_id', '=', self.id)],
            'view_mode': 'list,form',
            'target': 'current',
        }

    @api.model
    def _write(self, values):
        result = super(LedgerPaymentBillWiseAdjustments, self)._write(values)

        fields_changed = set(values.keys())

        if fields_changed & {'date', 'boole', 'source_acc', 'dest_acc', 'amount'}:
            self.update_journal_entry()

        return result

    def update_journal_entry(self):
        self.ensure_one()

        if not self.journal_entry_id:
            return

        # Update the journal entry with new values
        self.journal_entry_id.write({
            'date': self.date,
            'ref': self.name,
            'journal_id': self.journal_id.id,
        })

        # Update the journal items based on the new ledger payment data
        account_values = []

        self.journal_entry_id.line_ids = [(5, 0, 0)]

        if self.boole == 'send':
            # Credit the first account (source account)
            account_values.append((0, 0, {
                'account_id': self.source_acc.id,
                'debit': 0.0,
                'credit': self.amount,
                'date': self.date,
            }))
            # Debit the second account (destination account)
            account_values.append((0, 0, {
                'account_id': self.dest_acc.id,
                'debit': self.amount,
                'credit': 0.0,
                'date': self.date,
            }))

        # Write the updated journal items to the journal entry
        self.journal_entry_id.write({
            'line_ids': account_values,
        })

        return True

    @api.depends('bank_manual_line_bwa_ids.is_manual_reconcile', 'bank_manual_line_bwa_ids.amount')
    def _compute_amount(self):
        for order in self:
            reconciled_amount = sum(
                line.manual_reconcile_amount for line in order.bank_manual_line_bwa_ids if line.is_manual_reconcile)
            order.reconciled_amount = reconciled_amount

    def submit_reconciliation_records(self):
        """
        Finalizes the Bill Wise Adjustment.
        This applies the commission expense to the invoice, permanently clearing
        the shortfall and marking the invoice as fully reconciled.
        """
        for rec in self:
            remaining_adjustment_amount = rec.amount

            # 1. Separate the selected lines from the ignored lines
            selected_lines = rec.bank_manual_line_bwa_ids.filtered(lambda l: l.is_manual_reconcile)
            ignored_lines = rec.bank_manual_line_bwa_ids.filtered(lambda l: not l.is_manual_reconcile)

            # 2. Clean the slate by deleting unselected invoices from the UI
            ignored_lines.unlink()

            # 3. Process the selected invoices to write off the commission
            for line in selected_lines:
                invoice = line.invoice_id
                applied_commission = line.manual_reconcile_amount

                if applied_commission <= remaining_adjustment_amount:

                    # Because we passed the commission shortfall to this field in the Bank Receipt screen,
                    # we now zero it out, officially signifying the invoice has no pending balance.
                    invoice.manual_reconcile_amount = 0.0

                    # Mark the invoice as completely finalized
                    invoice.is_manual_reconcile = True

                    # Deduct what we just applied from the running BWA total
                    remaining_adjustment_amount -= applied_commission
                else:
                    raise UserError(
                        _("You are trying to write off more commission than you entered in the main Amount field!"))

            # 4. Finalize the state of the Adjustment
            rec.state = 'recocile'


class BankAccountManualLineInBwa(models.Model):
    _name = 'bank.account.manual.line.in.bwa'
    _description = 'Bank Account Manual Line in BWA'

    ledger_pay_bwa_id = fields.Many2one('ledger.payment.bill.wise.adjustments', string="Bank Manual ID:")
    parent_state = fields.Selection(related='ledger_pay_bwa_id.state', string='Parent State')
    name = fields.Char(string="Invoice Number")
    date = fields.Date(string="Invoice Date")
    provider_reference = fields.Char(string="Razorpay ref id")
    amount = fields.Float(string="Amount")
    commsn = fields.Float(string="Commsn", )
    customer_name = fields.Char(string="Customer Name")
    is_manual_reconcile = fields.Boolean(string='Reconciled', default=False)
    invoice_id = fields.Many2one('account.move', string='Invoice Id')
    manual_reconcile_amount = fields.Float(string='Reconcile Amount')

    # @api.onchange('manual_reconcile_amount')
    # def _onchange_manual_reconcile_amount(self):
    #     for line in self:
    #         if line.manual_reconcile_amount:
    #             line.commsn = line.amount - line.manual_reconcile_amount
