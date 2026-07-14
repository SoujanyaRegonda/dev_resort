/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { Component } from "@odoo/owl";
import { useAddPayslips } from '../add_payslips_hook.js';

export class AddPayslipsWidget extends Component {
    static template = "pragtech_community_payroll.AddPayslipsWidget";
    
    setup() {
        this.addPayslips = useAddPayslips();
    }
    
    async onClick() {
        await this.addPayslips(this.props.record);
    }
}

registry.category("view_widgets").add("add_payslips", AddPayslipsWidget);