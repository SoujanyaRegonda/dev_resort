from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class PragatiPlotImageRequestPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'plot_image_request_count' in counters:
            owner = self._get_owner_for_current_user()
            values['plot_image_request_count'] = len(owner.plot_image_request_ids) if owner else 0
        return values

    def _get_owner_for_current_user(self):
        partner = request.env.user.partner_id
        return request.env['pragati.customer'].sudo().search([('partner_id', '=', partner.id)], limit=1)

    def _get_approved_properties(self, owner):
        """Only this owner's fully-approved property ownership requests -
        the exact same gate used by the 'My Properties' page."""
        if not owner:
            return request.env['pragati.property.request']
        return request.env['pragati.property.request'].sudo().search([
            ('partner_id', '=', owner.partner_id.id),
            ('state', '=', 'approved'),
        ], order='id desc')

    # =========================================================
    # LIST OF MY LIVE PLOT IMAGE REQUESTS
    # =========================================================
    @http.route(['/my/plot-images'], type='http', auth='user', website=True)
    def portal_my_plot_image_requests(self, **kw):
        owner = self._get_owner_for_current_user()
        requests = request.env['pragati.plot.image.request'].sudo().search(
            [('customer_id', '=', owner.id)], order='id desc') if owner else request.env['pragati.plot.image.request']

        return request.render('pragati_resort.portal_my_plot_image_requests', {
            'owner': owner,
            'requests': requests,
            'page_name': 'plot_images',
        })

    # =========================================================
    # NEW REQUEST
    # =========================================================
    @http.route(['/my/plot-images/new'], type='http', auth='user', website=True, methods=['GET', 'POST'])
    def portal_plot_image_request_create(self, **post):
        owner = self._get_owner_for_current_user()
        approved_properties = self._get_approved_properties(owner)
        error = None

        if not owner:
            error = _("Your Owner Details record hasn't been set up yet. Please contact the resort office.")
        elif not approved_properties:
            error = _("You don't have any approved properties yet, so a live image request can't be submitted.")
        elif request.httprequest.method == 'POST':
            property_request_id = post.get('property_request_id')
            customer_notes = (post.get('customer_notes') or '').strip()

            selected = approved_properties.filtered(lambda r: str(r.id) == property_request_id)
            if not selected:
                error = _("Please select one of your approved properties.")
            elif selected.property_type != 'plot':
                error = _("Live Plot Images can only be requested for a Plot property. "
                           "\"%s\" is a Villa - please select a Plot instead.") % (selected.property_id.name or '')
            else:
                new_request = request.env['pragati.plot.image.request'].sudo().create({
                    'customer_id': owner.id,
                    'property_request_id': selected.id,
                    'customer_notes': customer_notes,
                })
                return request.redirect(f'/my/plot-images/{new_request.id}')

        property_type_labels = dict(
            request.env['pragati.property.request']._fields['property_type']._description_selection(request.env)
        )

        return request.render('pragati_resort.portal_plot_image_request_form', {
            'page_name': 'plot_images',
            'approved_properties': approved_properties,
            'property_type_labels': property_type_labels,
            'error': error,
            'selected_property_request': post.get('property_request_id'),
            'customer_notes': post.get('customer_notes') or '',
        })

    # =========================================================
    # STATUS / GALLERY
    # =========================================================
    @http.route(['/my/plot-images/<int:request_id>'], type='http', auth='user', website=True)
    def portal_plot_image_request_detail(self, request_id, **kw):
        owner = self._get_owner_for_current_user()
        plot_request = request.env['pragati.plot.image.request'].sudo().search([
            ('id', '=', request_id), ('customer_id', '=', owner.id if owner else 0)
        ])
        if not plot_request:
            return request.redirect('/my/plot-images')

        return request.render('pragati_resort.portal_plot_image_request_detail', {
            'req': plot_request,
            'page_name': 'plot_images',
        })