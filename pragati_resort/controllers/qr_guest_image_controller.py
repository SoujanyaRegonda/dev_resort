import io
import logging

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

try:
    import qrcode
except ImportError:  # pragma: no cover
    qrcode = None


class PragatiQrImageController(http.Controller):

    # =========================================================
    # SHARED QR CODE IMAGE ENDPOINT
    # Used by both the "My Access QR" (owner/allowed person) and
    # "Guest Entries" portal pages, instead of depending on Odoo's
    # internal /report/barcode/ route.
    # =========================================================
    @http.route(['/pragati/qr/<string:token>'], type='http', auth='public', website=False, csrf=False)
    def pragati_qr_image(self, token, width=220, **kw):
        try:
            size = max(80, min(int(width), 1000))
        except (TypeError, ValueError):
            size = 220

        if qrcode is None:
            _logger.error(
                "The 'qrcode' Python package is not installed in this Odoo environment. "
                "Install it with: pip install qrcode[pil]"
            )
            return request.make_response(
                "QR generation is unavailable: the 'qrcode' Python package isn't installed on the server.",
                headers=[('Content-Type', 'text/plain')],
                status=500,
            )

        qr = qrcode.QRCode(border=1, box_size=max(2, size // 30))
        qr.add_data(str(token))
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white").resize((size, size))

        buf = io.BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)

        return request.make_response(
            buf.read(),
            headers=[
                ('Content-Type', 'image/png'),
                ('Cache-Control', 'no-store'),
            ],
        )