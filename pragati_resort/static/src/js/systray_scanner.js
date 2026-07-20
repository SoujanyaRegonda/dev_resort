/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component } from "@odoo/owl";

class PatrolScannerSystray extends Component {
    setup() {
        this.actionService = useService("action");
    }

    // When the guard clicks the top-bar icon, redirect them to the scanner!
    onClick() {
        this.actionService.doAction({
            type: "ir.actions.act_url",
            url: "/security/patrol/scan",
            target: "self",
        });
    }
}

PatrolScannerSystray.template = "pragati_resort.PatrolScannerSystray";

// This adds our new button to the Odoo "systray" (the top right navigation bar)
registry.category("systray").add("pragati_resort.PatrolScannerSystray", {
    Component: PatrolScannerSystray,
}, { sequence: 1 }); // Sequence 1 puts it to the far left of the group!