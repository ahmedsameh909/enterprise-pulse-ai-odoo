/** @odoo-module **/

import { Component, markRaw, onMounted, onWillStart, useEffect, useExternalListener, useRef, useState } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { downloadFile } from "@web/core/network/download";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { PulseExplorer } from "./explorer";
import { sections, cleanName } from "./sections";
import { useSetupAction } from "@web/search/action_hook";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";
import { channelMix, chartConfig, date, metrics, number, periods, shortDate, summarize } from "./metrics";

class PulseDashboard extends Component {
    static template = "enterprise_pulse.Dashboard";
    static components = { PulseExplorer };
    static props = { ...standardActionServiceProps };
    metrics = metrics;
    periods = periods;
    number = number;
    shortDate = shortDate;
    cleanName = cleanName;
    icons = {
        pulse: "M2 12h5l3-9 4 18 3-9h5",
        store: "M4 11v10h16V11M2 8l2-5h16l2 5a3.34 3.34 0 0 1-6.67 0 3.33 3.33 0 0 1-6.66 0A3.34 3.34 0 0 1 2 8Zm7 13v-6h6v6",
        down: "m6 9 6 6 6-6",
        right: "m9 6 6 6-6 6",
        calendar: "M4 5h16q1 0 1 1v14q0 1-1 1H4q-1 0-1-1V6q0-1 1-1ZM7 3v4m10-4v4M3 10h18",
        refresh: "M20 10a8.25 8.25 0 1 0-1 7M20 4v6h-6",
        download: "M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4",
        wallet: "M20 8H5a2 2 0 0 1 0-4h13v4M3 6v12q0 2 2 2h15q1 0 1-1V9q0-1-1-1m1 4h-5a2 2 0 1 0 0 4h5",
        bag: "M5 7h14l1.5 13q0 1-1.5 1H5q-1.5 0-1.5-1ZM8.5 10V6a3.5 3.5 0 0 1 7 0v4",
        trend: "m2 17 7-7 4 4 9-9m-7 0h7v7",
        receipt: "M5 3l3 2 4-2 4 2 3-2v18l-3-2-4 2-4-2-3 2ZM9 10h6m-6 4h4",
        open: "M5 19 19 5M6 5h13v13",
        box: "M12 2 3 7v10l9 5 9-5V7ZM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5",
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.menu = useService("menu");
        this.body = useRef("body");
        this.canvas = useRef("chart");
        const saved = this.props.state || this.props.globalState?.pulse || {};
        this.state = useState({
            busy: true, error: "", filters: saved.filters || { period: "30d" },
            metric: saved.metric || "revenue", mix: saved.mix || "orders", editDates: false,
            start: "", end: "", data: null,
            tab: saved.tab || "overview", reports: {}, reportErrors: {}, search: saved.search || "",
            prefs: saved.prefs || {}, wide: saved.wide || false, expanded: false,
            bars: saved.bars || false, exportSignal: 0,
        });
        useExternalListener(window, "keydown", (e) => {
            if (e.key === "Escape") {
                if (this.state.expanded) {
                    this.state.expanded = false;
                } else if (!this.body.el?.querySelector(".ep-enlarged")) {
                    this.state.wide = false;
                }
            }
        });
        const snapshot = () => ({
            filters: { ...this.state.filters }, metric: this.state.metric, mix: this.state.mix,
            tab: this.state.tab, prefs: JSON.parse(JSON.stringify(this.state.prefs)), search: this.state.search,
            wide: this.state.wide, bars: this.state.bars,
        });
        useSetupAction({ getLocalState: snapshot, getGlobalState: () => ({ pulse: snapshot() }) });
        onWillStart(async () => {
            [this.canExport] = await Promise.all([
                user.hasGroup("base.group_allow_export"), loadBundle("web.chartjs_lib"),
            ]);
        });
        onMounted(() => this.load());
        useEffect((canvas, data, metric, bars) => {
            if (canvas && data) {
                const chart = new Chart(canvas, chartConfig(canvas, data.summary, metric, this.format, bars));
                return () => chart.destroy();
            }
        }, () => [this.canvas.el, this.state.data, this.state.metric, this.state.bars]);
    }

