/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import paymentForm from "@payment/js/payment_form";

patch(paymentForm.prototype, {
    /**
     * Add `acs_appointment_id` to the transaction route params.
     *
     * Odoo 18 payment form stores runtime data in `paymentContext`.
     *
     * @override
     * @returns {object}
     */
    _prepareTransactionRouteParams() {
        const transactionRouteParams = super._prepareTransactionRouteParams(...arguments);
        const acsAppointmentId = this.paymentContext?.acsAppointmentId;

        return {
            ...transactionRouteParams,
            acs_appointment_id: acsAppointmentId ? parseInt(acsAppointmentId, 10) : undefined,
        };
    },
});