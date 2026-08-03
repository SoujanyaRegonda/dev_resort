import logging
import datetime
from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

IST_OFFSET = datetime.timedelta(hours=5, minutes=30)


class SecurityPatrolController(http.Controller):

    @http.route('/security/patrol/scan', type='http', auth='user', website=True)
    def patrol_scan_interface(self, **kw):
        my_gates = request.env['pragati.security.gate.setup'].sudo().search(
            [('guard_ids', 'in', [request.env.user.id])]
        )
        return request.render('pragati_resort.patrol_scan_template', {
            'my_gates': my_gates,
        })

    @http.route('/security/patrol/submit', type='json', auth='user')
    def patrol_submit(self, qr_token, lat, lng, gate_id=None):
        clean_token = str(qr_token).strip()
        latitude = float(lat) if lat else 0.0
        longitude = float(lng) if lng else 0.0

        # SCENARIO A: Owner's own QR scanned at an entry gate
        owner = request.env['pragati.customer'].sudo().search([('qr_token', '=', clean_token)], limit=1)
        if owner:
            return self._log_gate_entry(owner=owner, allowed_person=None, guest=None, gate_id=gate_id)

        # SCENARIO B: A family member / allowed person's QR scanned
        person = request.env['pragati.allowed.person'].sudo().search([('qr_token', '=', clean_token)], limit=1)
        if person:
            return self._log_gate_entry(owner=person.customer_id, allowed_person=person, guest=None, gate_id=gate_id)

        # SCENARIO C: A one-time-use Guest Entry QR scanned
        guest = request.env['pragati.guest.entry'].sudo().search([('qr_token', '=', clean_token)], limit=1)
        if guest:
            if guest.state == 'used':
                when = (guest.used_at + IST_OFFSET).strftime("%d %b %Y, %I:%M %p") if guest.used_at else 'earlier'
                where = f" at {guest.used_gate_id.name}" if guest.used_gate_id else ""
                return {
                    'status': 'error',
                    'message': f"This Guest QR was already used on {when}{where}. "
                               f"It is valid for one entry only."
                }
            return self._log_gate_entry(owner=guest.customer_id, allowed_person=None, guest=guest, gate_id=gate_id)

        # SCENARIO D: Physical Gate Patrol (unchanged from before)
        gate = request.env['pragati.security.gate'].sudo().search([('qr_token', '=', clean_token)], limit=1)
        if gate:
            log = request.env['pragati.security.patrol.log'].sudo().create({
                'gate_id': gate.id,
                'user_id': request.env.user.id,
                'latitude': latitude,
                'longitude': longitude,
                'status': 'success'
            })
            return {
                'status': 'success',
                'scan_type': 'patrol',
                'gate_name': f"Gate Patrolled: {gate.name}",
                'guard_name': request.env.user.name,
                'time': (log.scan_time + IST_OFFSET).strftime("%d %b %Y, %I:%M %p")
            }

        # SCENARIO E: Failure
        _logger.warning("FAILED SCAN: Token received was '%s'", clean_token)
        return {'status': 'error', 'message': 'SECURITY ALERT: Unrecognized or Fake QR Code!'}

    def _log_gate_entry(self, owner, allowed_person, guest, gate_id):
        """Logs a scan of an owner's, family member's, or one-time guest
        pass's QR at an entry gate. Requires knowing which gate the guard is
        stationed at (unlike patrol-gate scans, a person's QR doesn't
        identify the gate itself) — either passed explicitly from the scan
        page's gate selector, or inferred if the guard is assigned to
        exactly one gate.
        """
        GateSetup = request.env['pragati.security.gate.setup'].sudo()
        entry_gate = False

        if gate_id:
            try:
                entry_gate = GateSetup.browse(int(gate_id)).exists()
            except (TypeError, ValueError):
                entry_gate = False

        if not entry_gate:
            my_gates = GateSetup.search([('guard_ids', 'in', [request.env.user.id])])
            if len(my_gates) == 1:
                entry_gate = my_gates
            else:
                return {
                    'status': 'error',
                    'message': 'Please select which gate you are stationed at before scanning.'
                }

        if request.env.user.id not in entry_gate.guard_ids.ids:
            return {
                'status': 'error',
                'message': "You aren't an assigned guard for this gate."
            }

        if guest:
            visitor_name = guest.guest_name
            relation_label = f"Guest (Group of {guest.member_count})" if guest.entry_type == 'group' else 'Guest'
            scanned_token = guest.qr_token
            photo_source = guest
        elif allowed_person:
            visitor_name = allowed_person.name
            relation_label = dict(allowed_person._fields['relation'].selection).get(allowed_person.relation)
            scanned_token = allowed_person.qr_token
            photo_source = allowed_person
        else:
            visitor_name = owner.name
            relation_label = 'Owner'
            scanned_token = owner.qr_token
            photo_source = owner

        log = request.env['pragati.gate.entry.log'].sudo().create({
            'gate_id': entry_gate.id,
            'guard_id': request.env.user.id,
            'customer_id': owner.id if owner else False,
            'allowed_person_id': allowed_person.id if allowed_person else False,
            'guest_id': guest.id if guest else False,
            'visitor_name': visitor_name,
            'relation_label': relation_label,
            'qr_token': scanned_token,
        })

        if guest:
            guest.action_mark_used(gate=entry_gate, guard=request.env.user, entry_log=log)

        return {
            'status': 'success',
            'scan_type': 'entry',
            'gate_name': f"{visitor_name} ({relation_label}) — {entry_gate.name}",
            'guard_name': request.env.user.name,
            'time': (log.entry_time + IST_OFFSET).strftime("%d %b %Y, %I:%M %p"),
            'photo': self._photo_data_uri(photo_source),
        }

    def _photo_data_uri(self, record):
        """Returns the record's `photo` (an Odoo Image field, already
        base64-encoded) as a data URI the browser can drop straight into an
        <img src="...">, or False if there's no photo."""
        if not record or not record.photo:
            return False
        raw = record.photo
        if isinstance(raw, bytes):
            raw = raw.decode()
        return f"data:image/png;base64,{raw}"