from odoo import models, fields, api, _
from odoo.exceptions import UserError


class PragatiAmcDueSchedule(models.Model):
    _name = 'pragati.amc.due.schedule'
    _description = 'AMC Due List Generation Schedule'
    _inherit = ['mail.thread']
    _order = 'schedule_date desc, id desc'

    name = fields.Char(string='Reference', default=lambda self: _('New'), readonly=True, copy=False)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    # A single Plot/Villa choice instead of picking individual owners or
    # contracts one by one - with 6000+ customers, a manual picker doesn't
    # scale. Selecting Plot Owners here means: EVERY plot contract in the
    # system gets a due generated on the Schedule Date, no exceptions and
    # nothing to hand-pick. Same for Villa Owners.
    owner_type = fields.Selection([
        ('plot', 'Plot Owners'),
        ('villa', 'Villa Owners'),
    ], string='Owners', required=True, tracking=True,
        help="Plot Owners: generates a due for EVERY plot contract in the system on the "
             "Schedule Date. Villa Owners: generates a due for EVERY villa contract. "
             "There's no need to pick individual owners or contracts.",
    )

    # Purely a readable reflection of owner_type - Plot Owners always bill
    # Annual, Villa Owners always bill Monthly, so this can't be set
    # independently. Kept as its own field (rather than just displaying
    # owner_type differently) because staff specifically asked to see the
    # billing period spelled out on the form.
    billing_period = fields.Selection([
        ('annual', 'Annual'),
        ('monthly', 'Monthly'),
    ], string='Billing Period', compute='_compute_billing_period', store=True, readonly=True, tracking=True)

    schedule_date = fields.Date(
        string='Schedule Date', required=True, default=fields.Date.context_today, tracking=True,
        help="If this date is today (or already in the past), due lists are generated as soon "
             "as you click Schedule. If it's a future date, generation happens automatically "
             "on that date via the daily cron - no one needs to come back and click anything.",
    )

    state = fields.Selection([
        ('draft', 'Draft'),
        ('scheduled', 'Scheduled'),
        ('done', 'Generated'),
        ('cancelled', 'Cancelled'),
    ], string='Status', default='draft', tracking=True, copy=False)

    contract_count = fields.Integer(
        string='Contracts Affected', compute='_compute_contract_count',
        help="How many Plot (or Villa) contracts currently exist system-wide - i.e. how many "
             "due records this schedule will create. If 'Due Lists Generated' ends up lower "
             "than this after running, check the log below the chatter - some contracts may "
             "have been skipped (e.g. missing GST tax or a zero maintenance amount).",
    )

    due_ids = fields.One2many('pragati.amc.due', 'schedule_id', string='Generated Due Lists')
    due_count = fields.Integer(string='Due Lists Generated', compute='_compute_due_count')

    # -------------------------------------------------------------
    # Computes
    # -------------------------------------------------------------
    @api.depends('owner_type')
    def _compute_billing_period(self):
        for record in self:
            record.billing_period = (
                'annual' if record.owner_type == 'plot'
                else 'monthly' if record.owner_type == 'villa'
                else False
            )

    @api.depends('owner_type', 'company_id')
    def _compute_contract_count(self):
        for record in self:
            record.contract_count = self.env['pragati.property.sale'].search_count(
                record._contract_domain()
            ) if record.owner_type else 0

    @api.depends('due_ids')
    def _compute_due_count(self):
        for record in self:
            record.due_count = len(record.due_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('pragati.amc.due.schedule') or _('New')
        return super().create(vals_list)

    # -------------------------------------------------------------
    # Buttons
    # -------------------------------------------------------------
    def action_schedule(self):
        """Locks the schedule in. If the schedule date is today or already
        in the past, dues are generated right now. If it's a future date,
        nothing happens yet - the daily cron will pick it up and generate
        on that date automatically."""
        today = fields.Date.context_today(self)
        for record in self:
            if not record.owner_type:
                raise UserError(_("Please select Plot Owners or Villa Owners before scheduling."))
            if record.state == 'done':
                continue
            record.state = 'scheduled'
            if record.schedule_date <= today:
                record._generate_dues()

        if len(self) == 1:
            message = (
                _('Due Lists have been generated for %(count)s contract(s)!', count=self.due_count)
                if self.state == 'done'
                else _('Scheduled! Due Lists will be generated automatically on %(date)s.',
                       date=self.schedule_date)
            )
            return {
                'effect': {
                    'fadeout': 'slow',
                    'message': message,
                    'type': 'rainbow_man',
                }
            }

    def action_cancel(self):
        for record in self:
            if record.state == 'done':
                raise UserError(_("This schedule has already generated due lists and can't be cancelled."))
        self.write({'state': 'cancelled'})

    def action_reset_to_draft(self):
        self.filtered(lambda r: r.state != 'done').write({'state': 'draft'})

    def action_view_dues(self):
        self.ensure_one()
        return {
            'name': _('Generated Due Lists'),
            'type': 'ir.actions.act_window',
            'res_model': 'pragati.amc.due',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.due_ids.ids)],
            'context': {'create': False},
        }

    # -------------------------------------------------------------
    # Generation logic
    # -------------------------------------------------------------
    def _contract_domain(self):
        """Every contract of this schedule's owner_type, company-scoped -
        the full universal sweep, not a hand-picked subset."""
        self.ensure_one()
        domain = [('property_type', '=', self.owner_type)]
        if self.company_id:
            domain.append(('company_id', '=', self.company_id.id))
        return domain

    def _generate_dues(self):
        """Sweeps EVERY contract matching this schedule's owner_type
        (Plot or Villa) and creates one due per contract on the schedule
        date. Any contract that can't be billed yet is skipped rather than
        aborting the whole batch, and the reason is posted to the chatter
        so it's never a silent mystery."""
        self.ensure_one()
        contracts = self.env['pragati.property.sale'].search(self._contract_domain())

        skipped = []
        for contract in contracts:
            reason = self._generate_due_for_contract(contract)
            if reason:
                skipped.append((contract, reason))

        if skipped:
            lines = "".join(
                f"<li>{c.name} ({c.property_id.name}) - {reason}</li>" for c, reason in skipped
            )
            self.message_post(
                body=_("The following %(count)s contract(s) were SKIPPED and got no due list: "
                       "<ul>%(lines)s</ul>", count=len(skipped), lines=lines)
            )

        self.state = 'done'

    def _generate_due_for_contract(self, contract):
        """Creates a single Pending due for this contract on the schedule
        date. Returns None on success, or a short reason string if the
        contract was skipped (used to build the chatter log above)."""
        self.ensure_one()

        if not contract.property_id:
            return _("no Property Unit set on the contract")
        if not contract.property_id.tax_id:
            return _("no GST tax configured on the property")

        period_type = self.billing_period
        amount = (
            contract.plot_maintenance_amount if period_type == 'annual'
            else contract.villa_maintenance_amount
        )
        if amount <= 0:
            return _("maintenance amount is 0 for this property")

        already_generated = contract.due_list_ids.filtered(
            lambda d: d.period_type == period_type and d.due_date == self.schedule_date
        )
        if already_generated:
            return _("a due for this exact date already exists (not duplicated)")

        self.env['pragati.amc.due'].sudo().create({
            'contract_id': contract.id,
            'period_type': period_type,
            'amount_untaxed': amount,
            'due_date': self.schedule_date,
            'state': 'pending',
            'schedule_id': self.id,
        })

        if contract.state != 'active':
            contract.state = 'active'
        return None

    # -------------------------------------------------------------
    # Cron - picks up schedules whose date has now arrived (or passed)
    # -------------------------------------------------------------
    @api.model
    def _cron_process_due_schedules(self):
        today = fields.Date.context_today(self)
        schedules = self.search([
            ('state', '=', 'scheduled'),
            ('schedule_date', '<=', today),
        ])
        for schedule in schedules:
            try:
                schedule._generate_dues()
            except Exception:
                continue