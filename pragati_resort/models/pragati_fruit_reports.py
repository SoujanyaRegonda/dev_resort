import io
from odoo import models, api, _
from odoo.http import request, route, Controller


class PragatiFruitReportPdf(models.AbstractModel):
    """Business logic engine for compiling the Fruit Distribution Landscape PDF report."""
    _name = 'report.pragati_resort.report_fruit_document'
    _description = 'Pragati Fruit Distribution PDF Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env['pragati.fruit.distribution'].browse(docids)
        company = docs[0].company_id if docs and docs[0].company_id else self.env.company
        return {
            'doc_ids': docids,
            'doc_model': 'pragati.fruit.distribution',
            'docs': docs,
            'company': company,
        }


class PragatiFruitExtension(models.Model):
    """Extends the core fruit model to provide native XLSX printing handles."""
    _inherit = 'pragati.fruit.distribution'

    def action_export_fruit_xlsx(self):
        """Generates a secure URL path to stream the formatted Excel grid."""
        self.ensure_one()
        ids_str = ','.join(map(str, self.ids))
        return {
            'type': 'ir.actions.act_url',
            'url': f'/pragati/fruit/xlsx_report?ids={ids_str}',
            'target': 'new',
        }


class PragatiFruitXlsxController(Controller):
    """Native Excel generation controller for Fruit Distributions."""

    @route('/pragati/fruit/xlsx_report', type='http', auth='user')
    def download_fruit_xlsx(self, ids, **kw):
        docids = [int(i) for i in ids.split(',') if i.isdigit()]
        distributions = request.env['pragati.fruit.distribution'].sudo().browse(docids)
        company = distributions[0].company_id if distributions and distributions[0].company_id else request.env.company

        output = io.BytesIO()
        import xlsxwriter
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Fruit Distribution')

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
        fmt_date = workbook.add_format(
            {'font_size': 10, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'border_color': border_color,
             'num_format': 'dd mmm yyyy'})
        fmt_date_alt = workbook.add_format(
            {'font_size': 10, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'border_color': border_color,
             'bg_color': grey_light, 'num_format': 'dd mmm yyyy'})
        fmt_num = workbook.add_format(
            {'font_size': 10, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'border_color': border_color})
        fmt_num_alt = workbook.add_format(
            {'font_size': 10, 'align': 'center', 'valign': 'vcenter', 'border': 1, 'border_color': border_color,
             'bg_color': grey_light})

        sheet.merge_range('A1:G1', f"{company.name.upper()} — FRUIT DISTRIBUTION LEDGER", fmt_title)
        sheet.set_row(0, 32)

        headers = ['Tracking Ref', 'Date', 'Owner Name', 'Unit ID', 'Fruit Details', 'Qty (Kg)', 'Status']
        col_widths = [16, 14, 25, 15, 30, 10, 18]

        for col_idx, (header, width) in enumerate(zip(headers, col_widths)):
            sheet.write(2, col_idx, header, fmt_header)
            sheet.set_column(col_idx, col_idx, width)
        sheet.set_row(2, 26)

        row_idx = 3
        for idx, d in enumerate(distributions):
            c_style = fmt_cell_alt if idx % 2 == 0 else fmt_cell
            date_style = fmt_date_alt if idx % 2 == 0 else fmt_date
            n_style = fmt_num_alt if idx % 2 == 0 else fmt_num

            sheet.write(row_idx, 0, d.name or '', c_style)
            sheet.write(row_idx, 1, d.distribution_date or '', date_style)
            sheet.write(row_idx, 2, d.partner_id.name or '', c_style)
            sheet.write(row_idx, 3, d.property_id.name or '', c_style)
            sheet.write(row_idx, 4, d.fruit_details or '', c_style)
            sheet.write_number(row_idx, 5, d.quantity_kg or 0.0, n_style)

            # Formatting the state output nicely
            state_dict = {'draft': 'PLANNED', 'ready': 'READY FOR PICKUP', 'distributed': 'COLLECTED'}
            sheet.write(row_idx, 6, state_dict.get(d.state, ''), c_style)

            sheet.set_row(row_idx, 22)
            row_idx += 1

        workbook.close()
        output.seek(0)

        response = request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', 'attachment; filename=Fruit_Distribution_Report.xlsx;')
            ]
        )
        output.close()
        return response