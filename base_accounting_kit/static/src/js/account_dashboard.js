/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useRef } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

export class AccountingDashboard extends Component {
    static template = "base_accounting_kit.Invoicedashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.currency = null;

        // This requires t-ref="root" on the main div in the XML
        this.root = useRef("root");

        onMounted(() => {
            this._initDashboard();
            this._bindEvents();
        });

        onWillUnmount(() => {
            if (window.myCharts) {
                window.myCharts.destroy();
                window.myCharts = undefined;
            }
            if (window.donut) {
                window.donut.destroy();
                window.donut = undefined;
            }
            if (window.donuts) {
                window.donuts.destroy();
                window.donuts = undefined;
            }

            if (this.root.el) {
                $(this.root.el).off();
            }
        });
    }

    // -------------------------------------------------------------------------
    // Currency formatting
    // -------------------------------------------------------------------------

    format_currency(currency, amount) {
        if (!currency) return amount; // Fallback if currency fails to load
        if (typeof amount !== "number") {
            amount = parseFloat(amount) || 0;
        }
        var formatted_value = amount.toLocaleString(currency.language, {
            minimumFractionDigits: 2,
        });
        if (currency.position === "after") {
            return formatted_value + " " + currency.symbol;
        } else {
            return currency.symbol + " " + formatted_value;
        }
    }

    // -------------------------------------------------------------------------
    // Event binding
    // -------------------------------------------------------------------------

    _bindEvents() {
        var $el = $(this.root.el);

        $el.on("click", ".invoice_dashboard",               (ev) => this.onclick_dashboard(ev));
        $el.on("click", "#prog_bar",                        (ev) => this.onclick_prog_bar(ev));
        $el.on("click", "#invoice_this_month",              (ev) => this.onclick_invoice_this_month(ev));
        $el.on("click", "#invoice_this_year",               (ev) => this.onclick_invoice_this_year(ev));
        $el.on("click", "#invoice_last_month",              (ev) => this.onclick_invoice_last_month(ev));
        $el.on("click", "#invoice_last_year",               (ev) => this.onclick_invoice_last_year(ev));
        $el.on("click", "#onclick_banks_balance",           (ev) => this.onclick_bank_balance(ev));
        $el.on("click", "#income_this_month",               (ev) => this.onclick_income_this_month(ev));
        $el.on("click", "#income_this_year",                (ev) => this.onclick_income_this_year(ev));
        $el.on("click", "#income_last_month",               (ev) => this.onclick_income_last_month(ev));
        $el.on("click", "#income_last_year",                (ev) => this.onclick_income_last_year(ev));
        $el.on("click", "#total_aged_payable",              (ev) => this.onclick_total_aged_payable(ev));
        $el.on("click", "#in_ex_bar_chart",                 (ev) => this.onclick_in_ex_bar_chart(ev));
        $el.on("click", "#aged_recevable_pie_chart",        (ev) => this.onclick_aged_recevable_pie_chart(ev));
        $el.on("click", "#invoice_bar_chart",               (ev) => this.onclick_invoice_bar_chart(ev));
        $el.on("click", ".overdue_line_cust",               (ev) => this.onclick_overdue_line_cust(ev));
        $el.on("click", ".top_customers",                   (ev) => this.onclick_top_customers(ev));
        $el.on("click", ".top_customers_amount",            (ev) => this.onclick_top_customers_amount(ev));
        $el.on("click", "#bank_balance_hide",               (ev) => this.onclick_bank_balance_hide(ev));
        $el.on("click", "#cash_balance_hide",               (ev) => this.onclick_cash_balance_hide(ev));
        $el.on("click", "#in_ex_hide",                      (ev) => this.onclick_in_ex_hide(ev));
        $el.on("click", "#aged_payable_hide",               (ev) => this.onclick_aged_payable_hide(ev));
        $el.on("click", "#unreconciled_counts_this_year",   (ev) => this.unreconciled_year(ev));
        $el.on("click", "#unreconciled_items_",             (ev) => this.unreconciled_month(ev));
        $el.on("click", "#total_customer_invoice_paid_current_month",  (ev) => this.invoice_month_paid(ev));
        $el.on("click", "#total_customer_invoice_current_month",       (ev) => this.invoice_month(ev));
        $el.on("click", "#total_supplier_invoice_paid_current_month",  (ev) => this.bill_month_paid(ev));
        $el.on("click", "#total_supplier_invoice_current_month",       (ev) => this.bill_month(ev));
        $el.on("click", "#total_customer_invoice_paid_current_year",   (ev) => this.invoice_year_paid(ev));
        $el.on("click", "#total_customer_invoice_current_year",        (ev) => this.invoice_year(ev));
        $el.on("click", "#total_supplier_invoice_paid_current_year",   (ev) => this.bill_year_paid(ev));
        $el.on("click", "#total_supplier_invoice_current_year",        (ev) => this.bill_year(ev));
        $el.on("click", "#net_profit_current_year",         (ev) => this.profit_income_year(ev));
        $el.on("click", "#net_profit_current_months",       (ev) => this.profit_income_month(ev));
        $el.on("click", "#total_incomes_this_year",         (ev) => this.total_income_year(ev));
        $el.on("click", "#total_incomes_",                  (ev) => this.total_income_month(ev));
        $el.on("click", "#total_expense_this_year",         (ev) => this.expense_year(ev));
        $el.on("click", "#total_expenses_",                 (ev) => this.expense_month(ev));
        $el.on("click", "#todayincome",                     (ev) => this.todayincome(ev));
        $el.on("click", "#todayexpense",                    (ev) => this.todayexpense(ev));

        $el.on("change", "#aged_receivable_values", (e) => {
            e.stopPropagation();
            this.onclick_aged_payable($el.find("#aged_receivable_values").val());
        });

        $el.on("change", "#aged_payable_value", (e) => {
            e.stopPropagation();
            $el.find(".aged_receivable_this_month").empty();
            this.onclick_aged_receivable($el.find("#aged_payable_value").val());
        });

        $el.on("change", "#top_10_customer_value", (e) => {
            e.stopPropagation();
            $el.find(".top_10_customers_this_month").empty();
            this.onclick_top_10_month($el.find("#top_10_customer_value").val());
        });

        $el.on("change", "#invoice_values", (e) => {
            e.stopPropagation();
            var value = $(e.target).val();
            if (value === "this_year") {
                this.onclick_invoice_this_year($el.find("#invoice_values").val());
            } else {
                this.onclick_invoice_this_month($el.find("#invoice_values").val());
            }
        });

        $el.on("change", "#income_expense_values", (e) => {
            e.stopPropagation();
            var value = $(e.target).val();
            if (value === "income_this_year") {
                this.onclick_income_this_year($el.find("#income_expense_values").val());
            } else if (value === "income_this_month") {
                this.onclick_income_this_month($el.find("#income_expense_values").val());
            } else if (value === "income_last_month") {
                this.onclick_income_last_month($el.find("#income_expense_values").val());
            } else {
                this.onclick_income_last_year($el.find("#income_expense_values").val());
            }
        });

        $el.on("change", "#toggle-two", (ev) => this.onclick_toggle_two(ev));
    }

    // -------------------------------------------------------------------------
    // Dashboard initialisation
    // -------------------------------------------------------------------------

    async _initDashboard() {
        var self = this;

        if ($.fn.bootstrapToggle) {
            $("#toggle-two").bootstrapToggle({
                on: "View All Entries",
                off: "View Posted Entries",
            });
        }

        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) {
            posted = "posted";
        }

        // Fetch currency first
        try {
            this.currency = await this.orm.call("account.move", "get_currency", []);
        } catch (e) {
            console.error("Failed to load currency", e);
            this.currency = { symbol: "$", position: "before", language: "en-US" };
        }
        var currency = this.currency;

        // Income this month chart
        this.orm.call("account.move", "get_income_this_month", [posted]).then(function (result) {
            if (!result) return;
            var ctx = document.getElementById("canvas").getContext("2d");
            var income = result.income || [];
            var expense = result.expense || [];
            var profit = result.profit || [];
            var labels = result.date || [];
            if (window.myCharts !== undefined) window.myCharts.destroy();
            window.myCharts = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: labels,
                    datasets: [
                        { label: "Income", data: income, backgroundColor: "#66aecf", borderColor: "#66aecf", borderWidth: 1, type: "bar", fill: false },
                        { label: "Expense", data: expense, backgroundColor: "#6993d6", borderColor: "#6993d6", borderWidth: 1, type: "bar", fill: false },
                        { label: "Profit/Loss", data: profit, backgroundColor: "#0bd465", borderColor: "#0bd465", borderWidth: 1, type: "line", fill: false },
                    ],
                },
                options: { responsive: true, maintainAspectRatio: false },
            });
        });

        // Today income / expense
        this.orm.call("account.move", "get_today_income_expense", [posted])
            .then(function (result) {
                if (!result || result.length < 2) return;
                var today_income = Math.abs(result[0]) || 0;
                var today_expense = Math.abs(result[1]) || 0;
                $("#today_income_value").text(self.format_currency(currency, today_income));
                $("#today_expense_value").text(self.format_currency(currency, today_expense));
                $("#todayincome").off("click").on("click", function () { self.todayincome(); }).css("cursor", "pointer");
                $("#todayexpense").off("click").on("click", function () { self.todayexpense(); }).css("cursor", "pointer");
            })
            .catch(function (error) {
                console.log("Error fetching today's data:", error);
            });

        // Aged payable doughnut
        var arg = "this_month";
        this.orm.call("account.move", "get_overdues_this_month_and_year", [posted, arg]).then(function (result) {
            if (!result || !result.due_partner) return;
            $(document).ready(function () {
                if (window.donut !== undefined) window.donut.destroy();
                window.donut = new Chart($("#canvas1"), {
                    type: "doughnut",
                    tooltipFillColor: "rgba(51, 51, 51, 0.55)",
                    data: {
                        labels: result.due_partner,
                        datasets: [{
                            data: result.due_amount,
                            backgroundColor: [
                                "#66aecf ", "#6993d6 ", "#666fcf", "#7c66cf", "#9c66cf",
                                "#bc66cf ", "#b75fcc", " #cb5fbf ", " #cc5f7f ", " #cc6260",
                                "#cc815f", "#cca15f ", "#ccc25f", "#b9cf66", "#99cf66",
                                " #75cb5f ", "#60cc6c", "#804D8000", "#80B33300", "#80CC80CC", "#f2552c", "#00cccc",
                                "#1f2e2e", "#993333", "#00cca3", "#1a1a00", "#3399ff",
                                "#8066664D", "#80991AFF", "#808E666FF", "#804DB3FF", "#801AB399",
                                "#80E666B3", "#8033991A", "#80CC9999", "#80B3B31A", "#8000E680",
                                "#804D8066", "#80809980", "#80E6FF80", "#801AFF33", "#80999933",
                                "#80FF3380", "#80CCCC00", "#8066E64D", "#804D80CC", "#809900B3",
                                "#80E64D66", "#804DB380", "#80FF4D4D", "#8099E6E6", "#806666FF",
                            ],
                            hoverBackgroundColor: [
                                "#66aecf ", "#6993d6 ", "#666fcf", "#7c66cf", "#9c66cf",
                                "#bc66cf ", "#b75fcc", " #cb5fbf ", " #cc5f7f ", " #cc6260",
                                "#cc815f", "#cca15f ", "#ccc25f", "#b9cf66", "#99cf66",
                                " #75cb5f ", "#60cc6c", "#804D8000", "#80B33300", "#80CC80CC", "#f2552c", "#00cccc",
                                "#1f2e2e", "#993333", "#00cca3", "#1a1a00", "#3399ff",
                                "#8066664D", "#80991AFF", "#808E666FF", "#804DB3FF", "#801AB399",
                                "#80E666B3", "#8033991A", "#80CC9999", "#80B3B31A", "#8000E680",
                                "#804D8066", "#80809980", "#80E6FF80", "#801AFF33", "#80999933",
                                "#80FF3380", "#80CCCC00", "#8066E64D", "#804D80CC", "#809900B3",
                                "#80E64D66", "#804DB380", "#80FF4D4D", "#8099E6E6", "#806666FF",
                            ],
                        }],
                    },
                    options: { responsive: false },
                });
            });
        });

        // Total invoice current month
        this.orm.call("account.move", "get_total_invoice_current_month", [posted]).then(function (result) {
            if (!result || result.length < 9) return; // Safety check for array size

            $("#total_supplier_invoice_paid").hide();
            $("#total_supplier_invoice").hide();
            $("#total_customer_invoice_paid").hide();
            $("#total_customer_invoice").hide();
            $("#tot_invoice").hide();
            $("#tot_supplier_inv").hide();

            $("#total_supplier_invoice_paid_current_month").empty();
            $("#total_supplier_invoice_current_month").empty();
            $("#total_customer_invoice_paid_current_month").empty();
            $("#total_customer_invoice_current_month").empty();
            $("#tot_invoice_current_month").empty();
            $("#tot_supplier_inv_current_month").empty();

            $("#total_supplier_invoice_paid_current_year").hide();
            $("#total_supplier_invoice_current_year").hide();
            $("#total_customer_invoice_paid_current_year").hide();
            $("#total_customer_invoice_current_year").hide();
            $("#tot_invoice_current_year").hide();
            $("#tot_supplier_inv_current_year").hide();

            $("#total_supplier_invoice_paid_current_month").show();
            $("#total_supplier_invoice_current_month").show();
            $("#total_customer_invoice_paid_current_month").show();
            $("#total_customer_invoice_current_month").show();
            $("#tot_invoice_current_month").show();
            $("#tot_supplier_inv_current_month").show();

            var tot_invoice_current_month = result[0][0] || 0;
            var tot_credit_current_month = result[1][0] || 0;
            var tot_supplier_inv_current_month = result[2][0] || 0;
            var tot_supplier_refund_current_month = result[3][0] || 0;
            var tot_customer_invoice_paid_current_month = result[4][0] || 0;
            var tot_supplier_invoice_paid_current_month = result[5][0] || 0;
            var tot_customer_credit_paid_current_month = result[6][0] || 0;
            var tot_supplier_refund_paid_current_month = result[7][0] || 0;

            var customer_invoice_total_current_month = (tot_invoice_current_month - tot_credit_current_month).toFixed(2);
            var customer_invoice_paid_current_month = (tot_customer_invoice_paid_current_month - tot_customer_credit_paid_current_month).toFixed(2);
            var supplier_invoice_total_current_month = (tot_supplier_inv_current_month - tot_supplier_refund_current_month).toFixed(2);
            var supplier_invoice_paid_current_month = (tot_supplier_invoice_paid_current_month - tot_supplier_refund_paid_current_month).toFixed(2);

            $("#tot_supplier_inv_current_month").attr("value", supplier_invoice_paid_current_month).attr("max", supplier_invoice_total_current_month);
            $("#tot_invoice_current_month").attr("value", customer_invoice_paid_current_month).attr("max", customer_invoice_total_current_month);

            var cur = result[8] || currency;
            $('#total_customer_invoice_paid_current_month').append('<div class="logo"><span>' + self.format_currency(cur, customer_invoice_paid_current_month) + "</span><span>Total Paid</span></div>");
            $('#total_customer_invoice_current_month').append('<div class="logo"><span>' + self.format_currency(cur, customer_invoice_total_current_month) + "</span><span>Total Invoice</span></div>");
            $('#total_supplier_invoice_paid_current_month').append('<div class="logo"><span>' + self.format_currency(cur, supplier_invoice_paid_current_month) + "</span><span>Total Paid</span></div>");
            $('#total_supplier_invoice_current_month').append('<div class="logo"><span>' + self.format_currency(cur, supplier_invoice_total_current_month) + "</span><span>Total Invoice</span></div>");
        });

        // Aged receivable doughnut
        var arg2 = "last_month";
        this.orm.call("account.move", "get_latebillss", [posted, arg2]).then(function (result) {
            if (!result || !result.bill_partner) return;
            $(document).ready(function () {
                if (window.donuts !== undefined) window.donuts.destroy();
                window.donuts = new Chart($("#horizontalbarChart"), {
                    type: "doughnut",
                    tooltipFillColor: "rgba(51, 51, 51, 0.55)",
                    data: {
                        labels: result.bill_partner,
                        datasets: [{
                            data: result.bill_amount,
                            backgroundColor: [
                                "#66aecf ", "#6993d6 ", "#666fcf", "#7c66cf", "#9c66cf",
                                "#bc66cf ", "#b75fcc", " #cb5fbf ", " #cc5f7f ", " #cc6260",
                                "#cc815f", "#cca15f ", "#ccc25f", "#b9cf66", "#99cf66",
                                " #75cb5f ", "#60cc6c", "#804D8000", "#80B33300", "#80CC80CC", "#f2552c", "#00cccc",
                                "#1f2e2e", "#993333", "#00cca3", "#1a1a00", "#3399ff",
                                "#8066664D", "#80991AFF", "#808E666FF", "#804DB3FF", "#801AB399",
                                "#80E666B3", "#8033991A", "#80CC9999", "#80B3B31A", "#8000E680",
                                "#804D8066", "#80809980", "#80E6FF80", "#801AFF33", "#80999933",
                                "#80FF3380", "#80CCCC00", "#8066E64D", "#804D80CC", "#809900B3",
                                "#80E64D66", "#804DB380", "#80FF4D4D", "#8099E6E6", "#806666FF",
                            ],
                            hoverBackgroundColor: [
                                "#66aecf ", "#6993d6 ", "#666fcf", "#7c66cf", "#9c66cf",
                                "#bc66cf ", "#b75fcc", " #cb5fbf ", " #cc5f7f ", " #cc6260",
                                "#cc815f", "#cca15f ", "#ccc25f", "#b9cf66", "#99cf66",
                                " #75cb5f ", "#60cc6c", "#804D8000", "#80B33300", "#80CC80CC", "#f2552c", "#00cccc",
                                "#1f2e2e", "#993333", "#00cca3", "#1a1a00", "#3399ff",
                                "#8066664D", "#80991AFF", "#808E666FF", "#804DB3FF", "#801AB399",
                                "#80E666B3", "#8033991A", "#80CC9999", "#80B3B31A", "#8000E680",
                                "#804D8066", "#80809980", "#80E6FF80", "#801AFF33", "#80999933",
                                "#80FF3380", "#80CCCC00", "#8066E64D", "#804D80CC", "#809900B3",
                                "#80E64D66", "#804DB380", "#80FF4D4D", "#8099E6E6", "#806666FF",
                            ],
                        }],
                    },
                    options: { responsive: false },
                });
            });
        });

        // Overdues list
        this.orm.call("account.move", "get_overdues", []).then(function (result) {
            var due_count = 0;
            if (result && Array.isArray(result)) {
                result.forEach(function (x) {
                    due_count++;
                    $("#overdues").append(
                        '<li><a class="overdue_line_cust" href="#" id="line_' + x.parent + '" data-user-id="' + x.parent + '">' +
                        x.due_partner + "</a>&nbsp;&nbsp;&nbsp;&nbsp;<span>" + x.due_amount + " " + currency.symbol + "</span></li>"
                    );
                });
            }
            $("#due_count").append('<span class="badge badge-danger">' + due_count + " Due(s)</span>");
        });

        // Top 10 customers this month
        var f = "this_month";
        this.orm.call("account.move", "get_top_10_customers_month", [posted, f]).then(function (result) {
            var due_count = 0;
            var amount;
            $("#top_10_customers_this_month").empty();
            if (result && Array.isArray(result)) {
                result.forEach(function (x) {
                    $("#top_10_customers_this_month").show();
                    due_count++;
                    amount = self.format_currency(currency, x.amount);
                    $("#top_10_customers_this_month").append(
                        '<li><div id="line_' + x.parent + '" data-user-id="' + x.parent + '">' + x.customers + "</div>" +
                        '<div id="line_' + x.parent + '" data-user-id="' + x.parent + '">' + amount + "</div></li>"
                    );
                    $("#line_" + x.parent).on("click", function () {
                        self.action.doAction({
                            res_model: "res.partner",
                            name: _t("Partner"),
                            views: [[false, "form"]],
                            type: "ir.actions.act_window",
                            res_id: x.parent,
                        });
                    });
                });
            }
        });

        // Bank balance
        this.orm.call("account.move", "bank_balance", [posted]).then(function (result) {
            if (result && result.banks && Array.isArray(result.banks)) {
                var banks = result["banks"];
                var amount;
                var balance = result["banking"] || [];
                var bnk_ids = result["bank_ids"] || [];
                for (var k = 0; k < banks.length; k++) {
                    amount = self.format_currency(currency, balance[k]);
                    $("#current_bank_balance").append(
                        '<li><div val="' + bnk_ids[k] + '" id="b_' + bnk_ids[k] + '">' + banks[k] + "</div><div>" + amount + "</div></li>"
                    );
                    $("#drop_charts_balance").append("<li>" + balance[k] + "</li>");
                    $("#b_" + bnk_ids[k]).on("click", function (ev) {
                        self.action.doAction({
                            res_model: "account.account",
                            name: _t("Account"),
                            views: [[false, "form"]],
                            type: "ir.actions.act_window",
                            res_id: parseInt(this.id.replace("b_", "")),
                        });
                    });
                }
            }
        });

        // Late bills
        this.orm.call("account.move", "get_latebills", []).then(function (result) {
            var late_count = 0;
            if (result && Array.isArray(result)) {
                result.forEach(function (x) {
                    late_count++;
                    $("#latebills").append(
                        '<li><a class="overdue_line_cust" href="#" id="line_' + x.parent + '" data-user-id="' + x.parent + '">' +
                        x.partner + "<span>" + x.amount + " " + currency.symbol + "</span></a></li>"
                    );
                });
            }
            $("#late_count").append('<span class="badge badge-danger">' + late_count + " Late(s)</span>");
        });

        // Total invoice (all time)
        this.orm.call("account.move", "get_total_invoice", []).then(function (result) {
            if (result && result[0] && result[0].sum) {
                var total_invoice = result[0].sum;
                $("#total_invoice").append("<span>" + total_invoice + " " + currency.symbol + "</span> ");
            }
        });

        // Total invoice this month
        this.orm.call("account.move", "get_total_invoice_this_month", [posted]).then(function (result) {
            if (result && result[0] && result[0].sum) {
                var total_invoices_this_month = result[0].sum.toFixed(2);
                $("#total_invoices_").append("<span>" + total_invoices_this_month + " " + currency.symbol + '</span> <div class="title">This month</div>');
            }
        });

        // Total invoice last month
        this.orm.call("account.move", "get_total_invoice_last_month", []).then(function (result) {
            if (result && result[0] && result[0].sum) {
                var invoice_last_month = result[0].sum;
                $("#total_invoices_last").append("<span>" + invoice_last_month + " " + currency.symbol + '</span><div class="title">Last month</div>');
            }
        });

        // Unreconciled items
        this.orm.call("account.move", "unreconcile_items", []).then(function (result) {
            if (result && result[0] && result[0].count !== undefined) {
                var unreconciled_count = result[0].count;
                $("#unreconciled_items").append("<span>" + unreconciled_count + " Item(s)</span> ");
            }
        });

        this.orm.call("account.move", "unreconcile_items_this_month", [posted]).then(function (result) {
            if (result && result[0] && result[0].count !== undefined) {
                var unreconciled_counts_ = result[0].count;
                $("#unreconciled_items_").empty().append("<span>" + unreconciled_counts_ + ' Item(s)</span><div class="title">This month</div>');
            }
        });

        this.orm.call("account.move", "unreconcile_items_this_year", [posted]).then(function (result) {
            if (result && result[0] && result[0].count !== undefined) {
                var unreconciled_counts_this_year = result[0].count;
                $("#unreconciled_counts_this_year").empty().append("<span>" + unreconciled_counts_this_year + ' Item(s)</span><div class="title">This Year</div>');
            }
        });

        this.orm.call("account.move", "unreconcile_items_last_year", []).then(function (result) {
            if (result && result[0] && result[0].count !== undefined) {
                var unreconciled_counts_last_year = result[0].count;
                $("#unreconciled_counts_last_year").empty().append("<span>" + unreconciled_counts_last_year + ' Item(s)</span><div class="title">Last Year</div>');
            }
        });

        // Monthly income/expense summaries
        this.orm.call("account.move", "month_income", []).then(function (result) {
            if (result && result[0]) {
                var income = -(result[0].debit - result[0].credit) || 0;
                $("#total_income").append("<span>" + self.format_currency(currency, income) + "</span>");
            }
        });

        this.orm.call("account.move", "month_income_this_month", [posted]).then(function (result) {
            if (result && result[0]) {
                var incomes_ = -(result[0].debit - result[0].credit) || 0;
                $("#total_incomes_").empty().append("<span>" + self.format_currency(currency, incomes_) + '</span><div class="title">This month</div>');
            }
        });

        this.orm.call("account.move", "month_income_last_month", []).then(function (result) {
            if (result && result[0]) {
                var incomes_last = -(result[0].debit - result[0].credit) || 0;
                $("#total_incomes_last").append("<span>" + self.format_currency(currency, incomes_last) + '</span><div class="title">Last month</div>');
            }
        });

        this.orm.call("account.move", "month_expense", []).then(function (result) {
            if (result && result[0]) {
                var expense = (result[0].debit - result[0].credit) || 0;
                $("#total_expense").append("<span>" + self.format_currency(currency, expense) + "</span>");
            }
        });

        this.orm.call("account.move", "month_expense_this_month", [posted]).then(function (result) {
            if (result && result[0]) {
                var expense_this_month = (result[0].debit - result[0].credit) || 0;
                $("#total_expenses_").empty().append("<span>" + self.format_currency(currency, expense_this_month) + '</span><div class="title">This month</div>');
            }
        });

        this.orm.call("account.move", "month_expense_this_year", [posted]).then(function (result) {
            if (result && result[0]) {
                var expense_this_year = (result[0].debit - result[0].credit) || 0;
                $("#total_expense_this_year").empty().append("<span>" + self.format_currency(currency, expense_this_year) + '</span><div class="title">This Year</div>');
            }
        });

        this.orm.call("account.move", "month_income_last_year", []).then(function (result) {
            if (result && result[0]) {
                var incomes_last_year = -(result[0].debit - result[0].credit) || 0;
                $("#total_incomes_last_year").empty().append("<span>" + self.format_currency(currency, incomes_last_year) + '</span><div class="title">Last Year</div>');
            }
        });

        this.orm.call("account.move", "month_income_this_year", [posted]).then(function (result) {
            if (result && result[0]) {
                var incomes_this_year = -(result[0].debit - result[0].credit) || 0;
                $("#total_incomes_this_year").empty().append("<span>" + self.format_currency(currency, incomes_this_year) + '</span><div class="title">This Year</div>');
            }
        });

        // Net profit this month
        this.orm.call("account.move", "profit_income_this_month", [posted]).then(function (result) {
            if (!result || result.length < 2) return;
            var res0 = result[0] === undefined ? 0 : result[0];
            var res1 = result[1] === undefined ? 0 : result[1];
            var net_profit = -res1 - res0;
            $("#net_profit_current_months").empty().append("<span>" + self.format_currency(currency, net_profit) + ' </span> <div class="title">This Month</div>');
        });

        // Net profit this year
        this.orm.call("account.move", "profit_income_this_year", [posted]).then(function (result) {
            if (!result || result.length < 2) return;
            var res0 = result[0] === undefined ? 0 : result[0];
            var res1 = result[1] === undefined ? 0 : result[1];
            var net_profit = -res1 - res0;
            $("#net_profit_current_year").empty().append("<span>" + self.format_currency(currency, net_profit) + ' </span> <div class="title">This Year</div>');
        });
    }

    // -------------------------------------------------------------------------
    // Click handlers
    // -------------------------------------------------------------------------

    profit_income_year(ev) {
        var posted = false;
        this.orm.call("account.move", "click_profit_income_year", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: _t("Net Profit or Loss"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    profit_income_month(ev) {
        var posted = false;
        this.orm.call("account.move", "click_profit_income_month", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: _t("Net Profit or Loss"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    total_income_year(ev) {
        var posted = false;
        this.orm.call("account.move", "click_total_income_year", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: _t("Total Income"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    total_income_month(ev) {
        var posted = false;
        this.orm.call("account.move", "click_total_income_month", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: _t("Total Income"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    expense_year(ev) {
        var posted = false;
        this.orm.call("account.move", "click_expense_year", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: _t("Total Expenses"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    expense_month(ev) {
        var posted = false;
        this.orm.call("account.move", "click_expense_month", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: _t("Total Expenses"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    todayincome(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_today_income", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: "Today Income",
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    todayexpense(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_today_expense", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: "Today Expense",
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    unreconciled_year(ev) {
        var posted = false;
        this.orm.call("account.move", "click_unreconcile_year", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: _t("Unreconciled"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    unreconciled_month(ev) {
        var posted = false;
        this.orm.call("account.move", "click_unreconcile_month", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move.line",
                name: _t("Unreconciled"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    invoice_month_paid(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_invoice_month_paid", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move",
                name: _t("Paid"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    invoice_month(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_invoice_month", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move",
                name: _t("Invoice"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    bill_month_paid(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_bill_month_paid", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move",
                name: _t("Paid"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    bill_month(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_bill_month", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move",
                name: _t("Invoice"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    bill_year(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_bill_year", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move",
                name: _t("Invoice"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    bill_year_paid(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_bill_year_paid", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move",
                name: _t("Paid"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    invoice_year(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_invoice_year", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move",
                name: _t("Invoice"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    invoice_year_paid(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "click_invoice_year_paid", [posted]).then((result) => {
            if(!result) return;
            this.action.doAction({
                res_model: "account.move",
                name: _t("Paid"),
                views: [[false, "list"], [false, "form"]],
                type: "ir.actions.act_window",
                domain: [["id", "in", result]],
            });
        });
    }

    onclick_toggle_two(ev) {
        this.onclick_aged_payable($(this.root.el).find("#aged_receivable_values").val());
        this.onclick_aged_receivable($(this.root.el).find("#aged_payable_value").val());
        this.onclick_invoice_this_year(ev);
        this.onclick_invoice_this_month(ev);
        this.onclick_income_this_month(ev);
        this.onclick_income_last_month(ev);
        this.onclick_income_last_year(ev);
        this.onclick_income_this_year(ev);
    }

    onclick_top_10_month(f) {
        var posted = false;
        var self = this;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "get_currency", []).then(function (result) {
            self.currency = result;
        });
        this.orm.call("account.move", "get_top_10_customers_month", [posted, f]).then((result) => {
            var currency = this.currency;
            $("#top_10_customers").hide();
            $("#top_10_customers_last_month").hide();
            $("#top_10_customers_this_month").show();
            $("#top_10_customers_this_month").empty();
            var due_count = 0;
            if (result && Array.isArray(result)) {
                result.forEach((x) => {
                    due_count++;
                    var amount = this.format_currency(currency, x.amount);
                    $("#top_10_customers_this_month").append(
                        '<li><div id="line_' + x.parent + '" data-user-id="' + x.parent + '">' + x.customers + "</div>" +
                        '<div id="line_' + x.parent + '" data-user-id="' + x.parent + '">' + amount + "</div></li>"
                    );
                    $("#line_" + x.parent).on("click", () => {
                        this.action.doAction({
                            res_model: "res.partner",
                            name: _t("Partner"),
                            views: [[false, "form"]],
                            type: "ir.actions.act_window",
                            res_id: x.parent,
                        });
                    });
                });
            }
        });
    }

    onclick_income_last_year(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "get_income_last_year", [posted]).then(function (result) {
            if (!result) return;
            $("#net_profit_current_months").hide();
            $("#net_profit_last_month").hide();
            $("#net_profit_this_year").hide();
            $("#net_profit_last_year").show();
            var ctx = document.getElementById("canvas").getContext("2d");
            if (window.myCharts !== undefined) window.myCharts.destroy();
            window.myCharts = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: result.month || [],
                    datasets: [
                        { label: "Income", data: result.income || [], backgroundColor: "#66aecf", borderColor: "#66aecf", borderWidth: 1, type: "bar", fill: false },
                        { label: "Expense", data: result.expense || [], backgroundColor: "#6993d6", borderColor: "#6993d6", borderWidth: 1, type: "bar", fill: false },
                        { label: "Profit/Loss", data: result.profit || [], backgroundColor: "#0bd465", borderColor: "#0bd465", borderWidth: 1, type: "line", fill: false },
                    ],
                },
                options: { responsive: true, maintainAspectRatio: false },
            });
        });
    }

    onclick_income_last_month(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "get_income_last_month", [posted]).then(function (result) {
            if (!result) return;
            $("#net_profit_current_months").hide();
            $("#net_profit_this_year").hide();
            $("#net_profit_last_year").hide();
            $("#net_profit_last_month").show();
            var ctx = document.getElementById("canvas").getContext("2d");
            if (window.myCharts !== undefined) window.myCharts.destroy();
            window.myCharts = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: result.date || [],
                    datasets: [
                        { label: "Income", data: result.income || [], backgroundColor: "#66aecf", borderColor: "#66aecf", borderWidth: 1, type: "bar", fill: false },
                        { label: "Expense", data: result.expense || [], backgroundColor: "#6993d6", borderColor: "#6993d6", borderWidth: 1, type: "bar", fill: false },
                        { label: "Profit/Loss", data: result.profit || [], backgroundColor: "#0bd465", borderColor: "#0bd465", borderWidth: 1, type: "line", fill: false },
                    ],
                },
                options: { responsive: true, maintainAspectRatio: false },
            });
        });
    }

    onclick_income_this_year(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "get_income_this_year", [posted]).then(function (result) {
            if (!result) return;
            $("#net_profit_current_months").hide();
            $("#net_profit_last_month").hide();
            $("#net_profit_last_year").hide();
            $("#net_profit_this_year").show();
            var ctx = document.getElementById("canvas").getContext("2d");
            if (window.myCharts !== undefined) window.myCharts.destroy();
            window.myCharts = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: result.month || [],
                    datasets: [
                        { label: "Income", data: result.income || [], backgroundColor: "#66aecf", borderColor: "#66aecf", borderWidth: 1, type: "bar", fill: false },
                        { label: "Expense", data: result.expense || [], backgroundColor: "#6993d6", borderColor: "#6993d6", borderWidth: 1, type: "bar", fill: false },
                        { label: "Profit/Loss", data: result.profit || [], backgroundColor: "#0bd465", borderColor: "#0bd465", borderWidth: 1, type: "line", fill: false },
                    ],
                },
                options: { responsive: true, maintainAspectRatio: false },
            });
        });
    }

    onclick_invoice_this_year(ev) {
        var posted = false;
        var self = this;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "get_currency", []).then((result) => { this.currency = result; });
        this.orm.call("account.move", "get_total_invoice_current_year", [posted]).then((result) => {
            if (!result || result.length < 9) return;
            var currency = this.currency;

            $("#total_supplier_invoice_paid").hide();
            $("#total_supplier_invoice").hide();
            $("#total_customer_invoice_paid").hide();
            $("#total_customer_invoice").hide();
            $("#tot_invoice").hide();
            $("#tot_supplier_inv").hide();

            $("#total_supplier_invoice_paid_current_month").hide();
            $("#total_supplier_invoice_current_month").hide();
            $("#total_customer_invoice_paid_current_month").hide();
            $("#total_customer_invoice_current_month").hide();
            $("#tot_invoice_current_month").hide();
            $("#tot_supplier_inv_current_month").hide();

            $("#total_supplier_invoice_paid_current_year").empty();
            $("#total_supplier_invoice_current_year").empty();
            $("#total_customer_invoice_paid_current_year").empty();
            $("#total_customer_invoice_current_year").empty();
            $("#tot_invoice_current_year").empty();
            $("#tot_supplier_inv_current_year").empty();

            $("#total_supplier_invoice_paid_current_year").show();
            $("#total_supplier_invoice_current_year").show();
            $("#total_customer_invoice_paid_current_year").show();
            $("#total_customer_invoice_current_year").show();
            $("#tot_invoice_current_year").show();
            $("#tot_supplier_inv_current_year").show();

            var tot_invoice_current_year                = result[0][0] || 0;
            var tot_credit_current_year                 = result[1][0] || 0;
            var tot_supplier_inv_current_year           = result[2][0] || 0;
            var tot_supplier_refund_current_year        = result[3][0] || 0;
            var tot_customer_invoice_paid_current_year  = result[4][0] || 0;
            var tot_supplier_invoice_paid_current_year  = result[5][0] || 0;
            var tot_customer_credit_paid_current_year   = result[6][0] || 0;
            var tot_supplier_refund_paid_current_year   = result[7][0] || 0;

            var customer_invoice_total_current_year  = (tot_invoice_current_year - tot_credit_current_year).toFixed(2);
            var customer_invoice_paid_current_year   = (tot_customer_invoice_paid_current_year - tot_customer_credit_paid_current_year).toFixed(2);
            var supplier_invoice_total_current_year  = (tot_supplier_inv_current_year - tot_supplier_refund_current_year).toFixed(2);
            var supplier_invoice_paid_current_year   = (tot_supplier_invoice_paid_current_year - tot_supplier_refund_paid_current_year).toFixed(2);

            $("#tot_supplier_inv_current_year").attr("value", supplier_invoice_paid_current_year).attr("max", supplier_invoice_total_current_year);
            $("#tot_invoice_current_year").attr("value", customer_invoice_paid_current_year).attr("max", customer_invoice_total_current_year);

            $('#total_customer_invoice_paid_current_year').append('<div class="logo"><span>' + self.format_currency(currency, customer_invoice_paid_current_year)  + "</span><span>Total Paid</span></div>");
            $('#total_customer_invoice_current_year').append('<div class="logo"><span>' + self.format_currency(currency, customer_invoice_total_current_year) + "</span><span>Total Invoice</span></div>");
            $('#total_supplier_invoice_paid_current_year').append('<div class="logo"><span>' + self.format_currency(currency, supplier_invoice_paid_current_year)  + "</span><span>Total Paid</span></div>");
            $('#total_supplier_invoice_current_year').append('<div class="logo"><span>' + self.format_currency(currency, supplier_invoice_total_current_year) + "</span><span>Total Invoice</span></div>");
        });
    }

    onclick_invoice_this_month(ev) {
        var posted = false;
        var self = this;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "get_currency", []).then((result) => { this.currency = result; });
        this.orm.call("account.move", "get_total_invoice_current_month", [posted]).then((result) => {
            if (!result || result.length < 9) return;
            var currency = this.currency;

            $("#total_supplier_invoice_paid").hide();
            $("#total_supplier_invoice").hide();
            $("#total_customer_invoice_paid").hide();
            $("#total_customer_invoice").hide();
            $("#tot_invoice").hide();
            $("#tot_supplier_inv").hide();

            $("#total_supplier_invoice_paid_current_year").hide();
            $("#total_supplier_invoice_current_year").hide();
            $("#total_customer_invoice_paid_current_year").hide();
            $("#total_customer_invoice_current_year").hide();
            $("#tot_invoice_current_year").hide();
            $("#tot_supplier_inv_current_year").hide();

            $("#total_supplier_invoice_paid_current_month").empty();
            $("#total_supplier_invoice_current_month").empty();
            $("#total_customer_invoice_paid_current_month").empty();
            $("#total_customer_invoice_current_month").empty();
            $("#tot_invoice_current_month").empty();
            $("#tot_supplier_inv_current_month").empty();

            $("#total_supplier_invoice_paid_current_month").show();
            $("#total_supplier_invoice_current_month").show();
            $("#total_customer_invoice_paid_current_month").show();
            $("#total_customer_invoice_current_month").show();
            $("#tot_invoice_current_month").show();
            $("#tot_supplier_inv_current_month").show();

            var tot_invoice_current_month               = result[0][0] || 0;
            var tot_credit_current_month                = result[1][0] || 0;
            var tot_supplier_inv_current_month          = result[2][0] || 0;
            var tot_supplier_refund_current_month       = result[3][0] || 0;
            var tot_customer_invoice_paid_current_month = result[4][0] || 0;
            var tot_supplier_invoice_paid_current_month = result[5][0] || 0;
            var tot_customer_credit_paid_current_month  = result[6][0] || 0;
            var tot_supplier_refund_paid_current_month  = result[7][0] || 0;

            var customer_invoice_total_current_month = (tot_invoice_current_month - tot_credit_current_month).toFixed(2);
            var customer_invoice_paid_current_month  = (tot_customer_invoice_paid_current_month - tot_customer_credit_paid_current_month).toFixed(2);
            var supplier_invoice_total_current_month = (tot_supplier_inv_current_month - tot_supplier_refund_current_month).toFixed(2);
            var supplier_invoice_paid_current_month  = (tot_supplier_invoice_paid_current_month - tot_supplier_refund_paid_current_month).toFixed(2);

            $("#tot_supplier_inv_current_month").attr("value", supplier_invoice_paid_current_month).attr("max",   supplier_invoice_total_current_month);
            $("#tot_invoice_current_month").attr("value", customer_invoice_paid_current_month).attr("max",   customer_invoice_total_current_month);

            $('#total_customer_invoice_paid_current_month').append('<div class="logo"><span>' + self.format_currency(currency, customer_invoice_paid_current_month)  + "</span><span>Total Paid</span></div>");
            $('#total_customer_invoice_current_month').append('<div class="logo"><span>' + self.format_currency(currency, customer_invoice_total_current_month) + "</span><span>Total Invoice</span></div>");
            $('#total_supplier_invoice_paid_current_month').append('<div class="logo"><span>' + self.format_currency(currency, supplier_invoice_paid_current_month)  + "</span><span>Total Paid</span></div>");
            $('#total_supplier_invoice_current_month').append('<div class="logo"><span>' + self.format_currency(currency, supplier_invoice_total_current_month) + "</span><span>Total Invoice</span></div>");
        });
    }

    onclick_income_this_month(ev) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "get_income_this_month", [posted]).then(function (result) {
            if (!result) return;
            var ctx = document.getElementById("canvas").getContext("2d");
            if (window.myCharts !== undefined) window.myCharts.destroy();
            window.myCharts = new Chart(ctx, {
                type: "bar",
                data: {
                    labels: result.date || [],
                    datasets: [
                        { label: "Income", data: result.income || [], backgroundColor: "#66aecf", borderColor: "#66aecf", borderWidth: 1, type: "bar", fill: false },
                        { label: "Expense", data: result.expense || [], backgroundColor: "#6993d6", borderColor: "#6993d6", borderWidth: 1, type: "bar", fill: false },
                        { label: "Profit/Loss", data: result.profit || [], backgroundColor: "#0bd465", borderColor: "#0bd465", borderWidth: 1, type: "line", fill: false },
                    ],
                },
                options: { responsive: true, maintainAspectRatio: false },
            });
        });
    }

    onclick_aged_payable(f) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "get_overdues_this_month_and_year", [posted, f]).then(function (result) {
            if (!result || !result.due_partner) return;
            $(document).ready(function () {
                if (window.donut !== undefined) window.donut.destroy();
                window.donut = new Chart($("#canvas1"), {
                    type: "doughnut",
                    tooltipFillColor: "rgba(51, 51, 51, 0.55)",
                    data: {
                        labels: result.due_partner,
                        datasets: [{
                            data: result.due_amount,
                            backgroundColor: [
                                "#66aecf ", "#6993d6 ", "#666fcf", "#7c66cf", "#9c66cf",
                                "#bc66cf ", "#b75fcc", " #cb5fbf ", " #cc5f7f ", " #cc6260",
                                "#cc815f", "#cca15f ", "#ccc25f", "#b9cf66", "#99cf66",
                                " #75cb5f ", "#60cc6c", "#804D8000", "#80B33300", "#80CC80CC", "#f2552c", "#00cccc",
                                "#1f2e2e", "#993333", "#00cca3", "#1a1a00", "#3399ff",
                                "#8066664D", "#80991AFF", "#808E666FF", "#804DB3FF", "#801AB399",
                                "#80E666B3", "#8033991A", "#80CC9999", "#80B3B31A", "#8000E680",
                                "#804D8066", "#80809980", "#80E6FF80", "#801AFF33", "#80999933",
                                "#80FF3380", "#80CCCC00", "#8066E64D", "#804D80CC", "#809900B3",
                                "#80E64D66", "#804DB380", "#80FF4D4D", "#8099E6E6", "#806666FF",
                            ],
                            hoverBackgroundColor: [
                                "#66aecf ", "#6993d6 ", "#666fcf", "#7c66cf", "#9c66cf",
                                "#bc66cf ", "#b75fcc", " #cb5fbf ", " #cc5f7f ", " #cc6260",
                                "#cc815f", "#cca15f ", "#ccc25f", "#b9cf66", "#99cf66",
                                " #75cb5f ", "#60cc6c", "#804D8000", "#80B33300", "#80CC80CC", "#f2552c", "#00cccc",
                                "#1f2e2e", "#993333", "#00cca3", "#1a1a00", "#3399ff",
                                "#8066664D", "#80991AFF", "#808E666FF", "#804DB3FF", "#801AB399",
                                "#80E666B3", "#8033991A", "#80CC9999", "#80B3B31A", "#8000E680",
                                "#804D8066", "#80809980", "#80E6FF80", "#801AFF33", "#80999933",
                                "#80FF3380", "#80CCCC00", "#8066E64D", "#804D80CC", "#809900B3",
                                "#80E64D66", "#804DB380", "#80FF4D4D", "#8099E6E6", "#806666FF",
                            ],
                        }],
                    },
                    options: { responsive: false },
                });
            });
        });
    }

    onclick_aged_receivable(f) {
        var posted = false;
        if ($("#toggle-two")[0] && $("#toggle-two")[0].checked === true) { posted = "posted"; }
        this.orm.call("account.move", "get_latebillss", [posted, f]).then(function (result) {
            if (!result || !result.bill_partner) return;
            $(document).ready(function () {
                if (window.donuts !== undefined) window.donuts.destroy();
                window.donuts = new Chart($("#horizontalbarChart"), {
                    type: "doughnut",
                    tooltipFillColor: "rgba(51, 51, 51, 0.55)",
                    data: {
                        labels: result.bill_partner,
                        datasets: [{
                            data: result.bill_amount,
                            backgroundColor: [
                                "#66aecf ", "#6993d6 ", "#666fcf", "#7c66cf", "#9c66cf",
                                "#bc66cf ", "#b75fcc", " #cb5fbf ", " #cc5f7f ", " #cc6260",
                                "#cc815f", "#cca15f ", "#ccc25f", "#b9cf66", "#99cf66",
                                " #75cb5f ", "#60cc6c", "#804D8000", "#80B33300", "#80CC80CC", "#f2552c", "#00cccc",
                                "#1f2e2e", "#993333", "#00cca3", "#1a1a00", "#3399ff",
                                "#8066664D", "#80991AFF", "#808E666FF", "#804DB3FF", "#801AB399",
                                "#80E666B3", "#8033991A", "#80CC9999", "#80B3B31A", "#8000E680",
                                "#804D8066", "#80809980", "#80E6FF80", "#801AFF33", "#80999933",
                                "#80FF3380", "#80CCCC00", "#8066E64D", "#804D80CC", "#809900B3",
                                "#80E64D66", "#804DB380", "#80FF4D4D", "#8099E6E6", "#806666FF",
                            ],
                            hoverBackgroundColor: [
                                "#66aecf ", "#6993d6 ", "#666fcf", "#7c66cf", "#9c66cf",
                                "#bc66cf ", "#b75fcc", " #cb5fbf ", " #cc5f7f ", " #cc6260",
                                "#cc815f", "#cca15f ", "#ccc25f", "#b9cf66", "#99cf66",
                                " #75cb5f ", "#60cc6c", "#804D8000", "#80B33300", "#80CC80CC", "#f2552c", "#00cccc",
                                "#1f2e2e", "#993333", "#00cca3", "#1a1a00", "#3399ff",
                                "#8066664D", "#80991AFF", "#808E666FF", "#804DB3FF", "#801AB399",
                                "#80E666B3", "#8033991A", "#80CC9999", "#80B3B31A", "#8000E680",
                                "#804D8066", "#80809980", "#80E6FF80", "#801AFF33", "#80999933",
                                "#80FF3380", "#80CCCC00", "#8066E64D", "#804D80CC", "#809900B3",
                                "#80E64D66", "#804DB380", "#80FF4D4D", "#8099E6E6", "#806666FF",
                            ],
                        }],
                    },
                    options: { responsive: false },
                });
            });
        });
    }
}

registry.category("actions").add("invoice_dashboard", AccountingDashboard);