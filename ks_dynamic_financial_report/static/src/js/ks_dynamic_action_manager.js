/** @odoo-module **/

import { registry } from "@web/core/registry";
import { download } from "@web/core/network/download";

/**
 * Migrated ks_executexlsxReportDownloadAction to Odoo 18 OWL Action Handler
 * 100% Feature parity maintained.
 */
async function ksExecuteXlsxReportDownloadAction(env, action) {
    // Replaces ks_framework.blockUI()
    env.services.ui.block();
    
    try {
        // Replaces ks_session.get_file
        await download({
            url: '/ks_dynamic_financial_report',
            data: action.data,
        });
    } finally {
        // Replaces ks_framework.unblockUI()
        env.services.ui.unblock();
    }
}

// Odoo 18 modern action registry
registry.category("actions").add("ks_executexlsxReportDownloadAction", ksExecuteXlsxReportDownloadAction);