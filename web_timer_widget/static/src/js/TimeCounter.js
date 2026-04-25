/** @odoo-module **/

import { registry } from "@web/core/registry";
import { formatFloatTime } from "@web/views/fields/formatters";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { Component, useState, onWillUpdateProps, onWillStart, onWillDestroy } from "@odoo/owl";

export class AcsTimer extends Component {
    static template = "web_timer_widget.AcsTimeCounter";

    // In Odoo 18, props should be explicitly defined
    static props = {
        ...standardFieldProps,
        acs_timer_start_field: { type: String, optional: true },
        acs_timer_stop_field: { type: String, optional: true },
        duration_field: { type: String, optional: true },
        ongoing: { type: Boolean, optional: true },
        duration: { type: Number, optional: true },
    };

    setup() {
        super.setup();
        this.state = useState({
            duration:
                this.props.duration !== undefined
                    ? this.props.duration
                    : this.props.record.data[this.props.duration_field],
        });

        const newLocal = this;
        let timer_running = 0;

        if (this.props.record.data[this.props.acs_timer_start_field]) {
            timer_running = 1;
        }
        if (this.props.record.data[this.props.acs_timer_start_field] && this.props.record.data[this.props.acs_timer_stop_field]) {
            timer_running = 0;
        }

        this.ongoing =
            this.props.ongoing !== undefined
                ? newLocal.props.ongoing
                : timer_running;

        onWillStart(() => this._runTimer());
        onWillUpdateProps((nextProps) => {
            this.ongoing = nextProps.ongoing;
            this._runTimer();
        });
        onWillDestroy(() => clearTimeout(this.timer));
    }

    get duration() {
        return formatFloatTime(this.state.duration / 60, { displaySeconds: true });
    }

    _runTimer() {
        if (this.ongoing) {
            this.timer = setTimeout(() => {
                this.state.duration += 1 / 60;
                this._runTimer();
            }, 1000);
        }
    }
}

// Odoo 18 REQUIRES this object structure to register a field
export const acsTimerField = {
    component: AcsTimer,
    supportedTypes: ["float"],
    extractProps: ({ attrs }) => {
        return {
            acs_timer_start_field: attrs.options.widget_start_field,
            acs_timer_stop_field: attrs.options.widget_stop_field,
            duration_field: attrs.options.duration_field,
        };
    },
};

registry.category("fields").add("AcsTimer", acsTimerField);