from odoo import models, fields, api, _
import re
# adding file to statging
class AccountInvoiceReport(models.Model):
    _inherit = "account.invoice.report"


    gstin_number = fields.Char(string='GSTIN NO', related='partner_id.vat')
    sale_price_product = fields.Float(string='Sale Price', related='product_id.list_price')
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
        ], string="GST Treatment", related='partner_id.l10n_in_gst_treatment')

    sgst_tax = fields.Float(string='SGST OUTPUT', compute='_compute_tax_values')
    cgst_tax = fields.Float(string='CGST OUTPUT', compute='_compute_tax_values')
    igst_tax = fields.Float(string='IGST OUTPUT', compute='_compute_tax_values')
    remaining_tax = fields.Float(string='Other Tax Amount', compute='_compute_tax_values')
    sgst_tax_char = fields.Float(string='SGST Tax Rate', compute='_compute_tax_values')
    cgst_tax_char = fields.Float(string='CGST Tax Rate', compute='_compute_tax_values')
    igst_tax_char = fields.Float(string='IGST Tax Rate', compute='_compute_tax_values')
    rem_tax_char = fields.Float(string='Other Tax Input', compute='_compute_tax_values')

    @api.depends('move_id.invoice_line_ids', 'move_id.invoice_line_ids.tax_ids',
                 'move_id.invoice_line_ids.price_subtotal')
    def _compute_tax_values(self):
        for record in self:
            sgst_tax = cgst_tax = igst_tax = remaining_tax = 0.0
            sgst_tax_char = cgst_tax_char = igst_tax_char = rem_tax_char = 0.0

            current_line = self.env['account.move.line'].browse(record.id)

            if current_line.exists():
                # Grab the active currency from the line or company to apply exact accounting rules
                currency = current_line.currency_id or current_line.company_id.currency_id

                for tax in current_line.tax_ids.children_tax_ids:
                    match = re.search(r'(\d+(\.\d+)?)%', tax.name)
                    tax_amount = float(match.group(1)) if match else 0.0

                    # THE FIX: Calculate the raw tax, then immediately round it to 2 decimals using Odoo's engine
                    raw_tax = current_line.price_subtotal * tax.amount / 100
                    calculated_tax = currency.round(raw_tax) if currency else round(raw_tax, 2)

                    if 'IGST' in tax.name.upper():
                        igst_tax += calculated_tax
                        igst_tax_char += tax_amount
                    elif 'CGST' in tax.name.upper():
                        cgst_tax += calculated_tax
                        cgst_tax_char += tax_amount
                    elif 'SGST' in tax.name.upper():
                        sgst_tax += calculated_tax
                        sgst_tax_char += tax_amount
                    elif 'GST' in tax.name.upper():
                        # Round the split GST so 50/50 division doesn't create paise fractions
                        half_tax = currency.round(calculated_tax / 2) if currency else round(calculated_tax / 2, 2)
                        sgst_tax += half_tax
                        cgst_tax += half_tax
                        sgst_tax_char += tax_amount / 2
                        cgst_tax_char += tax_amount / 2
                    else:
                        remaining_tax += calculated_tax
                        rem_tax_char += tax_amount

            # Negate ONLY the financial amounts for refunds, not the tax rate string
            if record.move_id.move_type in ['out_refund', 'in_refund']:
                sgst_tax = -sgst_tax
                cgst_tax = -cgst_tax
                igst_tax = -igst_tax
                remaining_tax = -remaining_tax

            record.igst_tax = igst_tax
            record.cgst_tax = cgst_tax
            record.sgst_tax = sgst_tax
            record.sgst_tax_char = sgst_tax_char
            record.cgst_tax_char = cgst_tax_char
            record.igst_tax_char = igst_tax_char
            record.rem_tax_char = rem_tax_char
            record.remaining_tax = remaining_tax
