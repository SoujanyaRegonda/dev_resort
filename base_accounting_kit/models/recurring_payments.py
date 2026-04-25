#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2019-TODAY Cybrosys Technologies(<https://www.cybrosys.com>)
#    Author: Cybrosys Techno Solutions(<https://www.cybrosys.com>)
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################
from datetime import datetime, date

from dateutil.relativedelta import relativedelta

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class FilterRecurringEntries(models.Model):
    _inherit = 'account.move'

    recurring_ref = fields.Char(string="Recurring Reference", copy=False)


class RecurringPayments(models.Model):
    _name = 'account.recurring.payments'
    _description = 'Accounting Recurring Payment'
    _check_company_auto = True

    name = fields.Char('Name', required=True)

    # Odoo 18: Use explicit company_id for filtering and validation
    company_id = fields.Many2one(
        'res.company',
        string='Company',
        required=True,
        default=lambda self: self.env.company
    )

    debit_account = fields.Many2one(
        'account.account',
        string='Debit Account',
        required=True,
        check_company=True,
        domain="[('deprecated', '=', False)]"
    )

    credit_account = fields.Many2one(
        'account.account',
        string='Credit Account',
        required=True,
        check_company=True,
        domain="[('deprecated', '=', False)]"
    )

    journal_id = fields.Many2one(
        'account.journal',
        string='Journal',
        required=True,
        check_company=True
    )

    analytic_account_id = fields.Many2one(
        'account.analytic.account',
        string='Analytic Account',
        check_company=True
    )

    date = fields.Date('Starting Date', required=True, default=fields.Date.context_today)
    next_date = fields.Date('Next Schedule', compute='_compute_next_date', store=True, copy=False)

    recurring_period = fields.Selection([
        ('days', 'Days'),
        ('weeks', 'Weeks'),
        ('months', 'Months'),
        ('years', 'Years')
    ], string='Recurring Period', required=True, default='months')

    recurring_interval = fields.Integer('Recurring Interval', default=1)
    amount = fields.Float('Amount', required=True)
    description = fields.Text('Description')

    state = fields.Selection([
        ('draft', 'Draft'),
        ('running', 'Running')
    ], default='draft', string='Status')

    journal_state = fields.Selection([
        ('draft', 'Unposted'),
        ('posted', 'Posted')
    ], required=True, default='draft', string='Generate Journal As')

    partner_id = fields.Many2one('res.partner', 'Partner')
    pay_time = fields.Selection([
        ('pay_now', 'Pay Directly'),
        ('pay_later', 'Pay Later')
    ], string='Payment Time', required=True, default='pay_now')

    recurring_lines = fields.One2many('account.recurring.entries.line', 'tmpl_id')

    @api.depends('date', 'recurring_period', 'recurring_interval')
    def _compute_next_date(self):
        for record in self:
            if record.date:
                today = fields.Date.context_today(record)
                next_date = record.date
                while next_date <= today:
                    if record.recurring_period == 'days':
                        next_date += relativedelta(days=record.recurring_interval)
                    elif record.recurring_period == 'weeks':
                        next_date += relativedelta(weeks=record.recurring_interval)
                    elif record.recurring_period == 'months':
                        next_date += relativedelta(months=record.recurring_interval)
                    else:
                        next_date += relativedelta(years=record.recurring_interval)
                record.next_date = next_date
            else:
                record.next_date = False

    @api.onchange('partner_id')
    def onchange_partner_id(self):
        if self.partner_id:
            if self.pay_time == 'pay_now':
                self.debit_account = self.partner_id.property_account_receivable_id
            else:
                self.credit_account = self.partner_id.property_account_payable_id

    @api.model
    def _cron_generate_entries(self):
        running_templates = self.search([('state', '=', 'running')])
        # Get existing recurring references to avoid duplicates
        existing_moves = self.env['account.move'].search_read(
            [('recurring_ref', '!=', False)],
            ['recurring_ref']
        )
        journal_codes = [m['recurring_ref'] for m in existing_moves]

        today = fields.Date.context_today(self)

        for template in running_templates:
            current_date = template.date
            while current_date <= today:
                recurr_code = f"{template.id}/{current_date}"

                if recurr_code not in journal_codes:
                    line_ids = [
                        (0, 0, {
                            'name': template.name,
                            'account_id': template.credit_account.id,
                            'partner_id': template.partner_id.id,
                            'credit': template.amount,
                        }),
                        (0, 0, {
                            'name': template.name,
                            'account_id': template.debit_account.id,
                            'partner_id': template.partner_id.id,
                            'debit': template.amount,
                            'analytic_distribution': {
                                str(template.analytic_account_id.id): 100} if template.analytic_account_id else False,
                        })
                    ]

                    move_vals = {
                        'date': current_date,
                        'recurring_ref': recurr_code,
                        'company_id': template.company_id.id,
                        'journal_id': template.journal_id.id,
                        'ref': template.name,
                        'move_type': 'entry',
                        'line_ids': line_ids,
                    }

                    move = self.env['account.move'].create(move_vals)
                    if template.journal_state == 'posted':
                        # Odoo 18: action_post() instead of post()
                        move.action_post()

                # Advance date for next iteration
                if template.recurring_period == 'days':
                    current_date += relativedelta(days=template.recurring_interval)
                elif template.recurring_period == 'weeks':
                    current_date += relativedelta(weeks=template.recurring_interval)
                elif template.recurring_period == 'months':
                    current_date += relativedelta(months=template.recurring_interval)
                else:
                    current_date += relativedelta(years=template.recurring_interval)


class GetAllRecurringEntries(models.TransientModel):
    _name = 'account.recurring.entries.line'
    _description = 'Account Recurring Entries Line'

    date = fields.Date('Date')
    template_name = fields.Char('Name')
    amount = fields.Float('Amount')
    tmpl_id = fields.Many2one('account.recurring.payments', string='Template')