    async load(changes = {}) {
        const filters = { ...this.state.filters, ...changes };
        this.state.busy = true;
        this.state.error = "";
        try {
            const data = await this.orm.call("sale.order", "get_ep_dashboard", [], filters);
            const options = { style: "currency", currency: data.currency };
            const money = new Intl.NumberFormat("en-US", options);
            const units = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
            const abbreviated = new Intl.NumberFormat("en-US",
                { ...options, notation: "compact", minimumFractionDigits: 0, maximumFractionDigits: 1 });
            this.format = (value, metric = "revenue", compact = false) => {
                if (metric === "orders") {
                    return compact ? units.format(value) : number(value);
                }
                return (compact ? abbreviated : money).format(value);
            };
            data.summary = summarize(data);
            data.mixes = {
                orders: channelMix(data.channels, "orders"),
                revenue: channelMix(data.channels, "revenue"),
            };
            this.state.filters = { ...filters, warehouse_id: data.warehouse_id };
            this.state.data = markRaw(data);
            this.state.start = data.start;
            this.state.end = data.end;
            this.state.editDates = false;
            this.pending = new Set();
            this.state.reports = {};
            this.state.reportErrors = {};
            if (Object.keys(changes).length) {
                this.state.prefs = {};
            }
            this.switchTab(this.tabs.some((t) => t.key === this.state.tab) ? this.state.tab : "overview");
        } catch (error) {
            this.state.error = error.data?.message || "Could not load the dashboard. Check your connection and retry.";
        } finally {
            this.state.busy = false;
        }
    }

    openMarketDemo() {
        return this.action.doAction("enterprise-pulse-ai-odoo.action_market_demo", {
            onClose: () => this.load(),
        });
    }

    get tabs() {
        const data = this.state.data;
        return [
            { key: "overview", label: "Overview", icon: "th-large" },
            { key: "products", label: "Sales & products", icon: "line-chart" },
            { key: "customers", label: "Customers", icon: "users" },
            { key: "inventory", label: "Inventory", icon: "cube" },
            ...(data?.purchase_access ? [{ key: "purchasing", label: "Purchasing", icon: "shopping-cart" }] : []),
            ...(data?.shipping_access ? [{ key: "delivery", label: "Fulfillment", icon: "truck" }] : []),
            { key: "directory", label: "All reports", icon: "folder-open-o" },
        ];
    }

    get title() {
        return this.state.tab === "overview" ? "Business overview" :
            this.tabs.find((t) => t.key === this.state.tab)?.label || "EnterprisePulse";
    }

    get directory() {
        const root = this.menu.getApps().find((app) => app.xmlid === "enterprise-pulse-ai-odoo.menu_enterprisepulse_root");
        const query = this.state.search.trim().toLowerCase();
        return (root ? this.menu.getMenuAsTree(root.id).childrenTree : [])
            .map((group) => ({
                name: group.name, id: group.id,
                items: group.childrenTree.filter((m) => m.actionID &&
                    (group.name + " " + m.name).toLowerCase().includes(query)),
            })).filter((g) => g.items.length);
    }

    get filename() {
        const { start, end } = this.state.data;
        return `EnterprisePulse-${this.warehouse?.code || "all"}-${start}-${end}`;
    }

    switchTab(tab, table = "") {
        this.state.tab = tab;
        this.state.expanded = false;
        this.body.el?.scrollTo(0, 0);
        if (tab === "directory") {
            return;
        }
        if (table || !this.state.prefs[tab]) {
            this.state.prefs[tab] = { table, query: "", sort: "", metric: "", kind: "", scope: "top", page: 1, size: 10, asc: false };
        }
        if (tab === "overview" && !this.state.data.purchase_access && !this.state.data.shipping_access) {
            return;
        }
        const key = ["overview", "purchasing", "delivery"].includes(tab) ? "operations" : tab;
        this.loadSection(key);
    }

