from odoo import models, fields, _
from odoo.exceptions import UserError
import xlsxwriter
import base64
from io import BytesIO
from datetime import datetime, time


class PosDetailsWizard(models.TransientModel):
    _inherit = 'pos.details.wizard'

    def _default_start_date_override(self):
        config_ids = self.env['pos.config'].search([]).ids
        self.env.cr.execute("""
            SELECT
            max(start_at) as start,
            config_id
            FROM pos_session
            WHERE config_id = ANY(%s)
            AND start_at > (NOW() - INTERVAL '2 DAYS')
            GROUP BY config_id
        """, (config_ids,))
        latest_start_dates = [res['start'] for res in self.env.cr.dictfetchall()]

        if latest_start_dates:
            return fields.Date.to_date(min(latest_start_dates))
        return fields.Date.context_today(self)

    start_date = fields.Date(required=True, default=_default_start_date_override)
    end_date = fields.Date(required=True, default=lambda self: fields.Date.context_today(self))

    def generate_report(self):
        start_dt = datetime.combine(self.start_date, time.min)
        end_dt = datetime.combine(self.end_date, time.max)

        data = {
            'date_start': fields.Datetime.to_string(start_dt),
            'date_stop': fields.Datetime.to_string(end_dt),
            'config_ids': self.pos_config_ids.ids
        }
        return self.env.ref('point_of_sale.sale_details_report').report_action([], data=data)

    def action_export_xlsx(self):
        if not self.start_date or not self.end_date:
            raise UserError(_("Please select both Start Date and End Date."))

        start_dt = datetime.combine(self.start_date, time.min)
        end_dt = datetime.combine(self.end_date, time.max)

        orders = self.env['pos.order'].search([
            ('session_id.config_id', 'in', self.pos_config_ids.ids),
            ('date_order', '>=', fields.Datetime.to_string(start_dt)),
            ('date_order', '<=', fields.Datetime.to_string(end_dt)),
            ('state', 'in', ['paid', 'done', 'invoiced'])
        ])

        if not orders:
            raise UserError(_('No POS Orders found for the selected criteria.'))

        output = BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet("Sales Details")

        # --- UI/UX FORMATTING STYLES ---
        sheet.set_column('A:A', 48)
        sheet.set_column('B:E', 20)

        # Header Styles
        title_format = workbook.add_format({'bold': True, 'font_size': 16, 'align': 'center', 'font_color': '#1F4E78'})

        # Cleaned Audit Info Format
        audit_info_format = workbook.add_format(
            {'align': 'center', 'font_color': '#333333', 'italic': True, 'font_size': 12, 'bold': True})

        # Color-Coded Section Headers
        header_prod = workbook.add_format({'bold': True, 'bg_color': '#D9E1F2', 'border': 1, 'align': 'center'})
        header_pay = workbook.add_format({'bold': True, 'bg_color': '#E2EFDA', 'border': 1, 'align': 'center'})
        header_tax = workbook.add_format({'bold': True, 'bg_color': '#FCE4D6', 'border': 1, 'align': 'center'})

        # Summary Styles
        summary_title = workbook.add_format(
            {'bold': True, 'font_size': 14, 'bg_color': '#1F4E78', 'font_color': 'white', 'align': 'center',
             'border': 1})
        summary_label = workbook.add_format({'bold': True, 'bg_color': '#F2F2F2', 'border': 1})
        summary_val = workbook.add_format({'bold': True, 'bg_color': '#F2F2F2', 'border': 1, 'num_format': '#,##0.00'})

        # Number Styles
        currency = workbook.add_format({'num_format': '#,##0.00'})
        red_currency = workbook.add_format({'num_format': '#,##0.00', 'font_color': '#C00000'})
        bold_text = workbook.add_format({'bold': True})
        total_label = workbook.add_format({'bold': True, 'top': 1})
        total_val = workbook.add_format({'bold': True, 'top': 1, 'num_format': '#,##0.00'})
        note_format = workbook.add_format({'italic': True, 'font_color': '#666666', 'font_size': 10, 'text_wrap': True})

        # --- MAIN REPORT HEADER ---
        sheet.merge_range('A1:E1', "POS Daily Sales & Audit Report", title_format)

        # Removed user and timestamp from header, keeping only Period and Total Orders
        audit_text = f"Period: {self.start_date} to {self.end_date}  |  Total Orders: {len(orders)}"
        sheet.merge_range('A2:E2', audit_text, audit_info_format)

        row = 3

        # === PRODUCTS SECTION ===
        product_headers = ['Products Sold', 'Quantity', 'Price Unit', 'Discount (%)', 'Net Value (₹)']
        for col, header in enumerate(product_headers):
            sheet.write(row, col, header, header_prod)
        row += 1

        sheet.freeze_panes(4, 0)

        total_qty = 0.0
        total_discount = 0.0
        total_products_value = 0.0

        for order in orders:
            for line in order.lines:
                discount_amt = (line.qty * line.price_unit) * (line.discount / 100.0)
                net_value = line.price_subtotal

                product_name = f"[{line.product_id.default_code}] {line.product_id.name}" if line.product_id.default_code else line.product_id.name

                val_format = red_currency if net_value < 0 else currency
                qty_format = red_currency if line.qty < 0 else None

                sheet.write(row, 0, product_name)
                sheet.write(row, 1, line.qty, qty_format)
                sheet.write(row, 2, line.price_unit, currency)
                sheet.write(row, 3, line.discount)
                sheet.write(row, 4, net_value, val_format)

                total_qty += line.qty
                total_discount += discount_amt
                total_products_value += net_value
                row += 1

        sheet.write(row, 0, "Total Products (Untaxed):", total_label)
        sheet.write(row, 1, total_qty, total_val)
        sheet.write(row, 3, "Total Discount Savings:", bold_text)
        sheet.write(row, 4, total_products_value, total_val)
        row += 3

        # === TAXES SECTION ===
        sheet.write(row, 0, "Tax Name", header_tax)
        sheet.write(row, 1, "Tax Amount", header_tax)
        sheet.write(row, 2, "Taxable Value (Base)", header_tax)
        row += 1

        taxes = {}
        total_tax_amount = 0.0
        for order in orders:
            for line in order.lines:
                price_after_discount = line.price_unit * (1 - (line.discount / 100.0))
                tax_details = line.tax_ids_after_fiscal_position.compute_all(
                    price_after_discount, order.currency_id, line.qty, line.product_id, is_refund=line.qty < 0
                )

                for tax in tax_details['taxes']:
                    name = tax['name']
                    taxes.setdefault(name, {'amount': 0.0, 'base': 0.0})
                    taxes[name]['amount'] += tax['amount']
                    taxes[name]['base'] += tax['base']

        for name, vals in taxes.items():
            sheet.write(row, 0, name)
            sheet.write(row, 1, vals['amount'], currency)
            sheet.write(row, 2, vals['base'], currency)
            total_tax_amount += vals['amount']
            row += 1

        sheet.write(row, 0, "Total Taxes:", total_label)
        sheet.write(row, 1, total_tax_amount, total_val)
        row += 3

        # === PAYMENTS SECTION ===
        sheet.write(row, 0, "Payment Method", header_pay)
        sheet.write(row, 1, "Amount Collected", header_pay)
        row += 1

        payments = {}
        total_payments_sum = 0.0
        for order in orders:
            for payment in order.payment_ids:
                name = payment.payment_method_id.name
                payments[name] = payments.get(name, 0.0) + payment.amount

        for name, total in payments.items():
            sheet.write(row, 0, name)
            sheet.write(row, 1, total, currency)
            total_payments_sum += total
            row += 1

        sheet.write(row, 0, "Total Payments Collected:", total_label)
        sheet.write(row, 1, total_payments_sum, total_val)
        row += 3

        # === EXECUTIVE SUMMARY SECTION ===
        sheet.merge_range(row, 0, row, 1, "FINAL EXECUTIVE SUMMARY", summary_title)
        row += 1

        sheet.write(row, 0, "1. Total Untaxed Revenue:", summary_label)
        sheet.write(row, 1, total_products_value, summary_val)
        row += 1

        sheet.write(row, 0, "2. Total Tax Amount:", summary_label)
        sheet.write(row, 1, total_tax_amount, summary_val)
        row += 1

        total_invoice_amount = sum(order.amount_total for order in orders)
        sheet.write(row, 0, "3. GRAND TOTAL (Invoice Amount):", summary_label)
        sheet.write(row, 1, total_invoice_amount, summary_val)
        row += 2

        sheet.write(row, 0, "Total Physical/Digital Payments Collected:", bold_text)
        sheet.write(row, 1, total_payments_sum, currency)
        row += 1

        rounding_difference = total_payments_sum - total_invoice_amount
        sheet.write(row, 0, "Cash Rounding Variance:", bold_text)

        var_format = red_currency if rounding_difference < 0 else currency
        sheet.write(row, 1, rounding_difference, var_format)
        row += 1

        audit_note = "* AUDIT NOTE: 'Grand Total' is the mathematical system total. 'Payments Collected' is the actual cash/digital money received. A minor variance (paisas) represents standard cash rounding at the register. A large variance requires manager investigation."
        sheet.merge_range(row, 0, row + 2, 4, audit_note, note_format)

        workbook.close()
        output.seek(0)
        xlsx_data = base64.b64encode(output.read())
        output.close()

        attachment = self.env['ir.attachment'].create({
            'name': 'pos_sales_audit_report.xlsx',
            'type': 'binary',
            'datas': xlsx_data,
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'self',
        }
