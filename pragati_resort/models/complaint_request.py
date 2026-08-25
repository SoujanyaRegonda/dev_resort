from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class PragatiComplaintRequest(models.Model):
    _name = 'pragati.complaint.request'
    _description = 'Owner Complaint / Service Request'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'portal.mixin']
    _order = 'create_date desc'
    _rec_name = 'name'

    # ------------------------------------------------------------------
    # Identification
    # ------------------------------------------------------------------
    name = fields.Char(
        string='Request No.', required=True, copy=False, readonly=True,
        default=lambda self: _('New'), tracking=True,
    )
    company_id = fields.Many2one(
        'res.company', string='Company', default=lambda self: self.env.company, index=True,
    )

    # ------------------------------------------------------------------
    # Requester (Owner) & Property
    # ------------------------------------------------------------------
    customer_id = fields.Many2one(
        'pragati.customer', string='Owner', required=True, tracking=True,
        index=True, ondelete='restrict',
        default=lambda self: self._default_customer_id(),
    )
    partner_id = fields.Many2one(
        related='customer_id.partner_id', string='Contact', store=True, readonly=True,
    )

    # Every property this owner actually holds a contract for. Non-stored,
    # recomputed whenever the owner changes - used purely to build the
    # selection domain for property_id, both in the backend form and on
    # the portal (an owner must only ever be able to pick their own unit).
    available_property_ids = fields.Many2many(
        'pragati.property', string='Owner Properties', compute='_compute_available_property_ids',
    )
    property_id = fields.Many2one(
        'pragati.property', string='Select Your Property', tracking=True,
        domain="[('id', 'in', available_property_ids)]",
        help="The plot/villa this request relates to. Only properties linked to the "
             "selected owner (via their AMC contracts) are shown.",
    )
    venture_id = fields.Many2one(
        related='property_id.venture_id', string='Venture', store=True, readonly=True,
    )

    # ------------------------------------------------------------------
    # Request details
    # ------------------------------------------------------------------
    request_type = fields.Selection([
        ('personal', 'Personal'),
        ('community', 'Community'),
    ], string='Request Type', default='personal', required=True, tracking=True)

    category = fields.Selection([
        ('common_facility', 'Common Facility Usage'),
        ('maintenance_billing', 'Maintenance Billing'),
        ('data_correction', 'Data Correction'),
        ('security', 'Security'),
        ('housekeeping', 'Housekeeping'),
        ('suggestions', 'Suggestions'),
        ('other', 'Other'),
    ], string='Category', default='suggestions', required=True, tracking=True)

    description = fields.Text(string='Request Description', required=True, tracking=True)
    attachment_ids = fields.Many2many(
        'ir.attachment', string='Attachments',
        help="Up to 5 files, 8 MB each.",
    )

    preferred_service_date = fields.Date(string='Preferred Service Date', tracking=True)
    is_urgent = fields.Boolean(string='This is Urgent!', tracking=True)

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    state = fields.Selection([
        ('new', 'New'),
        ('in_progress', 'In Progress'),
        ('resolved', 'Resolved'),
        ('closed', 'Closed'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='new', required=True, tracking=True, copy=False)

    assigned_to = fields.Many2one('res.users', string='Assigned To', tracking=True)
    resolution_notes = fields.Text(string='Resolution Notes', tracking=True)
    resolved_date = fields.Datetime(string='Resolved On', readonly=True, copy=False)
    closed_date = fields.Datetime(string='Closed On', readonly=True, copy=False)

    days_open = fields.Integer(string='Days Open', compute='_compute_days_open')

    # ------------------------------------------------------------------
    # Feedback (5-star rating)
    # ------------------------------------------------------------------
    feedback_rating = fields.Selection([
        ('1', '1 Star'),
        ('2', '2 Stars'),
        ('3', '3 Stars'),
        ('4', '4 Stars'),
        ('5', '5 Stars'),
    ], string='Owner Rating', tracking=True, copy=False)
    feedback_comment = fields.Text(string='Owner Feedback', copy=False)
    feedback_date = fields.Datetime(string='Feedback Given On', readonly=True, copy=False)
    can_give_feedback = fields.Boolean(string='Can Give Feedback', compute='_compute_can_give_feedback')

    # ------------------------------------------------------------------
    # Defaults / Computes
    # ------------------------------------------------------------------
    def _default_customer_id(self):
        """When a portal owner opens the form, default to their own owner
        record so they never need to search for themselves."""
        customer = self.env['pragati.customer'].search(
            [('user_id', '=', self.env.user.id)], limit=1
        )
        return customer.id if customer else False

    @api.depends('customer_id', 'customer_id.contract_ids', 'customer_id.contract_ids.property_id')
    def _compute_available_property_ids(self):
        for record in self:
            properties = self.env['pragati.property']
            if record.customer_id:
                contracts = record.customer_id.contract_ids
                # pragati.property.sale is expected to carry a property_id
                # (the plot/villa the AMC contract is for).
                if 'property_id' in contracts._fields:
                    properties = contracts.mapped('property_id')
            record.available_property_ids = properties

    @api.depends('create_date', 'state', 'resolved_date', 'closed_date')
    def _compute_days_open(self):
        now = fields.Datetime.now()
        for record in self:
            start = record.create_date or now
            end = record.closed_date or record.resolved_date or now
            record.days_open = (end - start).days if end and start else 0

    @api.depends('state', 'feedback_rating')
    def _compute_can_give_feedback(self):
        for record in self:
            record.can_give_feedback = record.state in ('resolved', 'closed') and not record.feedback_rating

    # ------------------------------------------------------------------
    # Onchange
    # ------------------------------------------------------------------
    @api.onchange('customer_id')
    def _onchange_customer_id(self):
        if self.property_id and self.property_id not in self.available_property_ids:
            self.property_id = False

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('pragati.complaint.request') or _('New')
        records = super().create(vals_list)
        records._notify_new_request()
        return records

    def _notify_new_request(self):
        for record in self:
            record.message_post(
                body=_('New %s request logged by %s.') % (
                    dict(self._fields['category'].selection).get(record.category),
                    record.customer_id.name,
                ),
            )

    # portal.mixin requirement
    def _compute_access_url(self):
        super()._compute_access_url()
        for record in self:
            record.access_url = '/my/complaint-requests/%s' % record.id

    # ------------------------------------------------------------------
    # Workflow actions (backend + portal use these)
    # ------------------------------------------------------------------
    def action_start_progress(self):
        for record in self:
            if record.state != 'new':
                raise UserError(_('Only new requests can be moved to In Progress.'))
            record.state = 'in_progress'

    def action_resolve(self):
        for record in self:
            if record.state not in ('new', 'in_progress'):
                raise UserError(_('Only open requests can be resolved.'))
            record.write({
                'state': 'resolved',
                'resolved_date': fields.Datetime.now(),
            })

    def action_close(self):
        for record in self:
            if record.state != 'resolved':
                raise UserError(_('Only resolved requests can be closed.'))
            record.write({
                'state': 'closed',
                'closed_date': fields.Datetime.now(),
            })

    def action_cancel(self):
        for record in self:
            record.state = 'cancelled'

    def action_reopen(self):
        for record in self:
            record.write({
                'state': 'new',
                'resolved_date': False,
                'closed_date': False,
            })

    # ------------------------------------------------------------------
    # Feedback submission (called from the portal controller)
    # ------------------------------------------------------------------
    def submit_feedback(self, rating, comment=False):
        self.ensure_one()
        if str(rating) not in dict(self._fields['feedback_rating'].selection):
            raise ValidationError(_('Please select a rating between 1 and 5 stars.'))
        if self.state not in ('resolved', 'closed'):
            raise ValidationError(_('Feedback can only be given once the request is resolved.'))
        if self.feedback_rating:
            raise ValidationError(_('Feedback has already been submitted for this request.'))
        self.write({
            'feedback_rating': str(rating),
            'feedback_comment': comment,
            'feedback_date': fields.Datetime.now(),
        })
        self.message_post(
            body=_('Owner rated this request %s/5 stars.') % rating,
        )
        return True