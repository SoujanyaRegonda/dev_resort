from odoo import models, fields, api, _
from odoo.exceptions import UserError


# =========================================================================
# COMPLAINT CATEGORY MASTER (from "Complaints Menu" sheet: GST / Unit /
# Rate / 2nd Hour). Staff define these once; owners just pick from the list
# when raising a complaint on the portal.
# =========================================================================
class PragatiComplaintCategory(models.Model):
    _name = 'pragati.complaint.category'
    _description = 'Complaint / Service Category'
    _order = 'sequence, name'

    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Complaint / Service Type', required=True)
    code = fields.Char(string='Short Code')

    unit = fields.Char(string='Unit', help="E.g. '1 HOUR', '1 KG', '1 Tractor', 'As Per Work'.")

    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')

    rate_first_hour = fields.Monetary(
        string='Rate (1st Hour / Unit)', currency_field='currency_id',
        help="Amount charged for the first hour (or first unit) of work.")
    rate_second_hour = fields.Monetary(
        string='Rate (Each Additional Hour)', currency_field='currency_id',
        help="Amount charged for every hour after the first. Leave 0 if the service is not billed hourly.")

    # NATIVE ODOO TAX LINK - same pattern as pragati.property.tax_id.
    # Left empty on categories such as "Tanker Water Charges" / "Milk
    # Charges" that the sheet marks "No GST".
    tax_id = fields.Many2one('account.tax', string='GST / Tax', domain=[('type_tax_use', '=', 'sale')])

    pricing_note = fields.Text(
        string='Pricing / Instructions',
        help="Free-text notes for categories with non-hourly or tiered pricing "
             "(Housekeeping, Gardening, Ambulance, etc.) so the assigned team knows what to quote.")

    team_ids = fields.Many2many('pragati.service.team', string='Default Teams',
                                help="Teams normally capable of handling this type of complaint. "
                                     "Purely informational - any team can still be picked manually.")

    _sql_constraints = [
        ('name_company_uniq', 'unique(name, company_id)', 'A complaint category with this name already exists.'),
    ]


# =========================================================================
# COMPLAINT TERMS & CONDITIONS - shown to owners on the portal before they
# submit a Service Request. Kept as data (not code) so management can
# update billing/timing/utility terms themselves, any time rates change,
# without needing a developer.
# =========================================================================
class PragatiComplaintTerms(models.Model):
    _name = 'pragati.complaint.terms'
    _description = 'Complaint Terms & Conditions'
    _order = 'id desc'

    name = fields.Char(string='Title', default='Terms & Conditions - Service Requests', required=True)
    content = fields.Html(
        string='Terms & Conditions', sanitize=True, required=True, sanitize_attributes=False,
        help="Shown to owners in a popup before they submit a Service Request. Edit this whenever billing "
             "rates, service timings, or water/electricity charge terms change - the portal always displays "
             "whatever is saved here, so no code change is needed.")
    active = fields.Boolean(default=True, help="Only one active record is used - the most recently updated "
                                                "active one (for this company, or company-independent if none "
                                                "is set for this company).")
    company_id = fields.Many2one('res.company', string='Company',
                                 help="Leave empty to apply across all companies. Set a company here only if "
                                      "this company needs different terms from everyone else.")

    @api.model
    def get_active_terms(self):
        """Terms & Conditions record to display on the portal: prefers a
        record scoped to the current company, falls back to a
        company-independent one, and finally to any active record at all."""
        company = self.env.company
        terms = self.search([('active', '=', True), ('company_id', '=', company.id)], limit=1)
        if not terms:
            terms = self.search([('active', '=', True), ('company_id', '=', False)], limit=1)
        if not terms:
            terms = self.search([('active', '=', True)], limit=1)
        return terms


