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
    def portal_my_dues(self, year=None, month=None, **kw):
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

        dues = request.env['pragati.amc.due'].sudo().search(domain, order='due_date desc')

        return request.render("pragati_resort.portal_my_dues_list", {
            'dues': dues,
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
# from odoo import http, fields, _
# from odoo.http import request
# from odoo.addons.portal.controllers.portal import CustomerPortal
# from odoo.addons.payment import utils as payment_utils
# from odoo.exceptions import UserError
# from werkzeug.urls import url_encode
# import time
# import calendar
# from datetime import date
#
# MONTH_NAMES = {
#     1: 'January', 2: 'February', 3: 'March', 4: 'April',
#     5: 'May', 6: 'June', 7: 'July', 8: 'August',
#     9: 'September', 10: 'October', 11: 'November', 12: 'December',
# }
#
#
# class PragatiCustomerPortal(CustomerPortal):
#
#     def _prepare_home_portal_values(self, counters):
#         values = super()._prepare_home_portal_values(counters)
#         partner = request.env.user.partner_id
#
#         if 'family_count' in counters:
#             values['family_count'] = request.env['pragati.family.member'].search_count(
#                 [('partner_id', '=', partner.id)])
#         if 'pet_count' in counters:
#             values['pet_count'] = request.env['pragati.pet'].search_count([('partner_id', '=', partner.id)])
#         if 'vehicle_count' in counters:
#             values['vehicle_count'] = request.env['pragati.vehicle'].search_count([('partner_id', '=', partner.id)])
#
#         if 'due_count' in counters:
#             values['due_count'] = request.env['pragati.amc.due'].sudo().search_count([
#                 ('partner_id', '=', partner.id),
#                 ('state', 'in', ['draft', 'pending', 'partial'])
#             ])
#         return values
#
#     @http.route(['/my/family', '/my/pets', '/my/vehicles'], type='http', auth="user", website=True)
#     def portal_legacy_redirects(self, **kw):
#         return request.redirect('/my/resort')
#
#     @http.route(['/my/resort'], type='http', auth="user", website=True)
#     def portal_my_resort(self, **kw):
#         partner = request.env.user.partner_id
#         contract = request.env['pragati.property.sale'].sudo().search([('partner_id', '=', partner.id)], limit=1)
#         property_unit = contract.property_id if contract else None
#         owner_qr_token = f"OWNER-{partner.id}-{property_unit.name if property_unit else 'GUEST'}"
#
#         members = request.env['pragati.family.member'].search([('partner_id', '=', partner.id)])
#         pets = request.env['pragati.pet'].search([('partner_id', '=', partner.id)])
#         vehicles = request.env['pragati.vehicle'].search([('partner_id', '=', partner.id)])
#
#         values = {
#             'page_name': 'resort_profile',
#             'partner': partner,
#             'property': property_unit,
#             'owner_qr_token': owner_qr_token,
#             'members': members,
#             'pets': pets,
#             'vehicles': vehicles,
#         }
#         return request.render("pragati_resort.portal_my_resort", values)
#
#     @http.route(['/my/family/create', '/my/family/edit/<int:member_id>'], type='http', auth="user", website=True)
#     def portal_my_family_form(self, member_id=None, **post):
#         member = request.env['pragati.family.member'].browse(member_id) if member_id else None
#         if member and member.partner_id.id != request.env.user.partner_id.id:
#             return request.redirect('/my/resort')
#         if request.httprequest.method == 'POST':
#             vals = {
#                 'name': post.get('name'),
#                 'relation': post.get('relation'),
#                 'blood_group': post.get('blood_group'),
#                 'mobile': post.get('mobile'),
#                 'partner_id': request.env.user.partner_id.id,
#             }
#             if member:
#                 member.sudo().write(vals)
#             else:
#                 request.env['pragati.family.member'].sudo().create(vals)
#             return request.redirect('/my/resort')
#         return request.render("pragati_resort.portal_my_family_form", {'page_name': 'resort_profile', 'member': member})
#
#     @http.route(['/my/family/delete/<int:member_id>'], type='http', auth="user", website=True)
#     def portal_my_family_delete(self, member_id, **kw):
#         member = request.env['pragati.family.member'].search(
#             [('id', '=', member_id), ('partner_id', '=', request.env.user.partner_id.id)])
#         if member:
#             member.sudo().unlink()
#         return request.redirect('/my/resort')
#
#     @http.route(['/my/pets/create', '/my/pets/edit/<int:pet_id>'], type='http', auth="user", website=True)
#     def portal_my_pets_form(self, pet_id=None, **post):
#         pet = request.env['pragati.pet'].browse(pet_id) if pet_id else None
#         if pet and pet.partner_id.id != request.env.user.partner_id.id:
#             return request.redirect('/my/resort')
#         if request.httprequest.method == 'POST':
#             vals = {
#                 'name': post.get('name'),
#                 'pet_type': post.get('pet_type'),
#                 'breed': post.get('breed'),
#                 'color': post.get('color'),
#                 'partner_id': request.env.user.partner_id.id,
#             }
#             if pet:
#                 pet.sudo().write(vals)
#             else:
#                 request.env['pragati.pet'].sudo().create(vals)
#             return request.redirect('/my/resort')
#         return request.render("pragati_resort.portal_my_pets_form", {'page_name': 'resort_profile', 'pet': pet})
#
#     @http.route(['/my/pets/delete/<int:pet_id>'], type='http', auth="user", website=True)
#     def portal_my_pets_delete(self, pet_id, **kw):
#         pet = request.env['pragati.pet'].search(
#             [('id', '=', pet_id), ('partner_id', '=', request.env.user.partner_id.id)])
#         if pet:
#             pet.sudo().unlink()
#         return request.redirect('/my/resort')
#
#     @http.route(['/my/vehicles/create', '/my/vehicles/edit/<int:vehicle_id>'], type='http', auth="user", website=True)
#     def portal_my_vehicles_form(self, vehicle_id=None, **post):
#         vehicle = request.env['pragati.vehicle'].browse(vehicle_id) if vehicle_id else None
#         if vehicle and vehicle.partner_id.id != request.env.user.partner_id.id:
#             return request.redirect('/my/resort')
#         if request.httprequest.method == 'POST':
#             vals = {
#                 'plate_number': post.get('plate_number'),
#                 'vehicle_type': post.get('vehicle_type'),
#                 'make': post.get('make'),
#                 'model': post.get('model'),
#                 'color': post.get('color'),
#                 'partner_id': request.env.user.partner_id.id,
#             }
#             if vehicle:
#                 vehicle.sudo().write(vals)
#             else:
#                 request.env['pragati.vehicle'].sudo().create(vals)
#             return request.redirect('/my/resort')
#         return request.render("pragati_resort.portal_my_vehicles_form",
#                               {'page_name': 'resort_profile', 'vehicle': vehicle})
#
#     @http.route(['/my/vehicles/delete/<int:vehicle_id>'], type='http', auth="user", website=True)
#     def portal_my_vehicles_delete(self, vehicle_id, **kw):
#         vehicle = request.env['pragati.vehicle'].search(
#             [('id', '=', vehicle_id), ('partner_id', '=', request.env.user.partner_id.id)])
#         if vehicle:
#             vehicle.sudo().unlink()
#         return request.redirect('/my/resort')
#
#     # =========================================================
#     # DUES AND FINANCE ROUTES
#     # =========================================================
#
#     @http.route(['/my/dues'], type='http', auth="user", website=True)
#     def portal_my_dues(self, year=None, month=None, **kw):
#         partner = request.env.user.partner_id
#         base_domain = [('partner_id', '=', partner.id), ('state', '!=', 'draft')]
#
#         # Years to offer in the dropdown: a full calendar range, not just the
#         # years that happen to already have a due record. We go back to
#         # whichever is earlier - the customer's oldest AMC due/contract, or a
#         # 15-year floor - so long-standing owners always find their history,
#         # and the list still makes sense for brand-new owners.
#         all_dues = request.env['pragati.amc.due'].sudo().search(base_domain)
#         current_year = fields.Date.context_today(partner).year
#
#         contract_years = request.env['pragati.property.sale'].sudo().search(
#             [('partner_id', '=', partner.id)]).mapped('create_date')
#         earliest_years = [d.year for d in all_dues.mapped('due_date') if d]
#         earliest_years += [d.year for d in contract_years if d]
#
#         floor_year = min(earliest_years) if earliest_years else current_year
#         floor_year = min(floor_year, current_year - 15)
#
#         years = list(range(current_year + 1, floor_year - 1, -1))
#
#         # Months are always the full 1-12 calendar - the user can pick any
#         # month for any year, whether or not a due already exists there.
#         months = list(range(1, 13))
#
#         try:
#             selected_year = int(year) if year else None
#         except ValueError:
#             selected_year = None
#         try:
#             selected_month = int(month) if month else None
#         except ValueError:
#             selected_month = None
#
#         domain = list(base_domain)
#         if selected_year:
#             if selected_month:
#                 last_day = calendar.monthrange(selected_year, selected_month)[1]
#                 start, end = date(selected_year, selected_month, 1), date(selected_year, selected_month, last_day)
#             else:
#                 start, end = date(selected_year, 1, 1), date(selected_year, 12, 31)
#             domain += [('due_date', '>=', start), ('due_date', '<=', end)]
#         else:
#             # A month can't be applied without a year (matches the
#             # "pick year, then month narrows within it" requirement).
#             selected_month = None
#
#         dues = request.env['pragati.amc.due'].sudo().search(domain, order='due_date desc')
#
#         return request.render("pragati_resort.portal_my_dues_list", {
#             'dues': dues,
#             'page_name': 'dues',
#             'years': years,
#             'months': months,
#             'month_names': MONTH_NAMES,
#             'selected_year': selected_year,
#             'selected_month': selected_month,
#         })
#
#     @http.route(['/my/dues/<int:due_id>'], type='http', auth="user", website=True)
#     def portal_my_due_detail(self, due_id, pay_status=None, error=None, **kw):
#         due = request.env['pragati.amc.due'].sudo().search([
#             ('id', '=', due_id),
#             ('partner_id', '=', request.env.user.partner_id.id)
#         ])
#         if not due:
#             return request.redirect('/my/dues')
#
#         clearances = request.env['pragati.amc.clearance'].sudo().search(
#             [('due_ids', 'in', due.id), ('payment_id', '!=', False)])
#         payments = clearances.mapped('payment_id')
#
#         return request.render("pragati_resort.portal_my_due_detail", {
#             'due': due,
#             'payments': payments,
#             'page_name': 'dues',
#             'pay_status': pay_status,
#             'pay_error': error,
#         })
#
#     # =========================================================
#     # SINGLE-DUE PAYMENT
#     # =========================================================
#     @http.route(['/my/dues/pay/<int:due_id>'], type='http', auth="user", website=True)
#     def portal_my_due_pay(self, due_id, **kw):
#         due = request.env['pragati.amc.due'].sudo().search([
#             ('id', '=', due_id),
#             ('partner_id', '=', request.env.user.partner_id.id)
#         ])
#
#         if not due or due.amount_residual <= 0:
#             return request.redirect(f'/my/dues/{due_id}')
#
#         amount = due.amount_residual
#         currency_id = due.currency_id.id
#         partner_id = due.partner_id.id
#
#         tx_reference = f"{due.name}-{int(time.time())}"
#         access_token = payment_utils.generate_access_token(partner_id, amount, currency_id)
#
#         # FIXED: Enforce the active portal company instead of the due company
#         # to ensure it strictly matches your Published Payment Providers[cite: 11]
#         query_params = {
#             'amount': str(amount),
#             'currency_id': str(currency_id),
#             'partner_id': str(partner_id),
#             'company_id': str(request.env.company.id),
#             'reference': tx_reference,
#             'access_token': access_token,
#         }
#
#         payment_url = '/payment/pay?' + url_encode(query_params)
#         return request.redirect(payment_url)
#
#     # =========================================================
#     # MULTI-DUE PAYMENT
#     # =========================================================
#     @http.route(['/my/dues/pay_selected'], type='http', auth="user", website=True, methods=['POST'])
#     def portal_my_dues_pay_selected(self, **post):
#         partner = request.env.user.partner_id
#
#         if hasattr(post, 'getlist'):
#             raw_due_ids = post.getlist('due_ids')
#         else:
#             raw_due_ids = post.get('due_ids') or []
#             if not isinstance(raw_due_ids, list):
#                 raw_due_ids = [raw_due_ids]
#
#         due_ids = [int(i) for i in raw_due_ids if i]
#
#         dues = request.env['pragati.amc.due'].sudo().search([
#             ('id', 'in', due_ids),
#             ('partner_id', '=', partner.id),
#             ('state', 'in', ['draft', 'pending', 'partial']),
#         ])
#         if not dues:
#             return request.redirect('/my/dues')
#
#         total_amount = sum(dues.mapped('amount_residual'))
#         currency_id = dues[0].currency_id.id
#         tx_reference = f"DUES-{partner.id}-{int(time.time())}"
#
#         access_token = payment_utils.generate_access_token(partner.id, total_amount, currency_id)
#
#         request.env['pragati.amc.due.payment.batch'].sudo().create({
#             'reference': tx_reference,
#             'partner_id': partner.id,
#             'due_ids': [(6, 0, dues.ids)],
#         })
#
#         # FIXED: Enforce active portal company[cite: 11]
#         query_params = {
#             'amount': str(total_amount),
#             'currency_id': str(currency_id),
#             'partner_id': str(partner.id),
#             'company_id': str(request.env.company.id),
#             'reference': tx_reference,
#             'access_token': access_token,
#         }
#
#         payment_url = '/payment/pay?' + url_encode(query_params)
#         return request.redirect(payment_url)
#
#     @http.route(['/my/dues/receipt/<int:payment_id>'], type='http', auth="user", website=True)
#     def download_due_receipt(self, payment_id, **kw):
#         # 1. Find the custom AMC Clearance record attached to this payment
#         clearance = request.env['pragati.amc.clearance'].sudo().search([('payment_id', '=', payment_id)], limit=1)
#
#         # 2. Security check: Ensure it exists and belongs to the logged-in user
#         if not clearance or clearance.partner_id.id != request.env.user.partner_id.id:
#             return request.redirect('/my/dues')
#
#         # 3. Generate your CUSTOM Professional PDF report instead of the default Odoo one
#         pdf, _ = request.env['ir.actions.report'].sudo()._render_qweb_pdf(
#             'pragati_resort.action_report_amc_payment_receipt', [clearance.id]
#         )
#
#         # 4. Package it up and force the browser to download it with a nice filename
#         pdfhttpheaders = [
#             ('Content-Type', 'application/pdf'),
#             ('Content-Length', len(pdf)),
#             ('Content-Disposition', f'attachment; filename="Receipt_{clearance.name}.pdf"')
#         ]
#         return request.make_response(pdf, headers=pdfhttpheaders)
#
