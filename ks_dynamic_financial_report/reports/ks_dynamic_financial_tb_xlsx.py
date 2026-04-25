
from odoo import models, fields, api, _
from odoo.tools.misc import xlsxwriter
import datetime
import io


class KsDynamicFinancialXlsxTB(models.Model):
    _inherit = 'ks.dynamic.financial.base'

    def ks_get_xlsx_trial_balance(self, ks_df_informations):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        row_pos = 0

        move_lines, retained, subtotal = self.ks_process_trial_balance(ks_df_informations)
        ks_company_id = self.env['res.company'].sudo().browse(
            ks_df_informations.get('company_id')
        )

        sheet = workbook.add_worksheet('Trial Balance')

        # Hide default Excel gridlines and freeze panes
        sheet.hide_gridlines(2)
        sheet.freeze_panes(3, 2)

        # ================= ADJUSTED COLUMN WIDTHS =================
        sheet.set_column(0, 0, 15)  # Code
        sheet.set_column(1, 1, 45)  # Account Name
        sheet.set_column(2, 7, 20)  # Amount Columns
        sheet.set_column(8, 9, 20)  # Main Group & Account Type
        sheet.set_column(10, 11, 20)  # Sub Type (Merged across 10 & 11)

        # ================= PROFESSIONAL FORMATS =================
        color_primary = '#2d5b8c'
        color_secondary = '#e2e6eb'
        color_text_dark = '#1a3654'
        color_alt_row = '#f8f9fa'

        format_company = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter',
            'font_size': 16, 'font_color': color_primary, 'border': 0
        })

        format_title = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter',
            'font_size': 14, 'font_color': color_primary, 'border': 0
        })

        # Main Header Format
        format_header = workbook.add_format({
            'bold': True, 'align': 'center', 'valign': 'vcenter',
            'bg_color': color_primary, 'font_color': 'white',
            'border': 1, 'border_color': '#b5c4d3', 'text_wrap': True
        })

        # Base Data Row Formatting
        base_fmt = {'valign': 'vcenter', 'border': 1, 'border_color': '#ced4da', 'font_size': 11, 'text_wrap': True}
        acct_num_fmt = '#,##0.00'

        # Standard Row Formats
        fmt_left = workbook.add_format({**base_fmt, 'align': 'left'})
        fmt_center = workbook.add_format({**base_fmt, 'align': 'center', 'font_color': color_primary, 'bold': True})
        fmt_right = workbook.add_format({**base_fmt, 'align': 'right', 'num_format': acct_num_fmt})

        # Alternating (Zebra) Row Formats
        fmt_left_alt = workbook.add_format({**base_fmt, 'align': 'left', 'bg_color': color_alt_row})
        fmt_center_alt = workbook.add_format(
            {**base_fmt, 'align': 'center', 'font_color': color_primary, 'bold': True, 'bg_color': color_alt_row})
        fmt_right_alt = workbook.add_format(
            {**base_fmt, 'align': 'right', 'num_format': acct_num_fmt, 'bg_color': color_alt_row})

        # ================= TOTAL ROW FORMATS =================
        format_total_label = workbook.add_format({
            'bold': True, 'align': 'right', 'valign': 'vcenter',
            'bg_color': '#d1e3f8', 'font_color': '#000000',
            'border': 1, 'bottom': 6, 'border_color': '#2d5b8c'
        })
        format_total_amt = workbook.add_format({
            'bold': True, 'align': 'right', 'valign': 'vcenter',
            'bg_color': '#d1e3f8', 'font_color': '#000000',
            'border': 1, 'bottom': 6, 'border_color': '#2d5b8c',
            'num_format': acct_num_fmt
        })
        format_total_empty = workbook.add_format({
            'bg_color': '#d1e3f8', 'border': 1, 'bottom': 6, 'border_color': '#2d5b8c'
        })

        # ================= DATE RANGE LOGIC =================
        start_date = ks_df_informations['date']['ks_start_date']
        end_date = ks_df_informations['date']['ks_end_date']

        start_fmt = datetime.datetime.strptime(start_date, '%Y-%m-%d').strftime('%d/%m/%Y')
        end_fmt = datetime.datetime.strptime(end_date, '%Y-%m-%d').strftime('%d/%m/%Y')

        # For the title
        date_range_text = f"Period: {start_fmt} to {end_fmt}"

        # ================= WRITE TOP TITLES (Merged up to 11 now) =================
        sheet.set_row(row_pos, 25)
        sheet.merge_range(row_pos, 0, row_pos, 11, ks_company_id.name.upper(), format_company)
        row_pos += 1

        # Combine Trial Balance and Period onto one line with white background
        sheet.set_row(row_pos, 22)
        combined_title = f"TRIAL BALANCE ({date_range_text})"
        sheet.merge_range(row_pos, 0, row_pos, 11, combined_title, format_title)
        row_pos += 1

        # ================= SINGLE ROW MAIN HEADERS =================
        sheet.set_row(row_pos, 30)

        # Code & Account Name
        sheet.write(row_pos, 0, "Code", format_header)
        sheet.write(row_pos, 1, "Account Name", format_header)

        # Amounts (Dates removed from the middle Debit/Credit columns)
        sheet.write(row_pos, 2, "Debit ( OPB )", format_header)
        sheet.write(row_pos, 3, "Credit ( OPB )", format_header)

        sheet.write(row_pos, 4, "Debit", format_header)
        sheet.write(row_pos, 5, "Credit", format_header)

        sheet.write(row_pos, 6, "Debit ( Closing )", format_header)
        sheet.write(row_pos, 7, "Credit ( Closing )", format_header)

        # Groups (Sub Type merged across 10 and 11)
        sheet.write(row_pos, 8, "Main Group", format_header)
        sheet.write(row_pos, 9, "Account Type", format_header)
        sheet.merge_range(row_pos, 10, row_pos, 11, "Sub Type", format_header)

        row_pos += 1

        # ================= WRITE ACCOUNT LINES =================
        is_alt_row = False
        for account_code, line in move_lines.items():
            sheet.set_row(row_pos, 18)

            c_left = fmt_left_alt if is_alt_row else fmt_left
            c_center = fmt_center_alt if is_alt_row else fmt_center
            c_right = fmt_right_alt if is_alt_row else fmt_right

            # Code & Name
            sheet.write(row_pos, 0, line.get("code"), c_center)
            sheet.write(row_pos, 1, line.get("name"), c_left)

            # Amounts
            sheet.write(row_pos, 2, line.get("initial_debit", 0.0), c_right)
            sheet.write(row_pos, 3, line.get("initial_credit", 0.0), c_right)
            sheet.write(row_pos, 4, line.get("debit", 0.0), c_right)
            sheet.write(row_pos, 5, line.get("credit", 0.0), c_right)
            sheet.write(row_pos, 6, line.get("ending_debit", 0.0), c_right)
            sheet.write(row_pos, 7, line.get("ending_credit", 0.0), c_right)

            # Groups (Notice the merge_range for Sub Type)
            sheet.write(row_pos, 8, line.get("main_type") or "", c_left)
            sheet.write(row_pos, 9, line.get("account_type") or "", c_left)
            sheet.merge_range(row_pos, 10, row_pos, 11, line.get("sub_type") or "", c_left)

            row_pos += 1
            is_alt_row = not is_alt_row

            # ================= WRITE TOTAL ROW =================
        total_data = subtotal.get('SUBTOTAL', {})
        if total_data:
            sheet.set_row(row_pos, 22)
            # Label
            sheet.merge_range(row_pos, 0, row_pos, 1, "TOTAL", format_total_label)

            # Amounts
            sheet.write(row_pos, 2, total_data.get("initial_debit", 0.0), format_total_amt)
            sheet.write(row_pos, 3, total_data.get("initial_credit", 0.0), format_total_amt)
            sheet.write(row_pos, 4, total_data.get("debit", 0.0), format_total_amt)
            sheet.write(row_pos, 5, total_data.get("credit", 0.0), format_total_amt)
            sheet.write(row_pos, 6, total_data.get("ending_debit", 0.0), format_total_amt)
            sheet.write(row_pos, 7, total_data.get("ending_credit", 0.0), format_total_amt)

            # Empty filled cells for the group columns to keep the bottom border continuous
            sheet.write(row_pos, 8, "", format_total_empty)
            sheet.write(row_pos, 9, "", format_total_empty)
            sheet.merge_range(row_pos, 10, row_pos, 11, "", format_total_empty)

            row_pos += 1

        workbook.close()
        output.seek(0)
        generated_file = output.read()
        output.close()

        return generated_file
