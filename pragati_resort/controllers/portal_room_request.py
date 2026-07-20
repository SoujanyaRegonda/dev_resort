from odoo import http, _
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal
from datetime import datetime


class PragatiRoomRequestPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        partner = request.env.user.partner_id
        if 'room_request_count' in counters:
            values['room_request_count'] = request.env['pragati.room.request'].search_count(
                [('partner_id', '=', partner.id)])
        return values

    @http.route(['/my/room_requests'], type='http', auth="user", website=True)
    def portal_my_room_requests(self, **kw):
        partner = request.env.user.partner_id
        current_year = datetime.now().year

        # 1. Fetch all requests
        requests = request.env['pragati.room.request'].search([('partner_id', '=', partner.id)])

        # 2. Calculate Used Quota for CURRENT YEAR (Only Confirmed & Pending count against them)
        active_requests = requests.filtered(
            lambda r: r.state in ['draft', 'confirmed'] and r.request_year == current_year)
        used_nights = sum(active_requests.mapped('consumed_quota'))

        # Max limit is 3 per year
        balance = max(3 - used_nights, 0)

        values = {
            'page_name': 'room_requests',
            'requests': requests,
            'used_nights': used_nights,
            'balance': balance,
            'current_year': current_year,
        }
        return request.render("pragati_resort.portal_my_room_requests_list", values)

    @http.route(['/my/room_requests/create'], type='http', auth="user", website=True)
    def portal_room_request_create(self, **post):
        partner = request.env.user.partner_id
        current_year = datetime.now().year

        # Re-calculate balance to prevent URL spoofing
        requests = request.env['pragati.room.request'].search([('partner_id', '=', partner.id)])
        active_requests = requests.filtered(
            lambda r: r.state in ['draft', 'confirmed'] and r.request_year == current_year)
        used_nights = sum(active_requests.mapped('consumed_quota'))
        balance = max(3 - used_nights, 0)

        error_message = None

        if request.httprequest.method == 'POST':
            check_in_str = post.get('check_in')
            check_out_str = post.get('check_out')
            num_rooms = int(post.get('num_rooms', 1))
            occupancy_type = post.get('occupancy_type')
            num_adults = int(post.get('num_adults', 1) or 1)
            num_children = int(post.get('num_children', 0) or 0)

            # Convert HTML5 datetime-local string to Python Datetime
            check_in = datetime.strptime(check_in_str, '%Y-%m-%dT%H:%M')
            check_out = datetime.strptime(check_out_str, '%Y-%m-%dT%H:%M')

            # Calculate requested quota internally
            nights = (check_out.date() - check_in.date()).days
            nights = max(nights, 1)
            requested_quota = nights * num_rooms

            if requested_quota > balance:
                error_message = f"Insufficient quota! You requested {requested_quota} night(s), but you only have {balance} complimentary night(s) remaining for {current_year}."
            elif check_in >= check_out:
                error_message = "Invalid dates: Check-Out time must be after Check-In time."
            elif not occupancy_type:
                error_message = "Please select an Occupancy Type."
            elif num_adults < 1:
                error_message = "Number of Adults must be at least 1."
            else:
                # Success! Create Request.
                request.env['pragati.room.request'].sudo().create({
                    'partner_id': partner.id,
                    'room_type': post.get('room_type'),
                    'occupancy_type': occupancy_type,
                    'num_adults': num_adults,
                    'num_children': num_children,
                    'num_rooms': num_rooms,
                    'check_in': check_in,
                    'check_out': check_out,
                })
                return request.redirect('/my/room_requests')

        return request.render("pragati_resort.portal_my_room_request_form", {
            'page_name': 'room_requests',
            'balance': balance,
            'error': error_message
        })