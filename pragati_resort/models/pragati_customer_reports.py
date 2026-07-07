# -*- coding: utf-8 -*-
import io
from odoo import models, api, fields, _
from odoo.http import request, route, Controller


class PragatiCustomerReportPdf(models.AbstractModel):
    """Business logic engine for compiling the custom Landscape PDF report."""
    _name = 'report.pragati_resort.report_customer_document'
    _description = 'Pragati Owner Landscape PDF Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['pragati.customer'].browse(docids)
        # Dynamic Multi-Company context detection fallback loop
        company = docs[0].company_id if docs and docs[0].company_id else self.env.company
        return {
            'doc_ids': docids,
            'doc_model': 'pragati.customer',
            'docs': docs,
            'company': company,
        }


class PragatiCustomerExtension(models.Model):
    """Extends the core customer registration model to provide native XLSX printing handles."""
    _inherit = 'pragati.customer'

    def action_export_customer_xlsx(self):
        """Generates a secure, real-time URL path to stream the custom formatted Excel grid."""
        self.ensure_one()
        ids_str = ','.join(map(str, self.ids))
        return {
            'type': 'ir.actions.act_url',
            'url': f'/pragati/customer/xlsx_report?ids={ids_str}',
            'target': 'new',
        }


class PragatiCustomerXlsxController(Controller):
    """Native high-speed Excel generation controller utilizing built-in core rendering."""

    @route('/pragati/customer/xlsx_report', type='http', auth='user')
    def download_customer_xlsx(self, ids, **kw):
        docids = [int(i) for i in ids.split(',') if i.isdigit()]
        customers = request.env['pragati.customer'].sudo().browse(docids)
        company = customers[0].company_id if customers and customers[0].company_id else request.env.company

        # Initialize the output buffer stream
        output = io.BytesIO()

        # Open an in-memory workbook workbook
        import xlsxwriter
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Owner Database')

        # Enforce professional Landscape layout configuration
        sheet.set_landscape()
        sheet.hide_gridlines(2)

        # Theme matching your executive dashboard
        navy = '#0f172a'
        grey_light = '#f8fafc'
        border_color = '#cbd5e1'

        # Structural Typography & Component Formatting styles
        fmt_title = workbook.add_format(
            {'bold': True, 'font_size': 14, 'font_color': '#ffffff', 'bg_color': navy, 'align': 'center',
             'valign': 'vcenter'})
        fmt_header = workbook.add_format(
            {'bold': True, 'font_size': 10, 'font_color': '#ffffff', 'bg_color': navy, 'align': 'center',
             'valign': 'vcenter', 'border': 1, 'border_color': border_color})
        fmt_cell = workbook.add_format(
            {'font_size': 10, 'align': 'left', 'valign': 'vcenter', 'border': 1, 'border_color': border_color})
        fmt_cell_alt = workbook.add_format(
            {'font_size': 10, 'align': 'left', 'valign': 'vcenter', 'border': 1, 'border_color': border_color,
             'bg_color': grey_light})

        # Write Corporate Header Block
        sheet.merge_range('A1:E1', f"{company.name.upper()} — OWNER MASTER SHEET", fmt_title)
        sheet.set_row(0, 32)

        # Construct explicit columns matrix
        headers = ['Owner Name', 'Mobile Number', 'Email ID', 'Passbook Number', 'Workflow Status']
        col_widths = [30, 20, 35, 25, 20]

        for col_idx, (header, width) in enumerate(zip(headers, col_widths)):
            sheet.write(2, col_idx, header, fmt_header)
            sheet.set_column(col_idx, col_idx, width)
        sheet.set_row(2, 26)

        # Stream individual dynamic records into table row items
        row_idx = 3
        for idx, c in enumerate(customers):
            current_style = fmt_cell_alt if idx % 2 == 0 else fmt_cell
            sheet.write(row_idx, 0, c.name or '', current_style)
            sheet.write(row_idx, 1, c.mobile or '', current_style)
            sheet.write(row_idx, 2, c.email or '', current_style)
            sheet.write(row_idx, 3, c.passbook_number or '', current_style)

            # Update state mapping check
            status_text = 'SUBMITTED' if c.state == 'submit' else 'DRAFT'
            sheet.write(row_idx, 4, status_text, current_style)

            sheet.set_row(row_idx, 22)
            row_idx += 1

        workbook.close()
        output.seek(0)

        # Create standard file streaming HTTP response wrapper
        response = request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename=Owner_Master_Report.xlsx;')
            ]
        )
        output.close()
        return response