from odoo import models, fields, api, _
from datetime import datetime


class PragatiRoomRequest(models.Model):
    _name = 'pragati.room.request'
    _description = 'Complimentary Room Request'
    _inherit = ['mail.thread']
    _order = 'create_date desc'

    # Removed the translation _('New') here to prevent language mismatch bugs
    name = fields.Char(string='Request Ref', default='New', readonly=True, copy=False)
    partner_id = fields.Many2one('res.partner', string='Owner', required=True, tracking=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    room_type = fields.Selection([
        ('cottage', 'Cottage'),
        ('deluxe', 'Deluxe Room'),
        ('gvr', 'Garden View Room (GVR)'),
        ('lagoon1', 'Lagoon-1'),
        ('lagoon2', 'Lagoon-2')
    ], string='Room Type', required=True, tracking=True)

    num_rooms = fields.Integer(string='Number of Rooms', default=1, required=True, tracking=True)
    check_in = fields.Datetime(string='Check-In Date & Time', required=True, tracking=True)
    check_out = fields.Datetime(string='Check-Out Date & Time', required=True, tracking=True)

    total_nights = fields.Integer(string='Nights per Room', compute='_compute_nights', store=True)
    consumed_quota = fields.Integer(string='Total Quota Used', compute='_compute_nights', store=True,
                                    help="Nights per Room multiplied by Number of Rooms")

    request_year = fields.Integer(string='Year', compute='_compute_year', store=True)

    state = fields.Selection([
        ('draft', 'Requested (Pending)'),
        ('confirmed', 'Reservation Confirmed'),
        ('rejected', 'Rejected / Unavailable')
    ], string='Status', default='draft', tracking=True)

    @api.depends('check_in', 'check_out', 'num_rooms')
    def _compute_nights(self):
        """Calculates total days stayed and multiplies by rooms booked"""
        for req in self:
            if req.check_in and req.check_out:
                delta = req.check_out.date() - req.check_in.date()
                req.total_nights = max(delta.days, 1)  # Minimum 1 night
                req.consumed_quota = req.total_nights * req.num_rooms
            else:
                req.total_nights = 0
                req.consumed_quota = 0

    @api.depends('check_in')
    def _compute_year(self):
        for req in self:
            if req.check_in:
                req.request_year = req.check_in.year
            else:
                req.request_year = fields.Date.today().year

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                # FIXED: Added .sudo() so portal users can increment the sequence safely!
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pragati.room.request') or 'New'
        return super().create(vals_list)

    def action_confirm(self):
        self.write({'state': 'confirmed'})
        for rec in self:
            rec.message_post(
                body="Room Request has been Confirmed. The owner can now see the reservation on their portal.")

    def action_reject(self):
        self.write({'state': 'rejected'})
        for rec in self:
            rec.message_post(body="Room Request has been Rejected. Ensure you contact the owner to reschedule.")


