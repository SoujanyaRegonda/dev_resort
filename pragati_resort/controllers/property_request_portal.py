import base64

from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class PragatiPropertyRequestPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        partner = request.env.user.partner_id
        if 'property_request_count' in counters:
            values['property_request_count'] = request.env['pragati.property.request'].sudo().search_count(
                [('partner_id', '=', partner.id)])
        if 'my_property_count' in counters:
            values['my_property_count'] = request.env['pragati.property.request'].sudo().search_count(
                [('partner_id', '=', partner.id), ('state', '=', 'approved')])
        return values

    # =========================================================
    # PUBLIC SUBMISSION FORM - NO LOGIN REQUIRED
    # A first-time customer has no portal account yet (that's only granted
    # after their request is approved), so this must be reachable while
    # signed out. If the visitor happens to already be logged in (e.g. an
    # existing owner requesting an additional property), we use their
    # partner record directly; otherwise we find-or-create a plain Contact
    # from the details they type in.
    # =========================================================
    @http.route(['/property-request'], type='http', auth='public', website=True, methods=['GET', 'POST'])
    def property_request_public_form(self, **post):
        env = request.env
        current_user = env.user
        is_logged_in = not current_user._is_public()
        logged_partner = current_user.partner_id if is_logged_in else env['res.partner']

        ventures = env['pragati.venture'].sudo().search([], order='name')
        properties = env['pragati.property'].sudo().search([], order='name')

        error = None

        if request.httprequest.method == 'POST':
            venture_id = post.get('venture_id')
            property_id = post.get('property_id')
            customer_name = (post.get('customer_name') or '').strip()
            customer_email = (post.get('customer_email') or '').strip()
            customer_mobile = (post.get('customer_mobile') or '').strip()
            agreement_file = request.httprequest.files.get('agreement_document')

            if not (venture_id and property_id and customer_name and customer_email and customer_mobile):
                error = _("Please fill in all required fields before submitting.")
            elif not (agreement_file and agreement_file.filename):
                error = _("Please attach a copy of your agreement document.")
            else:
                PropertyRequest = env['pragati.property.request'].sudo()
                partner = logged_partner if is_logged_in else PropertyRequest._find_or_create_customer_partner(
                    customer_name, customer_email, customer_mobile)

                vals = {
                    'partner_id': partner.id,
                    'customer_name': customer_name,
                    'customer_email': customer_email,
                    'customer_mobile': customer_mobile,
                    'venture_id': int(venture_id),
                    'property_id': int(property_id),
                    'agreement_document': base64.b64encode(agreement_file.read()),
                    'agreement_filename': agreement_file.filename,
                }
                new_request = PropertyRequest.create(vals)
                return request.redirect(f'/property-request/{new_request.id}/{new_request.access_token}')

        return request.render('pragati_resort.property_request_public_form', {
            'ventures': ventures,
            'properties': properties,
            'customer_name': post.get('customer_name') or logged_partner.name or '',
            'customer_email': post.get('customer_email') or logged_partner.email or '',
            'customer_mobile': post.get('customer_mobile') or logged_partner.mobile or logged_partner.phone or '',
            'selected_venture': post.get('venture_id'),
            'selected_property': post.get('property_id'),
            'error': error,
        })

    # =========================================================
    # PUBLIC STATUS PAGE - TOKEN BASED, NO LOGIN REQUIRED
    # Shown right after submission, and reachable again any time via the
    # same link (e.g. from the confirmation email you send them).
    # =========================================================
    @http.route(['/property-request/<int:request_id>/<string:token>'], type='http', auth='public', website=True)
    def property_request_public_status(self, request_id, token, **kw):
        prop_request = request.env['pragati.property.request'].sudo().search([
            ('id', '=', request_id), ('access_token', '=', token)
        ])
        if not prop_request:
            return request.render('pragati_resort.property_request_public_not_found', {})

        return request.render('pragati_resort.property_request_public_status', {
            'req': prop_request,
        })

    # =========================================================
    # PUBLIC "FIND MY REQUEST" LOOKUP
    # For a visitor who lost their status link - confirms identity with
    # email + reference number, then redirects to the token URL above.
    # =========================================================
    @http.route(['/property-request/track'], type='http', auth='public', website=True, methods=['GET', 'POST'])
    def property_request_public_track(self, **post):
        error = None
        if request.httprequest.method == 'POST':
            email = (post.get('customer_email') or '').strip()
            reference = (post.get('reference') or '').strip()
            prop_request = request.env['pragati.property.request'].sudo().search([
                ('customer_email', '=ilike', email), ('name', '=ilike', reference)
            ], limit=1)
            if prop_request:
                return request.redirect(f'/property-request/{prop_request.id}/{prop_request.access_token}')
            error = _("We couldn't find a request matching that email and reference number. Please double-check and try again.")

        return request.render('pragati_resort.property_request_public_track', {'error': error})

    # =========================================================
    # LOGGED-IN PORTAL PAGES (post portal-access-grant)
    # Once a customer has been granted portal access following approval,
    # they can browse their full request history here as normal.
    # =========================================================
    @http.route(['/my/property-requests'], type='http', auth='user', website=True)
    def portal_my_property_requests(self, **kw):
        partner = request.env.user.partner_id
        requests = request.env['pragati.property.request'].sudo().search(
            [('partner_id', '=', partner.id)], order='id desc')
        return request.render('pragati_resort.portal_my_property_requests', {
            'requests': requests,
            'page_name': 'property_requests',
        })

    @http.route(['/my/property-requests/<int:request_id>'], type='http', auth='user', website=True)
    def portal_property_request_detail(self, request_id, **kw):
        partner = request.env.user.partner_id
        prop_request = request.env['pragati.property.request'].sudo().search([
            ('id', '=', request_id), ('partner_id', '=', partner.id)
        ])
        if not prop_request:
            return request.redirect('/my/property-requests')

        return request.render('pragati_resort.portal_property_request_detail', {
            'req': prop_request,
            'page_name': 'property_requests',
        })

    # =========================================================
    # MY PROPERTIES - CUSTOMER'S OWN DETAILS + ONLY APPROVED PROPERTIES
    # =========================================================
    @http.route(['/my/properties'], type='http', auth='user', website=True)
    def portal_my_properties(self, **kw):
        partner = request.env.user.partner_id
        approved_requests = request.env['pragati.property.request'].sudo().search([
            ('partner_id', '=', partner.id),
            ('state', '=', 'approved'),
        ], order='approved_date desc, id desc')

        return request.render('pragati_resort.portal_my_properties', {
            'partner': partner,
            'approved_requests': approved_requests,
            'page_name': 'my_properties',
        })