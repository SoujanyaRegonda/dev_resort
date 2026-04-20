/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { onMounted } from "@odoo/owl";

patch(PaymentScreen.prototype, {

    /**
     * 1. Auto-check the invoice requirement the moment the payment screen loads.
     */
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            if (this.currentOrder && !this.currentOrder.is_to_invoice()) {
                this.currentOrder.set_to_invoice(true);
            }
        });
    },

    /**
     * 2. Override the CORRECT Odoo 18 method attached to the Invoice checkbox.
     * This prevents the cashier from unchecking it.
     */
    toggleIsToInvoice() {
        // If it is already set to true, the user is trying to uncheck it. Block it.
        if (this.currentOrder.is_to_invoice()) {
            this.dialog.add(AlertDialog, {
                title: _t('Invoice Mandatory'),
                body: _t('Invoice generation is mandatory and cannot be disabled.'),
            });
        } else {
            // If it is somehow false, allow the standard toggle to check it.
            super.toggleIsToInvoice(...arguments);
        }
    },

    /**
     * 3. Final safeguard: Ensure the order is marked for invoice before validation.
     * This catches any edge cases where the UI lock was somehow bypassed.
     */
    async _finalizeValidation() {
        if (!this.currentOrder) {
            return false;
        }

        // Auto-check invoice if it somehow bypassed the UI locks
        if (!this.currentOrder.is_to_invoice()) {
            this.currentOrder.set_to_invoice(true);
        }

        // Proceed with standard payment finalization
        return await super._finalizeValidation(...arguments);
    }
});