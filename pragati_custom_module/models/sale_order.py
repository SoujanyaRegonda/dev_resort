# -*- coding: utf-8 -*-
"""
sale_order.py

    Extends `sale.order` to support a decoupled "warehouse dispatch vs.
    last-mile delivery" workflow. Adds a computed readiness flag and an
    action that sends a customer-facing "your order has been delivered"
    email, restricted to orders whose related stock.picking(s) are fully
    Done.
    The Delivery Team in this business does not have access to (or use)
    the Inventory app. They work entirely from the Sales Order list/form
    views. The Warehouse Team validates pickings; once that validation
    is complete, the Delivery Team needs a single, safe, one-click action
    to notify the customer — without being able to fire that notification
    before the goods have actually left the warehouse.
    - `is_delivery_ready` is a stored computed Boolean, computed from the
      state of all `stock.picking` records linked via the order's
      `procurement_group_id` (the same relation Odoo's core "Delivery"
      smart button uses — see `picking_ids` below).
    - `delivery_email_sent` is a guard flag to make the action idempotent;
      once the email is sent, the action becomes a no-op (and the button
      can be hidden/relabeled in the view).
    - `action_send_delivery_email()` performs the actual guarded send via
      the mail.template defined in data/mail_template.xml.
"""

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    # ------------------------------------------------------------------
    # Fields
    # ------------------------------------------------------------------
    #
    # NOTE: `picking_ids` is NOT redeclared here. It is already provided
    # by core module `sale_stock` (confirmed present in this deployment —
    # it backs the standard "Delivery" smart button). We only add new
    # fields below; the compute method consumes the existing
    # `picking_ids` field as-is.

    is_delivery_ready = fields.Boolean(
        string="Delivery Ready",
        compute="_compute_is_delivery_ready",
        store=True,
        help=(
            "True only when this order has at least one related delivery "
            "(stock.picking of type 'outgoing') AND every such picking is "
            "in the 'done' state. Used to gate the "
            "'Confirm Delivery & Email' button so it cannot be used while "
            "goods are still in Draft/Waiting/Ready/Cancelled."
        ),
    )

    delivery_email_sent = fields.Boolean(
        string="Delivery Email Sent",
        default=False,
        copy=False,
        help=(
            "Idempotency guard. Set to True the first time "
            "action_send_delivery_email() successfully sends the "
            "confirmation email. Prevents duplicate customer emails from "
            "double-clicks or repeated manual triggers."
        ),
    )

    # ------------------------------------------------------------------
    # Compute methods
    # ------------------------------------------------------------------

    @api.depends(
        "picking_ids",
        "picking_ids.state",
    )
    def _compute_is_delivery_ready(self):
        """
            Sets `is_delivery_ready` to True iff the order has at least
            one outgoing delivery picking, and ALL outgoing pickings
            linked to the order are in state 'done'.

            An order can generate multiple pickings (e.g. backorders due
            to partial stock availability). Triggering the customer
            "delivered" email when only part of the order has shipped
            would be misleading. We deliberately require 100% of
            outgoing pickings to be Done before exposing the button.

            Filter `picking_ids` to outgoing (delivery) type only —
            ignoring incoming/internal transfers that may also be linked
            to the same procurement group in more complex routings — then
            check that the filtered set is both non-empty and uniformly
            'done'.
        """
        for order in self:
            outgoing_pickings = order.picking_ids.filtered(
                lambda p: p.picking_type_id.code == "outgoing"
            )
            order.is_delivery_ready = bool(outgoing_pickings) and all(
                picking.state == "done" for picking in outgoing_pickings
            )

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_send_delivery_email(self):
        """
            Sends the "Order Delivered" confirmation email to the
            customer using the `mail.template` defined in
            data/mail_template.xml, then marks the order so the email
            cannot be re-sent via this button.

            This is the single action exposed to the Delivery Team.
            It must be safe to expose broadly (no Inventory app
            permissions required) while remaining impossible to trigger
            before the warehouse has actually completed dispatch, and
            impossible to fire twice by accident (e.g. a driver
            double-tapping on a tablet).

            1. Hard server-side guard: re-validate `is_delivery_ready`
               and `delivery_email_sent` even though the button is also
               hidden/disabled in the view — the view-level `invisible`
               attribute is a UX convenience only, NOT a security
               boundary, since the action can still be called via the
               XML-RPC/JSON-RPC API or developer tools.
            2. Look up the mail template by its external XML ID.
            3. Send the email synchronously (force_send=True) so the
               driver gets immediate feedback if SMTP fails, rather than
               silently queuing.
            4. Flag `delivery_email_sent = True` and post a message in
               the order's chatter for audit trail purposes.

        RAISES:
            UserError: if called when the order is not actually
                delivery-ready, or if the email was already sent.
        """
        self.ensure_one()

        if not self.is_delivery_ready:
            raise UserError(
                _(
                    "Cannot send delivery confirmation: the related "
                    "delivery order is not yet marked as Done by the "
                    "warehouse team. Please wait for the Warehouse Team "
                    "to validate the picking first."
                )
            )

        if self.delivery_email_sent:
            raise UserError(
                _(
                    "The delivery confirmation email for order %(order)s "
                    "has already been sent and cannot be sent again."
                )
                % {"order": self.name}
            )

        template = self.env.ref(
            "pragati_custom_module.email_template_delivery_confirmation",
            raise_if_not_found=False,
        )
        if not template:
            raise UserError(
                _(
                    "Delivery confirmation email template is missing. "
                    "Please contact your system administrator."
                )
            )

        # force_send=True: the driver is standing there waiting for
        # confirmation feedback, so we don't want this silently sitting
        # in the mail queue cron for several minutes.
        template.send_mail(self.id, force_send=True)

        self.write({"delivery_email_sent": True})

        self.message_post(
            body=_(
                "Delivery confirmation email sent to customer (%(partner)s) "
                "by %(user)s."
            )
            % {
                "partner": self.partner_id.name,
                "user": self.env.user.name,
            }
        )

        return True