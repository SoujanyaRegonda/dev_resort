/** @odoo-module **/
import { Component } from "@odoo/owl";

export class LowStockLine extends Component {
    static template = "bi_pos_stock.LowStockLine";
    static props = { product: Object };
}