from odoo import models, fields, api, _
from odoo.exceptions import UserError
from odoo.tools import float_is_zero
import logging
from markupsafe import Markup

_logger = logging.getLogger(__name__)


class Partner(models.Model):
    _inherit = "res.partner"
    _description = 'Contact'

    patient_ids = fields.One2many('hms.patient', 'partner_id', string='Patients')

    primary_physician_id = fields.Many2one(
        'hms.physician',
        string='Primary Care Doctor',
        compute='_compute_primary_physician',
    )

    taxes_id = fields.Many2many(
        'account.tax',
        string="TDS Taxes",
    )

    customer_type = fields.Selection([
        ('vendor', 'Vendor'),
        ('customer', 'Customer'),
        ('ven_cus', 'Vendor&Customer'),
    ])

    @api.depends('patient_ids.primary_physician_id')
    def _compute_primary_physician(self):
        for partner in self:
            patient = partner.patient_ids[:1]
            partner.primary_physician_id = patient.primary_physician_id if patient else False

    @api.constrains('vat', 'l10n_in_pan')
    def _check_unique_vat_l10n_in_pan(self):
        for partner in self:
            if partner.vat:
                duplicate_vat_partners = self.search([
                    ('vat', '=', partner.vat),
                    ('id', '!=', partner.id),
                ], limit=1)
                if duplicate_vat_partners:
                    raise UserError(_('A contact with the same Tax ID already exists!'))


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    igst_tax = fields.Float(string='IGST', compute='_compute_taxes', store=True)
    cgst_tax = fields.Float(string='CGST', compute='_compute_taxes', store=True)
    sgst_tax = fields.Float(string='SGST', compute='_compute_taxes', store=True)
    sgst_tax_char = fields.Float(string='SGST Input', compute='_compute_taxes', store=True)
    cgst_tax_char = fields.Float(string='CGST Input', compute='_compute_taxes', store=True)
    igst_tax_char = fields.Float(string='IGST Input', compute='_compute_taxes', store=True)
    rem_tax_char = fields.Float(string='Other Tax Input', compute='_compute_taxes', store=True)
    remaining_tax = fields.Float(string="Line Taxes", compute='_compute_taxes', store=True)

    name_of_record = fields.Char(string='Reference', related='move_id.name')
    gstin_number = fields.Char(string='GSTIN NO', related='move_id.partner_id.vat')
    l10n_in_hsn_code = fields.Char(string='HSN Code', related='product_id.l10n_in_hsn_code')
    l10n_in_gst_treatment = fields.Selection([
        ('regular', 'Registered Business - Regular'),
        ('composition', 'Registered Business - Composition'),
        ('unregistered', 'Unregistered Business'),
        ('consumer', 'Consumer'),
        ('overseas', 'Overseas'),
        ('special_economic_zone', 'Special Economic Zone'),
        ('deemed_export', 'Deemed Export'),
        ('uin_holders', 'UIN Holders'),
    ], string="GST Treatment", related='move_id.partner_id.l10n_in_gst_treatment')

    state_of_rec = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('posted', 'Posted'),
            ('cancel', 'Cancelled'),
        ],
        string='Status',
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
        default='draft',
        related='move_id.state'
    )

    @api.depends('tax_ids', 'price_subtotal', 'display_type', 'move_id.move_type')
    def _compute_taxes(self):
        for line in self:
            igst = 0.0
            cgst = 0.0
            sgst = 0.0
            remaining_tax = 0.0
            igst_p = 0.0
            cgst_p = 0.0
            sgst_p = 0.0
            rem_p = 0.0

            # 1. Skip non-product rows or rows with no taxes
            if line.display_type not in ('product', False, None) or not line.tax_ids:
                line.update({
                    'igst_tax': 0.0, 'cgst_tax': 0.0, 'sgst_tax': 0.0,
                    'igst_tax_char': 0.0, 'cgst_tax_char': 0.0, 'sgst_tax_char': 0.0,
                    'rem_tax_char': 0.0, 'remaining_tax': 0.0
                })
                continue

            subtotal = line.price_subtotal or 0.0

            # 2. Skip zero amount rows
            if float_is_zero(subtotal, precision_rounding=(line.currency_id.rounding or 0.01)):
                line.update({
                    'igst_tax': 0.0, 'cgst_tax': 0.0, 'sgst_tax': 0.0,
                    'igst_tax_char': 0.0, 'cgst_tax_char': 0.0, 'sgst_tax_char': 0.0,
                    'rem_tax_char': 0.0, 'remaining_tax': 0.0
                })
                continue

            try:
                # 3. Safe calculation directly on subtotal to bypass delta-smoothing crash
                taxes_res = line.tax_ids.compute_all(
                    subtotal,
                    currency=line.currency_id,
                    quantity=1.0,
                    product=line.product_id,
                    partner=line.move_id.partner_id,
                    is_refund=line.move_id.move_type in ('out_refund', 'in_refund')
                )

                for tax_val in taxes_res['taxes']:
                    tax_record = self.env['account.tax'].browse(tax_val['id'])
                    upper_name = (tax_record.name or '').upper()
                    tax_amount = tax_val['amount']

                    if tax_record.amount_type == 'percent':
                        if 'IGST' in upper_name:
                            igst += tax_amount
                            igst_p += tax_record.amount
                        elif 'CGST' in upper_name:
                            cgst += tax_amount
                            cgst_p += tax_record.amount
                        elif 'SGST' in upper_name:
                            sgst += tax_amount
                            sgst_p += tax_record.amount
                        else:
                            remaining_tax += tax_amount
                            rem_p += tax_record.amount
                    else:
                        remaining_tax += tax_amount

            except Exception:
                # 4. Emergency fallback for corrupted/irregular legacy records
                for tax in line.tax_ids.flatten_taxes_hierarchy():
                    upper_name = (tax.name or '').upper()
                    if tax.amount_type == 'percent':
                        tax_amount = subtotal * tax.amount / 100.0
                        if 'IGST' in upper_name:
                            igst += tax_amount
                            igst_p += tax.amount
                        elif 'CGST' in upper_name:
                            cgst += tax_amount
                            cgst_p += tax.amount
                        elif 'SGST' in upper_name:
                            sgst += tax_amount
                            sgst_p += tax.amount
                        else:
                            remaining_tax += tax_amount
                            rem_p += tax.amount
                    else:
                        remaining_tax += tax.amount

            line.update({
                'igst_tax': igst,
                'cgst_tax': cgst,
                'sgst_tax': sgst,
                'igst_tax_char': igst_p,
                'cgst_tax_char': cgst_p,
                'sgst_tax_char': sgst_p,
                'rem_tax_char': rem_p,
                'remaining_tax': remaining_tax
            })


