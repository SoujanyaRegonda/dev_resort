/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { AlertDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { AccountMoveService } from "@account/services/account_move_service";
import { onMounted } from "@odoo/owl";

/** * 1. FIX THE "JUMP" AND PDF DATA:
 * Using the XML ID ('account.account_invoices') ensures Odoo fetches the
 * correct filename format from the database. The 'additionalContext'
 * ensures the report engine knows exactly which invoice to print.
 */
patch(AccountMoveService.prototype, {
    async downloadPdf(accountMoveId) {
        // We REMOVED 'return await'.
        // This fires the action but immediately releases the UI.
        this.action.doAction('account.account_invoices', {
            additionalContext: {
                active_ids: [accountMoveId],
                active_model: 'account.move',
            },
        });

        // Return immediately so the cashier can see the receipt screen
        return true;
    },
});
/** * 2. MANDATORY INVOICE LOGIC:
 * Ensures the invoice toggle is always on and cannot be turned off.
 */
patch(PaymentScreen.prototype, {
    setup() {
        super.setup(...arguments);
        onMounted(() => {
            if (this.currentOrder && !this.currentOrder.is_to_invoice()) {
                this.currentOrder.set_to_invoice(true);
            }
        });
    },

    toggleIsToInvoice() {
        if (this.currentOrder.is_to_invoice()) {
            this.dialog.add(AlertDialog, {
                title: _t('Invoice Mandatory'),
                body: _t('Invoice generation is mandatory and cannot be disabled.'),
            });
        } else {
            super.toggleIsToInvoice(...arguments);
        }
    },

    async _finalizeValidation() {
        if (this.currentOrder && !this.currentOrder.is_to_invoice()) {
            this.currentOrder.set_to_invoice(true);
        }
        return await super._finalizeValidation(...arguments);
    }
});