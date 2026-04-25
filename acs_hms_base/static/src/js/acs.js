/** @odoo-module **/

import { registry } from "@web/core/registry";

export const acsBlockUiService = {
    dependencies: ["orm"], // We request the ORM service instead of the old web.rpc
    
    async start(env, { orm }) {
        try {
            // Get block_ui data from backend
            const block_data = await orm.call("res.company", "acs_get_blocking_data", []);
            
            // UI name
            if (block_data && block_data.name && block_data.name !== "False") {
                // Using modern vanilla JS instead of relying heavily on jQuery
                const block_ui = document.createElement("div");
                block_ui.className = "acs-block_ui";
                block_ui.innerHTML = block_data.name;
                document.body.appendChild(block_ui);
                block_ui.style.display = "block";
            }
        } catch (error) {
            console.warn("ACS Block UI fetch failed:", error);
        }
    }
};

// Register this as a service so it runs automatically when Odoo's web client starts
registry.category("services").add("acsBlockUiService", acsBlockUiService);