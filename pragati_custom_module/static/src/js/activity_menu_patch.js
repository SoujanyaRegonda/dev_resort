/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ActivityMenu } from "@mail/core/web/activity_menu";
import { user } from "@web/core/user";

// REMOVED the "contact_account_activity_routing" string argument
patch(ActivityMenu.prototype, {
    async openActivityGroup(activityGroup) {
        // Intercept ONLY the account.move (Vendor Bills) routing
        if (activityGroup.model === 'account.move') {

            this.env.services.action.doAction({
                type: 'ir.actions.act_window',
                name: "Pending Vendor Bills",
                res_model: 'account.move',
                views: [[false, 'list'], [false, 'form']],
                domain: [
                    ['activity_user_id', '=', user.userId],
                    ['move_type', '=', 'in_invoice']
                ],
                context: {
                    search_default_activities_overdue: 1,
                    search_default_activities_today: 1,
                    default_move_type: 'in_invoice',
                    journal_type: 'purchase'
                }
            }, {
                clearBreadcrumbs: true,
            });

            // Close the systray dropdown menu
            document.body.click();
        } else {
            // For all other notifications, run standard Odoo behavior
            return super.openActivityGroup(...arguments);
        }
    }
});