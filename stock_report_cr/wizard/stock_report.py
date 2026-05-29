# Part of Odoo Module Developed by CandidRoot Solutions Pvt. Ltd.
# See LICENSE file for full copyright and licensing details.
from odoo import fields, models, api, _
from odoo.exceptions import UserError
import io, base64
import logging
from datetime import datetime, timedelta, time
from dateutil.relativedelta import relativedelta

_logger = logging.getLogger(__name__)

from odoo.tools.misc import xlsxwriter


class ReportWizard(models.TransientModel):
    _name = "stock.reports"
    _description = "stock report"

    date_range = fields.Selection([
        ('today', 'Today'),
        ('yesterday', 'Yesterday'),
        ('this_week', 'This Week'),
        ('last_week', 'Last Week'),
        ('this_month', 'This Month'),
        ('last_month', 'Last Month'),
        ('custom', 'Custom')
    ], string='Date Filter', default='today', required=True)

    start_date = fields.Date('Start date', required=True, default=fields.Date.context_today)
    end_date = fields.Date('End date', required=True, default=fields.Date.context_today)

    location_ids = fields.Many2many('stock.location', string='Locations')

    company_id = fields.Many2one('res.company', string='Company', required=True,
                                 default=lambda self: self.env['res.company']._company_default_get('stock.reports'))
    filterby = fields.Selection([('no_filtred', ' No Filterd'), ('product', 'Product')],
                                'Filter by',
                                default='no_filtred')
    products = fields.Many2many('product.product', 'products')
    group_by_category = fields.Boolean('Group By Category')

    include_sale_price = fields.Boolean('Include Sale Price', default=True)
    include_cost_price = fields.Boolean('Include Cost Price', default=False)

    xls_file = fields.Binary(string="XLS file")
    xls_filename = fields.Char()

    @api.onchange('date_range')
    def _onchange_date_range(self):
        today = fields.Date.context_today(self)
        if self.date_range == 'today':
            self.start_date = today
            self.end_date = today
        elif self.date_range == 'yesterday':
            self.start_date = today - timedelta(days=1)
            self.end_date = today - timedelta(days=1)
        elif self.date_range == 'this_week':
            self.start_date = today - timedelta(days=today.weekday())
            self.end_date = self.start_date + timedelta(days=6)
        elif self.date_range == 'last_week':
            self.start_date = today - timedelta(days=today.weekday() + 7)
            self.end_date = self.start_date + timedelta(days=6)
        elif self.date_range == 'this_month':
            self.start_date = today.replace(day=1)
            self.end_date = (today + relativedelta(months=1, day=1)) - timedelta(days=1)
        elif self.date_range == 'last_month':
            self.start_date = today - relativedelta(months=1, day=1)
            self.end_date = today.replace(day=1) - timedelta(days=1)

    def _compute_initial_stock(self, product_ids, location_ids, start_date):
        initial_stock_dict = {}
        domain = [('date', '<', start_date), ('state', '=', 'done')]
        if product_ids:
            domain.append(('product_id', 'in', product_ids))

        if location_ids:
            domain_in = domain + [('location_dest_id', 'in', location_ids.ids)]
            domain_out = domain + [('location_id', 'in', location_ids.ids)]
        else:
            domain_in = domain + [('location_dest_id.usage', '=', 'internal')]
            domain_out = domain + [('location_id.usage', '=', 'internal')]

        # 1. Fix Incoming Moves
        incoming_moves = self.env['stock.move.line']._read_group(
            domain_in,
            ['product_id', 'location_dest_id'],
            ['quantity:sum']
        )

        for product, location_dest, qty_sum in incoming_moves:
            key = (location_dest.id, product.id)
            initial_stock_dict[key] = initial_stock_dict.get(key, 0) + qty_sum

        # 2. Fix Outgoing Moves
        outgoing_moves = self.env['stock.move.line']._read_group(
            domain_out,
            ['product_id', 'location_id'],
            ['quantity:sum']
        )

        for product, location, qty_sum in outgoing_moves:
            key = (location.id, product.id)
            initial_stock_dict[key] = initial_stock_dict.get(key, 0) - qty_sum

        return initial_stock_dict

    def _get_report_data(self, start_dt, end_dt):
        domain_prod = [('product_id', 'in', self.products.ids)] if self.products else []
        initial_stock_dict = self._compute_initial_stock(self.products.ids if self.products else [], self.location_ids,
                                                         start_dt)

        domain_in = [('date', '>=', start_dt), ('date', '<=', end_dt), ('state', '=', 'done')] + domain_prod
        domain_out = list(domain_in)

        if self.location_ids:
            domain_in.append(('location_dest_id', 'in', self.location_ids.ids))
            domain_out.append(('location_id', 'in', self.location_ids.ids))
        else:
            domain_in.append(('location_dest_id.usage', '=', 'internal'))
            domain_out.append(('location_id.usage', '=', 'internal'))

        # --- Odoo 18 Fix: Incoming Dictionary ---
        incoming_moves = self.env['stock.move.line']._read_group(
            domain_in,
            ['location_dest_id', 'product_id'],
            ['quantity:sum']
        )
        incoming_dict = {}
        for location_dest, product, qty_sum in incoming_moves:
            key = (location_dest.id, product.id)
            incoming_dict[key] = incoming_dict.get(key, 0) + qty_sum

        # --- Odoo 18 Fix: Outgoing Dictionary ---
        outgoing_moves = self.env['stock.move.line']._read_group(
            domain_out,
            ['location_id', 'product_id'],
            ['quantity:sum']
        )
        outgoing_dict = {}
        for location, product, qty_sum in outgoing_moves:
            key = (location.id, product.id)
            outgoing_dict[key] = outgoing_dict.get(key, 0) + qty_sum

        all_keys = set(initial_stock_dict.keys()) | set(incoming_dict.keys()) | set(outgoing_dict.keys())

        loc_ids = list(set([k[0] for k in all_keys]))
        prod_ids = list(set([k[1] for k in all_keys]))

        locations_obj = self.env['stock.location'].browse(loc_ids)
        products_obj = self.env['product.product'].browse(prod_ids).with_company(self.company_id)

        loc_dict = {l.id: l.name for l in locations_obj}
        prod_dict = {p.id: p for p in products_obj}

        # --- NATIVE ODOO STOCK VALUATION MATCHING LOGIC ---
        # 1. Fetch exact total value natively to match the "Stock Valuation" screen.
        val_domain = [
            ('create_date', '<=', end_dt),
            ('company_id', '=', self.company_id.id)
        ]
        if self.products:
            val_domain.append(('product_id', 'in', self.products.ids))

        # --- Odoo 18 Fix: Valuation Layer Dictionary ---
        valuation_data = self.env['stock.valuation.layer']._read_group(
            val_domain,
            ['product_id'],
            ['value:sum']
        )
        valuation_lookup = {product.id: value_sum or 0.0 for product, value_sum in valuation_data}

        # 2. Pre-calculate values to absolutely eliminate penny rounding errors.
        product_net_balances = {}
        locations_count = {}

        for loc_id, prod_id in all_keys:
            product = prod_dict[prod_id]

            # CRITICAL FIX 1: Exclude 'consumables' from financial calculation like Odoo does
            if product.type != 'product':
                continue

            initial = initial_stock_dict.get((loc_id, prod_id), 0)
            in_qty = incoming_dict.get((loc_id, prod_id), 0)
            out_qty = outgoing_dict.get((loc_id, prod_id), 0)
            balance = initial + in_qty - out_qty

            product_net_balances[prod_id] = product_net_balances.get(prod_id, 0.0) + balance
            if balance != 0:
                locations_count[prod_id] = locations_count.get(prod_id, 0) + 1

        locations_processed = {}
        distributed_val_tracker = {}

        record_list = []
        for loc_id, prod_id in all_keys:
            initial = initial_stock_dict.get((loc_id, prod_id), 0)
            in_qty = incoming_dict.get((loc_id, prod_id), 0)
            out_qty = outgoing_dict.get((loc_id, prod_id), 0)
            balance = initial + in_qty - out_qty

            if initial == 0 and in_qty == 0 and out_qty == 0 and balance == 0:
                continue

            product = prod_dict[prod_id]
            sale_price = round(float(product.list_price or 0.0), 2)

            loc_cost_value = 0.0
            cost_price = 0.0

            if product.type == 'product':
                total_val = valuation_lookup.get(prod_id, 0.0)
                total_bal = product_net_balances.get(prod_id, 0.0)

                if total_bal != 0 and balance != 0:
                    locations_processed[prod_id] = locations_processed.get(prod_id, 0) + 1

                    # CRITICAL FIX 2: Exact remainder algorithm for penny rounding elimination
                    if locations_processed[prod_id] == locations_count[prod_id]:
                        # The very last location gets the exact remainder to force perfect match
                        already_dist = distributed_val_tracker.get(prod_id, 0.0)
                        loc_cost_value = total_val - already_dist
                        cost_price = total_val / total_bal
                    else:
                        loc_cost_value = round((total_val / total_bal) * balance, 2)
                        cost_price = total_val / total_bal
                        distributed_val_tracker[prod_id] = distributed_val_tracker.get(prod_id, 0.0) + loc_cost_value
                elif total_bal == 0 and balance == 0:
                    cost_price = product.standard_price
            else:
                # Consumables keep physical qty but get 0.00 financial cost to match Odoo Native
                cost_price = 0.0
                loc_cost_value = 0.0

            record_list.append({
                'location_name': loc_dict[loc_id],
                'product': product.name,
                'default_code': product.default_code or '',
                'uom': product.uom_id.name,
                'hsn': product.product_tmpl_id.l10n_in_hsn_code or '',
                'initial_stock': initial,
                'in': in_qty,
                'out': out_qty,
                'balance': balance,
                'sale_price': sale_price,
                'sale_value': round(sale_price * balance, 2),
                'cost_price': round(cost_price, 2),
                'cost_value': round(loc_cost_value, 2),
                'rec_set': product,
            })

        return sorted(record_list, key=lambda k: (k['location_name'], k['product']))

    def _calculate_totals(self, record_list):
        return {
            'initial_stock': sum(rec.get('initial_stock', 0) for rec in record_list),
            'in': sum(rec.get('in', 0) for rec in record_list),
            'out': sum(rec.get('out', 0) for rec in record_list),
            'balance': sum(rec.get('balance', 0) for rec in record_list),
            'sale_value': sum(rec.get('sale_value', 0) for rec in record_list),
            'cost_value': sum(rec.get('cost_value', 0) for rec in record_list),
        }

    def _calculate_category_totals(self, category_dict):
        category_totals = {}
        for category_name, records in category_dict.items():
            category_totals[category_name] = self._calculate_totals(records)
        return category_totals

    def _prepare_grouped_data(self, record_list):
        locations_data = {}
        location_totals = {}
        category_totals_by_loc = {}

        for loc_name in set(r['location_name'] for r in record_list):
            loc_recs = [r for r in record_list if r['location_name'] == loc_name]
            location_totals[loc_name] = self._calculate_totals(loc_recs)

            if self.group_by_category:
                cat_dict = {}
                for r in loc_recs:
                    cat_name = r['rec_set'].categ_id.name
                    cat_dict.setdefault(cat_name, []).append(r)
                locations_data[loc_name] = cat_dict
                category_totals_by_loc[loc_name] = self._calculate_category_totals(cat_dict)
            else:
                locations_data[loc_name] = loc_recs

        return locations_data, location_totals, category_totals_by_loc

    def button_export_pdf(self):
        if not self.start_date or not self.end_date:
            raise UserError(_("Please select both a Start Date and an End Date."))

        start_dt = datetime.combine(self.start_date, time.min)
        end_dt = datetime.combine(self.end_date, time.max)

        record_list = self._get_report_data(start_dt, end_dt)
        grand_totals = self._calculate_totals(record_list)
        locations_data, location_totals, category_totals_by_loc = self._prepare_grouped_data(record_list)

        locations_str = ', '.join(self.location_ids.mapped('name')) if self.location_ids else "All Locations"

        # --- PREPARE CONSOLIDATED DATA (Mirroring Excel) ---
        consolidated_dict = {}
        for rec in record_list:
            prod_key = rec['rec_set'].id
            if prod_key not in consolidated_dict:
                consolidated_dict[prod_key] = {
                    'default_code': rec['default_code'],
                    'product': rec['product'],
                    'uom': rec['uom'],
                    'hsn': rec['hsn'],
                    'initial_stock': 0,
                    'in': 0,
                    'out': 0,
                    'balance': 0,
                    'sale_price': rec['sale_price'],
                    'cost_price': rec['cost_price'],
                    'sale_value': 0,
                    'cost_value': 0,
                    'rec_set': rec['rec_set']
                }
            consolidated_dict[prod_key]['initial_stock'] += rec['initial_stock']
            consolidated_dict[prod_key]['in'] += rec['in']
            consolidated_dict[prod_key]['out'] += rec['out']
            consolidated_dict[prod_key]['balance'] += rec['balance']
            consolidated_dict[prod_key]['sale_value'] += rec['sale_value']  # Added missing sale_value
            consolidated_dict[prod_key]['cost_value'] += rec['cost_value']

        consolidated_list = sorted(list(consolidated_dict.values()), key=lambda k: k['product'])

        consolidated_by_cat = {}
        category_totals_cons = {}
        if self.group_by_category:
            for rec in consolidated_list:
                cat_name = rec['rec_set'].categ_id.name
                consolidated_by_cat.setdefault(cat_name, []).append(rec)
            # Use existing helper to calculate totals dynamically
            category_totals_cons = self._calculate_category_totals(consolidated_by_cat)

        data = {
            'report_start_date': self.start_date,
            'report_end_date': self.end_date,
            'report_company_id': self.company_id.name,
            'report_location': locations_str,
            'total_initial_stock': grand_totals['initial_stock'],
            'total_in': grand_totals['in'],
            'total_out': grand_totals['out'],
            'total_balance': grand_totals['balance'],
            'total_sale_value': grand_totals['sale_value'],
            'total_cost_value': grand_totals['cost_value'],
            'report_group_by_category': self.group_by_category,
            'locations_data': locations_data,
            'location_totals': location_totals,
            'category_totals_by_loc': category_totals_by_loc,
            'consolidated_list': consolidated_list,  # <-- NEW
            'consolidated_by_cat': consolidated_by_cat,  # <-- NEW
            'category_totals_cons': category_totals_cons,  # <-- NEW
            'include_sale_price': self.include_sale_price,
            'include_cost_price': self.include_cost_price,
        }

        return self.env.ref('stock_report_cr.action_report_stock_report').report_action(self, data=data)


    def button_export_xlsx(self):
        if not self.start_date or not self.end_date:
            raise UserError(_("Please select both a Start Date and an End Date."))

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})

        start_dt = datetime.combine(self.start_date, time.min)
        end_dt = datetime.combine(self.end_date, time.max)

        record_list = self._get_report_data(start_dt, end_dt)
        grand_totals = self._calculate_totals(record_list)
        locations_data, location_totals, category_totals_by_loc = self._prepare_grouped_data(record_list)

        # Formatting Styles for Data Sheets
        header_style = workbook.add_format({'bold': True, 'align': 'left'})
        date_style = workbook.add_format({'align': 'left', 'num_format': 'dd-mm-yyyy'})
        cat_header_style = workbook.add_format({'bg_color': '#f1f5f9', 'bold': True, 'align': 'left'})
        subtotal_style = workbook.add_format({'bold': True, 'align': 'center', 'bg_color': '#f8fafc'})
        loc_total_style = workbook.add_format({'bold': True, 'align': 'center', 'bg_color': '#e2e8f0'})
        total_style = workbook.add_format(
            {'bold': True, 'align': 'center', 'bg_color': '#10b981', 'font_color': 'white'})
        head_style = workbook.add_format(
            {'align': 'center', 'bold': True, 'bg_color': '#1e3a8a', 'font_color': 'white'})
        data_font_style = workbook.add_format({'align': 'center'})
        data_left_style = workbook.add_format({'align': 'left'})

        # Additional Styles for Summary Dashboard
        summary_head_style = workbook.add_format(
            {'align': 'center', 'bold': True, 'bg_color': '#1e3a8a', 'font_color': 'white', 'border': 1})
        summary_data_left = workbook.add_format({'align': 'left', 'border': 1})
        summary_data_center = workbook.add_format({'align': 'center', 'border': 1})
        summary_total_style = workbook.add_format(
            {'bold': True, 'align': 'center', 'bg_color': '#10b981', 'font_color': 'white', 'border': 1})

        locations_str = ', '.join(self.location_ids.mapped('name')) if self.location_ids else "All Locations"

        # --- DYNAMIC COLUMN CALCULATIONS ---
        # Individual Sheet Headers
        headers = ['Reference', 'Product Name', 'UoM', 'HSN', 'Initial stock', 'IN', 'OUT', 'Balance']
        max_col_idx = 7
        if self.include_sale_price:
            headers.extend(['Sale Price', 'Sale Value'])
            max_col_idx += 2
        if self.include_cost_price:
            headers.extend(['Cost Price', 'Cost Value'])
            max_col_idx += 2

        # Summary Sheet Headers
        # Summary Sheet Headers
        summary_headers = ['Location', 'Initial stock', 'IN', 'OUT', 'Balance']
        summary_max_col = 4
        if self.include_sale_price:
            summary_headers.append('Sale Value')
            summary_max_col += 1
        if self.include_cost_price:
            summary_headers.append('Cost Value')
            summary_max_col += 1

        def _write_line(sheet, row, line):
            sheet.write(row, 0, line.get('default_code'), data_font_style)
            sheet.write(row, 1, line.get('product'), data_left_style)
            sheet.write(row, 2, line.get('uom'), data_font_style)
            sheet.write(row, 3, line.get('hsn'), data_font_style)
            sheet.write(row, 4, line.get('initial_stock'), data_font_style)
            sheet.write(row, 5, line.get('in'), data_font_style)
            sheet.write(row, 6, line.get('out'), data_font_style)
            sheet.write(row, 7, line.get('balance'), data_font_style)
            col_idx = 8
            if self.include_sale_price:
                sheet.write(row, col_idx, line.get('sale_price'), data_font_style)
                sheet.write(row, col_idx + 1, line.get('sale_value'), data_font_style)
                col_idx += 2
            if self.include_cost_price:
                sheet.write(row, col_idx, line.get('cost_price'), data_font_style)
                sheet.write(row, col_idx + 1, line.get('cost_value'), data_font_style)

        # Set to keep track of unique sheet names
        used_sheet_names = set()

        # =========================================================================
        # --- 1. CREATE MAIN SUMMARY SHEET ---
        # =========================================================================
        summary_sheet = workbook.add_worksheet('Summary')
        summary_sheet.write(0, 0, 'Company:', header_style)
        summary_sheet.write(0, 1, self.company_id.name, date_style)
        summary_sheet.write(0, 3, 'Start Date:', header_style)
        summary_sheet.write(0, 4, str(self.start_date), date_style)

        summary_sheet.write(2, 0, 'Location Filter:', header_style)
        summary_sheet.write(2, 1, locations_str, date_style)
        summary_sheet.write(2, 3, 'End Date:', header_style)
        summary_sheet.write(2, 4, str(self.end_date), date_style)

        summary_sheet.set_column(0, 0, 35)
        summary_sheet.set_column(1, summary_max_col, 15)

        # Write Summary Table Headers dynamically
        sum_row = 5
        for col_num, header in enumerate(summary_headers):
            summary_sheet.write(sum_row, col_num, header, summary_head_style)

        sum_row += 1

        # Write individual location totals dynamically
        for loc_name, totals in location_totals.items():
            summary_sheet.write(sum_row, 0, loc_name, summary_data_left)
            summary_sheet.write(sum_row, 1, totals.get('initial_stock', 0), summary_data_center)
            summary_sheet.write(sum_row, 2, totals.get('in', 0), summary_data_center)
            summary_sheet.write(sum_row, 3, totals.get('out', 0), summary_data_center)
            summary_sheet.write(sum_row, 4, totals.get('balance', 0), summary_data_center)
            c_idx = 5
            if self.include_sale_price:
                summary_sheet.write(sum_row, c_idx, totals.get('sale_value', 0), summary_data_center)
                c_idx += 1
            if self.include_cost_price:
                summary_sheet.write(sum_row, c_idx, totals.get('cost_value', 0), summary_data_center)
            sum_row += 1

        # Write Final Grand Total Row dynamically
        summary_sheet.write(sum_row, 0, 'GRAND TOTAL:', summary_total_style)
        summary_sheet.write(sum_row, 1, grand_totals['initial_stock'], summary_total_style)
        summary_sheet.write(sum_row, 2, grand_totals['in'], summary_total_style)
        summary_sheet.write(sum_row, 3, grand_totals['out'], summary_total_style)
        summary_sheet.write(sum_row, 4, grand_totals['balance'], summary_total_style)
        c_idx = 5
        if self.include_sale_price:
            summary_sheet.write(sum_row, c_idx, grand_totals['sale_value'], summary_total_style)
            c_idx += 1
        if self.include_cost_price:
            summary_sheet.write(sum_row, c_idx, grand_totals['cost_value'], summary_total_style)

        # Freeze panes so header is always visible on summary
        summary_sheet.freeze_panes(6, 0)
        used_sheet_names.add('Summary')

        # =========================================================================
        # --- 2. CREATE CONSOLIDATED SHEET (ALL PRODUCTS) ---
        # =========================================================================

        # Aggregate data by product
        consolidated_dict = {}
        for rec in record_list:
            prod_key = rec['rec_set'].id
            if prod_key not in consolidated_dict:
                consolidated_dict[prod_key] = {
                    'default_code': rec['default_code'],
                    'product': rec['product'],
                    'uom': rec['uom'],
                    'hsn': rec['hsn'],
                    'initial_stock': 0,
                    'in': 0,
                    'out': 0,
                    'balance': 0,
                    'sale_price': rec['sale_price'],
                    'cost_price': rec['cost_price'],
                    'sale_value': 0,
                    'cost_value': 0,
                    'rec_set': rec['rec_set']
                }
            consolidated_dict[prod_key]['initial_stock'] += rec['initial_stock']
            consolidated_dict[prod_key]['in'] += rec['in']
            consolidated_dict[prod_key]['out'] += rec['out']
            consolidated_dict[prod_key]['balance'] += rec['balance']
            consolidated_dict[prod_key]['cost_value'] += rec['cost_value']

        consolidated_list = sorted(list(consolidated_dict.values()), key=lambda k: k['product'])

        # Setup the Sheet
        cons_sheet = workbook.add_worksheet('Consolidated')
        used_sheet_names.add('Consolidated')

        cons_sheet.write(0, 0, 'Company:', header_style)
        cons_sheet.write(0, 1, self.company_id.name, date_style)
        cons_sheet.write(0, 3, 'Start Date:', header_style)
        cons_sheet.write(0, 4, str(self.start_date), date_style)

        cons_sheet.write(2, 0, 'Location Filter:', header_style)
        cons_sheet.write(2, 1, locations_str, date_style)
        cons_sheet.write(2, 3, 'End Date:', header_style)
        cons_sheet.write(2, 4, str(self.end_date), date_style)

        cons_sheet.set_column(0, 0, 15)
        cons_sheet.set_column(1, 1, 38)
        cons_sheet.set_column(2, 3, 10)
        cons_sheet.set_column(4, max_col_idx, 13)

        row = 5
        for col_num, header in enumerate(headers):
            cons_sheet.write(row, col_num, header, head_style)
        cons_sheet.freeze_panes(6, 0)

        row = 6

        # Write Consolidated Records
        if self.group_by_category:
            consolidated_by_cat = {}
            for rec in consolidated_list:
                cat_name = rec['rec_set'].categ_id.name
                consolidated_by_cat.setdefault(cat_name, []).append(rec)

            for cat_name, recs in consolidated_by_cat.items():
                cons_sheet.merge_range(row, 0, row, max_col_idx, f"  Category: {cat_name}", cat_header_style)
                row += 1
                for line in recs:
                    _write_line(cons_sheet, row, line)
                    row += 1

                cat_totals = self._calculate_totals(recs)
                cons_sheet.write(row, 0, 'Category Subtotal:', subtotal_style)
                for i in range(1, 4): cons_sheet.write(row, i, '', subtotal_style)
                cons_sheet.write(row, 4, cat_totals['initial_stock'], subtotal_style)
                cons_sheet.write(row, 5, cat_totals['in'], subtotal_style)
                cons_sheet.write(row, 6, cat_totals['out'], subtotal_style)
                cons_sheet.write(row, 7, cat_totals['balance'], subtotal_style)
                c_idx = 8
                if self.include_sale_price:
                    cons_sheet.write(row, c_idx, '', subtotal_style)
                    cons_sheet.write(row, c_idx + 1, cat_totals['sale_value'], subtotal_style)
                    c_idx += 2
                if self.include_cost_price:
                    cons_sheet.write(row, c_idx, '', subtotal_style)
                    cons_sheet.write(row, c_idx + 1, cat_totals['cost_value'], subtotal_style)
                row += 1
        else:
            for line in consolidated_list:
                _write_line(cons_sheet, row, line)
                row += 1

        # Global Grand Total for Consolidated Sheet
        cons_sheet.write(row, 0, 'GRAND TOTAL:', total_style)
        for i in range(1, 4): cons_sheet.write(row, i, '', total_style)
        cons_sheet.write(row, 4, grand_totals['initial_stock'], total_style)
        cons_sheet.write(row, 5, grand_totals['in'], total_style)
        cons_sheet.write(row, 6, grand_totals['out'], total_style)
        cons_sheet.write(row, 7, grand_totals['balance'], total_style)
        c_idx = 8
        if self.include_sale_price:
            cons_sheet.write(row, c_idx, '', total_style)
            cons_sheet.write(row, c_idx + 1, grand_totals['sale_value'], total_style)
            c_idx += 2
        if self.include_cost_price:
            cons_sheet.write(row, c_idx, '', total_style)
            cons_sheet.write(row, c_idx + 1, grand_totals['cost_value'], total_style)

        # =========================================================================
        # --- 3. CREATE INDIVIDUAL SHEETS FOR EACH LOCATION ---
        # =========================================================================
        for loc_name, loc_data in locations_data.items():

            # Sanitize and truncate sheet name per Excel rules
            safe_name = str(loc_name)
            for char in ['\\', '*', '?', ':', '/', '[', ']']:
                safe_name = safe_name.replace(char, '')
            safe_name = safe_name.strip()[:31]

            # Ensure unique sheet names if truncation causes duplicates
            original_safe_name = safe_name
            counter = 1
            while safe_name in used_sheet_names:
                suffix = f"_{counter}"
                safe_name = f"{original_safe_name[:31 - len(suffix)]}{suffix}"
                counter += 1
            used_sheet_names.add(safe_name)

            # Add worksheet
            sheet = workbook.add_worksheet(safe_name)

            # --- TOP INFORMATION FOR SPECIFIC SHEET ---
            sheet.write(0, 0, 'Company:', header_style)
            sheet.write(0, 1, self.company_id.name, date_style)
            sheet.write(0, 3, 'Start Date:', header_style)
            sheet.write(0, 4, str(self.start_date), date_style)

            sheet.write(2, 0, 'Location Filter:', header_style)
            sheet.write(2, 1, loc_name, date_style)
            sheet.write(2, 3, 'End Date:', header_style)
            sheet.write(2, 4, str(self.end_date), date_style)

            sheet.set_column(0, 0, 15)
            sheet.set_column(1, 1, 38)
            sheet.set_column(2, 3, 10)
            sheet.set_column(4, max_col_idx, 13)

            row = 5
            # --- TABLE HEADERS ---
            for col_num, header in enumerate(headers):
                sheet.write(row, col_num, header, head_style)
            sheet.freeze_panes(6, 0)

            row = 6

            if self.group_by_category:
                for cat_name, recs in loc_data.items():
                    # Write Category Header Row spanning dynamic width
                    sheet.merge_range(row, 0, row, max_col_idx, f"  Category: {cat_name}", cat_header_style)
                    row += 1
                    for line in recs:
                        _write_line(sheet, row, line)
                        row += 1

                    # Category Subtotal dynamically
                    sheet.write(row, 0, 'Category Subtotal:', subtotal_style)
                    for i in range(1, 4): sheet.write(row, i, '', subtotal_style)
                    sheet.write(row, 4, category_totals_by_loc[loc_name][cat_name]['initial_stock'], subtotal_style)
                    sheet.write(row, 5, category_totals_by_loc[loc_name][cat_name]['in'], subtotal_style)
                    sheet.write(row, 6, category_totals_by_loc[loc_name][cat_name]['out'], subtotal_style)
                    sheet.write(row, 7, category_totals_by_loc[loc_name][cat_name]['balance'], subtotal_style)
                    c_idx = 8
                    if self.include_sale_price:
                        sheet.write(row, c_idx, '', subtotal_style)
                        sheet.write(row, c_idx + 1, category_totals_by_loc[loc_name][cat_name]['sale_value'],
                                    subtotal_style)
                        c_idx += 2
                    if self.include_cost_price:
                        sheet.write(row, c_idx, '', subtotal_style)
                        sheet.write(row, c_idx + 1, category_totals_by_loc[loc_name][cat_name]['cost_value'],
                                    subtotal_style)
                    row += 1
            else:
                for line in loc_data:
                    _write_line(sheet, row, line)
                    row += 1

            # Location Total dynamically
            sheet.write(row, 0, 'Total', loc_total_style)
            for i in range(1, 4): sheet.write(row, i, '', loc_total_style)
            sheet.write(row, 4, location_totals[loc_name]['initial_stock'], loc_total_style)
            sheet.write(row, 5, location_totals[loc_name]['in'], loc_total_style)
            sheet.write(row, 6, location_totals[loc_name]['out'], loc_total_style)
            sheet.write(row, 7, location_totals[loc_name]['balance'], loc_total_style)
            c_idx = 8
            if self.include_sale_price:
                sheet.write(row, c_idx, '', loc_total_style)
                sheet.write(row, c_idx + 1, location_totals[loc_name]['sale_value'], loc_total_style)
                c_idx += 2
            if self.include_cost_price:
                sheet.write(row, c_idx, '', loc_total_style)
                sheet.write(row, c_idx + 1, location_totals[loc_name]['cost_value'], loc_total_style)

        workbook.close()
        xlsx_data = output.getvalue()
        self.xls_file = base64.encodebytes(xlsx_data)
        self.xls_filename = "Stock Excel Report.xlsx"

        return {
            'type': 'ir.actions.act_url',
            'name': 'Inventory Excel Report',
            'url': '/web/content/stock.reports/%s/xls_file/%s?download=true' % (self.id, 'Stock Excel Report.xlsx'),
        }
