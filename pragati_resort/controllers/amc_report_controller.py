import io
from odoo import http, fields
from odoo.http import request

try:
    import xlsxwriter
except ImportError:  # pragma: no cover
    xlsxwriter = None


class PragatiAmcDueReportController(http.Controller):

    @http.route('/pragati/amc/due/export/xlsx', type='http', auth='user')
    def export_dues_xlsx(self, ids=None, **kw):
        if xlsxwriter is None:
            return request.make_response(
                "Excel export is unavailable: the 'xlsxwriter' Python package isn't installed on the server. "
                "Install it with: pip install xlsxwriter",
                headers=[('Content-Type', 'text/plain')],
                status=500,
            )

        domain = []
        if ids:
            id_list = [int(i) for i in ids.split(',') if i]
            if id_list:
                domain = [('id', 'in', id_list)]

        dues = request.env['pragati.amc.due'].sudo().search(domain, order='due_date desc')
        state_labels = dict(dues._fields['state'].selection)
        type_labels = dict(dues._fields['property_type'].selection)
        period_labels = dict(dues._fields['period_type'].selection)

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('AMC Dues')

        title_fmt = workbook.add_format({'bold': True, 'font_size': 16, 'font_color': '#234D3D'})
        subtitle_fmt = workbook.add_format({'italic': True, 'font_color': '#8A8171', 'font_size': 9})
        header_fmt = workbook.add_format({
            'bold': True, 'bg_color': '#234D3D', 'font_color': '#FFFFFF',
            'border': 1, 'align': 'center', 'valign': 'vcenter', 'text_wrap': True,
        })
        money_fmt = workbook.add_format({'num_format': '#,##0.00', 'border': 1})
        text_fmt = workbook.add_format({'border': 1})
        total_label_fmt = workbook.add_format({'bold': True, 'border': 1, 'bg_color': '#F5F3EC'})
        total_money_fmt = workbook.add_format({'bold': True, 'num_format': '#,##0.00', 'border': 1, 'bg_color': '#F5F3EC'})

        sheet.merge_range('A1:L1', 'Pragati Resort - AMC Dues Report', title_fmt)
        sheet.merge_range('A2:L2', f"Generated on {fields.Date.context_today(request.env.user)} "
                                    f"({len(dues)} record(s))", subtitle_fmt)

        headers = ['Due Reference', 'Customer', 'Property Unit', 'Property Type', 'Billing Period',
                   'Due Date', 'Base Amount', 'GST', 'Total (Inc. Tax)', 'Amount Paid',
                   'Remaining Due', 'Status']
        header_row = 3
        for col, h in enumerate(headers):
            sheet.write(header_row, col, h, header_fmt)

        row = header_row + 1
        first_data_row = row
        for due in dues:
            sheet.write(row, 0, due.name or '', text_fmt)
            sheet.write(row, 1, due.partner_id.name or '', text_fmt)
            sheet.write(row, 2, due.property_id.name or '', text_fmt)
            sheet.write(row, 3, type_labels.get(due.property_type, ''), text_fmt)
            sheet.write(row, 4, period_labels.get(due.period_type, ''), text_fmt)
            sheet.write(row, 5, due.due_date.strftime('%d-%m-%Y') if due.due_date else '', text_fmt)
            sheet.write(row, 6, due.amount_untaxed, money_fmt)
            sheet.write(row, 7, due.amount_tax, money_fmt)
            sheet.write(row, 8, due.amount_total, money_fmt)
            sheet.write(row, 9, due.amount_paid, money_fmt)
            sheet.write(row, 10, due.amount_residual, money_fmt)
            sheet.write(row, 11, state_labels.get(due.state, due.state or ''), text_fmt)
            row += 1
        last_data_row = row - 1

        sheet.write(row, 5, 'TOTAL', total_label_fmt)
        for col in (6, 7, 8, 9, 10):
            col_letter = chr(ord('A') + col)
            if last_data_row >= first_data_row:
                sheet.write_formula(
                    row, col,
                    f'=SUM({col_letter}{first_data_row + 1}:{col_letter}{last_data_row + 1})',
                    total_money_fmt,
                )
            else:
                sheet.write(row, col, 0, total_money_fmt)

        widths = [16, 22, 16, 12, 14, 12, 13, 11, 15, 13, 14, 14]
        for col, width in enumerate(widths):
            sheet.set_column(col, col, width)
        sheet.freeze_panes(header_row + 1, 0)

        workbook.close()
        output.seek(0)

        headers_out = [
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', 'attachment; filename="AMC_Dues_Report.xlsx"'),
        ]
        return request.make_response(output.read(), headers=headers_out)