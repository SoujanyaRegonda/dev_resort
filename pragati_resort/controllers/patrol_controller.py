import logging
import datetime
from dateutil.relativedelta import relativedelta
from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

IST_OFFSET = datetime.timedelta(hours=5, minutes=30)


# Overdue thresholds for the guard-facing pending-dues note.
VILLA_OVERDUE_MONTHS = 3
PLOT_OVERDUE_YEARS = 3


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
        # SCENARIO A: Owner's own QR scanned at an entry gate
        owner = request.env['pragati.customer'].sudo().search([('qr_token', '=', clean_token)], limit=1)
        if owner:
            result = self._log_gate_entry(owner=owner, allowed_person=None, guest=None, gate_id=gate_id)
            if result.get('status') == 'success':
                due_alert = self._get_owner_due_alert(owner)
                if due_alert:
                    result['due_alert'] = due_alert
            return result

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

        # SCENARIO D: A Domestic Helper / Driver pass scanned. Unlike the
        # guest pass, this QR never expires on its own — the only way it
        # stops working is if the owner explicitly deactivated it.
        helper = request.env['pragati.domestic.helper'].sudo().search([('qr_token', '=', clean_token)], limit=1)
        if helper:
            if helper.state == 'deactivated':
                return {
                    'status': 'error',
                    'message': f"This Domestic Helper pass for {helper.helper_name} has been deactivated "
                               f"by the owner. Entry denied."
                }
            if helper.state != 'active':
                return {
                    'status': 'error',
                    'message': f"This Domestic Helper pass for {helper.helper_name} is not active yet."
                }
            return self._log_gate_entry(
                owner=helper.customer_id, allowed_person=None, guest=None, gate_id=gate_id, domestic_helper=helper
            )

        # SCENARIO E: Physical Gate Patrol (unchanged from before)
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

        # SCENARIO F: Failure
        _logger.warning("FAILED SCAN: Token received was '%s'", clean_token)
        return {'status': 'error', 'message': 'SECURITY ALERT: Unrecognized or Fake QR Code!'}

    def _get_owner_due_alert(self, owner):
        """Returns a short note for the guard when this owner has a
        significantly overdue AMC due — more than 3 months for villas, or
        more than 3 years for plots — or False if there's nothing to flag.
        The overdue check (3 months / 3 years) only decides WHETHER to show
        a note; once triggered, the amount shown is the owner's FULL
        outstanding balance across all pending dues, not just the aged
        portion — so the owner sees their real total, not a partial figure.
        This is NEVER stored anywhere (not on the owner, not in the gate
        entry log) — it's computed fresh on every scan and only ever shown
        on the guard's screen for that one scan."""
        if not owner or not owner.partner_id:
            return False

        today = datetime.date.today()
        villa_cutoff = today - relativedelta(months=VILLA_OVERDUE_MONTHS)
        plot_cutoff = today - relativedelta(years=PLOT_OVERDUE_YEARS)

        Due = request.env['pragati.amc.due'].sudo()

        # Only used to decide whether to trigger the note at all, and to
        # build the "overdue since" wording below.
        overdue_dues = Due.search([
            ('partner_id', '=', owner.partner_id.id),
            ('state', 'in', ('pending', 'partial')),
            '|',
            '&', ('property_type', '=', 'villa'), ('due_date', '<=', villa_cutoff),
            '&', ('property_type', '=', 'plot'), ('due_date', '<=', plot_cutoff),
        ])
        if not overdue_dues:
            return False

        # The actual amount shown to the owner: EVERY pending due on their
        # property, not just the overdue slice.
        all_pending_dues = Due.search([
            ('partner_id', '=', owner.partner_id.id),
            ('state', 'in', ('pending', 'partial')),
        ])
        total_pending = sum(all_pending_dues.mapped('amount_residual'))

        villa_overdue = overdue_dues.filtered(lambda d: d.property_type == 'villa')
        plot_overdue = overdue_dues.filtered(lambda d: d.property_type == 'plot')

        period_bits = []
        if villa_overdue:
            months = sorted(set(villa_overdue.mapped('due_date')))
            month_labels = ', '.join(m.strftime('%b %Y') for m in months)
            period_bits.append(f"villa maintenance overdue since {month_labels}")
        if plot_overdue:
            years = sorted(set(d.year for d in plot_overdue.mapped('due_date')))
            year_labels = ', '.join(str(y) for y in years)
            period_bits.append(f"plot maintenance overdue since {year_labels}")

        period_text = ' and '.join(period_bits)

        return (f"Hi {owner.name}, your {period_text}. "
                f"Total pending due amount across your property is ₹{total_pending:,.2f}. "
                f"Please meet the CTC Department to clear this due.")

    def _log_gate_entry(self, owner, allowed_person, guest, gate_id, domestic_helper=None):
        """Logs a scan of an owner's, family member's, domestic helper's, or
        one-time guest pass's QR at an entry gate. Requires knowing which
        gate the guard is stationed at (unlike patrol-gate scans, a
        person's QR doesn't identify the gate itself) — either passed
        explicitly from the scan page's gate selector, or inferred if the
        guard is assigned to exactly one gate.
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
        elif domestic_helper:
            visitor_name = domestic_helper.helper_name
            relation_label = dict(
                domestic_helper._fields['helper_type'].selection
            ).get(domestic_helper.helper_type)
            scanned_token = domestic_helper.qr_token
            photo_source = domestic_helper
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
            'domestic_helper_id': domestic_helper.id if domestic_helper else False,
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

