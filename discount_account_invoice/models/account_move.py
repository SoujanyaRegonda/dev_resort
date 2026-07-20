# -*- coding: utf-8 -*-
import logging
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = "account.move"

    master_total_amount = fields.Monetary(
        string="Total Invoice Amount",
        compute="_compute_master_total",
        help="Total amount before any discounts are applied."
    )

    total_global_discount = fields.Monetary(
        string='Total Global Discount',
        store=True,
        compute='_compute_global_discount_amounts'
    )
    total_discount = fields.Monetary(
        string='Total Discount',
        store=True,
        compute='_compute_global_discount_amounts',
        tracking=True
    )

    global_discount_type = fields.Selection([
        ('fixed', 'Fixed'),
        ('percent', 'Percent')
    ], string="Discount Type", default="percent", tracking=True)

    global_order_discount = fields.Float(string='Global Discount', store=True, tracking=True)
    is_global_discount_applied = fields.Boolean("Is Global Discount Applied", default=False)

    @api.depends('invoice_line_ids.price_unit', 'invoice_line_ids.quantity')
    def _compute_master_total(self):
        """ Calculates the raw total of the invoice BEFORE any discounts are applied """
        for rec in self:
            total = sum(
                (line.price_unit * line.quantity) for line in rec.invoice_line_ids if line.display_type == 'product')
            rec.master_total_amount = total

    @api.depends('invoice_line_ids.discount', 'invoice_line_ids.price_unit', 'invoice_line_ids.quantity')
    def _compute_global_discount_amounts(self):
        """ Displays the exact monetary value of the discount applied based on Odoo's native calculations """
        for move in self:
            total_disc = 0.0
            for line in move.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
                line_base = line.price_unit * line.quantity
                total_disc += line_base * (line.discount / 100.0)

            move.total_discount = total_disc
            move.total_global_discount = total_disc

    def remove_global_discount(self):
        """ Clears the discount and restores original prices """
        for move in self:
            if move.invoice_line_ids:
                product_lines = move.invoice_line_ids.filtered(lambda l: l.display_type == 'product')

                # Reset native discount to 0 and safely clear any legacy fields
                product_lines.write({
                    'discount': 0.0,
                    'global_discount_percent': False,
                })

                move.write({
                    'is_global_discount_applied': False,
                    'global_order_discount': 0.0
                })

        # FIX: Force the UI to refresh and show the restored original prices & math
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_update_discount(self):
        """ Translates the Global Discount into Odoo's native line discount for flawless accounting & payments """
        for move in self:
            if not move.invoice_line_ids:
                continue

            product_lines = move.invoice_line_ids.filtered(lambda l: l.display_type == 'product')

            if not move.global_order_discount:
                return move.remove_global_discount()

            if move.global_discount_type == 'percent':
                if move.global_order_discount > 100 or move.global_order_discount < 0:
                    raise ValidationError("Please enter a valid discount percentage (0-100).")

                # Apply percent directly to native discount field
                product_lines.write({'discount': move.global_order_discount})
                move.is_global_discount_applied = True

            else:
                # Fixed Amount
                total_amount = sum((line.price_unit * line.quantity) for line in product_lines)
                if total_amount < move.global_order_discount:
                    raise ValidationError("Discount can't be greater than the Total Invoice Amount.")

                # Convert fixed amount to a percentage based on the total pre-discount amount
                discount_percent = (move.global_order_discount / total_amount) * 100 if total_amount > 0 else 0.0
                product_lines.write({'discount': discount_percent})
                move.is_global_discount_applied = True

        # FIX: Force the UI to refresh and show the newly calculated math
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    # Kept to prevent XML crashes, but now calculated flawlessly from Odoo's core discount field
    global_discount_percent = fields.Char("Global Discount Percentage")
    global_discount_amount = fields.Float("Global Discount Amount", compute="_compute_legacy_discount_amount")
    discount_type = fields.Selection([('fixed', 'Fixed'), ('percent', 'Percent')], string="Discount Type",
                                     default="percent")
    is_global_line = fields.Boolean(string='Global Discount Line')

    @api.depends('price_unit', 'quantity', 'discount')
    def _compute_legacy_discount_amount(self):
        for line in self:
            if line.display_type == 'product':
                line.global_discount_amount = (line.price_unit * line.quantity) * (line.discount / 100.0)
            else:
                line.global_discount_amount = 0.0


