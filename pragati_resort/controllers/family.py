from odoo import http, fields, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.addons.payment import utils as payment_utils
from odoo.exceptions import UserError
from werkzeug.urls import url_encode
import time
import calendar
from datetime import date

MONTH_NAMES = {
    1: 'January', 2: 'February', 3: 'March', 4: 'April',
    5: 'May', 6: 'June', 7: 'July', 8: 'August',
    9: 'September', 10: 'October', 11: 'November', 12: 'December',
}


class PragatiCustomerPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        partner = request.env.user.partner_id

        if 'due_count' in counters:
            values['due_count'] = request.env['pragati.amc.due'].sudo().search_count([
                ('partner_id', '=', partner.id),
                ('state', 'in', ['draft', 'pending', 'partial'])
            ])
        return values

    # =========================================================
    # DUES AND FINANCE ROUTES
    # =========================================================

    @http.route(['/my/dues'], type='http', auth="user", website=True)
    def portal_my_dues(self, year=None, month=None, tab=None, **kw):
        partner = request.env.user.partner_id
        base_domain = [('partner_id', '=', partner.id), ('state', '!=', 'draft')]

        # Years to offer in the dropdown: a full calendar range, not just the
        # years that happen to already have a due record. We go back to
        # whichever is earlier - the customer's oldest AMC due/contract, or a
        # 15-year floor - so long-standing owners always find their history,
        # and the list still makes sense for brand-new owners.
        all_dues = request.env['pragati.amc.due'].sudo().search(base_domain)
        current_year = fields.Date.context_today(partner).year

        contract_years = request.env['pragati.property.sale'].sudo().search(
            [('partner_id', '=', partner.id)]).mapped('create_date')
        earliest_years = [d.year for d in all_dues.mapped('due_date') if d]
        earliest_years += [d.year for d in contract_years if d]

        floor_year = min(earliest_years) if earliest_years else current_year
        floor_year = min(floor_year, current_year - 15)

        years = list(range(current_year + 1, floor_year - 1, -1))

        # Months are always the full 1-12 calendar - the user can pick any
        # month for any year, whether or not a due already exists there.
        months = list(range(1, 13))

        try:
            selected_year = int(year) if year else None
        except ValueError:
            selected_year = None
        try:
            selected_month = int(month) if month else None
        except ValueError:
            selected_month = None

        domain = list(base_domain)
        if selected_year:
            if selected_month:
                last_day = calendar.monthrange(selected_year, selected_month)[1]
                start, end = date(selected_year, selected_month, 1), date(selected_year, selected_month, last_day)
            else:
                start, end = date(selected_year, 1, 1), date(selected_year, 12, 31)
            domain += [('due_date', '>=', start), ('due_date', '<=', end)]
        else:
            # A month can't be applied without a year (matches the
            # "pick year, then month narrows within it" requirement).
            selected_month = None

        # Two separate buckets, never mixed on screen: dues still owed
        # (draft is already excluded above) vs. everything else, which
        # reads as the customer's payment history. We deliberately don't
        # hardcode the "cleared" state to 'paid' - the model's state field
        # may use a different key for that terminal state (the old combined
        # list only ever branched on pending/partial for red/orange and
        # treated every other non-draft state as the green "cleared"
        # bucket) - so "not pending/partial" is used here to match that
        # same catch-all behaviour and reliably surface fully cleared dues.
        pending_dues = request.env['pragati.amc.due'].sudo().search(
            domain + [('state', 'in', ['pending', 'partial'])], order='due_date desc')
        paid_dues = request.env['pragati.amc.due'].sudo().search(
            domain + [('state', 'not in', ['pending', 'partial'])], order='due_date desc')

        total_pending_amount = sum(pending_dues.mapped('amount_residual'))
        total_paid_amount = sum(paid_dues.mapped('amount_total'))

        # Both lists can be empty for a given filter, in which case neither
        # has a currency to fall back on for the stat cards - use the
        # portal company's currency so the monetary widget always has
        # exactly one record to work with.
        display_currency = (
            pending_dues[:1].currency_id
            or paid_dues[:1].currency_id
            or request.env.company.currency_id
        )

        active_tab = tab if tab in ('pending', 'history') else 'pending'

        return request.render("pragati_resort.portal_my_dues_list", {
            'pending_dues': pending_dues,
            'paid_dues': paid_dues,
            'total_pending_amount': total_pending_amount,
            'total_paid_amount': total_paid_amount,
            'display_currency': display_currency,
            'active_tab': active_tab,
            'page_name': 'dues',
            'years': years,
            'months': months,
            'month_names': MONTH_NAMES,
            'selected_year': selected_year,
            'selected_month': selected_month,
        })

    @http.route(['/my/dues/<int:due_id>'], type='http', auth="user", website=True)
    def portal_my_due_detail(self, due_id, pay_status=None, error=None, **kw):
        due = request.env['pragati.amc.due'].sudo().search([
            ('id', '=', due_id),
            ('partner_id', '=', request.env.user.partner_id.id)
        ])
        if not due:
            return request.redirect('/my/dues')

        clearances = request.env['pragati.amc.clearance'].sudo().search(
            [('due_ids', 'in', due.id), ('payment_id', '!=', False)])
        payments = clearances.mapped('payment_id')

        return request.render("pragati_resort.portal_my_due_detail", {
            'due': due,
            'payments': payments,
            'page_name': 'dues',
            'pay_status': pay_status,
            'pay_error': error,
        })

    # =========================================================
    # SINGLE-DUE PAYMENT
    # =========================================================
    @http.route(['/my/dues/pay/<int:due_id>'], type='http', auth="user", website=True)
    def portal_my_due_pay(self, due_id, **kw):
        due = request.env['pragati.amc.due'].sudo().search([
            ('id', '=', due_id),
            ('partner_id', '=', request.env.user.partner_id.id)
        ])

        if not due or due.amount_residual <= 0:
            return request.redirect(f'/my/dues/{due_id}')

        amount = due.amount_residual
        currency_id = due.currency_id.id
        partner_id = due.partner_id.id

        tx_reference = f"{due.name}-{int(time.time())}"
        access_token = payment_utils.generate_access_token(partner_id, amount, currency_id)

        # FIXED: Enforce the active portal company instead of the due company
        # to ensure it strictly matches your Published Payment Providers[cite: 11]
        query_params = {
            'amount': str(amount),
            'currency_id': str(currency_id),
            'partner_id': str(partner_id),
            'company_id': str(request.env.company.id),
            'reference': tx_reference,
            'access_token': access_token,
        }

        payment_url = '/payment/pay?' + url_encode(query_params)
        return request.redirect(payment_url)

    # =========================================================
    # MULTI-DUE PAYMENT
    # =========================================================
    @http.route(['/my/dues/pay_selected'], type='http', auth="user", website=True, methods=['POST'])
    def portal_my_dues_pay_selected(self, **post):
        partner = request.env.user.partner_id

        if hasattr(post, 'getlist'):
            raw_due_ids = post.getlist('due_ids')
        else:
            raw_due_ids = post.get('due_ids') or []
            if not isinstance(raw_due_ids, list):
                raw_due_ids = [raw_due_ids]

        due_ids = [int(i) for i in raw_due_ids if i]

        dues = request.env['pragati.amc.due'].sudo().search([
            ('id', 'in', due_ids),
            ('partner_id', '=', partner.id),
            ('state', 'in', ['draft', 'pending', 'partial']),
        ])
        if not dues:
            return request.redirect('/my/dues')

        total_amount = sum(dues.mapped('amount_residual'))
        currency_id = dues[0].currency_id.id
        tx_reference = f"DUES-{partner.id}-{int(time.time())}"

        access_token = payment_utils.generate_access_token(partner.id, total_amount, currency_id)

        request.env['pragati.amc.due.payment.batch'].sudo().create({
            'reference': tx_reference,
            'partner_id': partner.id,
            'due_ids': [(6, 0, dues.ids)],
        })

        # FIXED: Enforce active portal company[cite: 11]
        query_params = {
            'amount': str(total_amount),
            'currency_id': str(currency_id),
            'partner_id': str(partner.id),
            'company_id': str(request.env.company.id),
            'reference': tx_reference,
            'access_token': access_token,
        }

        payment_url = '/payment/pay?' + url_encode(query_params)
        return request.redirect(payment_url)

    @http.route(['/my/dues/receipt/<int:payment_id>'], type='http', auth="user", website=True)
    def download_due_receipt(self, payment_id, **kw):
        # 1. Find the custom AMC Clearance record attached to this payment
        clearance = request.env['pragati.amc.clearance'].sudo().search([('payment_id', '=', payment_id)], limit=1)

        # 2. Security check: Ensure it exists and belongs to the logged-in user
        if not clearance or clearance.partner_id.id != request.env.user.partner_id.id:
            return request.redirect('/my/dues')

        # 3. Generate your CUSTOM Professional PDF report instead of the default Odoo one
        pdf, _ = request.env['ir.actions.report'].sudo()._render_qweb_pdf(
            'pragati_resort.action_report_amc_payment_receipt', [clearance.id]
        )

        # 4. Package it up and force the browser to download it with a nice filename
        pdfhttpheaders = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf)),
            ('Content-Disposition', f'attachment; filename="Receipt_{clearance.name}.pdf"')
        ]
        return request.make_response(pdf, headers=pdfhttpheaders)
