# -*- coding: utf-8 -*-
"""
Post-Dated Cheque (PDC) / Post-Dated Payment Management
=========================================================

This module implements the enterprise-grade PDC sub-system described in the
Focus-style Bank Reconciliation architecture.

Two models are involved:

    * ``pdc.payment``       - The header document (the physical post-dated cheque).
    * ``pdc.payment.line``  - The debit distribution lines (expense/liability
                               accounts that will be debited once the cheque matures).

State Machine
-------------
    draft -> registered -> matured -> posted
                 \\             \\
                  -----------> cancelled  (also reachable from draft)

    * draft       : Document is being prepared. Fully editable.
    * registered  : Document has been verified/confirmed. Lines are locked
                     for structural changes but the record is still waiting
                     for its maturity date.
    * matured     : ``maturity_date`` has been reached (today >= maturity_date).
                     The document is now eligible for posting to the General
                     Ledger. This state is set either automatically (cron) or
                     manually (bulk server action "Convert Matured PDCs").
    * posted      : An ``account.move`` has been generated and posted. The
                     document is now closed and immutable.
    * cancelled   : Terminal state for documents that will never be honoured.

Traceability
------------
Every ``account.move`` generated from a PDC keeps a back-reference
(``pdc_payment_id``) to its originating document (see ``models/account_move.py``),
and the PDC keeps a forward-reference (``move_id``) to the generated entry -
giving full bidirectional audit traceability.
"""
from __future__ import annotations

import logging
from importlib.metadata import requires
from typing import Dict, List

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)

# Sequence code used to fetch the next document number via ir.sequence.
PDC_SEQUENCE_CODE = "pdc.payment"

# Floating point comparison precision used when validating the debit/credit balance.
AMOUNT_COMPARISON_PRECISION = 0.01


