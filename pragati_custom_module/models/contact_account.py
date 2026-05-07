from odoo import models, fields, api, _
from odoo.exceptions import UserError
from odoo.tools import float_is_zero
import logging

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

    @api.depends('tax_ids', 'price_subtotal', 'display_type')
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

            if line.display_type or not line.tax_ids:
                line.igst_tax = 0.0
                line.cgst_tax = 0.0
                line.sgst_tax = 0.0
                line.igst_tax_char = 0.0
                line.cgst_tax_char = 0.0
                line.sgst_tax_char = 0.0
                line.rem_tax_char = 0.0
                line.remaining_tax = 0.0
                continue

            subtotal = line.price_subtotal or 0.0

            if float_is_zero(subtotal, precision_rounding=(line.currency_id.rounding or 0.01)):
                line.igst_tax = 0.0
                line.cgst_tax = 0.0
                line.sgst_tax = 0.0
                line.igst_tax_char = 0.0
                line.cgst_tax_char = 0.0
                line.sgst_tax_char = 0.0
                line.rem_tax_char = 0.0
                line.remaining_tax = 0.0
                continue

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

            line.igst_tax = igst
            line.cgst_tax = cgst
            line.sgst_tax = sgst
            line.igst_tax_char = igst_p
            line.cgst_tax_char = cgst_p
            line.sgst_tax_char = sgst_p
            line.rem_tax_char = rem_p
            line.remaining_tax = remaining_tax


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
    original_bill = fields.Binary(string='Original Bill', store=True, attchment=True)
    original_bill_file_name = fields.Char(string='Original Bill', tracking=True)
    bill_reference = fields.Char(string='MRN Bill Reference', tracking=True)

    account_approval_id = fields.Many2one("approval.request", string="Account Approval Id")

    # NEW TRACKING: Pulls individual approver status lines from the background request
    approval_line_ids = fields.One2many(
        related='account_approval_id.approver_ids',
        string="Approver Tracking",
        readonly=True
    )

    # UPDATED: Added 'reject' state and changed labels for better UX
    account_approval_status = fields.Selection(
        [('pending', 'Waiting for Approval'), ('approve', 'Approved'), ('reject', 'Rejected')],
        string='Approval Status',
        default='pending',
        compute='_compute_approve_status',
        store=True,
    )

    request_owner_id = fields.Many2one(
        'res.users',
        string="Request Owner",
        check_company=True,
        domain="[('company_ids', 'in', company_id)]",
        default=lambda self: self.env.user
    )
    category_id = fields.Many2one('approval.category', string='category', default=_get_default_category_id)
    approver_1 = fields.Char(string='Approver 1', compute='_compute_approvers_names', store=True)
    approver_2 = fields.Char(string='Approver 2', compute='_compute_approvers_names', store=True)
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

    is_current_user_approver = fields.Boolean(
        string="Is Current User Approver",
        compute="_compute_is_current_user_approver"
    )

    @api.depends('approval_level_1', 'approval_level_2', 'approval_level_3')
    def _compute_is_current_user_approver(self):
        for record in self:
            valid_approver_ids = [
                record.approval_level_1.id if record.approval_level_1 else False,
                record.approval_level_2.id if record.approval_level_2 else False,
                record.approval_level_3.id if record.approval_level_3 else False,
            ]
            record.is_current_user_approver = self.env.user.id in valid_approver_ids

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

    @api.depends('account_approval_id.approver_ids.status', 'account_approval_id.approver_ids.user_id')
    def _compute_approvers_names(self):
        for record in self:
            approver_1_name = False
            approver_2_name = False
            if record.move_type in ('in_invoice', 'in_refund'):
                if record.account_approval_id:
                    approved_approvers = record.account_approval_id.approver_ids.filtered(
                        lambda a: a.status == 'approved')
                    if approved_approvers[:1]:
                        approver_1_name = approved_approvers[0].user_id.name
                    if approved_approvers[1:2]:
                        approver_2_name = approved_approvers[1].user_id.name
            record.approver_1 = approver_1_name
            record.approver_2 = approver_2_name

    @api.depends('account_approval_id.request_status')
    def _compute_approve_status(self):
        for record in self:
            if record.move_type in ('in_invoice', 'in_refund'):
                # UPDATED: Now maps refused status to 'reject' so the user is informed
                if not record.account_approval_id:
                    record.account_approval_status = False
                elif record.account_approval_id.request_status == 'approved':
                    record.account_approval_status = 'approve'
                elif record.account_approval_id.request_status == 'refused':
                    record.account_approval_status = 'reject'
                else:
                    record.account_approval_status = 'pending'
            else:
                record.account_approval_status = False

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

            if not record.request_owner_id or not record.category_id:
                raise UserError(_("Please fill in the required fields: Purchase No, Request Owner, and Category"))

            if record.move_type == 'in_invoice' and record.journal_id.name == 'Vendor Bills':
                rounding_option = self.env['account.cash.rounding'].search([('name', '=', 'ROUNDING')], limit=1)
                if rounding_option:
                    record.invoice_cash_rounding_id = rounding_option

            approval_request = self.env['approval.request'].create({
                'request_owner_id': record.request_owner_id.id,
                'category_id': record.category_id.id,
                'account_move_sep_id': record.id,
                'company_id': record.company_id.id or self.env.company.id,
            })

            record.account_approval_id = approval_request.id

            approver_values = []
            for user_id in approver_list:
                approver_values.append((0, 0, {
                    'user_id': user_id,
                    'required': True,
                }))

            approval_request.write({
                'approver_ids': approver_values,
            })

            approval_request.action_confirm()

        return True

    def action_approve_vendor_bill(self):
        for record in self:
            if record.account_approval_id:
                record.account_approval_id.action_approve()
        return True

    def action_reject_vendor_bill(self):
        for record in self:
            if record.account_approval_id:
                record.account_approval_id.action_refuse()
        return True

    def action_post(self):
        for record in self:
            if record.move_type in ('in_invoice', 'in_refund'):
                if not record.account_approval_id:
                    raise UserError(_('Please submit the record for approval before posting.'))
                elif record.account_approval_status == 'reject':
                    raise UserError(_('You cannot confirm a Vendor Bill that has been rejected by the manager.'))
                elif record.account_approval_status != 'approve':
                    raise UserError(
                        _('Vendor Bill must be approved by manager before posting. Current status is: Pending.'))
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

