/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component } from "@odoo/owl";

/**
 * Modern Odoo 18 implementation of the Depreciation Lines Toggler.
 * This component handles the visual state of posted/unposted lines
 * and triggers the backend move creation.
 */
export class AccountAssetWidget extends Component {
    static template = "base_accounting_kit.AccountAssetWidget";
    static props = {
        ...standardFieldProps,
    };

    /**
     * Determine visual class and title based on record data.
     */
    get buttonInfo() {
        const data = this.props.record.data;
        if (data.move_posted_check) {
            return {
                className: 'o_is_posted',
                title: _t('Posted'),
                disabled: true
            };
        } else if (data.move_check) {
            return {
                className: 'o_unposted',
                title: _t('Accounting entries waiting for manual verification'),
                disabled: true
            };
        } else {
            return {
                className: '',
                title: _t('Unposted'),
                disabled: false
            };
        }
    }

    /**
     * Handle the click event to trigger the 'create_move' method on the model.
     */
    async _onClick(ev) {
        ev.stopPropagation();
        if (this.buttonInfo.disabled) {
            return;
        }
        
        // Use the modern Odoo 'onButtonClick' flow or direct model call
        await this.props.record.model.root.triggerUp("button_clicked", {
            attrs: {
                name: 'create_move',
                type: 'object',
            },
            record: this.props.record,
        });
    }
}

// Register as a modern Odoo 18 field
export const accountAssetWidgetField = {
    component: AccountAssetWidget,
    supportedTypes: ["boolean", "integer"], // Adjust based on your technical field type
};

registry.category("fields").add("deprec_lines_toggler", accountAssetWidgetField);