# -------------------------------------------------------------
# 1. NEW STANDALONE WIZARD CLASS (Add this to your python file)
# -------------------------------------------------------------
class AccountMoveRejectionWizard(models.TransientModel):
    _name = 'account.move.rejection.wizard'
    _description = 'Vendor Bill Rejection Wizard'

    move_id = fields.Many2one('account.move', string='Vendor Bill', required=True)
    reason = fields.Text(string='Rejection Reason', required=True)

    def action_reject_confirm(self):
        self.ensure_one()

        # 1. CRITICAL ACCOUNTING FIX: If the bill is already live in the ledger,
        # safely unpost it and pull it out of financial books back to Draft state.
        if self.move_id.state == 'posted':
            self.move_id.button_draft()

        # 2. Update the custom approval state and store the reason on the form
        self.move_id.write({
            'bill_approval_state': 'reject',
            'rejection_reason': self.reason
        })

        # 3. Post a direct tracking notification message to the chatter log
        body = Markup("<b>{}</b><br/>{}: {}").format(
            _("Vendor Bill Rejected & Removed From Ledger"), _("Reason"), self.reason
        )
        self.move_id.message_post(body=body, subtype_xmlid='mail.mt_note')

        # 4. Mark the active notification activity as completed
        domain = [
            ('res_model', '=', 'account.move'),
            ('res_id', '=', self.move_id.id),
            ('activity_type_id', '=', self.env.ref('mail.mail_activity_data_todo').id),
            ('user_id', '=', self.env.user.id)
        ]
        activities = self.env['mail.activity'].search(domain)
        if activities:
            activities.action_done()

        return {'type': 'ir.actions.act_window_close'}


