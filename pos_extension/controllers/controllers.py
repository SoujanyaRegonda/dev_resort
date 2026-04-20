# -*- coding: utf-8 -*-
# Migration Notes (Odoo 16 → Odoo 18):
# No changes required. All controller code was commented out in the original.
# The http.Controller scaffold is preserved exactly as-is.
# If controllers are needed in the future, uncomment and update as follows:
#   - Odoo 18 uses the same odoo.http module for controllers
#   - Route decorators and http.request are unchanged
#   - Auth options: 'public', 'user', 'none' are still valid in Odoo 18

# from odoo import http


# class PosExtension(http.Controller):
#     @http.route('/pos_extension/pos_extension', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/pos_extension/pos_extension/objects', auth='public')
#     def list(self, **kw):
#         return http.request.render('pos_extension.listing', {
#             'root': '/pos_extension/pos_extension',
#             'objects': http.request.env['pos_extension.pos_extension'].search([]),
#         })

#     @http.route('/pos_extension/pos_extension/objects/<model("pos_extension.pos_extension"):obj>', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('pos_extension.object', {
#             'object': obj
#         })
