from odoo import models, fields, api, _
from odoo.exceptions import UserError


# =========================================================================
# LIVE PLOT IMAGE REQUEST
# Customer requests current, on-site photos of one of their APPROVED
# properties. Only Plot properties are valid for this request - Villas are
# rejected with a clear message, both in the portal UI and server-side.
# =========================================================================
class PragatiPlotImageRequest(models.Model):
    _name = 'pragati.plot.image.request'
    _description = 'Live Plot Image Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default=lambda self: _('New'), copy=False, readonly=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    request_date = fields.Date(string='Request Date', default=fields.Date.context_today, tracking=True)

    customer_id = fields.Many2one('pragati.customer', string='Owner', required=True, index=True, tracking=True)

    # Links directly to the owner's AMC Billing Contract (pragati.property.sale)
    # rather than a separate approval record - if a contract exists on the
    # owner's name, the property is theirs, full stop. Domain restricts
    # selection to Plot contracts only, since Live Plot Images don't apply
    # to Villas.
    contract_id = fields.Many2one(
        'pragati.property.sale', string='Property (AMC Contract)', required=True, tracking=True,
        domain="[('property_type', '=', 'plot')]",
        help="Only this owner's Plot AMC Contracts can be selected.")

    property_id = fields.Many2one(related='contract_id.property_id', string='Property Unit',
                                   store=True, readonly=True)
    property_type = fields.Selection(related='contract_id.property_type', string='Property Type',
                                      store=True, readonly=True)
    venture_id = fields.Many2one(related='contract_id.venture_id', string='Venture',
                                  store=True, readonly=True)

    customer_notes = fields.Text(string='What would you like us to capture?',
                                  help="Optional - e.g. \"boundary wall progress\", \"north-east corner\".")

    state = fields.Selection([
        ('new', 'New Request'),
        ('in_progress', 'Our Team Is On It'),
        ('completed', 'Images Uploaded'),
    ], string='Status', default='new', tracking=True)

    image_ids = fields.One2many('pragati.plot.image.request.line', 'request_id', string='Live Plot Images')
    image_count = fields.Integer(string='Images', compute='_compute_image_count')

    completed_date = fields.Datetime(string='Completed On', readonly=True, copy=False)
    uploaded_by_id = fields.Many2one('res.users', string='Uploaded By', readonly=True, copy=False)

    @api.depends('image_ids')
    def _compute_image_count(self):
        for rec in self:
            rec.image_count = len(rec.image_ids)

    @api.constrains('contract_id')
    def _check_property_is_plot(self):
        for rec in self:
            if rec.contract_id and rec.property_type != 'plot':
                raise UserError(_(
                    "Live Plot Images can only be requested for a Plot property. "
                    "The property you selected (%s) is a Villa."
                ) % (rec.property_id.name or ''))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pragati.plot.image.request') or _('New')
        return super().create(vals_list)

    # ------------------------------------------------------------
    # STAFF WORKFLOW
    # ------------------------------------------------------------
    def action_mark_in_progress(self):
        self.write({'state': 'in_progress'})

    def action_mark_completed(self):
        for rec in self:
            if not rec.image_ids:
                raise UserError(_("Please upload at least one image before marking this request as completed."))
            rec.write({
                'state': 'completed',
                'completed_date': fields.Datetime.now(),
                'uploaded_by_id': self.env.user.id,
            })
            rec.message_post(body=_("Live plot images uploaded and shared with the owner."))

    def action_reset_new(self):
        self.write({'state': 'new', 'completed_date': False, 'uploaded_by_id': False})


# =========================================================================
# ONE IMAGE WITHIN A REQUEST - STAFF CAN UPLOAD SEVERAL
# =========================================================================
class PragatiPlotImageRequestLine(models.Model):
    _name = 'pragati.plot.image.request.line'
    _description = 'Live Plot Image'
    _order = 'sequence, id'

    request_id = fields.Many2one('pragati.plot.image.request', string='Request', required=True, ondelete='cascade')
    sequence = fields.Integer(string='Sequence', default=10)
    image = fields.Image(string='Photo', max_width=1920, max_height=1920, required=True)
    caption = fields.Char(string='Caption', help="e.g. \"Front view\", \"Boundary wall - North side\"")
    upload_date = fields.Date(string='Taken On', default=fields.Date.context_today)


# =========================================================================
# EXTENSION: give the Owner record quick access to their own image requests
# =========================================================================
class PragatiCustomerPlotImageExt(models.Model):
    _inherit = 'pragati.customer'

    plot_image_request_ids = fields.One2many('pragati.plot.image.request', 'customer_id',
                                              string='Live Plot Image Requests')
    plot_image_request_count = fields.Integer(string='Live Plot Requests', compute='_compute_plot_image_request_count')

    def _compute_plot_image_request_count(self):
        for rec in self:
            rec.plot_image_request_count = len(rec.plot_image_request_ids)