from odoo import models, fields, api, _
from odoo.exceptions import UserError
import urllib.parse
from odoo.tools.float_utils import float_compare


class PragatiAmcDue(models.Model):
    _name = 'pragati.amc.due'
    _description = 'AMC Due List'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    transaction_count = fields.Integer(string="Transaction Count", compute="_compute_transaction_count")

    name = fields.Char(string='Due Reference', required=True, copy=False, readonly=True, default='New')
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    contract_id = fields.Many2one('pragati.property.sale', string='AMC Contract', required=True, ondelete='cascade')
    schedule_id = fields.Many2one(
        'pragati.amc.due.schedule', string='Generated Via Schedule', readonly=True, copy=False,
        help="Set automatically when this due was created by the Schedule Due Generation "
             "screen, rather than manually via the contract's 'Generate ... Due List' button.",
    )
    partner_id = fields.Many2one('res.partner', related='contract_id.partner_id', string='Customer', store=True)
    property_id = fields.Many2one('pragati.property', related='contract_id.property_id', string='Property Unit',
                                  store=True)
    property_type = fields.Selection(related='contract_id.property_type', string='Property Type', store=True)

    period_type = fields.Selection([
        ('annual', 'Annual (Plot)'),
        ('monthly', 'Monthly (Villa)'),
        ('service', 'Service / Complaint Charge'),
    ], string="Billing Period", required=True)

    due_date = fields.Date(string='Due Date', default=fields.Date.context_today, required=True)
    book_type = fields.Char(string='Book Type', default='CTC')
    receipt_no = fields.Char(string='BRS Receipt No.')
    prev_receipt_no = fields.Char(string='Prv. Receipt No.')
    cheque_details = fields.Char(string='Cheque Details')
    clear_date = fields.Date(string='Clear Date')
    currency_id = fields.Many2one('res.currency', related='contract_id.currency_id')

    # CORE FINANCIALS
    amount_untaxed = fields.Monetary(string='Base Amount', required=True, tracking=True)

    tax_id = fields.Many2one('account.tax', related='property_id.tax_id', string='Applicable Taxes')
    amount_tax = fields.Monetary(string='GST Amount', compute='_compute_native_tax', store=True)
    amount_sgst = fields.Monetary(string='SGST Amount', compute='_compute_native_tax', store=True)
    amount_cgst = fields.Monetary(string='CGST Amount', compute='_compute_native_tax', store=True)
    amount_total = fields.Monetary(string='Total Billed (Inc. Tax)', compute='_compute_native_tax', store=True,
                                   tracking=True)

    amount_paid = fields.Monetary(string='Amount Paid', default=0.0, tracking=True)
    amount_discount_approved = fields.Monetary(string='Discount Applied', default=0.0, tracking=True)
    last_payment_applied = fields.Monetary(string='Amount Applied (Current Transaction)', default=0.0, copy=False)
    amount_residual = fields.Monetary(string='Remaining Due', compute='_compute_residual', store=True, tracking=True)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('pending', 'Pending Payment'),
        ('partial', 'Partially Paid'),
        ('cleared', 'Fully Cleared')
    ], string='Status', default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pragati.amc.due') or 'New'
        return super().create(vals_list)

    @api.depends('amount_untaxed', 'tax_id')
    def _compute_native_tax(self):
        for due in self:
            if due.tax_id:
                taxes = due.tax_id.compute_all(due.amount_untaxed, due.currency_id, 1, product=None,
                                               partner=due.partner_id)
                due.amount_tax = sum(t.get('amount', 0.0) for t in taxes.get('taxes', []))
                due.amount_total = taxes.get('total_included', due.amount_untaxed)

                # 2. ADD SPLIT LOGIC
                # In standard Indian accounting, GST is split 50/50 between SGST and CGST
                due.amount_sgst = due.amount_tax / 2
                due.amount_cgst = due.amount_tax / 2
            else:
                due.amount_tax = 0.0
                due.amount_sgst = 0.0
                due.amount_cgst = 0.0
                due.amount_total = due.amount_untaxed

    @api.depends('amount_total', 'amount_paid', 'amount_discount_approved')
    def _compute_residual(self):
        for due in self:
            residual = due.amount_total - due.amount_paid - due.amount_discount_approved
            due.amount_residual = residual if residual > 0 else 0.0

            if due.state != 'draft':
                if due.amount_residual <= 0.01:
                    due.state = 'cleared'
                elif due.amount_paid > 0:
                    due.state = 'partial'
                else:
                    due.state = 'pending'

    def action_confirm_due(self):
        self.write({'state': 'pending'})

    def _compute_transaction_count(self):
        for due in self:
            # 1. Look for single payments (Reference starts with the Due Name)
            domain = [('reference', '=like', f'{due.name}-%')]

            # 2. Look for bulk payments (via the Batch tracker, if used)
            batches = self.env['pragati.amc.due.payment.batch'].sudo().search([('due_ids', 'in', due.id)])
            if batches:
                domain = ['|'] + domain + [('reference', 'in', batches.mapped('reference'))]

            due.transaction_count = self.env['payment.transaction'].sudo().search_count(domain)

    def action_view_transactions(self):
        self.ensure_one()
        domain = [('reference', '=like', f'{self.name}-%')]

        batches = self.env['pragati.amc.due.payment.batch'].sudo().search([('due_ids', 'in', self.id)])
        if batches:
            domain = ['|'] + domain + [('reference', 'in', batches.mapped('reference'))]

        return {
            'name': _('Payment Transactions'),
            'type': 'ir.actions.act_window',
            'res_model': 'payment.transaction',
            'view_mode': 'list,form',
            'domain': domain,
        }

    def action_send_due_email(self):
        self.ensure_one()

        if not self.partner_id.email:
            raise UserError(_("Customer does not have an email address."))

        template = self.env.ref(
            "pragati_resort.mail_template_amc_due_reminder",
            raise_if_not_found=False
        )

        ctx = {
            "default_model": "pragati.amc.due",
            "default_res_ids": [self.id],
            "default_template_id": template.id if template else False,
            "default_use_template": bool(template),
            "default_composition_mode": "comment",
            "force_email": True,
        }

        return {
            "type": "ir.actions.act_window",
            "name": _("Compose Email"),
            "res_model": "mail.compose.message",
            "view_mode": "form",
            "target": "new",
            "context": ctx,
        }

    # =========================================================
    # AUTOMATIC REMINDER EMAILS (task 11)
    # =========================================================
    def _send_due_reminder_email_auto(self):
        """Sends the SAME template as the manual 'Send Email' button above,
        but directly - no compose wizard, since this runs unattended from
        the cron and nobody's there to review/send it. Customers with no
        email on file are skipped rather than raising, so one missing
        address can't stop the rest of the batch."""
        self.ensure_one()
        if not self.partner_id.email:
            return False

        template = self.env.ref(
            "pragati_resort.mail_template_amc_due_reminder",
            raise_if_not_found=False
        )
        if not template:
            return False

        template.sudo().send_mail(self.id, force_send=True)
        return True

    @api.model
    def _cron_send_pending_due_reminders(self):
        """Daily/weekly cron entry point - reminds every customer who has
        an outstanding due (Pending or Partially Paid) without staff having
        to open and send each one by hand. How often customers actually
        get reminded is controlled by this cron's own scheduled interval
        (e.g. weekly), not by anything in this method."""
        dues = self.search([('state', 'in', ('pending', 'partial'))])
        for due in dues:
            try:
                due._send_due_reminder_email_auto()
            except Exception:
                continue

    def action_send_due_whatsapp(self):
        self.ensure_one()
        if not self.partner_id.mobile and not self.partner_id.phone:
            raise UserError("The customer does not have a primary mobile number set in their profile.")

        # Extract the phone number and clean it up
        phone = self.partner_id.mobile or self.partner_id.phone
        phone = ''.join(c for c in phone if c.isdigit() or c == '+')

        # Assume Indian country code (+91) if a 10-digit number is provided without a code
        if not phone.startswith('+') and len(phone) == 10:
            phone = f"+91{phone}"

        message = (
            f"Dear {self.partner_id.name},\n\n"
            f"This is a gentle reminder that your AMC due amount of ₹{self.amount_residual:,.2f} for property unit {self.property_id.name} is currently pending.\n\n"
            f"Please arrange to clear this balance as soon as possible.\n\n"
            f"Thank you,\nPragati Green Meadows Management"
        )

        # Safely format the text for a URL
        encoded_message = urllib.parse.quote(message)
        whatsapp_url = f"https://api.whatsapp.com/send?phone={phone}&text={encoded_message}"

        return {
            'type': 'ir.actions.act_url',
            'url': whatsapp_url,
            'target': 'new',
        }

    # =========================================================
    # EXCEL EXPORT
    # =========================================================
    def action_export_dues_excel(self):
        """Streams the current selection (or, if called with no records
        selected, everything matching the list's current filter) as an
        .xlsx file via the report controller below."""
        ids_param = ','.join(str(i) for i in self.ids)
        return {
            'type': 'ir.actions.act_url',
            'url': f'/pragati/amc/due/export/xlsx?ids={ids_param}',
            'target': 'self',
        }


