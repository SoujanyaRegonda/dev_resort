/** @odoo-module **/

import { loadJS } from "@web/core/assets";
import { registry } from "@web/core/registry";
// Odoo 18: Colors utility moved to core
import { getColor, hexToRGBA } from "@web/core/colors/colors";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

// Odoo 18: Global 'owl' destructuring is removed. Import directly from @odoo/owl
import { Component, onWillStart, useEffect, useRef } from "@odoo/owl";

export class AlmightyHmsGraphField extends Component {
    setup() {
        this.chart = null;
        this.canvasRef = useRef("canvas");

        // Safely parse data to prevent crashes if value is empty
        try {
            this.data = JSON.parse(this.props.value || "[]");
        } catch (e) {
            this.data = [];
        }

        onWillStart(() => loadJS("/web/static/lib/Chart/Chart.js"));

        useEffect(() => {
            this.renderChart();
            return () => {
                if (this.chart) {
                    this.chart.destroy();
                }
            };
        });
    }

    /**
     * Instantiates a Chart (Chart.js lib) to render the graph according to
     * the current config.
     */
    renderChart() {
        if (this.chart) {
            this.chart.destroy();
        }
        let config = this.getLineChartConfig();
        this.chart = new Chart(this.canvasRef.el, config);

        // Odoo 18 uses Chart.js v3/v4 where animationService is removed/deprecated.
        // We remove Chart.animationService.advance() to prevent undefined property crashes.
    }

    getLineChartConfig() {
        if (!this.data || this.data.length === 0) return {};

        const labels = this.data[0].values.map(function (pt) {
            return pt.x;
        });
        const borderColor = this.data[0].is_sample_data ? hexToRGBA(getColor(10), 0.1) : getColor(10);
        const backgroundColor = this.data[0].is_sample_data ? hexToRGBA(getColor(10), 0.05) : hexToRGBA(getColor(10), 0.2);

        let line_data = [
            {
                backgroundColor,
                borderColor: this.data[0].color || borderColor,
                data: this.data[0].values,
                fill: "start",
                label: this.data[0].key,
                borderWidth: 2,
            },
        ];

        if (this.data.length >= 2) {
            line_data.push({
                backgroundColor,
                borderColor: this.data[1].color || getColor(11),
                data: this.data[1].values,
                fill: "start",
                label: this.data[1].key,
                borderWidth: 2,
            });
        }

        return {
            type: "line",
            data: {
                labels,
                datasets: line_data,
            },
            options: {
                legend: { display: false },
                scales: {
                    yAxes: [{
                        display: true,
                        scaleLabel: {
                            display: true,
                            labelString: this.props.ylabel,
                            fontSize: 14
                        }
                    }],
                    xAxes: [{
                        display: true,
                        scaleLabel: {
                            display: true,
                            labelString: this.props.xlabel,
                            fontSize: 14
                        }
                    }]
                },
                maintainAspectRatio: false,
                elements: {
                    line: {
                        tension: 0.000001,
                    },
                },
                tooltips: {
                    intersect: false,
                    position: "nearest",
                    caretSize: 0,
                },
            },
        };
    }
}

AlmightyHmsGraphField.template = "acs_hms.AlmightyHmsGraphField";

// Odoo 18: ensure custom props are marked as optional to prevent validation crashes
AlmightyHmsGraphField.props = {
    ...standardFieldProps,
    xlabel: { type: String, optional: true },
    ylabel: { type: String, optional: true },
};

// Odoo 18 Field Registry requires a configuration object containing the component
export const almightyHmsGraphField = {
    component: AlmightyHmsGraphField,
    supportedTypes: ["text", "char"],
    extractProps: ({ attrs }) => {
        return {
            xlabel: attrs.xlabel,
            ylabel: attrs.ylabel,
        };
    },
};

registry.category("fields").add("AlmightyHmsGraph", almightyHmsGraphField);