class PdcPayment(models.Model):
    """Header (Document) model for a single Post-Dated Cheque / Payment."""

    _name = "pdc.payment"
    _description = "Post-Dated Cheque / Payment"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "maturity_date asc, name desc"
    _rec_name = "name"
    _check_company_auto = True

    # =====================================================================
    # HEADER FIELDS
    # =====================================================================
    name = fields.Char(
        string="Document No",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
        help="Unique document reference, auto-generated from the "
             "'pdc.payment' sequence upon creation.",
    )
    date = fields.Date(
        string="Entry Date",
        required=True,
        copy=False,
        tracking=True,
        default=fields.Date.context_today,
        help="Date on which this PDC was registered/entered into the system.",
    )
    maturity_date = fields.Date(
        string="Maturity Date",
        required=True,
        copy=False,
        tracking=True,
        help="Date on which the cheque is due for clearing. Once this date "
             "is reached, the document becomes eligible to move into the "
             "'Matured' state and subsequently be posted.",
    )
    journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Bank/Cash Journal",
        required=True,
        tracking=True,
        check_company=True,
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        help="The Cash/Bank journal to be CREDITED once the cheque matures. "
             "The journal's configured Default (Outstanding) Account is used "
             "as the credit account on the generated Journal Entry.",
    )
    cheque_number = fields.Char(
        string="Cheque Number",
        tracking=True,
        help="Physical cheque / instrument number as printed on the PDC.",
        required=True
    )
    branch_id = fields.Many2one(
        comodel_name="res.company",
        string="Branch",
        default=lambda self: self.env.company,
        help="Represents the Branch / Sub-Company issuing or receiving this "
             "PDC. Modelled against 'res.company' to remain installable on "
             "stock Odoo (multi-company = multi-branch). If a dedicated "
             "branch model is installed (e.g. a localisation's res.branch), "
             "this field can be re-pointed to it via a thin inherit without "
             "touching any business logic below.",
    )
    department_id = fields.Many2one(
        comodel_name="hr.department",
        string="Department",
        required=True,
        help="Optional. Reserved for future multi-level approval workflows "
             "(e.g. Department Head must approve before a PDC is Registered).",
    )
    narration = fields.Text(
        string="Narration / Remarks",
        help="Free-text remarks. Copied onto the generated Journal Entry.",
    )

    company_id = fields.Many2one(
        comodel_name="res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        related="company_id.currency_id",
        store=True,
        readonly=True,
    )

    amount = fields.Monetary(
        string="PDC Amount",
        required=True,
        tracking=True,
        currency_field="currency_id",
        help="Total face value of the cheque. This is the amount that will "
             "be CREDITED to the selected journal's outstanding account. "
             "The sum of all debit lines below must equal this amount "
             "before the document can be Registered or Posted.",
    )
    amount_lines_total = fields.Monetary(
        string="Total Debit Lines",
        compute="_compute_amount_lines_total",
        store=True,
        currency_field="currency_id",
        help="Running total of the debit distribution lines. Used to "
             "validate against 'PDC Amount' and displayed for quick "
             "reconciliation by the accountant.",
    )
    is_balanced = fields.Boolean(
        string="Is Balanced",
        compute="_compute_amount_lines_total",
        store=True,
        help="Technical flag: True when the sum of debit lines exactly "
             "matches the header PDC Amount.",
    )

    line_ids = fields.One2many(
        comodel_name="pdc.payment.line",
        inverse_name="payment_id",
        string="Debit Entries",
        copy=True,
    )

    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("registered", "Registered"),
            ("matured", "Matured"),
            ("posted", "Posted"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        required=True,
        copy=False,
        tracking=True,
        default="draft",
        index=True,
        help="Lifecycle status of the Post-Dated Payment document.",
    )

    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Journal Entry",
        readonly=True,
        copy=False,
        tracking=True,
        help="The Journal Entry generated when this PDC was Approved & Posted.",
    )
    posted_date = fields.Date(
        string="Posted On",
        readonly=True,
        copy=False,
    )

    # Used purely for the "Matured PDCs" search filter / smart badge on kanban-like uses.
    is_due = fields.Boolean(
        string="Due Today or Earlier",
        compute="_compute_is_due",
        search="_search_is_due",
        help="Technical field: True when maturity_date <= today. Powers the "
             "'Matured PDCs' menu filter without needing a stored/cron-only field.",
    )

    _sql_constraints = [
        (
            "amount_positive",
            "CHECK(amount > 0)",
            "The PDC Amount must be strictly positive.",
        ),
    ]

    # =====================================================================
    # COMPUTE / SEARCH METHODS
    # =====================================================================
    @api.depends("line_ids.amount", "amount")
    def _compute_amount_lines_total(self) -> None:
        """Aggregate the debit lines and flag whether they balance the header amount.

        Kept as a single compute (rather than two) since both outputs share
        the same dependency graph and looping twice over ``line_ids`` would
        be wasteful for documents with many distribution lines.
        """
        for pdc in self:
            total = sum(pdc.line_ids.mapped("amount"))
            pdc.amount_lines_total = total
            pdc.is_balanced = bool(
                abs(total - pdc.amount) <= AMOUNT_COMPARISON_PRECISION
            )

    @api.depends("maturity_date")
    def _compute_is_due(self) -> None:
        today = fields.Date.context_today(self)
        for pdc in self:
            pdc.is_due = bool(pdc.maturity_date and pdc.maturity_date <= today)

    def _search_is_due(self, operator: str, value: bool) -> List:
        """Enable ``is_due`` to be used inside Search View filters/domains."""
        today = fields.Date.context_today(self)
        if (operator == "=" and value) or (operator == "!=" and not value):
            return [("maturity_date", "<=", today)]
        return [("maturity_date", ">", today)]

    # =====================================================================
    # ORM OVERRIDES
    # =====================================================================
    @api.model_create_multi
    def create(self, vals_list: List[Dict]) -> "PdcPayment":
        """Assign the next sequence number on creation.

        Uses ``ir.sequence`` (company-scoped, see data/pdc_sequence.xml) so
        numbering behaves correctly across multi-company installations,
        rather than a naive incrementing counter.
        """
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                seq_company_id = vals.get("company_id", self.env.company.id)
                vals["name"] = (
                        self.env["ir.sequence"]
                        .with_company(seq_company_id)
                        .next_by_code(PDC_SEQUENCE_CODE)
                        or _("New")
                )
        return super().create(vals_list)

    def unlink(self):
        """Prevent deletion of documents that are no longer in Draft/Cancelled.

        Posted or in-flight documents must be cancelled first, preserving a
        clean audit trail (mirrors core ``account.move`` behaviour).
        """
        for pdc in self:
            if pdc.state not in ("draft", "cancelled"):
                raise UserError(
                    _(
                        "You cannot delete PDC '%(name)s' while it is in the "
                        "'%(state)s' state. Cancel it first.",
                        name=pdc.name,
                        state=pdc.state,
                    )
                )
        return super().unlink()

    # =====================================================================
    # VALIDATION HELPERS
    # =====================================================================
    def _check_balance(self) -> None:
        """Ensure the debit lines exactly foot to the header PDC Amount.

        Raises
        ------
        ValidationError
            If there are no lines, or the totals differ by more than the
            rounding tolerance defined in ``AMOUNT_COMPARISON_PRECISION``.
        """
        for pdc in self:
            if not pdc.line_ids:
                raise ValidationError(
                    _("PDC '%s' has no debit distribution lines. Please add "
                      "at least one line before proceeding.", pdc.name)
                )
            if not pdc.is_balanced:
                raise ValidationError(
                    _(
                        "PDC '%(name)s' is unbalanced: the debit lines total "
                        "%(lines_total)s but the PDC Amount is %(amount)s. "
                        "Both must match exactly.",
                        name=pdc.name,
                        lines_total=pdc.amount_lines_total,
                        amount=pdc.amount,
                    )
                )

    # =====================================================================
    # STATE TRANSITION ACTIONS (UI BUTTONS)
    # =====================================================================
    def action_register(self) -> bool:
        """Transition: draft -> registered.

        Locks in the debit distribution after validating that it balances
        against the header amount and that mandatory header fields are set.
        """
        for pdc in self:
            if pdc.state != "draft":
                raise UserError(_("Only Draft documents can be Registered."))
            if not pdc.journal_id.default_account_id:
                raise UserError(
                    _(
                        "The journal '%s' has no Default Account configured. "
                        "Please configure it before registering this PDC.",
                        pdc.journal_id.name,
                    )
                )
            pdc._check_balance()
        self.write({"state": "registered"})
        return True

    def action_convert_matured(self) -> bool:
        """Manually transition registered PDCs into matured immediately."""
        for pdc in self:
            if pdc.state != "registered":
                raise UserError(_("Only Registered documents can be marked as Matured."))

        self.write({"state": "matured"})
        return True

    def action_cancel(self) -> bool:
        """Transition: draft/registered/matured -> cancelled."""
        for pdc in self:
            if pdc.state == "posted":
                raise UserError(
                    _("Posted PDC '%s' cannot be cancelled directly. "
                      "Reverse the related Journal Entry first.", pdc.name)
                )
        self.write({"state": "cancelled"})
        return True

    def action_reset_to_draft(self) -> bool:
        """Transition: cancelled -> draft, for corrections and re-entry."""
        for pdc in self:
            if pdc.state != "cancelled":
                raise UserError(_("Only Cancelled documents can be reset to Draft."))
        self.write({"state": "draft"})
        return True

    def action_approve_and_post(self) -> bool:
        """Transition: matured -> posted.

        Core business logic of the PDC subsystem: generates and posts the
        corresponding ``account.move`` (see :meth:`_prepare_move_vals`),
        then closes the PDC document.
        """
        for pdc in self:
            if pdc.state != "matured":
                raise UserError(
                    _("PDC '%s' must be in the 'Matured' state before it "
                      "can be Approved & Posted.", pdc.name)
                )
            pdc._check_balance()
            move = pdc._create_and_post_move()
            pdc.write(
                {
                    "move_id": move.id,
                    "state": "posted",
                    "posted_date": fields.Date.context_today(pdc),
                }
            )
            pdc.message_post(
                body=_(
                    "PDC approved and posted. Journal Entry %s created.",
                    move.name,
                )
            )
        return True

    # =====================================================================
    # ACCOUNT.MOVE GENERATION
    # =====================================================================
    def _prepare_move_vals(self) -> Dict:
        """Build the ``account.move`` creation dict for a single PDC.

        Layout of the generated entry:
            * ONE credit line on ``journal_id.default_account_id`` for the
              full ``amount``.
            * ONE debit line per ``pdc.payment.line`` record, on that
              line's ``account_id``.

        Returns
        -------
        dict
            Values suitable for ``account.move.create()``.
        """
        self.ensure_one()
        credit_account = self.journal_id.default_account_id
        if not credit_account:
            raise UserError(
                _(
                    "Cannot post PDC '%s': the journal '%s' has no Default "
                    "Account configured.",
                    self.name,
                    self.journal_id.name,
                )
            )

        move_line_vals: List[tuple] = []

        # --- Debit side: one line per distribution entry ---------------
        for line in self.line_ids:
            move_line_vals.append(
                (
                    0,
                    0,
                    {
                        "account_id": line.account_id.id,
                        "name": line.reference or line.remarks or self.name,
                        "debit": line.amount,
                        "credit": 0.0,
                        "partner_id": False,
                    },
                )
            )

        # --- Credit side: single consolidated line on the journal ------
        move_line_vals.append(
            (
                0,
                0,
                {
                    "account_id": credit_account.id,
                    "name": self.narration or self.cheque_number or self.name,
                    "debit": 0.0,
                    "credit": self.amount,
                    "partner_id": False,
                },
            )
        )

        return {
            "move_type": "entry",
            "journal_id": self.journal_id.id,
            "date": self.maturity_date,
            "ref": self.cheque_number or self.name,
            "company_id": self.company_id.id,
            "narration": self.narration,
            # Reuse the pre-existing custom fields on account.move
            # (see models/account_move.py) instead of duplicating them.
            "payment_narration": self.narration,
            "cheque_number": self.cheque_number,
            # Back-reference for full traceability (see account.move inherit below).
            "pdc_payment_id": self.id,
            "line_ids": move_line_vals,
        }

    def _create_and_post_move(self):
        """Create and post the Journal Entry for ``self`` (single record).

        Returns
        -------
        account.move
            The newly posted journal entry.
        """
        self.ensure_one()
        move_vals = self._prepare_move_vals()
        move = self.env["account.move"].create(move_vals)
        move.action_post()
        _logger.info(
            "PDC '%s': posted Journal Entry '%s' (id=%s) for amount %s.",
            self.name,
            move.name,
            move.id,
            self.amount,
        )
        return move

    # =====================================================================
    # SMART BUTTON NAVIGATION
    # =====================================================================
    def action_view_journal_entry(self) -> Dict:
        """Open the generated Journal Entry from the PDC form's smart button."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_journal_line"
        )
        action.update(
            {
                "view_mode": "form",
                "views": [(False, "form")],
                "res_id": self.move_id.id,
                "target": "current",
            }
        )
        return action


class PdcPaymentLine(models.Model):
    """Debit distribution line attached to a ``pdc.payment`` header."""

    _name = "pdc.payment.line"
    _description = "Post-Dated Payment Debit Line"
    _order = "sequence, id"
    _check_company_auto = True

    payment_id = fields.Many2one(
        comodel_name="pdc.payment",
        string="PDC Reference",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(string="Sequence", default=10)

    company_id = fields.Many2one(
        comodel_name="res.company",
        related="payment_id.company_id",
        store=True,
        readonly=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="payment_id.currency_id",
        store=True,
        readonly=True,
    )

    account_id = fields.Many2one(
        comodel_name="account.account",
        string="Debit Account",
        required=True,
        check_company=True,
        domain="[('deprecated', '=', False), ('company_ids', 'in', company_id)]",
        help="Chart of Accounts account to be DEBITED for this portion of "
             "the PDC once it is posted (e.g. an expense or liability account).",
    )
    amount = fields.Monetary(
        string="Amount",
        required=True,
        currency_field="currency_id",
    )
    reference = fields.Char(
        string="Reference",
        help="Optional cross-reference (e.g. Vendor Bill number) for this "
             "distribution line.",
    )
    remarks = fields.Char(string="Remarks")

    _sql_constraints = [
        (
            "line_amount_positive",
            "CHECK(amount > 0)",
            "Each debit line amount must be strictly positive.",
        ),
    ]
