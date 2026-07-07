from odoo import models, fields, api


class PragatiVenture(models.Model):
    _name = 'pragati.venture'
    _description = 'Pragati Venture / Project'
    _inherit = ['mail.thread']

    name = fields.Char(string='Venture Name', required=True, tracking=True)
    code = fields.Char(string='Venture Code', required=True, tracking=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    location = fields.Char(string='Project Location')
    total_acres = fields.Float(string='Total Area (Acres)')
    dtcp_number = fields.Char(string='DTCP/RERA Approval Number')

    sector_ids = fields.One2many('pragati.sector', 'venture_id', string='Sectors')
    property_ids = fields.One2many('pragati.property', 'venture_id', string='Properties')


class PragatiSector(models.Model):
    _name = 'pragati.sector'
    _description = 'Pragati Sector / Phase'

    name = fields.Char(string='Sector Name', required=True)
    venture_id = fields.Many2one('pragati.venture', string='Venture', required=True, ondelete='cascade')

    property_ids = fields.One2many('pragati.property', 'sector_id', string='Properties')


class PragatiProperty(models.Model):
    _name = 'pragati.property'
    _description = 'Pragati Property Unit (Plot/Villa)'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(string='Property ID / No.', required=True, copy=False, tracking=True)
    venture_id = fields.Many2one('pragati.venture', string='Venture', required=True, tracking=True)
    sector_id = fields.Many2one('pragati.sector', string='Sector', domain="[('venture_id', '=', venture_id)]",
                                required=True, tracking=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company, index=True)

    property_type = fields.Selection([
        ('plot', 'Plot'),
        ('villa', 'Villa')
    ], string='Property Type', default='plot', required=True, tracking=True)

    plot_area_sqyd = fields.Float(string='Plot Area (Sq. Yards)', tracking=True)
    rate_per_sqyd = fields.Monetary(string='Rate per Sq. Yard', currency_field='currency_id', default=20.0,
                                    tracking=True)

    plot_annual_maintenance = fields.Monetary(
        string='Plot Annual Maintenance',
        compute='_compute_plot_amc',
        store=True,
        currency_field='currency_id'
    )

    villa_monthly_maintenance = fields.Monetary(string='Villa Monthly Maintenance', currency_field='currency_id',
                                                default=0.0)

    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    @api.depends('plot_area_sqyd', 'rate_per_sqyd')
    def _compute_plot_amc(self):
        """Automatically calculates Area * Rate"""
        for record in self:
            record.plot_annual_maintenance = record.plot_area_sqyd * record.rate_per_sqyd

    @api.onchange('venture_id')
    def _onchange_venture_id(self):
        if self.sector_id and self.sector_id.venture_id != self.venture_id:
            self.sector_id = False