# =========================================================================
# SERVICE TEAM MASTER. Only staff (back office) can create teams and
# assign members to them - owners never see this model.
# =========================================================================
class PragatiServiceTeam(models.Model):
    _name = 'pragati.service.team'
    _description = 'Complaint Service Team'
    _order = 'name'

    active = fields.Boolean(default=True)
    name = fields.Char(string='Team Name', required=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    leader_id = fields.Many2one('res.users', string='Team Leader')
    member_ids = fields.Many2many('res.users', string='Team Members', required=True,
                                  domain="[('share', '=', False)]")
    complaint_count = fields.Integer(string='Open Complaints', compute='_compute_complaint_count')

    def _compute_complaint_count(self):
        grouped = self.env['pragati.property.complaint']._read_group(
            [('team_id', 'in', self.ids), ('state', 'not in', ('done', 'cancelled'))],
            ['team_id'], ['__count'],
        )
        counts = {team.id: count for team, count in grouped}
        for team in self:
            team.complaint_count = counts.get(team.id, 0)

    def action_view_complaints(self):
        self.ensure_one()
        return {
            'name': _('Complaints'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.property.complaint',
            'view_mode': 'list,form',
            'domain': [('team_id', '=', self.id)],
        }


# =========================================================================
# COMPLAINT / SERVICE REQUEST - raised by the owner from the portal,
# worked by a Team -> Member, billed on completion.
# =========================================================================
class PragatiPropertyComplaint(models.Model):
    _name = 'pragati.property.complaint'
    _description = 'Owner Complaint / Service Request'
    # Order matters for models combining mail/portal mixins - kept as
    # ['portal.mixin', 'mail.thread', 'mail.activity.mixin'] since that's
    # the well-proven combination (no rating.mixin here - see feedback_rating
    # below, a plain field instead, to avoid an MRO conflict rating.mixin
    # introduced when combined with mail.thread + mail.activity.mixin on
    # this Odoo 18 instance).
    _inherit = ['portal.mixin', 'mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(string='Reference', default=lambda self: _('New'), copy=False, readonly=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    currency_id = fields.Many2one('res.currency', related='company_id.currency_id')

    # ------------------------------------------------------------
    # OWNER + PROPERTY
    # ------------------------------------------------------------
    partner_id = fields.Many2one('res.partner', string='Owner', required=True, tracking=True)

    # Non-stored helper so the backend form can restrict property_id to
    # only the properties this owner has an APPROVED ownership request for.
    # The portal enforces the same rule directly in the controller.
    allowed_property_ids = fields.Many2many('pragati.property', compute='_compute_allowed_property_ids')

    property_id = fields.Many2one('pragati.property', string='Property Unit', required=True, tracking=True,
                                  domain="[('id', 'in', allowed_property_ids)]")
    venture_id = fields.Many2one('pragati.venture', related='property_id.venture_id', store=True, readonly=True)
    sector_id = fields.Many2one('pragati.sector', related='property_id.sector_id', store=True, readonly=True)
    plot_area_sqyd = fields.Float(related='property_id.plot_area_sqyd', readonly=True,
                                  string='Plot Area (Sq. Yards)')

    @api.depends('partner_id')
    def _compute_allowed_property_ids(self):
        Contract = self.env['pragati.property.sale'].sudo()
        for rec in self:
            if rec.partner_id:
                contracts = Contract.search([('partner_id', '=', rec.partner_id.id)])
                rec.allowed_property_ids = contracts.mapped('property_id')
            else:
                rec.allowed_property_ids = False

    # ------------------------------------------------------------
    # THE COMPLAINT ITSELF
    # ------------------------------------------------------------
    complaint_category_id = fields.Many2one('pragati.complaint.category', string='Complaint Type', required=True,
                                            tracking=True)
    subject = fields.Char(string='Subject', required=True, tracking=True)
    description = fields.Text(string='Description', required=True)
    image_ids = fields.One2many('pragati.complaint.image', 'complaint_id', string='Photos of the Issue')
    image_count = fields.Integer(compute='_compute_image_count')
    date_reported = fields.Date(string='Date Reported', default=fields.Date.context_today, tracking=True)

    @api.depends('image_ids')
    def _compute_image_count(self):
        for rec in self:
            rec.image_count = len(rec.image_ids)

    team_id = fields.Many2one('pragati.service.team', string='Assigned Team', tracking=True)

    # 1. ADD THIS NEW FIELD
    team_member_ids = fields.Many2many('res.users', related='team_id.member_ids')

    # 2. UPDATE THE DOMAIN ON THIS FIELD
    member_id = fields.Many2one('res.users', string='Assigned Member', tracking=True,
                                domain="[('id', 'in', team_member_ids)]")

    # ------------------------------------------------------------
    # WORK DONE / BILLING
    # ------------------------------------------------------------
    hours_spent = fields.Float(string='Hours Spent', tracking=True, digits=(16, 2))
    rate_first_hour = fields.Monetary(related='complaint_category_id.rate_first_hour', readonly=True,
                                      string='Rate (1st Hour)')
    rate_second_hour = fields.Monetary(related='complaint_category_id.rate_second_hour', readonly=True,
                                       string='Rate (Additional Hours)')

    tax_id = fields.Many2one('account.tax', related='complaint_category_id.tax_id', string='GST / Tax',
                             readonly=True,
                             help="Always taken from the Complaint Category - not editable here, so it can't be "
                                  "set wrong per-complaint.")

    amount_untaxed = fields.Monetary(string='Base Amount', compute='_compute_amounts', store=True)
    amount_tax = fields.Monetary(string='GST Amount', compute='_compute_amounts', store=True)
    amount_total = fields.Monetary(string='Total Amount', compute='_compute_amounts', store=True, tracking=True)

    @api.depends('hours_spent', 'complaint_category_id.rate_first_hour', 'complaint_category_id.rate_second_hour',
                 'complaint_category_id.tax_id')
    def _compute_amounts(self):
        for rec in self:
            cat = rec.complaint_category_id
            if rec.hours_spent > 0 and cat:
                extra_hours = max(rec.hours_spent - 1, 0.0)
                base = cat.rate_first_hour + extra_hours * cat.rate_second_hour
            else:
                base = 0.0
            rec.amount_untaxed = base

            if cat.tax_id and base:
                taxes = cat.tax_id.compute_all(base, rec.currency_id, 1, product=None, partner=rec.partner_id)
                rec.amount_tax = sum(t.get('amount', 0.0) for t in taxes.get('taxes', []))
                rec.amount_total = taxes.get('total_included', base)
            else:
                rec.amount_tax = 0.0
                rec.amount_total = base

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.property_id and self.property_id not in self.allowed_property_ids:
            self.property_id = False

    @api.onchange('team_id')
    def _onchange_team_id(self):
        if self.member_id and self.member_id not in self.team_id.member_ids:
            self.member_id = False

    # ------------------------------------------------------------
    # STAGE
    # ------------------------------------------------------------
    state = fields.Selection([
        ('new', 'New'),
        ('assigned', 'Assigned'),
        ('in_progress', 'In Progress'),
        ('done', 'Done'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='new', required=True, tracking=True)

    completion_date = fields.Date(string='Completed On', readonly=True, copy=False)
    cancel_reason = fields.Text(string='Cancellation Reason', readonly=True)

    # ------------------------------------------------------------
    # PORTAL TERMS & CONDITIONS
    # ------------------------------------------------------------
    terms_accepted = fields.Boolean(
        string='Terms & Conditions Accepted', copy=False, tracking=True,
        help="Ticked by the owner on the portal when raising this request, confirming they were shown and "
             "accepted the billing rates, service timings, and water/electricity charge terms in effect at "
             "the time this request was submitted.")

    due_id = fields.Many2one('pragati.amc.due', string='Due List Entry', readonly=True, copy=False,
                             help="Linked to the existing AMC Due List feature - created on demand via "
                                  "'Create Due List' once this complaint is Done.")

    # ------------------------------------------------------------
    # OWNER FEEDBACK (plain fields, not rating.mixin - see _inherit note above)
    # ------------------------------------------------------------
    feedback_rating = fields.Selection([
        ('1', '1 Star'),
        ('2', '2 Stars'),
        ('3', '3 Stars'),
        ('4', '4 Stars'),
        ('5', '5 Stars'),
    ], string='Owner Rating', copy=False, tracking=True)
    feedback_comments = fields.Text(string='Owner Comments', copy=False)

    # ------------------------------------------------------------
    # SEQUENCE + PORTAL ACCESS
    # ------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pragati.property.complaint') or _('New')
        return super().create(vals_list)

    def _compute_access_url(self):
        super()._compute_access_url()
        for rec in self:
            rec.access_url = '/my/complaints/%s' % rec.id

    def action_submit_feedback(self, rating, comment=False):
        """Called from the portal once - guarded there so a rating can't be overwritten."""
        self.ensure_one()
        if self.state == 'done' and not self.feedback_rating and rating in ('1', '2', '3', '4', '5'):
            self.write({'feedback_rating': rating, 'feedback_comments': comment or False})

    # ------------------------------------------------------------
    # WORKFLOW ACTIONS
    # ------------------------------------------------------------
    def action_assign(self):
        for rec in self:
            if rec.state != 'new':
                raise UserError(_("Only a New complaint can be assigned."))
            if not rec.team_id or not rec.member_id:
                raise UserError(_("Please select both a Team and a Member before assigning."))
            rec.write({'state': 'assigned'})

    def action_start_progress(self):
        for rec in self:
            if rec.state != 'assigned':
                raise UserError(_("This complaint must be Assigned before work can start."))
            rec.write({'state': 'in_progress'})

    def action_mark_done(self):
        for rec in self:
            if rec.state not in ('assigned', 'in_progress'):
                raise UserError(_("This complaint must be Assigned or In Progress to be marked Done."))
            if rec.hours_spent <= 0:
                raise UserError(_("Please enter the number of hours spent before closing this complaint."))
            rec.write({'state': 'done', 'completion_date': fields.Date.context_today(rec)})

    def action_cancel(self):
        for rec in self:
            if rec.state in ('done', 'cancelled'):
                raise UserError(_("A Done or already Cancelled complaint cannot be cancelled."))
            rec.write({'state': 'cancelled'})

    def action_reopen(self):
        for rec in self:
            if rec.state != 'cancelled':
                raise UserError(_("Only a Cancelled complaint can be reopened."))
            rec.write({'state': 'new', 'cancel_reason': False})

    def action_create_due_list(self):
        """Bills this completed complaint through the EXISTING AMC Due List
        feature (pragati.amc.due) - no separate due model. Every property
        already has an AMC Contract (pragati.property.sale); we bill the
        complaint against that same contract, exactly like any other AMC
        due, so it shows up for the owner/finance team in the one place
        they already use."""
        self.ensure_one()
        if self.state != 'done':
            raise UserError(_("Only a Done complaint can generate a Due List entry."))
        if self.due_id:
            raise UserError(_("A Due List entry already exists for this complaint."))

        contract = self.env['pragati.property.sale'].sudo().search([
            ('property_id', '=', self.property_id.id),
            ('partner_id', '=', self.partner_id.id),
        ], limit=1)
        if not contract:
            raise UserError(_(
                "No AMC Contract was found for %(owner)s / %(property)s. Please create/link the AMC "
                "Contract for this property before generating a Due List entry.",
                owner=self.partner_id.name, property=self.property_id.name))

        due = self.env['pragati.amc.due'].sudo().create({
            'contract_id': contract.id,
            'period_type': 'service',
            'due_date': fields.Date.context_today(self),
            'amount_untaxed': self.amount_untaxed,
        })
        due.action_confirm_due()
        self.due_id = due.id
        return self.action_view_due()

    def action_view_due(self):
        self.ensure_one()
        return {
            'name': _('Due List Entry'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.amc.due',
            'view_mode': 'form',
            'res_id': self.due_id.id,
        }


# =========================================================================
# PHOTOS OF THE ISSUE - owner can attach one or more images when raising
# (or later updating) a complaint. All optional.
# =========================================================================
class PragatiComplaintImage(models.Model):
    _name = 'pragati.complaint.image'
    _description = 'Complaint Photo'
    _order = 'sequence, id'

    complaint_id = fields.Many2one('pragati.property.complaint', string='Complaint', required=True,
                                   ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Label', default='Photo')
    image = fields.Binary(string='Image', required=True, attachment=True)