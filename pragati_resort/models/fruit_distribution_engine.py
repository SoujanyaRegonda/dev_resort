# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PragatiFruitDistribution(models.Model):
    _name = 'pragati.fruit.distribution'
    _description = 'Fruit Distribution Tracker'
    _inherit = ['mail.thread']
    _order = 'distribution_date desc, id desc'

    name = fields.Char(string='Distribution Ref', required=True, copy=False, readonly=True,
                       default=lambda self: _('New'))
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    # 1. Owner Details
    partner_id = fields.Many2one('res.partner', string='Property Owner', required=True, tracking=True)
    mobile = fields.Char(string='Mobile Number', tracking=True)
    email = fields.Char(string='Email ID', tracking=True)

    # Authorized Representative (Optional Secondary Contact)
    secondary_contact_name = fields.Char(string='Secondary Contact Name', tracking=True,
                                         help="Name of the person collecting fruits on behalf of the owner")
    secondary_contact_mobile = fields.Char(string='Secondary Contact Mobile Number', tracking=True,
                                           help="Mobile number of the authorized representative")

    # 2. Plot / Asset Details
    property_id = fields.Many2one('pragati.property', string='Property Unit (Plot)', required=True, tracking=True)
    venture_id = fields.Many2one(related='property_id.venture_id', string='Venture', store=True)
    sector_id = fields.Many2one(related='property_id.sector_id', string='Sector', store=True)
    property_type = fields.Selection(related='property_id.property_type', string="Property Type", store=True)

    # 3. Distribution Tracking
    fruit_details = fields.Char(string='Fruit Type / Details', required=True, tracking=True)
    quantity_kg = fields.Float(string='Quantity (Kg)', tracking=True)
    distribution_date = fields.Date(string='Date of Distribution', default=fields.Date.context_today, required=True,
                                    tracking=True)
    notes = fields.Text(string='Additional Notes')

    state = fields.Selection([
        ('draft', 'Planned'),
        ('ready', 'Ready for Pickup'),
        ('distributed', 'Distributed')
    ], string='Status', default='draft', tracking=True)

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        """Auto-fetches the mobile/email for the owner, and restricts the
        Property Unit dropdown to only the properties that have been fully
        APPROVED for this owner (pragati.property.request, state == 'approved') -
        the same gate used across the rest of the portal."""
        if not self.partner_id:
            self.mobile = False
            self.email = False
            self.property_id = False
            return {'domain': {'property_id': []}}

        # 1. Auto-Fetch Owner Contact Info
        owner = self.env['pragati.customer'].search([('partner_id', '=', self.partner_id.id)], limit=1)
        if owner:
            self.mobile = owner.mobile
            self.email = owner.email
        else:
            self.mobile = self.partner_id.mobile or self.partner_id.phone
            self.email = self.partner_id.email

        # 2. Fetch this owner's fully-approved properties (Plots AND Villas -
        # the Villa ones stay selectable but get flagged, see the note below).
        approved_requests = self.env['pragati.property.request'].search([
            ('partner_id', '=', self.partner_id.id),
            ('state', '=', 'approved'),
        ])
        approved_property_ids = approved_requests.mapped('property_id').ids

        if not approved_property_ids:
            self.property_id = False
            return {
                'domain': {'property_id': [('id', '=', 0)]},
                'warning': {
                    'title': _("No Approved Properties"),
                    'message': _(
                        "%s doesn't have any approved properties linked to their account yet."
                    ) % (self.partner_id.name or 'This owner'),
                },
            }

        # If the currently-selected property no longer belongs to this owner's
        # approved list, clear it (or auto-select the only match there is).
        if self.property_id.id not in approved_property_ids:
            self.property_id = approved_property_ids[0] if len(approved_property_ids) == 1 else False

        return {'domain': {'property_id': [('id', 'in', approved_property_ids)]}}

    @api.onchange('property_id')
    def _onchange_property_id_plot_only_note(self):
        """Fruit Distribution is meant for Plots only. Villas stay selectable
        (in case staff genuinely need to record one), but we surface a clear
        note so it isn't picked by mistake."""
        if self.property_id and self.property_type == 'villa':
            return {
                'warning': {
                    'title': _("Plots Only"),
                    'message': _(
                        "Fruit Distribution is meant for Plot owners only. "
                        "\"%s\" is a Villa - please double-check this is intentional "
                        "before proceeding."
                    ) % (self.property_id.name or ''),
                }
            }

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('pragati.fruit.distribution') or _('New')
        return super().create(vals_list)

    def action_mark_ready(self):
        self.write({'state': 'ready'})

    def action_mark_distributed(self):
        self.write({'state': 'distributed'})
        return {
            'effect': {
                'fadeout': 'slow',
                'message': _('Success! Fruits successfully distributed to the owner.'),
                'type': 'rainbow_man',
            }
        }


