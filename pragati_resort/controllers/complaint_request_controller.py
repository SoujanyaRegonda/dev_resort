import base64

from odoo import http, _
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager


class PragatiComplaintRequestPortal(CustomerPortal):

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_current_customer(self):
        """The pragati.customer record for the logged-in portal user, if any."""
        return request.env['pragati.customer'].sudo().search(
            [('user_id', '=', request.env.user.id)], limit=1
        )

    def _complaint_request_check_access(self, complaint_request_id):
        complaint_request = request.env['pragati.complaint.request'].browse(complaint_request_id).sudo()
        if not complaint_request.exists():
            raise MissingError(_("This request does not exist."))
        if complaint_request.partner_id != request.env.user.partner_id:
            raise AccessError(_("You are not allowed to access this request."))
        return complaint_request

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'complaint_request_count' in counters:
            customer = self._get_current_customer()
            values['complaint_request_count'] = request.env['pragati.complaint.request'].sudo().search_count(
                [('partner_id', '=', request.env.user.partner_id.id)]
            ) if customer else 0
        return values

    # ------------------------------------------------------------------
    # List: /my/complaint-requests
    # ------------------------------------------------------------------
    @http.route(['/my/complaint-requests', '/my/complaint-requests/page/<int:page>'],
                type='http', auth='user', website=True)
    def portal_my_complaint_requests(self, page=1, sortby=None, filterby=None, search=None, **kw):
        values = self._prepare_portal_layout_values()
        ComplaintRequest = request.env['pragati.complaint.request'].sudo()
        partner = request.env.user.partner_id

        domain = [('partner_id', '=', partner.id)]

        searchbar_sortings = {
            'date': {'label': _('Newest'), 'order': 'create_date desc'},
            'state': {'label': _('Status'), 'order': 'state asc'},
            'urgent': {'label': _('Urgent First'), 'order': 'is_urgent desc, create_date desc'},
        }
        sortby = sortby or 'date'
        order = searchbar_sortings[sortby]['order']

        searchbar_filters = {
            'all': {'label': _('All'), 'domain': []},
            'open': {'label': _('Open'), 'domain': [('state', 'in', ('new', 'in_progress'))]},
            'resolved': {'label': _('Resolved'), 'domain': [('state', '=', 'resolved')]},
            'closed': {'label': _('Closed'), 'domain': [('state', '=', 'closed')]},
        }
        filterby = filterby or 'all'
        domain += searchbar_filters[filterby]['domain']

        if search:
            domain += ['|', '|',
                       ('name', 'ilike', search),
                       ('description', 'ilike', search),
                       ('property_id.name', 'ilike', search)]

        complaint_request_count = ComplaintRequest.search_count(domain)
        pager = portal_pager(
            url='/my/complaint-requests',
            url_args={'sortby': sortby, 'filterby': filterby, 'search': search},
            total=complaint_request_count,
            page=page,
            step=self._items_per_page,
        )
        complaint_requests = ComplaintRequest.search(
            domain, order=order, limit=self._items_per_page, offset=pager['offset']
        )

        values.update({
            'complaint_requests': complaint_requests,
            'page_name': 'complaint_request',
            'pager': pager,
            'default_url': '/my/complaint-requests',
            'searchbar_sortings': searchbar_sortings,
            'searchbar_filters': searchbar_filters,
            'sortby': sortby,
            'filterby': filterby,
            'search': search,
            'search_in': 'complaint_requests',
        })
        return request.render('pragati_resort.portal_my_complaint_requests', values)

    # ------------------------------------------------------------------
    # Create: /my/complaint-requests/new
    # ------------------------------------------------------------------
    @http.route(['/my/complaint-requests/new'], type='http', auth='user', website=True, methods=['GET'])
    def portal_complaint_request_new(self, **kw):
        customer = self._get_current_customer()
        properties = customer.contract_ids.mapped('property_id') if customer else request.env['pragati.property']
        values = {
            'page_name': 'complaint_request_new',
            'customer': customer,
            'properties': properties,
            'categories': dict(request.env['pragati.complaint.request']._fields['category'].selection),
            'error': {},
            'error_message': [],
        }
        return request.render('pragati_resort.portal_complaint_request_form', values)

    @http.route(['/my/complaint-requests/new/submit'], type='http', auth='user', website=True, methods=['POST'])
    def portal_complaint_request_submit(self, **post):
        customer = self._get_current_customer()
        if not customer:
            return request.redirect('/my/complaint-requests?error=no_owner_profile')

        error_message = []
        if not (post.get('description') or '').strip():
            error_message.append(_('Please describe your request.'))

        property_id = int(post.get('property_id')) if post.get('property_id') else False
        if property_id:
            owned_property_ids = customer.contract_ids.mapped('property_id').ids
            if property_id not in owned_property_ids:
                error_message.append(_('You may only select one of your own properties.'))

        if error_message:
            properties = customer.contract_ids.mapped('property_id')
            values = {
                'page_name': 'complaint_request_new',
                'customer': customer,
                'properties': properties,
                'categories': dict(request.env['pragati.complaint.request']._fields['category'].selection),
                'error_message': error_message,
                'post': post,
            }
            return request.render('pragati_resort.portal_complaint_request_form', values)

        complaint_request_vals = {
            'customer_id': customer.id,
            'property_id': property_id,
            'request_type': post.get('request_type', 'personal'),
            'category': post.get('category', 'other'),
            'description': post.get('description'),
            'preferred_service_date': post.get('preferred_service_date') or False,
            'is_urgent': bool(post.get('is_urgent')),
        }
        complaint_request = request.env['pragati.complaint.request'].sudo().create(complaint_request_vals)

        # Attachments (up to 5 files, enforced client + server side)
        files = request.httprequest.files.getlist('attachments')
        attachments = request.env['ir.attachment'].sudo()
        for file in files[:5]:
            if not file or not file.filename:
                continue
            attachments.create({
                'name': file.filename,
                'datas': base64.b64encode(file.read()),
                'res_model': 'pragati.complaint.request',
                'res_id': complaint_request.id,
            })
        return request.redirect('/my/complaint-requests/%s?created=1' % complaint_request.id)

    # ------------------------------------------------------------------
    # Detail + feedback: /my/complaint-requests/<id>
    # ------------------------------------------------------------------
    @http.route(['/my/complaint-requests/<int:complaint_request_id>'], type='http', auth='user', website=True)
    def portal_complaint_request_detail(self, complaint_request_id, **kw):
        try:
            complaint_request = self._complaint_request_check_access(complaint_request_id)
        except (AccessError, MissingError):
            return request.redirect('/my/complaint-requests')

        values = {
            'complaint_request': complaint_request,
            'page_name': 'complaint_request_detail',
        }
        return request.render('pragati_resort.portal_complaint_request_detail', values)

    @http.route(['/my/complaint-requests/<int:complaint_request_id>/feedback'], type='http', auth='user',
                website=True, methods=['POST'])
    def portal_complaint_request_feedback(self, complaint_request_id, **post):
        try:
            complaint_request = self._complaint_request_check_access(complaint_request_id)
        except (AccessError, MissingError):
            return request.redirect('/my/complaint-requests')

        rating = post.get('rating')
        comment = post.get('comment')
        try:
            complaint_request.sudo().submit_feedback(rating, comment)
        except ValidationError:
            pass
        return request.redirect('/my/complaint-requests/%s?feedback=1' % complaint_request.id)