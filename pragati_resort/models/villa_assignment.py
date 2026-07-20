# -*- coding: utf-8 -*-
from odoo import models, fields, api, _


class PragatiVillaAssignment(models.Model):
    _name = 'pragati.villa.assignment'
    _description = 'Villa Tenant Assignment'
    _inherit = ['mail.thread']
    _order = 'tenancy_start_date desc, id desc'

    name = fields.Char(string='Assignment Ref', default=lambda self: _('New'), readonly=True, copy=False)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    # 1. Tenant / Guest Details (from res.partner)
    partner_id = fields.Many2one('res.partner', string='Tenant / Guest', required=True, tracking=True)
    mobile = fields.Char(related='partner_id.mobile', string='Mobile Number', store=True)
    email = fields.Char(related='partner_id.email', string='Email ID', store=True)

    # 2. Villa Details (Strictly filtered to Villas, NO Financials)
    property_id = fields.Many2one('pragati.property', string='Assigned Villa',
                                  domain="[('property_type', '=', 'villa')]", required=True, tracking=True)
    venture_id = fields.Many2one(related='property_id.venture_id', string='Venture', store=True)
    sector_id = fields.Many2one(related='property_id.sector_id', string='Sector', store=True)

    # 3. Tenancy / Lease Duration
    tenancy_start_date = fields.Date(string='Lease Start Date', required=True, tracking=True)
    tenancy_end_date = fields.Date(string='Lease End Date', tracking=True,
                                   help="Leave blank if the lease is ongoing or auto-renewing.")

    notes = fields.Text(string='Internal Notes')

    state = fields.Selection([
        ('draft', 'Draft / Planned'),
        ('active', 'Active Tenant'),
        ('completed', 'Vacated / Ended')
    ], string='Status', default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                # Added .sudo() to ensure no permission errors block the sequence
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pragati.villa.assignment') or 'New'
        return super().create(vals_list)

    def action_activate(self):
        self.write({'state': 'active'})

    def action_complete(self):
        self.write({'state': 'completed'})

    # NEW: Reset to Draft Button Logic
    def action_set_draft(self):
        self.write({'state': 'draft'})