import io
import uuid
import urllib.parse
import base64

from odoo import http
from odoo.http import request, content_disposition
from odoo.addons.portal.controllers.portal import CustomerPortal
from odoo.exceptions import AccessError, UserError

try:
    import qrcode
except ImportError:
    qrcode = None


class PragatiCustomerQrPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if 'my_qr_count' in counters:
            partner = request.env.user.partner_id
            owner = request.env['pragati.customer'].sudo().search([('partner_id', '=', partner.id)], limit=1)
            values['my_qr_count'] = (1 + len(owner.allowed_person_ids)) if owner else 0
        return values

    # =========================================================
    # Helpers
    # =========================================================
    def _get_my_owner(self):
        partner = request.env.user.partner_id
        return request.env['pragati.customer'].sudo().search([('partner_id', '=', partner.id)], limit=1)

    def _get_qr_target(self, owner, target_model, target_id):
        """Resolve either the owner record itself ('owner') or one of the
        owner's allowed persons ('person'), after checking it really
        belongs to this owner. Raises AccessError otherwise."""
        try:
            target_id = int(target_id)
        except (TypeError, ValueError):
            raise AccessError("Invalid target.")

        if target_model == 'owner':
            if not owner or owner.id != target_id:
                raise AccessError("Not allowed.")
            return owner

        if target_model == 'person':
            person = owner.allowed_person_ids.filtered(lambda p: p.id == target_id) if owner else False
            if not person:
                raise AccessError("Not allowed.")
            return person

        raise AccessError("Invalid target.")

    def _whatsapp_share_link(self, record, label):
        base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url', '')
        model_key = 'owner' if record._name == 'pragati.customer' else 'person'
        download_url = f"{base_url}/my/access-qr/download?target_model={model_key}&target_id={record.id}"
        text = f"{label} Access QR Code: {download_url}"
        return 'https://wa.me/?text=' + urllib.parse.quote(text)

    def _generate_qr_png_bytes(self, value, box_size=10):
        """Renders a QR code to PNG bytes using the 'qrcode' + Pillow
        libraries directly. Deliberately does NOT go through Odoo's
        /report/barcode (ir.actions.report.barcode), because that route
        depends on reportlab's renderPM rasterizer, which on some
        environments fails with:
            RenderPMError: cannot import desired renderPM backend rlPyCairo
        Generating the PNG ourselves avoids that dependency entirely.
        """
        if qrcode is None:
            raise UserError(
                "The 'qrcode' Python package is not installed in this environment. "
                "Install it with: pip install qrcode"
            )
        qr = qrcode.QRCode(border=2, box_size=box_size)
        qr.add_data(value)
        qr.make(fit=True)
        img = qr.make_image(fill_color='black', back_color='white')
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        return buf.getvalue()

    # =========================================================
    # MY ACCESS QR CODES (list page)
    # =========================================================
    @http.route(['/my/access-qr'], type='http', auth='user', website=True)
    def portal_my_access_qr(self, **kw):
        owner = self._get_my_owner()

        qr_share_links = {}
        if owner:
            if owner.qr_token:
                qr_share_links[owner.id] = self._whatsapp_share_link(owner, f"{owner.name} (Owner)")
            for person in owner.allowed_person_ids:
                if person.qr_token:
                    qr_share_links[person.id] = self._whatsapp_share_link(person, person.name)

        return request.render('pragati_resort.portal_my_access_qr', {
            'owner': owner,
            'qr_share_links': qr_share_links,
            'page_name': 'access_qr',
        })

    # =========================================================
    # SINGLE QR — dedicated full page, for showing at the gate
    # =========================================================
    @http.route(['/my/access-qr/view'], type='http', auth='user', website=True)
    def portal_view_single_qr(self, target_model=None, target_id=None, **kw):
        owner = self._get_my_owner()
        try:
            record = self._get_qr_target(owner, target_model, target_id)
        except AccessError:
            return request.redirect('/my/access-qr')

        is_owner = target_model == 'owner'
        label = 'Owner' if is_owner else dict(record._fields['relation'].selection).get(record.relation)

        return request.render('pragati_resort.portal_my_access_qr_single', {
            'record': record,
            'target_model': target_model,
            'label': label,
            'share_link': self._whatsapp_share_link(record, record.name) if record.qr_token else False,
            'page_name': 'access_qr',
        })

    # =========================================================
    # GENERATE / REGENERATE
    # =========================================================
    @http.route(['/my/access-qr/generate'], type='http', auth='user', website=True, methods=['POST'], csrf=True)
    def portal_generate_qr(self, target_model=None, target_id=None, **kw):
        owner = self._get_my_owner()
        try:
            record = self._get_qr_target(owner, target_model, target_id)
        except AccessError:
            return request.redirect('/my/access-qr')

        if not record.qr_token:
            record.write({'qr_token': str(uuid.uuid4())})

        return request.redirect(request.httprequest.referrer or '/my/access-qr')

    # =========================================================
    # QR IMAGE (inline <img> source)
    # =========================================================
    @http.route(['/my/access-qr/image'], type='http', auth='user', website=True)
    def portal_qr_image(self, target_model=None, target_id=None, **kw):
        owner = self._get_my_owner()
        try:
            record = self._get_qr_target(owner, target_model, target_id)
        except AccessError:
            return request.not_found()

        if not record.qr_token:
            return request.not_found()

        png_bytes = self._generate_qr_png_bytes(record.qr_token, box_size=8)
        headers = [
            ('Content-Type', 'image/png'),
            ('Content-Length', len(png_bytes)),
            ('Cache-Control', 'no-cache'),
        ]
        return request.make_response(png_bytes, headers=headers)

    # =========================================================
    # QR DOWNLOAD (forces a file download)
    # =========================================================
    @http.route(['/my/access-qr/download'], type='http', auth='user', website=True)
    def portal_download_qr(self, target_model=None, target_id=None, **kw):
        owner = self._get_my_owner()
        try:
            record = self._get_qr_target(owner, target_model, target_id)
        except AccessError:
            return request.not_found()

        if not record.qr_token:
            return request.not_found()

        png_bytes = self._generate_qr_png_bytes(record.qr_token, box_size=12)

        safe_name = "".join(
            ch for ch in (record.name or 'qr') if ch.isalnum() or ch in (' ', '_', '-')
        ).strip().replace(' ', '_') or 'qr'
        filename = f"{safe_name}_QR.png"

        headers = [
            ('Content-Type', 'image/png'),
            ('Content-Length', len(png_bytes)),
            ('Content-Disposition', content_disposition(filename)),
        ]
        return request.make_response(png_bytes, headers=headers)

    # =========================================================
    # PERSON / OWNER PHOTO (portal-safe, sudo'd + ownership-checked)
    # =========================================================
    @http.route(['/my/access-qr/photo'], type='http', auth='user', website=True)
    def portal_qr_photo(self, target_model=None, target_id=None, **kw):
        owner = self._get_my_owner()
        try:
            record = self._get_qr_target(owner, target_model, target_id)
        except AccessError:
            return request.not_found()

        if not record.photo:
            return request.not_found()

        image_bytes = base64.b64decode(record.photo)
        headers = [
            ('Content-Type', 'image/png'),
            ('Content-Length', len(image_bytes)),
            ('Cache-Control', 'no-cache'),
        ]
        return request.make_response(image_bytes, headers=headers)