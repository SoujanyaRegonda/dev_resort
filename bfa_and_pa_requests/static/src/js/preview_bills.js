/** @odoo-module */

import { patch } from "@web/core/utils/patch";
import { ListController } from "@web/views/list/list_controller";
import { useService } from "@web/core/utils/hooks";

/**
 * Odoo 18 Migration of payment_advice_form.
 * This file replaces the legacy ListController.include.
 * IMPORTANT: In Odoo 18, buttons are not appended via jQuery in JS.
 * You must add the button in XML (see the list button XML below) and link it to _onOpenPDF.
 */
patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        this.actionService = useService("action");
        this.orm = useService("orm");

        // CRITICAL: Do NOT add 'this.rpc = useService("rpc")' here.
        // This is what causes the "Service rpc is not available" crash.
    },

    /**
     * Logic for opening the PDF.
     * Replaces the legacy _getActionOpenPDF and button click handler.
     */
    _onOpenPDF() {
        // Selection-aware: Get ID from the first selected row in the list
        const resId = this.model.root.selection[0]?.resId || this.model.root.resId;

        if (!resId) {
            // No record selected
            return;
        }

        this.actionService.doAction({
            type: 'ir.actions.act_url',
            url: `/web/content/?model=${this.model.root.resModel}&id=${resId}&field=original_bills`,
            target: 'new',
        });
    },

    // --- PRESERVED COMMENTED CODE (MIGRATED TO ODOO 18 SYNTAX) ---
    /*
    async _fetchOriginalBillFilename(resId) {
        const result = await this.orm.read(
            this.model.root.resModel,
            [resId],
            ['original_bills_filename']
        );
        if (result && result.length > 0 && result[0].original_bills_filename) {
            return result[0].original_bills_filename;
        }
        return false;
    },

    async _onOpenPDFWithDownload() {
        const resId = this.model.root.selection[0]?.resId || this.model.root.resId;
        if (!resId) return;

        const filename = await this._fetchOriginalBillFilename(resId);
        if (filename) {
            this.actionService.doAction({
                type: 'ir.actions.act_url',
                url: `/web/content/${this.model.root.resModel}/${resId}/original_bills?download=true`,
                target: 'new',
            });
        } else {
            // In Odoo 18, use notification service instead of alert()
            // console.warn('Filename not available.');
        }
    },
    */
});

/**
 * Vanilla JS listener for activity automation.
 * Preserved exactly as in the original file.
 */
document.addEventListener('click', function(ev) {
    if (ev.target && ev.target.closest('.action_approve')) {
        const doneButton = document.querySelector('.o_ActivityMarkDonePopoverContent_doneButton');
        if (doneButton) {
            doneButton.click();
        }
    }
});