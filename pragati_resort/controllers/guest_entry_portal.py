import base64
import io
from urllib.parse import quote

from PIL import Image, UnidentifiedImageError

from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class PragatiGuestEntryPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'guest_entry_count' in counters:
            owner = self._get_owner_for_current_user()
            values['guest_entry_count'] = len(owner.guest_entry_ids) if owner else 0
        return values

    def _get_owner_for_current_user(self):
        partner = request.env.user.partner_id
        return request.env['pragati.customer'].sudo().search([('partner_id', '=', partner.id)], limit=1)

    # =========================================================
    # LIST OF MY GUEST PASSES
    # =========================================================
    @http.route(['/my/guest-entries'], type='http', auth='user', website=True)
    def portal_my_guest_entries(self, **kw):
        owner = self._get_owner_for_current_user()
        guests = request.env['pragati.guest.entry'].sudo().search(
            [('customer_id', '=', owner.id)], order='create_date desc') if owner else request.env['pragati.guest.entry']

        return request.render('pragati_resort.portal_my_guest_entries', {
            'owner': owner,
            'guests': guests,
            'page_name': 'guest_entries',
        })

    # =========================================================
    # CREATE A NEW GUEST PASS
    # =========================================================
    @http.route(['/my/guest-entries/new'], type='http', auth='user', website=True, methods=['GET', 'POST'])
    def portal_guest_entry_create(self, **post):
        owner = self._get_owner_for_current_user()
        error = None

        if not owner:
            error = _("Your Owner Details record hasn't been set up yet. Please contact the resort office.")
        elif request.httprequest.method == 'POST':
            guest_name = (post.get('guest_name') or '').strip()
            mobile = (post.get('mobile') or '').strip()
            entry_type = post.get('entry_type') or 'single'
            try:
                member_count = int(post.get('member_count') or '1')
            except ValueError:
                member_count = 1
            photo_file = request.httprequest.files.get('photo')

            if not (guest_name and mobile and photo_file and photo_file.filename):
                error = _("Please fill in the guest's name, mobile number, and upload a photo.")
            elif entry_type == 'group' and member_count < 2:
                error = _("A Group entry needs at least 2 people. Choose Single Person for one visitor.")
            else:
                # Validate and normalize the photo ourselves first. Odoo's
                # Image field raises a hard, unhandled UserError deep in the
                # ORM if it can't decode whatever bytes it's given - by
                # opening it with Pillow here, a bad/corrupted/unsupported
                # file gets a clear, friendly message on the form instead of
                # a 500 error page, and a good-but-unusual file (odd color
                # profile, etc.) gets normalized into a clean PNG that Odoo
                # will always accept.
                raw_bytes = photo_file.read()
                clean_photo_b64 = None
                try:
                    img = Image.open(io.BytesIO(raw_bytes))
                    img.verify()
                    img = Image.open(io.BytesIO(raw_bytes)).convert('RGB')
                    buf = io.BytesIO()
                    img.save(buf, format='PNG')
                    clean_photo_b64 = base64.b64encode(buf.getvalue())
                except (UnidentifiedImageError, OSError):
                    error = _("That photo couldn't be read as a valid image. Please upload a JPG or PNG file.")

                if clean_photo_b64:
                    vals = {
                        'customer_id': owner.id,
                        'guest_name': guest_name,
                        'mobile': mobile,
                        'entry_type': entry_type,
                        'member_count': 1 if entry_type == 'single' else member_count,
                        'photo': clean_photo_b64,
                    }
                    new_guest = request.env['pragati.guest.entry'].sudo().create(vals)
                    return request.redirect(f'/my/guest-entries/{new_guest.id}')

        return request.render('pragati_resort.portal_guest_entry_form', {
            'page_name': 'guest_entries',
            'error': error,
            'guest_name': post.get('guest_name') or '',
            'mobile': post.get('mobile') or '',
            'entry_type': post.get('entry_type') or 'single',
            'member_count': post.get('member_count') or '1',
        })

    # =========================================================
    # VIEW / DOWNLOAD / SHARE A GUEST PASS'S QR
    # =========================================================
    @http.route(['/my/guest-entries/<int:guest_id>'], type='http', auth='user', website=True)
    def portal_guest_entry_detail(self, guest_id, **kw):
        owner = self._get_owner_for_current_user()
        guest = request.env['pragati.guest.entry'].sudo().search([
            ('id', '=', guest_id), ('customer_id', '=', owner.id if owner else 0)
        ])
        if not guest:
            return request.redirect('/my/guest-entries')

        whatsapp_url = False
        if guest.state == 'valid':
            base_url = request.httprequest.url_root.rstrip('/')
            img_url = f"{base_url}/pragati/qr/{guest.qr_token}?width=400"
            whatsapp_url = f"https://wa.me/?text={quote(f'Guest Pass for {guest.guest_name}: ' + img_url)}"

        return request.render('pragati_resort.portal_guest_entry_detail', {
            'guest': guest,
            'whatsapp_url': whatsapp_url,
            'page_name': 'guest_entries',
        })