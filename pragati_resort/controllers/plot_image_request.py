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

    def _get_plot_contracts(self, owner):
        """This owner's AMC Contracts for Plot properties - the exact same
        gate used by the 'My Properties' page. A property is the owner's
        the moment a contract exists on their name; no separate approval
        step is needed."""
        if not owner:
            return request.env['pragati.property.sale']
        return request.env['pragati.property.sale'].sudo().search([
            ('partner_id', '=', owner.partner_id.id),
            ('property_type', '=', 'plot'),
        ], order='id desc')

    # =========================================================
    # LIST OF MY LIVE PLOT IMAGE REQUESTS
    # =========================================================
    @http.route(['/my/plot-images'], type='http', auth='user', website=True)
    def portal_my_plot_image_requests(self, **kw):
        owner = self._get_owner_for_current_user()
        Request = request.env['pragati.plot.image.request']
        requests = Request.sudo().search(
            [('customer_id', '=', owner.id)], order='id desc') if owner else Request

        new_count = len(requests.filtered(lambda r: r.state == 'new'))
        in_progress_count = len(requests.filtered(lambda r: r.state == 'in_progress'))
        completed_count = len(requests.filtered(lambda r: r.state == 'completed'))

        # Resolved here, not in QWeb, the same safe way as elsewhere in this
        # module - `dict(field.selection)` breaks for related Selection
        # fields since `.selection` can be a resolver function rather than
        # a plain list; `_description_selection(env)` handles both cases.
        state_labels = dict(Request._fields['state']._description_selection(request.env))

        return request.render('pragati_resort.portal_my_plot_image_requests', {
            'owner': owner,
            'requests': requests,
            'new_count': new_count,
            'in_progress_count': in_progress_count,
            'completed_count': completed_count,
            'state_labels': state_labels,
            'page_name': 'plot_images',
        })

    # =========================================================
    # NEW REQUEST
    # =========================================================
    @http.route(['/my/plot-images/new'], type='http', auth='user', website=True, methods=['GET', 'POST'])
    def portal_plot_image_request_create(self, **post):
        owner = self._get_owner_for_current_user()
        plot_contracts = self._get_plot_contracts(owner)
        error = None

        if not owner:
            error = _("Your Owner Details record hasn't been set up yet. Please contact the resort office.")
        elif not plot_contracts:
            error = _("You don't have any Plot AMC Contracts yet, so a live image request can't be submitted.")
        elif request.httprequest.method == 'POST':
            contract_id = post.get('contract_id')
            customer_notes = (post.get('customer_notes') or '').strip()

            selected = plot_contracts.filtered(lambda r: str(r.id) == contract_id)
            if not selected:
                error = _("Please select one of your Plot properties.")
            elif selected.property_type != 'plot':
                error = _("Live Plot Images can only be requested for a Plot property. "
                           "\"%s\" is a Villa - please select a Plot instead.") % (selected.property_id.name or '')
            else:
                new_request = request.env['pragati.plot.image.request'].sudo().create({
                    'customer_id': owner.id,
                    'contract_id': selected.id,
                    'customer_notes': customer_notes,
                })
                return request.redirect(f'/my/plot-images/{new_request.id}')

        property_type_labels = dict(
            request.env['pragati.property.sale']._fields['property_type']._description_selection(request.env)
        )

        return request.render('pragati_resort.portal_plot_image_request_form', {
            'page_name': 'plot_images',
            'plot_contracts': plot_contracts,
            'property_type_labels': property_type_labels,
            'error': error,
            'selected_contract': post.get('contract_id'),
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