/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";

publicWidget.registry.ZipCodeFetch = publicWidget.Widget.extend({
    selector: "#zip_code",

    async start() {
        const result = await this._super(...arguments);

        try {
            const data = await rpc("/get_zip_codes", {});

            if (Array.isArray(data) && this.el) {
                this.el.innerHTML = "";

                const placeholder = document.createElement("option");
                placeholder.textContent = "Select Zip Code...";
                placeholder.value = "";
                placeholder.selected = true;
                placeholder.disabled = true;
                this.el.appendChild(placeholder);

                data.forEach((item) => {
                    const zip = item.zip_field || "";
                    const location = item.location_field || "";
                    const optValue = location ? `${zip} - ${location}` : zip;

                    const option = document.createElement("option");
                    option.textContent = optValue;
                    option.value = zip || optValue;
                    this.el.appendChild(option);
                });
            }
        } catch (error) {
            console.error("Failed to fetch zip codes:", error);
        }

        return result;
    },
});

export default publicWidget.registry.ZipCodeFetch;