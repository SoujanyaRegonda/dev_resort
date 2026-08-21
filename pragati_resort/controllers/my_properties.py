from odoo import http
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class PragatiMyPropertiesPortal(CustomerPortal):
    """A property belongs to a customer the moment an AMC Billing Contract
    (pragati.property.sale) exists on their name - there is no separate
    ownership-approval step. This controller simply lists that customer's
    own contracts, grouped for a clean "which properties are mine" view."""

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        partner = request.env.user.partner_id
        if 'my_property_count' in counters:
            values['my_property_count'] = request.env['pragati.property.sale'].sudo().search_count(
                [('partner_id', '=', partner.id)])
        return values

    @http.route(['/my/properties'], type='http', auth='user', website=True)
    def portal_my_properties(self, **kw):
        partner = request.env.user.partner_id
        Contract = request.env['pragati.property.sale']
        contracts = Contract.sudo().search(
            [('partner_id', '=', partner.id)], order='create_date desc')

        plot_count = len(contracts.filtered(lambda c: c.property_type == 'plot'))
        villa_count = len(contracts.filtered(lambda c: c.property_type == 'villa'))
        active_count = len(contracts.filtered(lambda c: c.state == 'active'))

        # Selection labels are resolved here (not in QWeb) because
        # `property_type` is a *related* Selection field: its `.selection`
        # attribute is a resolver function, not a plain list, so
        # `dict(field.selection)` breaks in the template. This is the
        # documented safe way to read selection labels for any field,
        # related or not.
        property_type_labels = dict(
            Contract._fields['property_type']._description_selection(request.env))
        state_labels = dict(
            Contract._fields['state']._description_selection(request.env))

        return request.render('pragati_resort.portal_my_properties', {
            'partner': partner,
            'contracts': contracts,
            'plot_count': plot_count,
            'villa_count': villa_count,
            'active_count': active_count,
            'property_type_labels': property_type_labels,
            'state_labels': state_labels,
            'page_name': 'my_properties',
        })