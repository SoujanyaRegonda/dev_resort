# -*- coding: utf-8 -*-
from odoo import models, fields, api


class PragatiSecurityGateSetup(models.Model):
    _name = 'pragati.security.gate.setup'
    _description = 'Security Gate Setup (Entry / Access Gates)'
    _inherit = ['mail.thread']
    _order = 'name'

    # NOTE: This model is intentionally separate from pragati.security.gate
    # (used for guard patrol QR scanning). This one is for configuring which
    # entry gates exist for owner/guest access, and which guards are
    # assigned to operate each one.

    name = fields.Char(string='Gate Name', required=True, tracking=True,
                        placeholder="e.g. Main Entrance Gate")
    location = fields.Text(string='Location Details', tracking=True)
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    # Many2many: a gate can have several guards assigned to it, and a guard
    # can be assigned to more than one gate.
    guard_ids = fields.Many2many(
        'res.users', 'pragati_gate_setup_guard_rel', 'gate_setup_id', 'user_id',
        string='Assigned Security Guards', tracking=True,
        help="Guards allowed to operate/verify entries at this gate. "
             "A guard can be assigned to more than one gate."
    )
    guard_count = fields.Integer(string='Guards Assigned', compute='_compute_guard_count')

    @api.depends('guard_ids')
    def _compute_guard_count(self):
        for rec in self:
            rec.guard_count = len(rec.guard_ids)






class PragatiSecurityGateSetupExt(models.Model):
    _inherit = 'pragati.security.gate.setup'

    entry_log_ids = fields.One2many('pragati.gate.entry.log', 'gate_id', string='Entry Logs')
    entry_log_count = fields.Integer(string='Entry Logs', compute='_compute_entry_log_count')

    def _compute_entry_log_count(self):
        for gate in self:
            gate.entry_log_count = len(gate.entry_log_ids)

    def action_view_entry_logs(self):
        self.ensure_one()
        # NOTE: adjust the module prefix below ('pragati_resort') if your
        # module's technical name differs.
        action = self.env['ir.actions.act_window']._for_xml_id(
            'pragati_resort.action_pragati_gate_entry_log'
        )
        action['domain'] = [('gate_id', '=', self.id)]
        action['context'] = {'default_gate_id': self.id}
        return action