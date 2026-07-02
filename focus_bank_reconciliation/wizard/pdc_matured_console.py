# -*- coding: utf-8 -*-
"""
Matured PDCs Console
=====================

A "Focus ERP"-style interactive console that REPLACES the plain list view
for the Matured PDCs screen.

Design rationale
-----------------
Rather than a live ``ir.actions.act_window`` domain (``state = 'matured'``)
which would show records immediately on open, the business wants a
*deliberate* two-step workflow:

    1. The accountant chooses a date parameter (As on Date / Specific Date)
       and clicks "Load PDCs".
    2. Only then are matching ``pdc.payment`` records fetched and displayed,
       ready for a single-click bulk "Approve & Post".

A ``TransientModel`` is the correct tool for this: it behaves like a
throwaway "search form + results grid" wizard, is automatically garbage
collected by Odoo, and - opened with ``target="inline"`` - renders as a
full-page dashboard rather than a popup, matching the requested UX.
"""
from __future__ import annotations

import logging
from typing import Dict

from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class PdcMaturedConsole(models.TransientModel):
    """Search + bulk-action console for Matured PDCs awaiting posting."""

    _name = "pdc.matured.console"
    _description = "Matured PDCs Console"

    # =====================================================================
    # CONFIGURATION FIELDS (search parameters)
    # =====================================================================

    name = fields.Char(
        string="Name",
        compute="_compute_name",
        store=False,
    )

    @api.depends()
    def _compute_name(self):
        for rec in self:
            rec.name = "Matured PDCs Console"

    _rec_name = "name"

    filter_type = fields.Selection(
        selection=[
            ("as_on_date", "As on Date"),
            ("specific_date", "Specific Date"),
        ],
        string="Filter Type",
        required=True,
        default="as_on_date",
        help="'As on Date' fetches every Matured PDC whose maturity date "
             "falls on or before the Target Date (a cumulative catch-up "
             "view). 'Specific Date' fetches only the PDCs maturing on "
             "exactly that date (today's clearing batch).",
    )
    target_date = fields.Date(
        string="Target Date",
        required=True,
        default=fields.Date.context_today,
        help="Reference date used together with 'Filter Type' to fetch "
             "the matching Matured PDCs.",
    )

    # =====================================================================
    # RESULTS
    # =====================================================================
    pdc_ids = fields.Many2many(
        comodel_name="pdc.payment",
        relation="pdc_matured_console_pdc_payment_rel",
        column1="console_id",
        column2="pdc_payment_id",
        string="Matured PDCs",
        help="Search results populated by 'Load PDCs'. Intentionally empty "
             "when the console is first opened - nothing is shown until "
             "the accountant explicitly loads a batch.",
    )

    total_amount = fields.Monetary(
        string="Total Amount",
        compute="_compute_pdc_count",
        currency_field="currency_id",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        default=lambda self: self.env.company.currency_id,
    )

    # =====================================================================
    # COMPUTE METHODS
    # =====================================================================
    @api.depends("pdc_ids", "pdc_ids.amount")
    def _compute_pdc_count(self) -> None:
        for console in self:
            console.total_amount = sum(console.pdc_ids.mapped("amount"))

    # =====================================================================
    # ACTIONS
    # =====================================================================
    def action_load_pdcs(self) -> bool:
        """Search for eligible Matured PDCs and populate ``pdc_ids``.

        The result set always starts from a clean slate (any previously
        loaded batch is discarded) so repeated clicks never accumulate
        stale records.
        """
        self.ensure_one()

        # 1. Always clear any previously loaded batch first.
        self.pdc_ids = [(5, 0, 0)]

        if not self.target_date:
            raise UserError(_("Please set a Target Date before loading."))

        domain = [
            ('state', '=', 'matured'),
            ('company_id', '=', self.env.company.id)
        ]
        if self.filter_type == "as_on_date":
            domain.append(("maturity_date", "<=", self.target_date))
        else:  # specific_date
            domain.append(("maturity_date", "=", self.target_date))

        matured_pdcs = self.env["pdc.payment"].search(domain)

        # 2. Populate with the fresh result set.
        self.pdc_ids = [(6, 0, matured_pdcs.ids)]

        _logger.info(
            "PDC Matured Console: loaded %s record(s) using filter_type=%s, "
            "target_date=%s.",
            len(matured_pdcs),
            self.filter_type,
            self.target_date,
        )
        return True

    def action_mass_approve_and_post(self) -> Dict:
        """Approve & Post every PDC currently loaded in the console.

        After processing, the console automatically re-runs
        :meth:`action_load_pdcs`, which removes the now-posted records
        from the result set (since they no longer match ``state =
        'matured'``) - giving the accountant instant visual confirmation
        of what was processed.

        Returns
        -------
        dict
            A window action that keeps the user on the same console
            (target='inline') with the refreshed, now-shorter list.
        """
        self.ensure_one()

        if not self.pdc_ids:
            raise UserError(_("There are no loaded PDCs to post. Click 'Load PDCs' first."))

        processed = self.pdc_ids
        _logger.info(
            "PDC Matured Console: mass-posting %s record(s): %s",
            len(processed),
            ", ".join(processed.mapped("name")),
        )

        errors = []
        for pdc in processed:
            try:
                # Each PDC is posted independently and wrapped so that a
                # single failing record (e.g. missing default account)
                # does not abort the entire batch.
                with self.env.cr.savepoint():
                    pdc.action_approve_and_post()
            except UserError as exc:
                errors.append(_("%(name)s: %(error)s", name=pdc.name, error=str(exc)))

        # Refresh the grid so posted (now non-matured) records drop off.
        self.action_load_pdcs()

        reload_action = {
            "type": "ir.actions.act_window",
            "res_model": "pdc.matured.console",
            "view_mode": "form",
            "res_id": self.id,
            "target": "current",
        }

        if errors:
            # IMPORTANT: we deliberately do NOT raise here. Each PDC was
            # posted inside its own cr.savepoint(), so successes are only
            # rolled back on their own failure - raising an exception at
            # this point would abort the entire HTTP request/transaction
            # and undo every successful post along with it. Instead we
            # report failures as a non-blocking, sticky notification and
            # chain straight into the console reload.
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("PDC Mass Posting: Partial Failure"),
                    "message": _(
                        "%(posted)s posted successfully. %(failed)s failed:\n%(errors)s",
                        posted=len(processed) - len(errors),
                        failed=len(errors),
                        errors="\n".join(errors),
                    ),
                    "type": "warning",
                    "sticky": True,
                    "next": reload_action,
                },
            }

        return reload_action
