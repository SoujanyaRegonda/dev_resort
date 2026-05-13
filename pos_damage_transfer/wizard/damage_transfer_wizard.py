from odoo import models, fields, api
from odoo.exceptions import UserError
import io
import base64

try:
    import xlsxwriter
except ImportError:
    xlsxwriter = None


class DamageTransferReportWizard(models.TransientModel):
    _name = 'damage.transfer.report.wizard'
    _description = 'Damage Transfer Excel Report Wizard'

    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")

    # Replaced Department with Point of Sale
    pos_config_id = fields.Many2one('pos.config', string="Point of Sale")

    excel_file = fields.Binary('Excel Report', readonly=True)
    file_name = fields.Char('File Name', readonly=True)

    def action_generate_excel(self):
        if not xlsxwriter:
            raise UserError(
                "The 'XlsxWriter' Python module is not installed. Please install it to generate Excel reports.")

        # 1. Build the Base Search Domain based on dates
        domain = []
        if self.start_date:
            domain.append(('date', '>=', self.start_date))
        if self.end_date:
            domain.append(('date', '<=', self.end_date))

        transfers = self.env['damage.transfer'].search(domain)

        # 2. Filter by selected Point of Sale
        if self.pos_config_id:
            filtered_transfers = self.env['damage.transfer']
            for transfer in transfers:
                has_matching_pos = False
                for invoice in transfer.invoice_ids:
                    # Find POS order linked to the invoice
                    pos_order = self.env['pos.order'].search([('account_move', '=', invoice.id)], limit=1)
                    # Check if the POS config matches the selected one
                    if pos_order and pos_order.session_id.config_id.id == self.pos_config_id.id:
                        has_matching_pos = True
                        break

                if has_matching_pos:
                    filtered_transfers |= transfer

            transfers = filtered_transfers

        # 3. Setup the Excel Workbook
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Damage Transfers')

        # Formatting
        header_format = workbook.add_format({'bold': True, 'bg_color': '#D3D3D3', 'border': 1})
        cell_format = workbook.add_format({'border': 1})

        # 4. Define the Headers (Added 'Remarks' as the last column)
        headers = [
            'Transfer Ref', 'Date', 'Status', 'Customer', 'Point of Sale',
            'Approver 1', 'Approver 2', 'Approver 3',
            'Invoice Ref', 'Receipt Status', 'POS Order Ref',
            'Product', 'Quantity', 'Unit Price', 'Subtotal', 'Remarks'
        ]

        for col_num, header in enumerate(headers):
            sheet.write(0, col_num, header, header_format)

        # 5. Populate the Data
        row_num = 1
        for transfer in transfers:
            t_state = dict(transfer._fields['state'].selection).get(transfer.state, '')
            t_date = str(transfer.date) if transfer.date else ''

            if not transfer.invoice_ids:
                sheet.write(row_num, 0, transfer.name, cell_format)
                sheet.write(row_num, 1, t_date, cell_format)
                sheet.write(row_num, 2, t_state, cell_format)
                sheet.write(row_num, 3, transfer.partner_id.name or '', cell_format)
                sheet.write(row_num, 4, '', cell_format)  # POS Name empty
                sheet.write(row_num, 5, transfer.approver_1_id.name or '', cell_format)
                sheet.write(row_num, 6, transfer.approver_2_id.name or '', cell_format)
                sheet.write(row_num, 7, transfer.approver_3_id.name or '', cell_format)
                for col in range(8, 16):  # Extended to 16 to clear the empty 'Remarks' column
                    sheet.write(row_num, col, '', cell_format)
                row_num += 1
                continue

            for invoice in transfer.invoice_ids:
                pos_order = self.env['pos.order'].search([('account_move', '=', invoice.id)], limit=1)

                # Fetch POS Details
                pos_ref = pos_order.name if pos_order else 'N/A'
                pos_name = pos_order.session_id.config_id.name if pos_order else 'N/A'

                # If user selected a POS filter, skip invoices inside this transfer that belong to a DIFFERENT POS
                if self.pos_config_id and pos_order.session_id.config_id.id != self.pos_config_id.id:
                    continue

                receipt_status = dict(invoice._fields['damage_receipt_status'].selection).get(
                    invoice.damage_receipt_status, '')

                product_lines = invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product')

                for line in product_lines:
                    sheet.write(row_num, 0, transfer.name, cell_format)
                    sheet.write(row_num, 1, t_date, cell_format)
                    sheet.write(row_num, 2, t_state, cell_format)
                    sheet.write(row_num, 3, transfer.partner_id.name or '', cell_format)

                    # Added POS Name to the report
                    sheet.write(row_num, 4, pos_name, cell_format)

                    sheet.write(row_num, 5, transfer.approver_1_id.name or '', cell_format)
                    sheet.write(row_num, 6, transfer.approver_2_id.name or '', cell_format)
                    sheet.write(row_num, 7, transfer.approver_3_id.name or '', cell_format)

                    sheet.write(row_num, 8, invoice.name, cell_format)
                    sheet.write(row_num, 9, receipt_status, cell_format)
                    sheet.write(row_num, 10, pos_ref, cell_format)

                    sheet.write(row_num, 11, line.product_id.display_name or line.name, cell_format)
                    sheet.write(row_num, 12, line.quantity, cell_format)
                    sheet.write(row_num, 13, line.price_unit, cell_format)
                    sheet.write(row_num, 14, line.price_subtotal, cell_format)

                    # Added Invoice Remarks to the last column (Column 15)
                    sheet.write(row_num, 15, invoice.damage_remarks or '', cell_format)

                    row_num += 1

        # 6. Save and Close the Workbook
        workbook.close()
        output.seek(0)
        excel_data = base64.b64encode(output.read())
        output.close()

        # 7. Save the file in the wizard and refresh the view
        self.write({
            'excel_file': excel_data,
            'file_name': 'Damage_Transfer_Report.xlsx'
        })

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'damage.transfer.report.wizard',
            'view_mode': 'form',
            'res_id': self.id,
            'target': 'new',
        }