# =========================================================================
# MASTER CLEARANCE / DISCOUNT VOUCHER ENGINE
# =========================================================================
class PragatiAmcClearance(models.Model):
    _name = 'pragati.amc.clearance'
    _description = 'AMC Payment Clearance & Discount Vouchers'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default=lambda self: _('New'), readonly=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')

    clearance_type = fields.Selection([
        ('direct', 'Direct Payment (No Discount)'),
        ('discount', 'Discount Voucher')
    ], string="Process Type", required=True, tracking=True)

    partner_id = fields.Many2one('res.partner', string="Customer", required=True, tracking=True)
    due_ids = fields.Many2many('pragati.amc.due', string="Pending Dues to Clear")

    total_untaxed = fields.Monetary(string="Total Base", compute='_compute_totals', store=True)
    total_tax = fields.Monetary(string="Total GST", compute='_compute_totals', store=True)
    total_sgst = fields.Monetary(string="Total SGST", compute='_compute_totals', store=True)
    total_cgst = fields.Monetary(string="Total CGST", compute='_compute_totals', store=True)
    total_due = fields.Monetary(string="Total Outstanding", compute='_compute_totals', store=True)

    discount_amount = fields.Monetary(string="Discount Amount", tracking=True)
    discount_percentage = fields.Float(string="Discount (%)", tracking=True, digits=(16, 4))

    net_payable = fields.Monetary(string="Net Payable Amount", compute='_compute_totals', store=True)
    payment_percentage = fields.Float(string="Payable (%)", compute='_compute_totals', store=True)

    approver_id = fields.Many2one('res.users', string="Approval Required By (AJAY SIR)", tracking=True)

    department_id = fields.Many2one('hr.department', string="Department", tracking=True,
                                    help="Select the department whose configured Approver 1 & Approver 2 "
                                         "will be used for this voucher's approval flow.")
    approver_1_id = fields.Many2one('res.users', string="Approver 1", compute='_compute_department_approvers',
                                    store=True, readonly=True, tracking=True)
    approver_2_id = fields.Many2one('res.users', string="Approver 2", compute='_compute_department_approvers',
                                    store=True, readonly=True, tracking=True)

    @api.depends('department_id')
    def _compute_department_approvers(self):
        for rec in self:
            rec.approver_1_id = rec.department_id.approver1
            rec.approver_2_id = rec.department_id.approver2

    # Replace the old invoice_id with this new Many2many field
    invoice_ids = fields.Many2many('account.move', string="Generated Invoices", copy=False)

    # Cross-reference: mirrors the linked invoice(s)' own number so the
    # receipt (this record) can print "Invoice No: ..." without the report
    # template having to reach across the relation itself. Recomputes
    # automatically if invoice_ids changes, so it also backfills correctly
    # for invoices that were generated before this field existed.
    invoice_number = fields.Char(string="Invoice Number", compute='_compute_invoice_number', store=True)

    @api.depends('invoice_ids', 'invoice_ids.name')
    def _compute_invoice_number(self):
        for rec in self:
            rec.invoice_number = ", ".join(rec.invoice_ids.mapped('name')) if rec.invoice_ids else False

    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting_approver1', 'Waiting For Approver 1'),
        ('waiting_approver2', 'Waiting For Approver 2'),
        ('approved', 'Approved'),
        ('rejected_approver1', 'Rejected By Approver 1'),
        ('rejected_approver2', 'Rejected By Approver 2'),
        ('paid', 'Payment Registered & Cleared')
    ], string="Status", default='draft', tracking=True)

    reject_reason = fields.Text(string="Reason for Rejection", tracking=True, readonly=True)
    payment_id = fields.Many2one('account.payment', string="Official Receipt", readonly=True)

    amount_paid = fields.Monetary(related='payment_id.amount', string="Amount Paid", readonly=True)
    amount_residual = fields.Monetary(string="Remaining Balance", compute='_compute_clearance_residual', store=True)



    # def _due_base_for_target(self, due, target_incl):
    #     """Find the pre-tax price for this due's line so its tax-inclusive
    #     total lands EXACTLY on target_incl - accounting for Odoo's
    #     per-component (SGST/CGST) rounding. Tries the natural division and
    #     its two nearest-paisa neighbours; one of them always matches exactly
    #     for a standard GST split, so no separate 'rounding' line is ever
    #     needed."""
    #     currency = due.currency_id
    #     tax = due.tax_id
    #     if not tax:
    #         return target_incl
    #     naive = currency.round(target_incl / (1 + tax.amount / 100.0))
    #     for candidate in (naive, naive - 0.01, naive + 0.01):
    #         taxes = tax.compute_all(candidate, currency, 1, product=None, partner=due.partner_id)
    #         if currency.is_zero(taxes.get('total_included', 0.0) - target_incl):
    #             return candidate
    #     return naive  # extremely rare fallback; at most a paisa off
    #
    # def action_generate_invoice(self):
    #     self.ensure_one()
    #     if self.state != 'paid':
    #         raise UserError("You can only generate an invoice after the payment is registered.")
    #
    #     invoice_lines = []
    #
    #     # 1. ONE LINE PER DUE - exactly matching the number of rows on the
    #     # "Loaded Due Lists" table, no extras. Priced at what's genuinely
    #     # outstanding for THIS transaction (cash applied now + whatever's
    #     # still left), computed to land exactly on target with no rounding
    #     # drift and no separate adjustment line.
    #     for due in self.due_ids:
    #         target_incl = due.last_payment_applied + due.amount_residual
    #         due_base = self._due_base_for_target(due, target_incl)
    #         due_date_str = due.due_date.strftime('%d/%m/%Y') if due.due_date else ''
    #         invoice_lines.append((0, 0, {
    #             'name': f"AMC Due: {due.name} - {due.property_id.name} (Due Date: {due_date_str})",
    #             'quantity': 1,
    #             'price_unit': due_base,
    #             'tax_ids': [(6, 0, due.tax_id.ids)] if due.tax_id else False,
    #         }))
    #
    #     # 2. Discount line (if applicable) - unchanged, same as before.
    #     tax_ids = self.due_ids.mapped('tax_id')[:1]
    #     if self.discount_amount > 0:
    #         if tax_ids and not tax_ids[0].price_include:
    #             discount_base = self.discount_amount / (1 + tax_ids[0].amount / 100.0)
    #         else:
    #             discount_base = self.discount_amount
    #         invoice_lines.append((0, 0, {
    #             'name': "Management Discount Applied",
    #             'quantity': 1,
    #             'price_unit': -discount_base,
    #             'tax_ids': [(6, 0, tax_ids.ids)] if tax_ids else False,
    #         }))
    #
    #     # 3. Payment Summary note - unchanged.
    #     summary_bits = [f"Total Outstanding: {self.currency_id.symbol}{self.total_due:,.2f}"]
    #     if self.discount_amount > 0:
    #         summary_bits.append(f"Discount Applied: {self.currency_id.symbol}{self.discount_amount:,.2f}")
    #     summary_bits.append(f"Amount Paid Now: {self.currency_id.symbol}{self.amount_paid:,.2f}")
    #     if self.amount_residual > 0.01:
    #         summary_bits.append(f"Remaining Balance: {self.currency_id.symbol}{self.amount_residual:,.2f}")
    #     else:
    #         summary_bits.append("Remaining Balance: Fully Cleared")
    #
    #     invoice_lines.append((0, 0, {
    #         'display_type': 'line_note',
    #         'name': " | ".join(summary_bits),
    #     }))
    #
    #     narration_rows = "".join(
    #         f"<tr><td style='padding:4px 8px; color:#666;'>{bit.split(':')[0]}</td>"
    #         f"<td style='padding:4px 8px; text-align:right; font-weight:bold;'>{bit.split(':', 1)[1].strip()}</td></tr>"
    #         for bit in summary_bits
    #     )
    #     narration = (
    #         "<p><strong>Payment Summary</strong></p>"
    #         f"<table style='width:320px;'>{narration_rows}</table>"
    #     )
    #
    #     # 4. Create the Invoice.
    #     invoice = self.env['account.move'].sudo().create({
    #         'move_type': 'out_invoice',
    #         'partner_id': self.partner_id.id,
    #         'currency_id': self.currency_id.id,
    #         'invoice_line_ids': invoice_lines,
    #         'ref': self.name,
    #         'narration': narration,
    #     })
    #
    #     # 5. Post it
    #     invoice.action_post()
    #
    #     # 6. Reconcile the ACTUAL registered payment against this invoice.
    #     if self.payment_id:
    #         inv_receivable = invoice.line_ids.filtered(
    #             lambda l: l.account_id.account_type in ('asset_receivable', 'receivable')
    #         )
    #         pay_receivable = self.payment_id.move_id.line_ids.filtered(
    #             lambda l: l.account_id.account_type in ('asset_receivable', 'receivable') and not l.reconciled
    #         )
    #         if inv_receivable and pay_receivable:
    #             (inv_receivable + pay_receivable).reconcile()
    #
    #     # 7. Save to history and open
    #     self.invoice_ids = [(4, invoice.id)]
    #     return self.action_view_invoice()

    def _base_for_target(self, tax, currency, partner, target_incl):
        """Find the pre-tax price whose tax-inclusive total lands EXACTLY on
        target_incl - accounting for Odoo's per-component (SGST/CGST)
        rounding. Tries the natural division and its two nearest-paisa
        neighbours; one of them always matches exactly for a standard GST
        split. Works for a due's own tax or the discount line's tax."""
        if not tax:
            return target_incl
        naive = currency.round(target_incl / (1 + tax.amount / 100.0))
        for candidate in (naive, naive - 0.01, naive + 0.01):
            taxes = tax.compute_all(candidate, currency, 1, product=None, partner=partner)
            if currency.is_zero(taxes.get('total_included', 0.0) - target_incl):
                return candidate
        return naive  # extremely rare fallback; at most a paisa off


    def action_generate_invoice(self):
        self.ensure_one()
        if self.state != 'paid':
            raise UserError("You can only generate an invoice after the payment is registered.")

        invoice_lines = []

        # ONE LINE PER DUE ONLY - matches the "Loaded Due Lists" row count
        # exactly. No separate discount line anymore - the discount goes
        # into the invoice's own existing Global Discount field instead
        # (below), so it never adds an extra line here.

        for due in self.due_ids:
            target_incl = due.last_payment_applied + due.amount_residual
            due_base = self._base_for_target(due.tax_id, due.currency_id, due.partner_id, target_incl)
            due_date_str = due.due_date.strftime('%d/%m/%Y') if due.due_date else ''

            # Show the FULL due amount and the discount portion right in the
            # line description, so this reads exactly like the Loaded Due Lists
            # row - even though the actual billed price (below) is the correct
            # net figure, guaranteeing an exact total with zero rounding risk.
            line_name = f"AMC Due: {due.name} - {due.property_id.name} (Due Date: {due_date_str})"
            line_name += f" | Full Amount: {due.currency_id.symbol}{due.amount_total:,.2f}"
            if due.amount_discount_approved > 0:
                line_name += f" | Discount: {due.currency_id.symbol}{due.amount_discount_approved:,.2f}"
                line_name += f" | Net Billed: {due.currency_id.symbol}{target_incl:,.2f}"

            invoice_lines.append((0, 0, {
                'name': line_name,
                'quantity': 1,
                'price_unit': due_base,
                'tax_ids': [(6, 0, due.tax_id.ids)] if due.tax_id else False,
            }))
        # for due in self.due_ids:
        #     target_incl = due.last_payment_applied + due.amount_residual
        #     due_base = self._base_for_target(due.tax_id, due.currency_id, due.partner_id, target_incl)
        #     due_date_str = due.due_date.strftime('%d/%m/%Y') if due.due_date else ''
        #     invoice_lines.append((0, 0, {
        #         'name': f"AMC Due: {due.name} - {due.property_id.name} (Due Date: {due_date_str})",
        #         'quantity': 1,
        #         'price_unit': due_base,
        #         'tax_ids': [(6, 0, due.tax_id.ids)] if due.tax_id else False,
        #     }))

        # Payment Summary note - unchanged, but now leads with the two
        # cross-reference numbers so anyone reading the printed invoice can
        # find the matching receipt (and vice versa) without opening Odoo.
        summary_bits = [f"Total Outstanding: {self.currency_id.symbol}{self.total_due:,.2f}"]
        if self.discount_amount > 0:
            summary_bits.append(f"Discount Applied: {self.currency_id.symbol}{self.discount_amount:,.2f}")
        summary_bits.append(f"Amount Paid Now: {self.currency_id.symbol}{self.amount_paid:,.2f}")
        if self.amount_residual > 0.01:
            summary_bits.append(f"Remaining Balance: {self.currency_id.symbol}{self.amount_residual:,.2f}")
        else:
            summary_bits.append("Remaining Balance: Fully Cleared")

        invoice_lines.append((0, 0, {
            'display_type': 'line_note',
            'name': " | ".join(summary_bits),
        }))

        narration_rows = "".join(
            f"<tr><td style='padding:4px 8px; color:#666;'>{bit.split(':')[0]}</td>"
            f"<td style='padding:4px 8px; text-align:right; font-weight:bold;'>{bit.split(':', 1)[1].strip()}</td></tr>"
            for bit in summary_bits
        )
        narration = (
            "<p><strong>Payment Summary</strong></p>"
            f"<table style='width:320px;'>{narration_rows}</table>"
        )

        # Our own sequence, not the journal's default one, so we control the
        # exact format (adds the month alongside the year/running number
        # the journal sequence already gave us). Setting 'name' explicitly
        # at create time means account.move's own numbering logic leaves it
        # alone when the invoice is posted below.
        invoice_number = self.env['ir.sequence'].sudo().next_by_code('pragati.amc.invoice')
        if not invoice_number:
            raise UserError(_(
                "The AMC Invoice sequence (code: pragati.amc.invoice) is not configured. "
                "Please contact your administrator."
            ))

        invoice = self.env['account.move'].sudo().create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_id.id,
            'currency_id': self.currency_id.id,
            'invoice_line_ids': invoice_lines,
            'name': invoice_number,
            'ref': self.name,
            'narration': narration,
            # Our OWN field (defined below) - just displays the discount
            # given, doesn't need to trigger any hidden computation.
            'discount_amount_given': self.discount_amount,
            # Explicit cross-reference field so the receipt number is
            # readable on the invoice under its own label, independent of
            # whatever the generic "Customer Reference" (ref) field is
            # used for elsewhere.
            'pragati_receipt_number': self.name,
        })


        invoice.action_post()

        if self.payment_id:
            inv_receivable = invoice.line_ids.filtered(
                lambda l: l.account_id.account_type in ('asset_receivable', 'receivable')
            )
            pay_receivable = self.payment_id.move_id.line_ids.filtered(
                lambda l: l.account_id.account_type in ('asset_receivable', 'receivable') and not l.reconciled
            )
            if inv_receivable and pay_receivable:
                (inv_receivable + pay_receivable).reconcile()

        self.invoice_ids = [(4, invoice.id)]
        return self.action_view_invoice()


    def action_view_invoice(self):
        self.ensure_one()
        # If there are multiple invoices, open a list view. If just one, open the form directly.
        return {
            'name': _('Customer Invoices'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form' if len(self.invoice_ids) > 1 else 'form',
            'domain': [('id', 'in', self.invoice_ids.ids)],
            'res_id': self.invoice_ids.ids[0] if len(self.invoice_ids) == 1 else False,
        }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                seq_code = 'pragati.discount.voucher' if vals.get(
                    'clearance_type') == 'discount' else 'pragati.amc.clearance'
                vals['name'] = self.env['ir.sequence'].next_by_code(seq_code) or _('New')
        return super().create(vals_list)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id:
            dues = self.env['pragati.amc.due'].search(
                [('partner_id', '=', self.partner_id.id), ('state', 'in', ['pending', 'partial'])])
            self.due_ids = [(6, 0, dues.ids)]

    @api.onchange('discount_amount')
    def _onchange_discount_amount(self):
        for rec in self:
            if rec.total_due > 0:
                if rec.discount_amount > rec.total_due:
                    rec.discount_amount = rec.total_due
                elif rec.discount_amount < 0:
                    rec.discount_amount = 0.0

                expected_amount = round(rec.total_due * (rec.discount_percentage / 100.0), 2)
                if round(rec.discount_amount, 2) == expected_amount:
                    pass
                else:
                    rec.discount_percentage = (rec.discount_amount / rec.total_due) * 100.0

                rec.payment_percentage = 100.0 - rec.discount_percentage
                rec.net_payable = rec.total_due - rec.discount_amount

    @api.onchange('discount_percentage')
    def _onchange_discount_percentage(self):
        for rec in self:
            if rec.total_due > 0:
                if rec.discount_percentage > 100.0:
                    rec.discount_percentage = 100.0
                elif rec.discount_percentage < 0.0:
                    rec.discount_percentage = 0.0

                expected_percentage = (rec.discount_amount / rec.total_due) * 100.0
                if round(rec.discount_percentage, 2) == round(expected_percentage, 2):
                    pass
                else:
                    rec.discount_amount = round(rec.total_due * (rec.discount_percentage / 100.0), 2)

                rec.payment_percentage = 100.0 - rec.discount_percentage
                rec.net_payable = rec.total_due - rec.discount_amount

    @api.depends('due_ids', 'due_ids.amount_residual', 'due_ids.amount_untaxed', 'due_ids.amount_tax',
                 'due_ids.amount_sgst', 'due_ids.amount_cgst', 'discount_amount')
    def _compute_totals(self):
        for rec in self:
            if rec.state == 'paid':
                rec.total_untaxed = rec.total_untaxed
                rec.total_tax = rec.total_tax
                rec.total_due = rec.total_due
                rec.net_payable = rec.net_payable
                continue

            rec.total_untaxed = sum(rec.due_ids.mapped('amount_untaxed'))
            rec.total_tax = sum(rec.due_ids.mapped('amount_tax'))
            rec.total_sgst = sum(rec.due_ids.mapped('amount_sgst'))
            rec.total_cgst = sum(rec.due_ids.mapped('amount_cgst'))
            total = sum(rec.due_ids.mapped('amount_residual'))
            rec.total_due = total

            payable = total - rec.discount_amount
            rec.net_payable = payable if payable > 0 else 0.0

            if total > 0:
                rec.discount_percentage = (rec.discount_amount / total) * 100.0
                rec.payment_percentage = 100.0 - rec.discount_percentage
            else:
                rec.discount_percentage = 0.0
                rec.payment_percentage = 0.0

    @api.depends('net_payable', 'amount_paid')
    def _compute_clearance_residual(self):
        for rec in self:
            rec.amount_residual = rec.net_payable - rec.amount_paid

    def action_request_approval(self):
        if self.discount_amount <= 0:
            raise UserError("Please enter a valid Discount Amount or Percentage to request approval.")
        if not self.department_id:
            raise UserError("Please select a Department so the approvers can be fetched.")
        if not self.approver_1_id or not self.approver_2_id:
            raise UserError("The selected Department does not have both Approver 1 and Approver 2 configured.")

        self.write({'state': 'waiting_approver1', 'reject_reason': False})

        # Automatically schedule an activity in Approver 1's inbox
        for rec in self:
            rec.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=rec.approver_1_id.id,
                summary=f"Discount Approval Required (Approver 1): {rec.name}",
                note=f"Please review the discount voucher requested for {rec.partner_id.name}."
            )

    def action_approve(self):
        for rec in self:
            if rec.state == 'waiting_approver1':
                if self.env.user != rec.approver_1_id:
                    raise UserError("Only Approver 1 for this voucher can approve at this stage.")
                rec.write({'state': 'waiting_approver2'})
                rec.activity_feedback(['mail.mail_activity_data_todo'])
                rec.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=rec.approver_2_id.id,
                    summary=f"Discount Approval Required (Approver 2): {rec.name}",
                    note=f"Please review the discount voucher requested for {rec.partner_id.name}."
                )
            elif rec.state == 'waiting_approver2':
                if self.env.user != rec.approver_2_id:
                    raise UserError("Only Approver 2 for this voucher can approve at this stage.")
                rec.write({'state': 'approved'})
                rec.activity_feedback(['mail.mail_activity_data_todo'])
            else:
                raise UserError("This voucher is not currently waiting for approval.")

    def action_reject_wizard(self):
        self.ensure_one()
        return {
            'name': _('Reason for Rejection'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.amc.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_clearance_id': self.id}
        }

    def action_reset_draft(self):
        self.write({'state': 'draft'})

    def action_open_payment_wizard(self):
        self.ensure_one()
        if self.net_payable <= 0 and self.discount_amount > 0:
            self._process_zero_payment_clearance()
            return
        return {
            'name': _('Register Payment (Partial / Full)'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.payment.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_clearance_id': self.id,
                'default_amount': self.net_payable,
            }
        }

    def _process_zero_payment_clearance(self):
        rem_discount = self.discount_amount
        for due in self.due_ids.sorted(key=lambda d: d.due_date):
            if rem_discount > 0 and due.amount_residual > 0:
                applied = min(rem_discount, due.amount_residual)
                due.amount_discount_approved += applied
                rem_discount -= applied
                due._compute_residual()
        self.write({'state': 'paid'})

    def action_view_receipt(self):
        return {
            'name': _('Payment Receipt'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment',
            'view_mode': 'form',
            'res_id': self.payment_id.id,
        }

    def action_print_receipt(self):
        self.ensure_one()
        if self.state != 'paid':
            raise UserError(_("Receipts can only be generated for fully or partially paid AMC records."))
        return self.env.ref('pragati_resort.action_report_amc_payment_receipt').report_action(self)


# =========================================================================
# WIZARD: REJECTION REASON POPUP
# =========================================================================
class PragatiAmcRejectWizard(models.TransientModel):
    _name = 'pragati.amc.reject.wizard'
    _description = 'Voucher Rejection Wizard'

    clearance_id = fields.Many2one('pragati.amc.clearance', required=True)
    reason = fields.Text(string="Reason for Rejection", required=True)

    def action_confirm_reject(self):
        clearance = self.clearance_id
        if clearance.state == 'waiting_approver1':
            new_state = 'rejected_approver1'
        elif clearance.state == 'waiting_approver2':
            new_state = 'rejected_approver2'
        else:
            new_state = 'rejected_approver1'  # fallback safety net

        clearance.write({'state': new_state, 'reject_reason': self.reason})
        clearance.activity_feedback(['mail.mail_activity_data_todo'])


# =========================================================================
# WIZARD: PAYMENT REGISTRATION
# =========================================================================
class PragatiPaymentWizard(models.TransientModel):
    _name = 'pragati.payment.wizard'
    _description = 'Payment Registration Wizard'

    clearance_id = fields.Many2one('pragati.amc.clearance', required=True)
    journal_id = fields.Many2one('account.journal', string="Payment Method", domain=[('type', 'in', ['bank', 'cash'])],
                                 required=True)

    total_payable = fields.Monetary(related='clearance_id.net_payable', string="Total Due Now", readonly=True)

    amount = fields.Monetary(string="Amount Paying Now", required=True)
    pending_balance = fields.Monetary(string="Remaining Balance", compute='_compute_pending_balance')

    payment_date = fields.Date(string="Payment Date", default=fields.Date.context_today, required=True)
    currency_id = fields.Many2one('res.currency', related='clearance_id.currency_id')

    @api.depends('amount', 'total_payable')
    def _compute_pending_balance(self):
        for rec in self:
            rec.pending_balance = rec.total_payable - rec.amount

    def action_confirm_payment(self):
        if self.amount <= 0:
            raise UserError("Payment amount must be greater than zero.")
        if self.amount > self.total_payable:
            raise UserError(f"You cannot pay more than the total outstanding amount ({self.total_payable}).")

        payment = self.env['account.payment'].create({
            'payment_type': 'inbound',
            'partner_type': 'customer',
            'partner_id': self.clearance_id.partner_id.id,
            'amount': self.amount,
            'journal_id': self.journal_id.id,
            'date': self.payment_date,
            'memo': self.clearance_id.name,
        })
        payment.action_post()

        rem_discount = self.clearance_id.discount_amount
        rem_payment = self.amount

        for due in self.clearance_id.due_ids.sorted(key=lambda d: d.due_date):
            if rem_discount > 0 and due.amount_residual > 0:
                applied_disc = min(rem_discount, due.amount_residual)
                due.amount_discount_approved += applied_disc
                rem_discount -= applied_disc
                due._compute_residual()

            if rem_payment > 0 and due.amount_residual > 0:
                applied_pay = min(rem_payment, due.amount_residual)
                due.amount_paid += applied_pay
                due.last_payment_applied = applied_pay
                rem_payment -= applied_pay
                due._compute_residual()

        self.clearance_id.write({'payment_id': payment.id, 'state': 'paid'})


# =========================================================================
# BATCH RECORD FOR "PAY SELECTED DUES" (MULTI-DUE PORTAL CHECKOUT)
# =========================================================================
class PragatiAmcDuePaymentBatch(models.Model):
    _name = 'pragati.amc.due.payment.batch'
    _description = 'AMC Due Payment Batch (multi-due portal checkout)'
    _order = 'id desc'

    reference = fields.Char(string='Transaction Reference', required=True, index=True)
    partner_id = fields.Many2one('res.partner', string='Customer', required=True)
    due_ids = fields.Many2many('pragati.amc.due', string='Dues in this Batch')
    consumed = fields.Boolean(string='Consumed', default=False,
                              help="Set once _post_process() has turned this batch into a "
                                   "clearance, so a retried webhook can't process it twice.")


# =========================================================================
# NATIVE ODOO PAYMENT GATEWAY LISTENER (PORTAL CHECKOUT)
# =========================================================================
class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _post_process(self):
        """
        Listens for successful transactions from Razorpay/Stripe/Demo.
        If the transaction reference contains a DUE reference, we automatically
        generate the Clearance backend record and mark it Paid.
        """
        super()._post_process()

        for tx in self.filtered(lambda t: t.state == 'done'):
            # Check if this transaction came from our Custom Portal Dues page
            if tx.reference and tx.reference.startswith('DUE/'):
                # Extract the Due Name (removes the timestamp suffix)
                due_ref = tx.reference.split('-')[0]
                due = self.env['pragati.amc.due'].sudo().search([('name', '=', due_ref)], limit=1)

                if due and due.amount_residual > 0:
                    # Auto-create the Clearance & Official Receipt
                    clearance = self.env['pragati.amc.clearance'].sudo().create({
                        'clearance_type': 'direct',
                        'partner_id': due.partner_id.id,
                        'due_ids': [(6, 0, [due.id])],
                        'state': 'draft',
                    })

                    # Try to use the journal associated with the Payment Provider,
                    # otherwise fallback to any Bank/Cash journal
                    journal = tx.provider_id.journal_id or self.env['account.journal'].sudo().search([
                        ('type', 'in', ['bank', 'cash']),
                        ('company_id', '=', due.company_id.id)
                    ], limit=1)

                    if journal:
                        # Utilize our existing wizard logic to correctly distribute the payment
                        wizard = self.env['pragati.payment.wizard'].sudo().create({
                            'clearance_id': clearance.id,
                            'journal_id': journal.id,
                            'amount': tx.amount,
                            'payment_date': fields.Date.context_today(self),
                        })
                        wizard.action_confirm_payment()

            # Same idea, but for "Pay selected dues" - several dues settled
            # together under one DUES-<partner>-<timestamp> reference, looked
            # up via the batch record the portal controller created.
            elif tx.reference and tx.reference.startswith('DUES-'):
                batch = self.env['pragati.amc.due.payment.batch'].sudo().search([
                    ('reference', '=', tx.reference),
                    ('consumed', '=', False),
                ], limit=1)

                if batch and batch.due_ids:
                    dues = batch.due_ids.filtered(lambda d: d.amount_residual > 0)
                    if dues:
                        clearance = self.env['pragati.amc.clearance'].sudo().create({
                            'clearance_type': 'direct',
                            'partner_id': batch.partner_id.id,
                            'due_ids': [(6, 0, dues.ids)],
                            'state': 'draft',
                        })

                        journal = tx.provider_id.journal_id or self.env['account.journal'].sudo().search([
                            ('type', 'in', ['bank', 'cash']),
                            ('company_id', '=', dues[0].company_id.id)
                        ], limit=1)

                        if journal:
                            # action_confirm_payment() already spreads one
                            # amount across every due in clearance.due_ids,
                            # oldest first - exactly what a multi-due batch
                            # needs, no extra logic required here.
                            wizard = self.env['pragati.payment.wizard'].sudo().create({
                                'clearance_id': clearance.id,
                                'journal_id': journal.id,
                                'amount': tx.amount,
                                'payment_date': fields.Date.context_today(self),
                            })
                            wizard.action_confirm_payment()

                    # Mark consumed either way so a retried/duplicate webhook
                    # for the same reference can't double-process it.
                    batch.consumed = True




class PragatiAccountMoveDiscountField(models.Model):
    _inherit = 'account.move'

    discount_amount_given = fields.Monetary(
        string="Discount Amount Given",
        help="The discount amount from the Discount Voucher this invoice was generated from, "
             "shown here for reference - same figure as 'Discount Amount' on that voucher.",
    )

    pragati_receipt_number = fields.Char(
        string="Receipt Number",
        copy=False,
        help="The AMC payment receipt (pragati.amc.clearance reference) this invoice was "
             "generated from, so the two documents can always be cross-referenced.",
    )