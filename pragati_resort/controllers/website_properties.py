# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class PragatiWebsiteProperties(http.Controller):

    @http.route(['/properties'], type='http', auth="public", website=True)
    def properties_directory(self, **kw):
        # Fetch all properties securely for the public website
        # We order by venture_id so they group together nicely
        properties = request.env['pragati.property'].sudo().search([], order="venture_id, name")

        return request.render('pragati_resort.website_property_directory_page', {
            'properties': properties,
        })