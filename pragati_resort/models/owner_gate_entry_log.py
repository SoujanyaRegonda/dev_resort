from odoo import models, fields


class PragatiGateEntryLog(models.Model):
    _name = 'pragati.gate.entry.log'
    _description = 'Owner / Allowed Person Gate Entry Log'
    _order = 'entry_time desc'
    _rec_name = 'visitor_name'

    gate_id = fields.Many2one('pragati.security.gate.setup', string='Gate', required=True, index=True)
    guard_id = fields.Many2one('res.users', string='Scanned By (Guard)', required=True,
                                default=lambda self: self.env.user)

    customer_id = fields.Many2one(
        'pragati.customer', string='Owner', index=True,
        help="Set whenever the owner's own QR was scanned, or via the allowed person's owner "
             "reference when a family member's QR was scanned instead."
    )
    allowed_person_id = fields.Many2one('pragati.allowed.person', string='Family / Allowed Person', index=True)

    visitor_name = fields.Char(string='Visitor Name', required=True)
    relation_label = fields.Char(
        string='Relationship',
        help="'Owner' if the owner themselves was scanned, otherwise the allowed person's relationship."
    )

    qr_token = fields.Char(string='Scanned QR Token', readonly=True)
    entry_time = fields.Datetime(string='Entry Time', required=True, default=fields.Datetime.now)

    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)