# -------------------------------------------------------------
# 2. UPDATED ACCOUNTMOVE CLASS (Replace this class in your file)
# -------------------------------------------------------------
class AccountMove(models.Model):
    _inherit = 'account.move'

    def _get_default_category_id(self):
        category_type = self.env['approval.category'].search([
            ('name', '=', "Account Move"),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        return category_type.id if category_type else False

    tds_apply = fields.Selection(
        [('yes', "Yes"), ('no', "No")],
        default='no',
        string="TDS availability",
        compute='_compute_tds_apply'
    )
    stock_name = fields.Char(string='Stock_name')
    schedule_date = fields.Date(string='Schedule Date')

    journal_id_name = fields.Char(string="Journal Name", related="journal_id.name")
    original_bill = fields.Binary(string='Original Bill', store=True, attachment=True)
    original_bill_file_name = fields.Char(string='Original Bill', tracking=True)
    bill_reference = fields.Char(string='MRN Bill Reference', tracking=True)

    # Native workflow state tracking
    bill_approval_state = fields.Selection([
        ("draft", "Draft"),
        ("waiting1", "Waiting Level1"),
        ("waiting2", "Waiting Level2"),
        ("waiting3", "Waiting Level3"),
        ("approve", "Approved"),
        ('reject', 'Approval Rejected'),
        ("cancel", "Cancel")
    ], default="draft", tracking=True, string="Bill Approval State")

    account_approval_status = fields.Selection(
        [('pending', 'Pending'), ('approve', 'Approved')],
        string='Approval Status',
        default='pending',
        compute='_compute_approve_status'
    )
    request_owner_id = fields.Many2one(
        'res.users',
        string="Request Owner",
        check_company=True,
        domain="[('company_ids', 'in', company_id)]",
        default=lambda self: self.env.user
    )
    category_id = fields.Many2one('approval.category', string='category', default=_get_default_category_id)

    approver_1 = fields.Char(string='Approver 1', store=True)
    approver_2 = fields.Char(string='Approver 2', store=True)
    approver_3 = fields.Char(string='Approver 3', store=True)

    rejection_reason = fields.Text(string="Rejection Reason", tracking=True)
    reuse_button = fields.Boolean(default=False)
    department_id = fields.Many2one('hr.department', 'Department', tracking=True)

    approval_level_1 = fields.Many2one(
        'res.users',
        string='Approver Level 1',
        domain="[('share', '=', False)]",
        readonly=True
    )
    approval_level_2 = fields.Many2one(
        'res.users',
        string='Approver Level 2',
        domain="[('share', '=', False)]",
        readonly=True
    )
    approval_level_3 = fields.Many2one(
        'res.users',
        string='Approver Level 3',
        domain="[('share', '=', False)]",
        readonly=True
    )

    show_approve_button = fields.Boolean(string='Show Approve Button', compute='_compute_show_approve_button')

    @api.onchange('department_id')
    def _onchange_department_id(self):
        if self.move_type not in ('in_invoice', 'in_refund'):
            return
        if self.department_id:
            self.approval_level_1 = self.department_id.approver1.id if self.department_id.approver1 else False
            self.approval_level_2 = self.department_id.approver2.id if self.department_id.approver2 else False
            self.approval_level_3 = self.department_id.approver3.id if self.department_id.approver3 else False
        else:
            self.approval_level_1 = False
            self.approval_level_2 = False
            self.approval_level_3 = False

    @api.onchange('approval_level_1')
    def _onchange_approval_level_1(self):
        for record in self:
            if record.approval_level_1 and (
                    record.approval_level_1 == record.approval_level_2
                    or record.approval_level_1 == record.approval_level_3
            ):
                raise UserError(_("The same Approver is selected more than once. Please check and correct it."))

    @api.onchange('approval_level_2')
    def _onchange_approval_level_2(self):
        for record in self:
            if record.approval_level_2 and (
                    record.approval_level_2 == record.approval_level_1
                    or record.approval_level_2 == record.approval_level_3
            ):
                raise UserError(_("The same Approver is selected more than once. Please check and correct it."))

    @api.onchange('approval_level_3')
    def _onchange_approval_level_3(self):
        for record in self:
            if record.approval_level_3 and (
                    record.approval_level_3 == record.approval_level_1
                    or record.approval_level_3 == record.approval_level_2
            ):
                raise UserError(_("The same Approver is selected more than once. Please check and correct it."))

    @api.depends('partner_id', 'partner_id.taxes_id')
    def _compute_tds_apply(self):
        for record in self:
            record.tds_apply = 'yes' if record.partner_id and record.partner_id.taxes_id else 'no'

    @api.depends('bill_approval_state')
    def _compute_approve_status(self):
        for record in self:
            if record.move_type in ('in_invoice', 'in_refund'):
                record.account_approval_status = 'approve' if record.bill_approval_state == 'approve' else 'pending'
            else:
                record.account_approval_status = False

    @api.depends('bill_approval_state', 'approval_level_1', 'approval_level_2', 'approval_level_3')
    def _compute_show_approve_button(self):
        for record in self:
            if record.move_type in ('in_invoice', 'in_refund'):
                if record.bill_approval_state == 'waiting1' and record.approval_level_1 == self.env.user:
                    record.show_approve_button = True
                elif record.bill_approval_state == 'waiting2' and record.approval_level_2 == self.env.user:
                    record.show_approve_button = True
                elif record.bill_approval_state == 'waiting3' and record.approval_level_3 == self.env.user:
                    record.show_approve_button = True
                else:
                    record.show_approve_button = False
            else:
                record.show_approve_button = False

    def action_for_account_move_submit(self):
        for record in self:
            if record.move_type not in ('in_invoice', 'in_refund'):
                continue

            approver_list = []
            if record.approval_level_1:
                approver_list.append(record.approval_level_1.id)
            if record.approval_level_2:
                approver_list.append(record.approval_level_2.id)
            if record.approval_level_3:
                approver_list.append(record.approval_level_3.id)

            if not record.request_owner_id:
                raise UserError(_("Please fill in the Request Owner"))

            if record.move_type == 'in_invoice' and record.journal_id.name == 'Vendor Bills':
                rounding_option = self.env['account.cash.rounding'].search([('name', '=', 'ROUNDING')], limit=1)
                if rounding_option:
                    record.invoice_cash_rounding_id = rounding_option

            domain = [
                ('res_model', '=', 'account.move'),
                ('res_id', 'in', record.ids),
                ('activity_type_id', '=', self.env.ref('mail.mail_activity_data_todo').id),
            ]
            old_activities = self.env['mail.activity'].search(domain)
            if old_activities:
                old_activities.action_done()

            if approver_list:
                first_approver = approver_list[0]
                record.activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=first_approver,
                    summary='Vendor Bill Approval Required',
                    note='Please review and approve this bill.'
                )
                record.bill_approval_state = 'waiting1'
                record.rejection_reason = False  # Reset the reason field automatically on resubmission
            else:
                record.bill_approval_state = 'approve'

        return True

    def action_approve(self):
        for record in self:
            if record.bill_approval_state == 'waiting1':
                record.approver_1 = self.env.user.name
                if record.approval_level_2:
                    record.bill_approval_state = 'waiting2'
                    record.activity_schedule(
                        'mail.mail_activity_data_todo',
                        user_id=record.approval_level_2.id,
                        summary='Vendor Bill Approval Required',
                        note='Please review and approve this bill.'
                    )
                else:
                    record.bill_approval_state = 'approve'
            elif record.bill_approval_state == 'waiting2':
                record.approver_2 = self.env.user.name
                if record.approval_level_3:
                    record.bill_approval_state = 'waiting3'
                    record.activity_schedule(
                        'mail.mail_activity_data_todo',
                        user_id=record.approval_level_3.id,
                        summary='Vendor Bill Approval Required',
                        note='Please review and approve this bill.'
                    )
                else:
                    record.bill_approval_state = 'approve'
            elif record.bill_approval_state == 'waiting3':
                record.approver_3 = self.env.user.name
                record.bill_approval_state = 'approve'

            domain = [
                ('res_model', '=', 'account.move'),
                ('res_id', '=', record.id),
                ('activity_type_id', '=', self.env.ref('mail.mail_activity_data_todo').id),
                ('user_id', '=', self.env.user.id)
            ]
            activities = self.env['mail.activity'].search(domain)
            if activities:
                activities.action_done()
        return True

    def action_reject_wizard(self):
        self.ensure_one()
        return {
            'name': _('Reason for Rejection'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move.rejection.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_move_id': self.id},
        }

    # -------------------------------------------------------------
    # FIXED ENFORCEMENT METHOD: Blocks both Draft AND Reject entries
    # -------------------------------------------------------------
    def action_post(self):
        for record in self:
            if record.move_type == 'in_invoice' and record.bill_approval_state in ('draft', 'reject'):
                raise UserError(_('Please submit the record for approval before posting.'))
        return super().action_post()

    def action_reset_to_draft(self):
        for record in self:
            record.write({'state': 'draft'})
        return True

    def open_pdf_viewer(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/?model=account.move&id=%s&field=original_bill' % self.id,
            'target': 'new',
        }

