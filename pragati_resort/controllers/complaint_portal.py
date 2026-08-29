import base64

from markupsafe import Markup

from odoo import http, _
from odoo.exceptions import AccessError, MissingError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager as portal_pager


class ComplaintCustomerPortal(CustomerPortal):

    # Keyword -> Font Awesome icon, used to give every complaint category a
    # recognisable badge on the portal (falls back to a generic clipboard).
    # Kept to the classic FA4 icon set that Odoo has bundled/aliased since
    # v8, so these render correctly regardless of the exact Odoo version.
    _CATEGORY_ICONS = [
        ('electrical', 'fa-bolt'),
        ('plumb', 'fa-tint'),
        ('carpen', 'fa-wrench'),
        ('jcb', 'fa-truck'),
        ('nmr', 'fa-user'),
        ('water', 'fa-tint'),
        ('maintenance', 'fa-cogs'),
        ('milk', 'fa-shopping-basket'),
        ('food', 'fa-cutlery'),
        ('cow', 'fa-paw'),
        ('debris', 'fa-recycle'),
        ('manure', 'fa-leaf'),
        ('soil', 'fa-cube'),
        ('tree', 'fa-tree'),
        ('tsspdcl', 'fa-plug'),
        ('articulture', 'fa-leaf'),
        ('garden', 'fa-leaf'),
        ('house', 'fa-magic'),
        ('ambulance', 'fa-ambulance'),
    ]

    @classmethod
    def _category_icon(cls, name):
        low = (name or '').lower()
        for keyword, icon in cls._CATEGORY_ICONS:
            if keyword in low:
                return icon
        return 'fa-clipboard'

    # ------------------------------------------------------------
    # HOME PAGE COUNTER
    # ------------------------------------------------------------
    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'complaint_count' in counters:
            partner = request.env.user.partner_id
            values['complaint_count'] = request.env['pragati.property.complaint'].search_count(
                [('partner_id', '=', partner.id)]
            )
        return values

    def _get_owner_properties(self):
        """Properties this portal user has an AMC contract created for."""
        partner = request.env.user.partner_id
        contracts = request.env['pragati.property.sale'].sudo().search([
            ('partner_id', '=', partner.id),
        ])
        return contracts.mapped('property_id')

    def _get_terms_content(self):
        """Current Terms & Conditions HTML, managed by staff under
        Domestic Helpers > Complaint Terms & Conditions - never hardcoded
        here, so management can update it themselves at any time."""
        terms = request.env['pragati.complaint.terms'].sudo().get_active_terms()
        if terms and terms.content:
            return Markup(terms.content)
        return Markup(_('<p>Terms &amp; Conditions have not been configured yet. Please contact the office.</p>'))

    def _complaint_get_page_view_values(self, complaint, access_token, **kwargs):
        values = {
            'page_name': 'complaint',
            'complaint': complaint,
            'category_icon': self._category_icon(complaint.complaint_category_id.name),
            # Odoo's shared portal.portal_breadcrumbs template has a Sales
            # snippet that reads a global 'order' variable (for RFQ/Sale
            # Order breadcrumbs) whenever page_name isn't 'rfq'. If some
            # other part of the site (e.g. a header/cart widget) leaves a
            # stray 'order' value in the render context, that check can
            # blow up on OUR page. Setting it explicitly to False here
            # guarantees it's always safely falsy for complaint pages.
            'order': False,
        }
        return self._get_page_view_values(complaint, access_token, values, 'my_complaints_history', False, **kwargs)

    # ------------------------------------------------------------
    # LIST
    # ------------------------------------------------------------
    @http.route(['/my/complaints', '/my/complaints/page/<int:page>'], type='http', auth='user', website=True)
    def portal_my_complaints(self, page=1, sortby=None, filterby=None, **kw):
        values = self._prepare_portal_layout_values()
        # sudo() here is safe: the domain below is always scoped to the
        # logged-in portal user's own partner_id, exactly like the ir.rule
        # already does. We need sudo so that reading related fields on the
        # template (property_id.name, venture_id, etc.) doesn't hit the
        # portal group's lack of direct access to pragati.property.
        Complaint = request.env['pragati.property.complaint'].sudo()
        partner = request.env.user.partner_id

        domain = [('partner_id', '=', partner.id)]

        searchbar_filters = {
            'all': {'label': _('All'), 'domain': []},
            'new': {'label': _('New'), 'domain': [('state', '=', 'new')]},
            'in_progress': {'label': _('In Progress'), 'domain': [('state', 'in', ('assigned', 'in_progress'))]},
            'done': {'label': _('Done'), 'domain': [('state', '=', 'done')]},
            'cancelled': {'label': _('Cancelled'), 'domain': [('state', '=', 'cancelled')]},
        }
        if not filterby:
            filterby = 'all'
        domain += searchbar_filters[filterby]['domain']

        searchbar_sortings = {
            'date': {'label': _('Date'), 'order': 'date_reported desc'},
            'name': {'label': _('Reference'), 'order': 'name desc'},
            'state': {'label': _('Status'), 'order': 'state'},
        }
        if not sortby:
            sortby = 'date'
        order = searchbar_sortings[sortby]['order']

        complaint_count = Complaint.search_count(domain)
        pager = portal_pager(
            url="/my/complaints",
            url_args={'sortby': sortby, 'filterby': filterby},
            total=complaint_count,
            page=page,
            step=self._items_per_page,
        )
        complaints = Complaint.search(domain, order=order, limit=self._items_per_page, offset=pager['offset'])
        category_icons = {c.id: self._category_icon(c.name) for c in complaints.complaint_category_id}

        values.update({
            'complaints': complaints,
            'category_icons': category_icons,
            'page_name': 'complaint',
            'order': False,  # see note in _complaint_get_page_view_values
            'pager': pager,
            'default_url': '/my/complaints',
            'searchbar_sortings': searchbar_sortings,
            'searchbar_filters': searchbar_filters,
            'sortby': sortby,
            'filterby': filterby,
        })
        return request.render('pragati_resort.portal_my_complaints', values)

    # ------------------------------------------------------------
    # NEW COMPLAINT
    # ------------------------------------------------------------
    @http.route(['/my/complaints/new'], type='http', auth='user', website=True)
    def portal_complaint_new(self, **kw):
        properties = self._get_owner_properties()
        categories = request.env['pragati.complaint.category'].sudo().search([])
        category_icons = {c.id: self._category_icon(c.name) for c in categories}
        values = {
            'page_name': 'complaint_new',
            'properties': properties,
            'categories': categories,
            'category_icons': category_icons,
            'order': False,  # see note in _complaint_get_page_view_values
            'error': {},
            'formatted': {},
            'terms_content': self._get_terms_content(),
        }
        return request.render('pragati_resort.portal_complaint_new_form', values)

    @http.route(['/my/complaints/new/submit'], type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def portal_complaint_new_submit(self, **post):
        partner = request.env.user.partner_id
        properties = self._get_owner_properties()

        property_id = int(post.get('property_id') or 0)
        category_id = int(post.get('complaint_category_id') or 0)
        subject = (post.get('subject') or '').strip()
        description = (post.get('description') or '').strip()

        terms_accepted = post.get('terms_accepted') in ('on', '1', 'true', 'True')

        errors = {}
        if property_id not in properties.ids:
            errors['property_id'] = _('Please select one of your approved properties.')
        if not category_id:
            errors['complaint_category_id'] = _('Please select a complaint type.')
        if not subject:
            errors['subject'] = _('Please enter a subject.')
        if not description:
            errors['description'] = _('Please describe the issue.')
        if not terms_accepted:
            errors['terms_accepted'] = _('Please read and accept the Terms & Conditions before submitting.')

        if errors:
            categories = request.env['pragati.complaint.category'].sudo().search([])
            category_icons = {c.id: self._category_icon(c.name) for c in categories}
            values = {
                'page_name': 'complaint_new',
                'properties': properties,
                'categories': categories,
                'category_icons': category_icons,
                'order': False,  # see note in _complaint_get_page_view_values
                'error': errors,
                'formatted': post,
                'terms_content': self._get_terms_content(),
            }
            return request.render('pragati_resort.portal_complaint_new_form', values)

        complaint = request.env['pragati.property.complaint'].sudo().create({
            'partner_id': partner.id,
            'property_id': property_id,
            'complaint_category_id': category_id,
            'subject': subject,
            'description': description,
            'terms_accepted': True,
        })

        # Optional images - any number of files under input name "images"
        files = request.httprequest.files.getlist('images')
        image_vals = []
        for f in files:
            if f and f.filename:
                content = f.read()
                if content:
                    image_vals.append((0, 0, {
                        'name': f.filename,
                        'image': base64.b64encode(content),
                    }))
        if image_vals:
            complaint.sudo().write({'image_ids': image_vals})

        return request.redirect('/my/complaints/%s' % complaint.id)

    # ------------------------------------------------------------
    # DETAIL / FEEDBACK
    # ------------------------------------------------------------
    @http.route(['/my/complaints/<int:complaint_id>'], type='http', auth='user', website=True)
    def portal_complaint_detail(self, complaint_id, access_token=None, **kw):
        try:
            complaint_sudo = self._document_check_access('pragati.property.complaint', complaint_id, access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')

        values = self._complaint_get_page_view_values(complaint_sudo, access_token, **kw)
        return request.render('pragati_resort.portal_complaint_page', values)

    @http.route(['/my/complaints/<int:complaint_id>/feedback'], type='http', auth='user', website=True,
                methods=['POST'], csrf=True)
    def portal_complaint_feedback(self, complaint_id, access_token=None, **post):
        try:
            complaint_sudo = self._document_check_access('pragati.property.complaint', complaint_id, access_token)
        except (AccessError, MissingError):
            return request.redirect('/my')

        if complaint_sudo.state == 'done' and not complaint_sudo.feedback_rating:
            rate = post.get('rating')
            comment = (post.get('comment') or '').strip()
            if rate in ('1', '2', '3', '4', '5'):
                complaint_sudo.action_submit_feedback(rate, comment)

        return request.redirect('/my/complaints/%s' % complaint_id)