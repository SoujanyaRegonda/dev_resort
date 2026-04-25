/** @odoo-module **/

import { registry } from "@web/core/registry";

/**
 * Modern Odoo 18 implementation of the Search Bar filter.
 * We replace the deprecated legacy publicWidget and jQuery with a
 * lightweight, native Odoo 18 background service.
 */
const rayazorpaySearchService = {
    start() {
        console.log("Search Bar background service initialized");

        // Attach a global event listener, delegating the event just like the old selector: 'body'
        document.body.addEventListener('keyup', (ev) => {
            // Only execute if the user is typing in our specific input field
            if (ev.target && ev.target.id === 'rayazorpaySearch') {
                const filter = ev.target.value.toUpperCase();

                // Find the closest notebook (standard Odoo form notebook)
                const notebook = ev.target.closest('.o_notebook');
                if (!notebook) {
                    console.warn("Notebook element not found");
                    return;
                }

                // Target rows in the list view inside the One2many field
                const rows = notebook.querySelectorAll('table tbody tr.o_data_row');

                rows.forEach(row => {
                    let match = false;

                    // Iterate through cells (Customer Name, Amount, etc.) to find text match
                    row.querySelectorAll('td').forEach(cell => {
                        if (cell.textContent.toUpperCase().includes(filter)) {
                            match = true;
                        }
                    });

                    // Toggle visibility based on match using vanilla JS
                    row.style.display = match ? '' : 'none';
                });
            }
        });
    }
};

// Register this as a core service so it loads globally in the backend
registry.category("services").add("rayazorpay_search", rayazorpaySearchService);