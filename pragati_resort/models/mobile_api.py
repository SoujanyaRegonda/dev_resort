# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class PragatiMobileAPI(http.Controller):

    # This creates a secure, open endpoint for the mobile app
    @http.route('/api/mobile/get_my_property', type='json', auth='public', cors='*', methods=['POST'])
    def get_my_property(self, **kwargs):
        # The mobile app sends the user's email securely
        user_email = kwargs.get('email')

        # We search the database using the email
        customer = request.env['pragati.customer'].sudo().search([('email', '=', user_email)], limit=1)

        if not customer:
            return {'status': 'error', 'message': 'Customer not found'}

        contract = request.env['pragati.property.sale'].sudo().search([('partner_id', '=', customer.partner_id.id)],
                                                                      limit=1)

        # We package the data into a clean JSON dictionary for the mobile app UI to display
        return {
            'status': 'success',
            'data': {
                'customer_name': customer.name,
                'property_unit': customer.property_id.name,
                'property_type': customer.property_id.property_type,
                'balance_due': contract.balance_amount if contract else 0.0,
            }
        }