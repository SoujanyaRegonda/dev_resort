import uuid
from odoo import models, fields, api, _


class PragatiSecurityGate(models.Model):
    _name = 'pragati.security.gate'
    _description = 'Security Patrol Gate'

    name = fields.Char('Gate Name', required=True, placeholder="e.g. PGV Maingate")
    qr_token = fields.Char('QR Token', default=lambda self: str(uuid.uuid4()), readonly=True, copy=False)
    notes = fields.Text('Location Details')


class PragatiPatrolLog(models.Model):
    _name = 'pragati.security.patrol.log'
    _description = 'Security Patrol Log'
    _order = 'scan_time desc'

    # THIS IS THE FIELD ODOO WAS LOOKING FOR!
    scan_type = fields.Selection([
        ('gate', 'Gate Patrol'),
        ('owner', 'Owner Entry'),
        ('guest', 'Guest/Family Entry')
    ], string='Scan Type', required=True, readonly=True, default='gate')

    gate_id = fields.Many2one('pragati.security.gate', string='Patrolled Gate', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Scanned Person', readonly=True)
    user_id = fields.Many2one('res.users', string='Scanned By', default=lambda self: self.env.user, required=True,
                              readonly=True)
    scan_time = fields.Datetime('Scan Timestamp', default=fields.Datetime.now, required=True, readonly=True)

    latitude = fields.Float('Latitude', digits=(10, 7), readonly=True)
    longitude = fields.Float('Longitude', digits=(10, 7), readonly=True)
    map_link = fields.Char('Google Maps Link', compute='_compute_map_link')

    status = fields.Selection([
        ('success', 'Verified'),
        ('failed', 'Failed / Invalid')
    ], string="Status", default="success", readonly=True)

    @api.depends('latitude', 'longitude')
    def _compute_map_link(self):
        for log in self:
            if log.latitude and log.longitude:
                log.map_link = f"https://www.google.com/maps/search/?api=1&query={log.latitude},{log.longitude}"
            else:
                log.map_link = False

    def action_open_map(self):
        self.ensure_one()
        if self.map_link:
            return {
                'type': 'ir.actions.act_url',
                'url': self.map_link,
                'target': 'new',
            }

        
# import uuid
# from odoo import models, fields, api, _
#
#
# class PragatiSecurityGate(models.Model):
#     _name = 'pragati.security.gate'
#     _description = 'Security Patrol Gate'
#
#     name = fields.Char('Gate Name', required=True, placeholder="e.g. PGV Maingate")
#     # A unique hidden token embedded in the QR code to prevent guards from cheating
#     qr_token = fields.Char('QR Token', default=lambda self: str(uuid.uuid4()), readonly=True, copy=False)
#
#     notes = fields.Text('Location Details')
#
#
# class PragatiPatrolLog(models.Model):
#     _name = 'pragati.security.patrol.log'
#     _description = 'Security Patrol Log'
#     _order = 'scan_time desc'
#
#     gate_id = fields.Many2one('pragati.security.gate', string='Patrolled Gate', required=True, readonly=True)
#     user_id = fields.Many2one('res.users', string='Security Guard', default=lambda self: self.env.user, required=True,
#                               readonly=True)
#
#     scan_time = fields.Datetime('Scan Timestamp', default=fields.Datetime.now, required=True, readonly=True)
#
#     latitude = fields.Float('Latitude', digits=(10, 7), readonly=True)
#     longitude = fields.Float('Longitude', digits=(10, 7), readonly=True)
#
#     # Automatically generates a clickable Google Maps link based on the GPS coordinates!
#     map_link = fields.Char('Google Maps Link', compute='_compute_map_link')
#
#     status = fields.Selection([
#         ('success', 'Verified Patrol'),
#         ('failed', 'Failed / Invalid')
#     ], string="Status", default="success", readonly=True)
#
#     @api.depends('latitude', 'longitude')
#     def _compute_map_link(self):
#         for log in self:
#             if log.latitude and log.longitude:
#                 # Creates a direct link to drop a pin on Google Maps
#                 log.map_link = f"https://www.google.com/maps/search/?api=1&query={log.latitude},{log.longitude}"
#             else:
#                 log.map_link = False
#
#     def action_open_map(self):
#         """ Button action to open the map link in a new tab """
#         self.ensure_one()
#         if self.map_link:
#             return {
#                 'type': 'ir.actions.act_url',
#                 'url': self.map_link,
#                 'target': 'new',
#             }