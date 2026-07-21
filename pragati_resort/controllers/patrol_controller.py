import logging
from odoo import http
from odoo.http import request
import datetime

_logger = logging.getLogger(__name__)

class SecurityPatrolController(http.Controller):

    @http.route('/security/patrol/scan', type='http', auth='user', website=True)
    def patrol_scan_interface(self, **kw):
        return request.render('pragati_resort.patrol_scan_template')

    @http.route('/security/patrol/submit', type='json', auth='user')
    def patrol_submit(self, qr_token, lat, lng):
        clean_token = str(qr_token).strip()
        latitude = float(lat) if lat else 0.0
        longitude = float(lng) if lng else 0.0

        # SCENARIO 1: Owner Default QR
        if clean_token.startswith("OWNER-"):
            parts = clean_token.split('-')
            if len(parts) >= 2:
                partner_id = int(parts[1])
                owner = request.env['res.partner'].sudo().browse(partner_id)
                if owner.exists():
                    log = request.env['pragati.security.patrol.log'].sudo().create({
                        'scan_type': 'owner',
                        'partner_id': owner.id,
                        'user_id': request.env.user.id,
                        'latitude': latitude,
                        'longitude': longitude,
                        'status': 'success'
                    })
                    return {
                        'status': 'success',
                        'gate_name': f"Owner Verified: {owner.name}",
                        'guard_name': request.env.user.name,
                        'time': (log.scan_time + datetime.timedelta(hours=5, minutes=30)).strftime("%d %b %Y, %I:%M %p")
                    }

        # SCENARIO 2: Guest / Family Pass
        guest = request.env['pragati.family.member'].sudo().search([('qr_token', '=', clean_token)], limit=1)
        if guest:
            log = request.env['pragati.security.patrol.log'].sudo().create({
                'scan_type': 'guest',
                'partner_id': guest.partner_id.id, # Keep the owner link so we know who invited them
                'guest_id': guest.id,              # NEW: Save the exact guest who entered!
                'user_id': request.env.user.id,
                'latitude': latitude,
                'longitude': longitude,
                'status': 'success'
            })
            return {
                'status': 'success',
                'gate_name': f"Guest Verified: {guest.name} ({guest.relation.capitalize()})",
                'guard_name': request.env.user.name,
                'time': (log.scan_time + datetime.timedelta(hours=5, minutes=30)).strftime("%d %b %Y, %I:%M %p")
            }

        # SCENARIO 3: Physical Gate Patrol
        gate = request.env['pragati.security.gate'].sudo().search([('qr_token', '=', clean_token)], limit=1)
        if gate:
            log = request.env['pragati.security.patrol.log'].sudo().create({
                'scan_type': 'gate',
                'gate_id': gate.id,
                'user_id': request.env.user.id,
                'latitude': latitude,
                'longitude': longitude,
                'status': 'success'
            })
            return {
                'status': 'success',
                'gate_name': f"Gate Patrolled: {gate.name}",
                'guard_name': request.env.user.name,
                'time': (log.scan_time + datetime.timedelta(hours=5, minutes=30)).strftime("%d %b %Y, %I:%M %p")
            }

        # SCENARIO 4: Failure
        _logger.warning("FAILED SCAN: Token received was '%s'", clean_token)
        return {'status': 'error', 'message': 'SECURITY ALERT: Unrecognized or Fake QR Code!'}
