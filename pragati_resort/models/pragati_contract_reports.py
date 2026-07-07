import io
from odoo import models, api, _
from odoo.http import request, route, Controller


class PragatiContractReportPdf(models.AbstractModel):
    """Business logic engine for compiling the AMC Contract Landscape PDF report."""
    _name = 'report.pragati_resort.report_contract_document'
    _description = 'Pragati AMC Contract PDF Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['pragati.property.sale'].browse(docids)
        # Dynamic Multi-Company context detection fallback loop
        company = docs[0].company_id if docs and docs[0].company_id else self.env.company
        return {
            'doc_ids': docids,
            'doc_model': 'pragati.property.sale',
            'docs': docs,
            'company': company,
        }


class PragatiContractExtension(models.Model):
    """Extends the core contract model to provide native XLSX printing handles."""
    _inherit = 'pragati.property.sale'

    def action_export_contract_xlsx(self):
        """Generates a secure URL path to stream the formatted Excel grid."""
        self.ensure_one()
        ids_str = ','.join(map(str, self.ids))
        return {
            'type': 'ir.actions.act_url',
            'url': f'/pragati/contract/xlsx_report?ids={ids_str}',
            'target': 'new',
        }


class PragatiContractXlsxController(Controller):
    """Native Excel generation controller for AMC Contracts."""

    @route('/pragati/contract/xlsx_report', type='http', auth='user')
    def download_contract_xlsx(self, ids, **kw):
        docids = [int(i) for i in ids.split(',') if i.isdigit()]
        contracts = request.env['pragati.property.sale'].sudo().browse(docids)
        company = contracts[0].company_id if contracts and contracts[0].company_id else request.env.company

        output = io.BytesIO()
        import xlsxwriter
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('AMC Contracts')

        # Enforce professional Landscape layout configuration
        sheet.set_landscape()
        sheet.hide_gridlines(2)

        navy = '#0f172a'
        grey_light = '#f8fafc'
        border_color = '#cbd5e1'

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
        fmt_money = workbook.add_format(
            {'font_size': 10, 'align': 'right', 'valign': 'vcenter', 'border': 1, 'border_color': border_color,
             'num_format': '#,##0.00'})
        fmt_money_alt = workbook.add_format(
            {'font_size': 10, 'align': 'right', 'valign': 'vcenter', 'border': 1, 'border_color': border_color,
             'bg_color': grey_light, 'num_format': '#,##0.00'})

        # Write Corporate Header Block
        sheet.merge_range('A1:G1', f"{company.name.upper()} — AMC CONTRACT MASTER SHEET", fmt_title)
        sheet.set_row(0, 32)

        headers = ['Contract Ref', 'Owner Name', 'Passbook No.', 'Venture', 'Unit ID', 'Unit Type',
                   'Maintenance Amount']
        col_widths = [16, 25, 20, 22, 14, 12, 22]

        for col_idx, (header, width) in enumerate(zip(headers, col_widths)):
            sheet.write(2, col_idx, header, fmt_header)
            sheet.set_column(col_idx, col_idx, width)
        sheet.set_row(2, 26)

        row_idx = 3
        for idx, c in enumerate(contracts):
            c_style = fmt_cell_alt if idx % 2 == 0 else fmt_cell
            m_style = fmt_money_alt if idx % 2 == 0 else fmt_money

            sheet.write(row_idx, 0, c.name or '', c_style)
            sheet.write(row_idx, 1, c.partner_id.name or '', c_style)

            # Safe access to passbook if available on owner, otherwise blank
            owner = request.env['pragati.customer'].sudo().search([('partner_id', '=', c.partner_id.id)], limit=1)
            sheet.write(row_idx, 2, owner.passbook_number if owner else '', c_style)

            sheet.write(row_idx, 3, c.venture_id.name or '', c_style)
            sheet.write(row_idx, 4, c.property_id.name or '', c_style)
            sheet.write(row_idx, 5, str(c.property_type).upper() if c.property_type else '', c_style)

            amount = c.plot_maintenance_amount if c.property_type == 'plot' else c.villa_maintenance_amount
            sheet.write_number(row_idx, 6, amount or 0.0, m_style)

            sheet.set_row(row_idx, 22)
            row_idx += 1

        workbook.close()
        output.seek(0)

        response = request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename=AMC_Contract_Report.xlsx;')
            ]
        )
        output.close()
        return response