# -*- encoding: utf-8 -*-

from odoo import api, fields, models, _
from datetime import date, datetime, timedelta
from dateutil.relativedelta import relativedelta
from odoo.exceptions import UserError


class FacilityActivity(models.Model):
    _name = 'facility.activity'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Facility Activity'
    _order = 'id desc'

    # Odoo 18 Fix: Removed READONLYSTATE and = parameters
    name = fields.Char(string='Sequence', copy=False, readonly=True)
    activity_name = fields.Char('Activity Name', required=True)
    date_activity = fields.Date('Date')
    user_id = fields.Many2one('res.users', 'Assigned To', help="User assigned to the Activity", ondelete="restrict")
    reviewer_id = fields.Many2one('res.users', 'Reviewer', help="User reviewing the Activity", ondelete="restrict")
    date_review = fields.Date('Review Date', readonly=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('done', 'Done')], 'Status', default="draft", tracking=True)
    remark = fields.Text('Remark')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code('facility.activity') or ''
        return super().create(vals_list)

    def action_done(self):
        for rec in self:
            rec.write({
                'date_review': fields.Date.today(),
                'reviewer_id': self.env.user.id,
                'state': 'done'
            })

    def unlink(self):
        for rec in self:
            if rec.state == 'done':
                raise UserError(_('You cannot delete a record in "Done" state.'))
        return super(FacilityActivity, self).unlink()


class FacilityMaster(models.Model):
    _name = 'facility.master'
    _description = "Facility Master"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    # Odoo 18 Fix: Removed  and = parameters
    name = fields.Char(string='Sequence', copy=False, readonly=True)
    facility_name = fields.Char('Name', required=True)
    reviewer_id = fields.Many2one('res.users', 'Reviewer', help="User reviewing the task", ondelete="restrict")
    recurring_type = fields.Selection([
        ('daily', 'Day(s)'),
        ('weekly', 'Week(s)'),
        ('monthly', 'Month(s)'),
        ('yearly', 'Year(s)'), ], default="daily", required=True, string='Recurring Period')
    recurring_interval = fields.Integer(string="Repeat Every", default=1, required=True)
    user_id = fields.Many2one('res.users', 'Responsible', help="User responsible for the task", ondelete="restrict")
    start_date = fields.Date('Start Date')
    end_date = fields.Date('End Date')
    next_execution_date = fields.Date('Next Execution Date')
    state = fields.Selection([
        ('draft', 'Draft'),
        ('running', 'Running'),
        ('done', 'Done'),
        ('cancel', 'Cancelled')], 'Status', default="draft", tracking=True)
    remark = fields.Text('Remark')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                vals['name'] = self.env['ir.sequence'].next_by_code('facility.master') or ''
        return super().create(vals_list)

    def unlink(self):
        for rec in self:
            if rec.state not in ('draft', 'cancel'):
                raise UserError(_('You cannot delete a record which is not draft or cancelled.'))
        return super(FacilityMaster, self).unlink()

    def action_running(self):
        self.state = 'running'

    def action_cancel(self):
        self.state = 'cancel'

    def action_done(self):
        self.state = 'done'

    @api.model
    def create_facility_activity(self):
        ActivityObj = self.env['facility.activity']
        today = fields.Date.today()
        master_data = self.search([
            ('start_date', '<=', today),
            '|', ('end_date', '>', today), ('end_date', '=', False),
            ('state', '=', 'running'),
            '|', ('next_execution_date', '=', False), ('next_execution_date', '=', today)
        ])
        periods = {'daily': 'days', 'weekly': 'weeks', 'monthly': 'months', 'yearly': 'years'}
        for master in master_data:
            next_date = master.next_execution_date or master.start_date
            ActivityObj.create({
                'activity_name': master.facility_name,
                'date_activity': next_date,
                'user_id': master.user_id.id,
                'reviewer_id': master.reviewer_id.id
            })
            rule, interval = master.recurring_type, master.recurring_interval
            new_date = next_date + relativedelta(**{periods[rule]: interval})
            master.write({'next_execution_date': new_date})

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
