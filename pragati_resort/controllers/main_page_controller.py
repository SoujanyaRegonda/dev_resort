from odoo import http
from odoo.http import request
from odoo.addons.web.controllers.home import Home


class PragatiPortalController(http.Controller):

    def _quick_actions(self):
        # name (exact label under the box) : url (redirect path) : icon key
        return [
            {'name': 'My properties', 'icon': 'properties', 'url': '/my/properties'},
            {'name': 'My Access', 'icon': 'access', 'url': '/my/access-qr'},
            {'name': 'Guest Entry', 'icon': 'guest', 'url': '/my/guest-entries'},
            {'name': 'Domestic helper request', 'icon': 'helper', 'url': '/my/domestic-helpers'},
            {'name': 'Plot images request', 'icon': 'plot', 'url': '/my/plot-images'},
            {'name': 'Service request', 'icon': 'service', 'url': '/my/complaints'},
            {'name': 'Helpdesk', 'icon': 'helpdesk', 'url': '/my/complaint-requests'},
            # TODO: give me the 8th box's name + redirect path and I'll add it here
        ]

    # ---------- Portal Home / Dashboard (post-login landing page) ----------
    @http.route(['/my/dashboard'], type='http', auth='user', website=True, sitemap=False)
    def portal_dashboard(self, **kw):
        actions = self._quick_actions()
        values = {
            'quick_actions': actions[:7],   # dashboard shows only 7
            'user': request.env.user,
        }
        return request.render('pragati_resort.portal_dashboard_template', values)

    # ---------- View More: shows ALL quick action boxes ----------
    @http.route(['/my/all-services'], type='http', auth='user', website=True, sitemap=False)
    def all_services(self, **kw):
        values = {
            'quick_actions': self._quick_actions(),  # full list (7 or 8 once you give me the last one)
            'user': request.env.user,
        }
        return request.render('pragati_resort.all_services_template', values)

    # ---------- My Properties ----------
    @http.route(['/my/properties'], type='http', auth='user', website=True, sitemap=False)
    def my_properties(self, **kw):
        return request.render('pragati_resort.generic_placeholder_template', {'page_title': 'My Properties'})

    # ---------- My Access (QR) ----------
    @http.route(['/my/access-qr'], type='http', auth='user', website=True, sitemap=False)
    def my_access(self, **kw):
        return request.render('pragati_resort.generic_placeholder_template', {'page_title': 'My Access'})

    # ---------- Guest Entry ----------
    @http.route(['/my/guest-entries'], type='http', auth='user', website=True, sitemap=False)
    def guest_entries(self, **kw):
        return request.render('pragati_resort.generic_placeholder_template', {'page_title': 'Guest Entry'})

    # ---------- Domestic Helper Request ----------
    @http.route(['/my/domestic-helpers'], type='http', auth='user', website=True, sitemap=False)
    def domestic_helpers(self, **kw):
        return request.render('pragati_resort.generic_placeholder_template', {'page_title': 'Domestic Helper Request'})

    # ---------- Plot Images ----------
    @http.route(['/my/plot-images'], type='http', auth='user', website=True, sitemap=False)
    def plot_images(self, **kw):
        return request.render('pragati_resort.generic_placeholder_template', {'page_title': 'Plot Images'})

    # ---------- Service Request ----------
    @http.route(['/my/complaints'], type='http', auth='user', website=True, sitemap=False)
    def complaints(self, **kw):
        return request.render('pragati_resort.generic_placeholder_template', {'page_title': 'Service Request'})

    # ---------- Helpdesk ----------
    @http.route(['/my/complaint-requests'], type='http', auth='user', website=True, sitemap=False)
    def complaint_requests(self, **kw):
        return request.render('pragati_resort.generic_placeholder_template', {'page_title': 'Helpdesk'})


class PragatiLoginRedirect(Home):
    """Redirect portal users straight to the Quick Actions dashboard after login,
    instead of Odoo's default /my."""

    @http.route()
    def web_login(self, redirect=None, *args, **kw):
        if request.httprequest.method == 'GET' and not redirect:
            redirect = '/my/dashboard'
        response = super(PragatiLoginRedirect, self).web_login(redirect=redirect, *args, **kw)
        return response