import io
import base64
import urllib.parse

from odoo import http, _
from odoo.http import request, content_disposition
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.exceptions import AccessError, UserError

try:
    import qrcode
except ImportError:
    qrcode = None


class PragatiDomesticHelperPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'my_domestic_helper_count' in counters:
            owner = self._get_my_owner()
            values['my_domestic_helper_count'] = request.env['pragati.domestic.helper'].sudo().search_count(
                [('customer_id', '=', owner.id)]
            ) if owner else 0
        return values

    # =========================================================
    # Helpers
    # =========================================================
    def _get_my_owner(self):
        partner = request.env.user.partner_id
        return request.env['pragati.customer'].sudo().search([('partner_id', '=', partner.id)], limit=1)

    def _get_my_helper(self, helper_id):
        owner = self._get_my_owner()
        try:
            helper_id = int(helper_id)
        except (TypeError, ValueError):
            raise AccessError("Invalid request.")
        helper = request.env['pragati.domestic.helper'].sudo().search(
            [('id', '=', helper_id), ('customer_id', '=', owner.id if owner else -1)], limit=1
        )
        if not helper:
            raise AccessError("Not allowed.")
        return helper

    def _domestic_helper_whatsapp_share_link(self, helper):
        base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
        download_url = f"{base_url}/my/domestic-helpers/{helper.id}/download"
        text = f"{helper.helper_name} ({dict(helper._fields['helper_type'].selection).get(helper.helper_type)}) " \
               f"Access QR Code: {download_url}"
        return 'https://wa.me/?text=' + urllib.parse.quote(text)

    def _generate_qr_png_bytes(self, value, box_size=10):
        if qrcode is None:
            raise UserError(_("The 'qrcode' Python package is not installed in this environment. "
                               "Install it with: pip install qrcode"))
        qr = qrcode.QRCode(border=2, box_size=box_size)
        qr.add_data(value)
        qr.make(fit=True)
        img = qr.make_image(fill_color='black', back_color='white')
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        return buf.getvalue()

    def _uploaded_file_b64(self, field_name):
        upload = request.httprequest.files.get(field_name)
        if not upload or not upload.filename:
            return False, False
        return base64.b64encode(upload.read()), upload.filename

    # =========================================================
    # LIST
    # =========================================================
    @http.route(['/my/domestic-helpers'], type='http', auth='user', website=True)
    def portal_domestic_helper_list(self, **kw):
        owner = self._get_my_owner()
        helpers = request.env['pragati.domestic.helper'].sudo().search(
            [('customer_id', '=', owner.id)], order='id desc'
        ) if owner else request.env['pragati.domestic.helper']

        return request.render('pragati_resort.portal_domestic_helper_list', {
            'owner': owner,
            'helpers': helpers,
            'page_name': 'domestic_helpers',
        })

    # =========================================================
    # NEW REQUEST
    # =========================================================
    @http.route(['/my/domestic-helpers/new'], type='http', auth='user', website=True, methods=['GET'])
    def portal_domestic_helper_new_form(self, **kw):
        owner = self._get_my_owner()
        return request.render('pragati_resort.portal_domestic_helper_form', {
            'owner': owner,
            'error': kw.get('error'),
            'page_name': 'domestic_helpers',
        })

    @http.route(['/my/domestic-helpers/new'], type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def portal_domestic_helper_new_submit(self, **post):
        owner = self._get_my_owner()
        if not owner:
            return request.redirect('/my/domestic-helpers')

        photo_b64, __ = self._uploaded_file_b64('photo')
        id_proof_b64, id_proof_filename = self._uploaded_file_b64('id_proof_document')

        required = ['helper_name', 'helper_type', 'mobile', 'id_proof_type', 'id_proof_number']
        if not all(post.get(f) for f in required) or not photo_b64:
            return request.redirect(
                '/my/domestic-helpers/new?error=' + urllib.parse.quote(
                    'Please fill in all required fields and upload a photo.')
            )

        helper = request.env['pragati.domestic.helper'].sudo().create({
            'customer_id': owner.id,
            'helper_name': post.get('helper_name'),
            'helper_type': post.get('helper_type'),
            'mobile': post.get('mobile'),
            'photo': photo_b64,
            'id_proof_type': post.get('id_proof_type'),
            'id_proof_number': post.get('id_proof_number'),
            'id_proof_document': id_proof_b64 or False,
            'id_proof_filename': id_proof_filename or False,
        })

        # REMOVED: helper.action_submit()
        # The record will now correctly stay in the 'draft' state so backend
        # staff can set the department before submitting it to approvers.

        return request.redirect(f'/my/domestic-helpers/{helper.id}')

    # =========================================================
    # DETAIL / STATUS PAGE
    # =========================================================
    @http.route(['/my/domestic-helpers/<int:helper_id>'], type='http', auth='user', website=True)
    def portal_domestic_helper_detail(self, helper_id, **kw):
        try:
            helper = self._get_my_helper(helper_id)
        except AccessError:
            return request.redirect('/my/domestic-helpers')

        return request.render('pragati_resort.portal_domestic_helper_detail', {
            'helper': helper,
            'share_link': self._domestic_helper_whatsapp_share_link(helper) if helper.qr_token else False,
            'page_name': 'domestic_helpers',
        })

    # =========================================================
    # GENERATE QR (only once approved)
    # =========================================================
    @http.route(['/my/domestic-helpers/<int:helper_id>/generate'], type='http', auth='user', website=True,
                methods=['POST'], csrf=True)
    def portal_domestic_helper_generate(self, helper_id, **kw):
        try:
            helper = self._get_my_helper(helper_id)
        except AccessError:
            return request.redirect('/my/domestic-helpers')

        if helper.state == 'approved':
            helper.action_generate_qr()

        return request.redirect(f'/my/domestic-helpers/{helper.id}')

    # =========================================================
    # DEACTIVATE
    # =========================================================
    @http.route(['/my/domestic-helpers/<int:helper_id>/deactivate'], type='http', auth='user', website=True,
                methods=['POST'], csrf=True)
    def portal_domestic_helper_deactivate(self, helper_id, **kw):
        try:
            helper = self._get_my_helper(helper_id)
        except AccessError:
            return request.redirect('/my/domestic-helpers')

        helper.action_deactivate()
        return request.redirect(f'/my/domestic-helpers/{helper.id}')

    # =========================================================
    # QR IMAGE (inline)
    # =========================================================
    @http.route(['/my/domestic-helpers/<int:helper_id>/image'], type='http', auth='user', website=True)
    def portal_domestic_helper_qr_image(self, helper_id, **kw):
        try:
            helper = self._get_my_helper(helper_id)
        except AccessError:
            return request.not_found()

        if not helper.qr_token:
            return request.not_found()

        png_bytes = self._generate_qr_png_bytes(helper.qr_token, box_size=8)
        headers = [
            ('Content-Type', 'image/png'),
            ('Content-Length', len(png_bytes)),
            ('Cache-Control', 'no-cache'),
        ]
        return request.make_response(png_bytes, headers=headers)

    # =========================================================
    # QR DOWNLOAD (attachment)
    # =========================================================
    @http.route(['/my/domestic-helpers/<int:helper_id>/download'], type='http', auth='user', website=True)
    def portal_domestic_helper_qr_download(self, helper_id, **kw):
        try:
            helper = self._get_my_helper(helper_id)
        except AccessError:
            return request.not_found()

        if not helper.qr_token:
            return request.not_found()

        png_bytes = self._generate_qr_png_bytes(helper.qr_token, box_size=12)
        safe_name = "".join(
            ch for ch in (helper.helper_name or 'helper') if ch.isalnum() or ch in (' ', '_', '-')
        ).strip().replace(' ', '_') or 'helper'
        filename = f"{safe_name}_QR.png"

        headers = [
            ('Content-Type', 'image/png'),
            ('Content-Length', len(png_bytes)),
            ('Content-Disposition', content_disposition(filename)),
        ]
        return request.make_response(png_bytes, headers=headers)

    # =========================================================
    # PHOTO (portal-safe)
    # =========================================================
    @http.route(['/my/domestic-helpers/<int:helper_id>/photo'], type='http', auth='user', website=True)
    def portal_domestic_helper_photo(self, helper_id, **kw):
        try:
            helper = self._get_my_helper(helper_id)
        except AccessError:
            return request.not_found()

        if not helper.photo:
            return request.not_found()

        image_bytes = base64.b64decode(helper.photo)
        headers = [
            ('Content-Type', 'image/png'),
            ('Content-Length', len(image_bytes)),
            ('Cache-Control', 'no-cache'),
        ]
        return request.make_response(image_bytes, headers=headers)