class ResCompany(models.Model):
    _inherit = "res.company"

    discount_account_invoice = fields.Many2one(
        string="Invoice Discount Account",
        comodel_name='account.account',
        help="Account for Global discount on invoices.")
    discount_account_bill = fields.Many2one(
        string="Bill Discount Account",
        comodel_name='account.account',
        help="Account for Global discount on bills.")


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    group_order_global_discount = fields.Boolean(
        string="A global discount on invoices/bills",
        implied_group='discount_account_invoice.group_order_global_discount',
        config_parameter='account.group_order_global_discount',
        help="Allows to give a global discount on invoice/bills. ")

    global_discount_tax = fields.Selection(
        selection=[('untax', 'Untaxed amount'), ('taxed', 'Tax added amount')],
        string="Global Discount Calculation",
        default="untax")

    discount_account_invoice = fields.Many2one(
        string="Invoice Discount Account",
        comodel_name='account.account',
        related="company_id.discount_account_invoice",
        readonly=False)

    discount_account_bill = fields.Many2one(
        string="Bill Discount Account",
        comodel_name='account.account',
        related="company_id.discount_account_bill",
        readonly=False)


# ##############################################################################
# # Copyright (c) 2015-Present Webkul Software Pvt. Ltd. (<https://webkul.com/>)
# # See LICENSE file for full copyright and licensing details.
# # License URL : <https://store.webkul.com/license.html/>
# ##############################################################################
#
# import logging
#
#
# from odoo import api, fields, models, _, Command
# from odoo.exceptions import UserError
# from odoo.tools import frozendict, formatLang, format_date, float_is_zero, float_compare
# import functools
# from contextlib import ExitStack, contextmanager
# from odoo.exceptions import AccessError, UserError, ValidationError
#
# _logger = logging.getLogger(__name__)
#
#
# class AccountTax(models.Model):
#     _inherit = "account.tax"
#
#     @api.model
#     def _compute_taxes_for_single_line(self, base_line, handle_price_include=True, include_caba_tags=False,
#                                        early_pay_discount_computation=None, early_pay_discount_percentage=None):
#         line = base_line.get('record')
#         if line and line._name == "account.move.line":
#             orig_price_unit_after_discount = base_line['price_unit'] * (1 - (base_line.get('discount', 0) / 100.0))
#             if line.discount_type and line.discount_type == 'fixed':
#                 orig_price_unit_after_discount = base_line['price_unit'] - base_line.get('discount', 0) / (
#                         base_line.get('quantity', 1) or 1)
#             if line.global_discount_percent:
#                 if line.global_discount_amount:
#                     orig_price_unit_after_discount = orig_price_unit_after_discount - line.global_discount_amount / \
#                                                      (base_line.get('quantity', 1) or 1)
#                 else:
#                     orig_price_unit_after_discount = orig_price_unit_after_discount * (
#                             1 - float(line.global_discount_percent))
#             price_unit_after_discount = orig_price_unit_after_discount
#
#             # Odoo 18 FIX: Safely check for 'tax_ids' or fallback to legacy 'taxes'
#             taxes = base_line.get('tax_ids', base_line.get('taxes', self.env['account.tax']))
#             if hasattr(taxes, '_origin'):
#                 taxes = taxes._origin
#
#             # Odoo 18 FIX: Safely check for 'currency_id' or fallback to legacy 'currency'
#             currency = base_line.get('currency_id', base_line.get('currency', self.env.company.currency_id))
#             rate = base_line.get('rate', 1.0)
#
#             if early_pay_discount_computation in ('included', 'excluded'):
#                 remaining_part_to_consider = (100 - (early_pay_discount_percentage or 0)) / 100.0
#                 price_unit_after_discount = remaining_part_to_consider * price_unit_after_discount
#
#             if taxes:
#
#                 if handle_price_include is None:
#                     manage_price_include = bool(base_line.get('handle_price_include'))
#                 else:
#                     manage_price_include = handle_price_include
#
#                 extra_context = base_line.get('extra_context', {})
#
#                 try:
#                     taxes_res = taxes.with_context(**extra_context).compute_all(
#                         price_unit_after_discount,
#                         currency=currency,
#                         quantity=base_line.get('quantity', 1.0),
#                         product=base_line.get('product'),
#                         partner=base_line.get('partner'),
#                         is_refund=base_line.get('is_refund', False),
#                         handle_price_include=manage_price_include,
#                         include_caba_tags=include_caba_tags,
#                     )
#                 except Exception:
#                     # Fallback if Odoo core tax engine crashes on repartition lines
#                     taxes_res = {
#                         'taxes': [],
#                         'total_excluded': price_unit_after_discount * base_line.get('quantity', 1.0),
#                         'total_included': price_unit_after_discount * base_line.get('quantity', 1.0),
#                         'base_tags': [],
#                     }
#
#                 to_update_vals = {
#                     'tax_tag_ids': [Command.set(taxes_res['base_tags'])],
#                     'price_subtotal': taxes_res['total_excluded'],
#                     'price_total': taxes_res['total_included'],
#                 }
#
#                 if early_pay_discount_computation == 'excluded':
#                     try:
#                         new_taxes_res = taxes.with_context(**extra_context).compute_all(
#                             orig_price_unit_after_discount,
#                             currency=currency,
#                             quantity=base_line.get('quantity', 1.0),
#                             product=base_line.get('product'),
#                             partner=base_line.get('partner'),
#                             is_refund=base_line.get('is_refund', False),
#                             handle_price_include=manage_price_include,
#                             include_caba_tags=include_caba_tags,
#                         )
#                     except Exception:
#                         new_taxes_res = {
#                             'taxes': [],
#                             'total_excluded': orig_price_unit_after_discount * base_line.get('quantity', 1.0),
#                             'total_included': orig_price_unit_after_discount * base_line.get('quantity', 1.0),
#                             'base_tags': [],
#                         }
#
#                     for tax_res, new_tax_res in zip(taxes_res['taxes'], new_taxes_res['taxes']):
#                         delta_tax = new_tax_res['amount'] - tax_res['amount']
#                         tax_res['amount'] += delta_tax
#                         to_update_vals['price_total'] += delta_tax
#
#                 tax_values_list = []
#                 for tax_res in taxes_res['taxes']:
#                     tax_amount = tax_res['amount'] / rate
#                     if self.env.company.tax_calculation_rounding_method == 'round_per_line':
#                         tax_amount = currency.round(tax_amount)
#                     tax_rep = self.env['account.tax.repartition.line'].browse(tax_res['tax_repartition_line_id'])
#                     tax_values_list.append({
#                         **tax_res,
#                         'tax_repartition_line': tax_rep,
#                         'base_amount_currency': tax_res['base'],
#                         'base_amount': currency.round(tax_res['base'] / rate),
#                         'tax_amount_currency': tax_res['amount'],
#                         'tax_amount': tax_amount,
#                     })
#
#             else:
#                 price_subtotal = currency.round(price_unit_after_discount * base_line.get('quantity', 1.0))
#                 to_update_vals = {
#                     'tax_tag_ids': [Command.clear()],
#                     'price_subtotal': price_subtotal,
#                     'price_total': price_subtotal,
#                 }
#                 tax_values_list = []
#
#             return to_update_vals, tax_values_list
#
#         # Odoo 18 FIX: Safely fallback since this method was removed from standard Odoo 18
#         if hasattr(super(AccountTax, self), '_compute_taxes_for_single_line'):
#             return super(AccountTax, self)._compute_taxes_for_single_line(
#                 base_line, handle_price_include=handle_price_include,
#                 include_caba_tags=include_caba_tags,
#                 early_pay_discount_computation=early_pay_discount_computation,
#                 early_pay_discount_percentage=early_pay_discount_percentage)
#         return {}, []
#
#
# class AccountMove(models.Model):
#     _inherit = "account.move"
#
#     master_total_amount = fields.Monetary("Total Invoice Amount", compute="_compute_master_total")
#
#     def _compute_master_total(self):
#         for rec in self:
#             rec.master_total_amount = rec.total_discount + rec.amount_untaxed
#
#     def remove_global_discount(self):
#         if self.invoice_line_ids:
#             self.invoice_line_ids.write({
#                 'global_discount_percent': '',
#                 'global_discount_amount': 0
#             })
#             self.is_global_discount_applied = False
#             self.global_order_discount = 0
#             self.invoice_line_ids._compute_totals()
#             self._compute_amount()
#
#     def action_update_discount(self):
#         if self.invoice_line_ids:
#             if not self.global_order_discount:
#                 self.invoice_line_ids.write({
#                     'global_discount_percent': '',
#                     'global_discount_amount': 0
#                 })
#                 self.is_global_discount_applied = False
#             elif self.global_discount_type == 'percent':
#                 if self.global_order_discount > 100 or self.global_order_discount < 0:
#                     raise ValidationError("Please enter the valid discount")
#                 self.invoice_line_ids.write({
#                     'global_discount_percent': str(self.global_order_discount / 100),
#                     'global_discount_amount': 0
#
#                 })
#                 self.is_global_discount_applied = True
#
#             else:
#
#                 total_amount = 0
#                 for line in self.invoice_line_ids:
#                     discount_type = ''
#                     discount_type = line.discount_type
#                     quantity = line.quantity
#                     if discount_type == 'fixed':
#                         line_discount_price_unit = line.price_unit * line.quantity - line.discount
#                         quantity = 1.0
#                     else:
#                         line_discount_price_unit = line.price_unit * (1 - (line.discount / 100.0))
#                     total_amount += line_discount_price_unit * quantity
#                 if total_amount < self.global_order_discount:
#                     raise ValidationError("Discount can't be greater than the invoice total amount")
#                 self.is_global_discount_applied = True
#                 self.invoice_line_ids.write({
#                     'global_discount_percent': str(self.global_order_discount / total_amount),
#                     'global_discount_amount': 0
#                 })
#             self.invoice_line_ids._compute_totals()
#             self._compute_amount()
#             self._compute_tax_totals()
#             self._recompute_cash_rounding_lines()
#
#     def _prepare_product_base_line_for_taxes_computation(self, product_line):
#         """ Odoo 18 Backend Fix: Ensure tax calculations use the discounted price natively for Vendor Bills """
#         base_line = super()._prepare_product_base_line_for_taxes_computation(product_line)
#
#         # Apply your custom discount logic directly to the base_line price
#         price = product_line.price_unit * (1 - (product_line.discount / 100.0))
#         if product_line.discount_type == 'fixed':
#             price = product_line.price_unit - (product_line.discount / (product_line.quantity or 1.0))
#
#         if product_line.global_discount_percent:
#             if product_line.global_discount_amount:
#                 price = price - (product_line.global_discount_amount / (product_line.quantity or 1.0))
#             else:
#                 price = price * (1 - float(product_line.global_discount_percent))
#
#         # Update the dictionary before Odoo computes the final tax lines
#         base_line['price_unit'] = price
#         base_line['discount'] = 0.0
#
#         return base_line
#
#     @api.depends(
#         'invoice_line_ids.currency_rate',
#         'invoice_line_ids.tax_base_amount',
#         'invoice_line_ids.tax_line_id',
#         'invoice_line_ids.price_total',
#         'invoice_line_ids.price_subtotal',
#         'invoice_payment_term_id',
#         'partner_id',
#         'currency_id',
#     )
#     def _compute_tax_totals(self):
#         """ Computed field used for custom widget's rendering.
#             Only set on invoices.
#             Odoo 18 Migration FIX: Perfect dictionaries via native Odoo helper methods!
#         """
#         for move in self:
#             if move.is_invoice(include_receipts=True):
#                 base_amls = move.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
#                 base_lines = []
#
#                 # STEP 1: Let Odoo build the perfect dictionary, then modify it!
#                 for line in base_amls:
#                     # Odoo 18 Core Helper: Generates a flawless dict with 'tax_ids', 'currency_id', 'rate', etc.
#                     base_line = move._prepare_product_base_line_for_taxes_computation(line)
#
#                     # Custom Logic: Mathematically apply the global discount to price_unit
#                     price = line.price_unit * (1 - (line.discount / 100.0))
#                     if line.discount_type == 'fixed':
#                         price = line.price_unit - (line.discount / (line.quantity or 1.0))
#
#                     if line.global_discount_percent:
#                         if line.global_discount_amount:
#                             price = price - (line.global_discount_amount / (line.quantity or 1.0))
#                         else:
#                             price = price * (1 - float(line.global_discount_percent))
#
#                     # Inject the discounted price
#                     base_line['price_unit'] = price
#                     base_line['discount'] = 0.0  # Prevent double discount by Odoo core
#
#                     base_lines.append(base_line)
#
#                 tax_lines = []
#                 if move.id:
#                     # STEP 2a: Add EPD and Rounding lines (using Odoo 18 native helper methods)
#                     epd_amls = move.line_ids.filtered(lambda line: line.display_type == 'epd')
#                     if epd_amls:
#                         base_lines += [move._prepare_epd_base_line_for_taxes_computation(line) for line in epd_amls]
#
#                     cash_rounding_amls = move.line_ids.filtered(
#                         lambda line: line.display_type == 'rounding' and not line.tax_repartition_line_id)
#                     if cash_rounding_amls:
#                         base_lines += [move._prepare_cash_rounding_base_line_for_taxes_computation(line) for line in
#                                        cash_rounding_amls]
#
#                     self.env['account.tax']._add_tax_details_in_base_lines(base_lines, move.company_id)
#
#                     tax_amls = move.line_ids.filtered('tax_repartition_line_id')
#                     tax_lines = [move._prepare_tax_line_for_taxes_computation(tax_line) for tax_line in tax_amls]
#
#                     self.env['account.tax']._round_base_lines_tax_details(base_lines, move.company_id,
#                                                                           tax_lines=tax_lines)
#                 else:
#                     # STEP 2b: Unsaved invoice logic
#                     base_lines += move._prepare_epd_base_lines_for_taxes_computation_from_base_lines(base_amls)
#                     self.env['account.tax']._add_tax_details_in_base_lines(base_lines, move.company_id)
#                     self.env['account.tax']._round_base_lines_tax_details(base_lines, move.company_id)
#
#                 # STEP 3: Summarize natively
#                 move.tax_totals = self.env['account.tax']._get_tax_totals_summary(
#                     base_lines=base_lines,
#                     currency=move.currency_id,
#                     company=move.company_id,
#                     cash_rounding=move.invoice_cash_rounding_id,
#                 )
#
#                 if move.tax_totals:
#                     move.tax_totals['display_in_company_currency'] = (
#                             move.company_id.display_invoice_tax_company_currency
#                             and move.company_currency_id != move.currency_id
#                             and move.tax_totals.get('has_tax_groups', False)
#                             and move.is_sale_document(include_receipts=True)
#                     )
#
#                 move._recompute_cash_rounding_lines()
#             else:
#                 move.tax_totals = None
#
#     @api.depends(
#         'line_ids.matched_debit_ids.debit_move_id.move_id.line_ids.amount_residual',
#         'line_ids.matched_debit_ids.debit_move_id.move_id.line_ids.amount_residual_currency',
#         'line_ids.matched_credit_ids.credit_move_id.move_id.line_ids.amount_residual',
#         'line_ids.matched_credit_ids.credit_move_id.move_id.line_ids.amount_residual_currency',
#         'line_ids.debit',
#         'line_ids.credit',
#         'line_ids.currency_id',
#         'line_ids.amount_currency',
#         'line_ids.amount_residual',
#         'line_ids.amount_residual_currency',
#         'line_ids.full_reconcile_id', )
#     def _compute_amount(self):
#         res = super(AccountMove, self)._compute_amount()
#         for move in self:
#             total_global_discount = 0.0
#             total_discount = 0.0
#             global_discount = 0.0
#             global_discount_currency = 0.0
#
#             # Odoo 18 FIX: _get_lines_onchange_currency was removed in v17/18.
#             currencies = move.line_ids.mapped('currency_id')
#
#             for line in move.line_ids:
#                 if move.is_invoice(True):
#                     if line.global_discount_amount:
#                         global_discount += line.global_discount_amount
#                         global_discount_currency += line.global_discount_amount
#                     if line.display_type in ('product', 'rounding'):
#                         total_discount += line.discount if line.discount_type == 'fixed' else line.quantity * line.price_unit * line.discount / 100.0
#
#             if move.move_type == 'entry' or move.is_outbound():
#                 sign = 1
#             else:
#                 sign = -1
#             total_global_discount = -1 * sign * (global_discount_currency if len(
#                 currencies) == 1 else global_discount)
#             total_discount += abs(total_global_discount)
#             move.total_global_discount = total_global_discount
#             move.total_discount = total_discount
#         return res
#
#     total_global_discount = fields.Monetary(string='Total Global Discount',
#                                             store=True, default=0, compute='_compute_amount')
#     total_discount = fields.Monetary(string='Total Discount', store=True,
#                                      default=0, compute='_compute_amount', tracking=True)
#     global_discount_type = fields.Selection([('fixed', 'Fixed'),
#                                              ('percent', 'Percent')],
#                                             string="Discount Type", default="percent", tracking=True)
#     global_order_discount = fields.Float(string='Global Discount', store=True, tracking=True)
#     is_global_discount_applied = fields.Boolean("Is Global Discount Appliend", default=False)
#
#
# class AccountMoveLine(models.Model):
#     _inherit = "account.move.line"
#
#     global_discount_percent = fields.Char("Global Discount Percentage")
#     global_discount_amount = fields.Float("Global Discount Amount")
#     discount_type = fields.Selection([('fixed', 'Fixed'),
#                                       ('percent', 'Percent')],
#                                      string="Discount Type", default="percent")
#     is_global_line = fields.Boolean(string='Global Discount Line',
#                                     help="This field is used to separate global discount line.")
#
#     display_type = fields.Selection(
#         selection_add=[('gd', 'Global Discount')],
#         ondelete={'gd': lambda records: records.write({'display_type': 'product'})},
#     )
#
#     @api.onchange('discount_type', 'discount')
#     def onchange_discount_validation(self):
#         for line in self:
#             if line.discount_type and line.discount:
#                 if line.discount_type == 'percent' and line.discount > 100:
#                     raise ValidationError("Discount can be greater than 100 percent")
#                 elif line.discount_type == 'fixed' and line.discount > line.price_subtotal:
#                     raise ValidationError("Discount can be greater than line subtotal price")
#
#     # ORM Fix: Missing dependencies explicitly added so changes carry over natively
#     @api.depends('quantity', 'discount', 'price_unit', 'tax_ids', 'currency_id', 'discount_type',
#                  'global_discount_percent', 'global_discount_amount')
#     def _compute_totals(self):
#         for line in self:
#             if line.display_type != 'product':
#                 line.price_total = line.price_subtotal = False
#                 continue
#             # Compute 'price_subtotal'.
#             # line.global_discount_amount = 0
#             line_discount_price_unit = line.price_unit * (1 - (line.discount / 100.0))
#             if line.discount_type and line.discount_type == 'fixed':
#                 line_discount_price_unit = line.price_unit - line.discount / (line.quantity or 1.0)
#             if line.global_discount_percent:
#                 if line.global_discount_amount:
#                     line_discount_price_unit = line_discount_price_unit - line.global_discount_amount / (
#                             line.quantity or 1.0)
#                 else:
#                     line.global_discount_amount = line_discount_price_unit * float(
#                         line.global_discount_percent) * line.quantity
#                     line_discount_price_unit = line_discount_price_unit * (1 - float(line.global_discount_percent))
#             subtotal = line.quantity * line_discount_price_unit
#
#             # Compute 'price_total'.
#             if line.tax_ids:
#                 try:
#                     taxes_res = line.tax_ids.compute_all(
#                         line_discount_price_unit,
#                         quantity=line.quantity,
#                         currency=line.currency_id,
#                         product=line.product_id,
#                         partner=line.partner_id,
#                         is_refund=line.is_refund,
#                     )
#                     line.price_subtotal = taxes_res['total_excluded']
#                     line.price_total = taxes_res['total_included']
#                 except Exception:
#                     # Fallback for Odoo core tax engine crash edge cases
#                     line.price_subtotal = subtotal
#                     line.price_total = subtotal
#             else:
#                 line.price_total = line.price_subtotal = subtotal
#
#     # ORM Fix: Missing dependencies explicitly added
#     @api.depends('tax_ids', 'currency_id', 'partner_id', 'analytic_distribution', 'balance', 'partner_id',
#                  'move_id.partner_id', 'price_unit', 'discount', 'discount_type', 'global_discount_percent',
#                  'global_discount_amount')
#     def _compute_all_tax(self):
#         for line in self:
#             sign = line.move_id.direction_sign if hasattr(line.move_id, 'direction_sign') else 1
#             if line.display_type == 'tax':
#                 line.compute_all_tax = {}
#                 line.compute_all_tax_dirty = False
#                 continue
#             if line.display_type == 'product' and line.move_id.is_invoice(True):
#                 amount_currency = line.price_unit * (1 - line.discount / 100)
#                 if line.discount_type and line.discount_type == 'fixed':
#                     amount_currency = (line.price_unit - line.discount / (line.quantity or 1.0))
#                 if line.global_discount_percent:
#                     if line.global_discount_amount:
#                         amount_currency = amount_currency - line.global_discount_amount / (line.quantity or 1.0)
#                     else:
#                         amount_currency = amount_currency * (1 - float(line.global_discount_percent))
#                 amount_currency = sign * amount_currency
#                 handle_price_include = True
#                 quantity = line.quantity
#             else:
#                 amount_currency = line.amount_currency
#                 handle_price_include = False
#                 quantity = 1
#
#             try:
#                 compute_all_currency = line.tax_ids.compute_all(
#                     amount_currency,
#                     currency=line.currency_id,
#                     quantity=quantity,
#                     product=line.product_id,
#                     partner=line.move_id.partner_id or line.partner_id,
#                     is_refund=line.is_refund,
#                     handle_price_include=handle_price_include,
#                     include_caba_tags=getattr(line.move_id, 'always_tax_exigible', False),
#                     fixed_multiplicator=sign,
#                 )
#             except Exception:
#                 # Fallback for Odoo core tax engine crash edge cases
#                 compute_all_currency = {
#                     'taxes': [],
#                     'base_tags': [],
#                 }
#
#             rate = line.amount_currency / line.balance if line.balance else 1
#             line.compute_all_tax_dirty = True
#             line.compute_all_tax = {
#                 frozendict({
#                     'tax_repartition_line_id': tax['tax_repartition_line_id'],
#                     'group_tax_id': tax['group'] and tax['group'].id or False,
#                     'account_id': tax['account_id'] or line.account_id.id,
#                     'currency_id': line.currency_id.id,
#                     'analytic_distribution': (tax.get('analytic') or not tax.get('use_in_tax_closing',
#                                                                                  False)) and line.analytic_distribution,
#                     'tax_ids': [(6, 0, tax['tax_ids'])],
#                     'tax_tag_ids': [(6, 0, tax['tag_ids'])],
#                     'partner_id': line.move_id.partner_id.id or line.partner_id.id,
#                     'move_id': line.move_id.id,
#                 }): {
#                     'name': tax['name'],
#                     'balance': tax['amount'] / rate,
#                     'amount_currency': tax['amount'],
#                     'tax_base_amount': tax['base'] / rate * (-1 if getattr(line, 'tax_tag_invert', False) else 1),
#                 }
#                 for tax in compute_all_currency['taxes']
#                 if tax['amount']
#             }
#             if not getattr(line, 'tax_repartition_line_id', False):
#                 line.compute_all_tax[frozendict({'id': line.id})] = {
#                     'tax_tag_ids': [(6, 0, compute_all_currency.get('base_tags', []))],
#                 }