    async loadSection(key) {
        if (this.pending.has(key) || this.state.reports[key]) {
            return;
        }
        const data = this.state.data;
        this.pending.add(key);
        delete this.state.reportErrors[key];
        try {
            const raw = await this.orm.call("sale.order", "get_ep_section", [], {
                section: key, warehouse_id: data.warehouse_id, start: data.start, end: data.end,
                period: data.period === "all" ? "all" : "custom",
            });
            if (this.state.data !== data) {
                return;
            }
            if (key === "operations") {
                for (const part of Object.keys(raw)) {
                    this.state.reports[part] = markRaw(sections[part](data, raw[part]));
                }
                this.state.reports.operations = true;
            } else {
                this.state.reports[key] = markRaw(sections[key](data, raw));
            }
        } catch (error) {
            if (this.state.data === data) {
                this.state.reportErrors[key] = error.data?.message || "Unable to load the breakdown.";
            }
        } finally {
            if (this.state.data === data) {
                this.pending.delete(key);
            }
        }
    }

    get sectionError() {
        const key = ["purchasing", "delivery", "overview"].includes(this.state.tab) ? "operations" : this.state.tab;
        return this.state.reportErrors[key];
    }

    get warehouse() {
        const data = this.state.data;
        return data.warehouses.find((wh) => wh.id === data.warehouse_id);
    }

    warehouseName(wh) {
        return wh ? wh.name.replace(/^(HM|EP DEMO) \| /, "") : "All warehouses";
    }

    changePeriod(event) {
        const period = event.target.value;
        if (period === "custom") {
            this.state.editDates = true;
        } else {
            this.state.editDates = false;
            this.load({ period });
        }
    }

    get dateRange() {
        const { start, end } = this.state.data;
        const first = date(start).toFormat(start.slice(0, 4) === end.slice(0, 4) ? "MMM d" : "MMM d, yyyy");
        return first + " – " + shortDate(end);
    }

    get stockRows() {
        const { total, low_ids, out } = this.state.data.inventory;
        return [
            { label: "Healthy stock", count: total - low_ids.length - out, color: "#11b69a",
                domain: [["available_quantity", ">", 0], ["id", "not in", low_ids]] },
            { label: "Low stock", count: low_ids.length, color: "#f6ae42", domain: [["id", "in", low_ids]] },
            { label: "Out of stock", count: out, color: "#ee687d", domain: [["available_quantity", "<=", 0]] },
        ];
    }

    async openRecords(name, model, domain, viewId = false) {
        return this.action.doAction({
            type: "ir.actions.act_window", name, res_model: model, domain,
            views: [[viewId, "list"], [false, "form"]], context: { create: false },
        });
    }

    openOrders(channel) {
        const domain = [...this.state.data.order_domain];
        if (channel) {
            domain.push(["sales_channel", "=", channel.name]);
        }
        return this.openRecords(channel ? channel.name || "Unspecified" : "Sales orders", "sale.order", domain);
    }

    openReturned() {
        return this.openItems(null, [["returned_quantity", ">", 0]]);
    }

    openItems(product, extra = []) {
        const data = this.state.data;
        const domain = data.order_domain.map(([k, op, v]) => ["order_id." + k, op, v]);
        domain.push(["display_type", "=", false], ...extra);
        if (product) {
            domain.push(["product_id", "=", product.id]);
        }
        return this.openRecords(product?.name || "Sales order items", "sale.order.line", domain, data.line_view);
    }

    openStock(row) {
        const domain = [...this.state.data.inventory.domain, ...(row?.domain || [])];
        return this.openRecords(row?.label || "Inventory stock", "inventory.stock.snapshot", domain);
    }

    exportReport() {
        if (this.state.tab !== "overview") {
            this.state.exportSignal++;
            return;
        }
        const { start, end, daily, currency } = this.state.data;
        const rows = [["Date", "Orders", "Revenue", "Gross profit", "Average order value", "Currency"]];
        for (let day = date(start); day <= date(end); day = day.plus({ days: 1 })) {
            const iso = day.toISODate();
            const { orders = 0, revenue = 0, profit = 0 } = daily[iso] || {};
            rows.push([iso, orders, revenue.toFixed(2), profit.toFixed(2),
                (orders ? revenue / orders : 0).toFixed(2), currency]);
        }
        downloadFile(rows.map((row) => row.join(",")).join("\r\n"), this.filename + ".csv", "text/csv;charset=utf-8");
    }
}

registry.category("actions").add("enterprise_pulse.overview", PulseDashboard);
