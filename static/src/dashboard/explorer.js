/** @odoo-module **/

import { Component, useEffect, useExternalListener, useRef, useState } from "@odoo/owl";
import { downloadFile } from "@web/core/network/download";
import { cleanName, typeOf } from "./sections";
import { chartPalette, number } from "./metrics";

const collator = new Intl.Collator("en", { numeric: true, sensitivity: "base" });

function csv(value) {
    let text = String(value ?? "");
    if (typeof value === "string" && /^\s*[=+@-]/.test(text)) {
        text = "'" + text;
    }
    return '"' + text.replaceAll('"', '""') + '"';
}

export class PulseExplorer extends Component {
    static template = "enterprise_pulse.Explorer";
    static props = {
        section: Object, prefs: Object, open: Function, format: Function, filename: String,
        canExport: Boolean, exportSignal: Number,
    };

    setup() {
        this.canvas = useRef("graph");
        this.state = useState({ expanded: false });
        this.prefs = useState(this.props.prefs);
        useExternalListener(window, "keydown", (e) => {
            if (e.key === "Escape") {
                this.state.expanded = false;
            }
        });
        useEffect(() => {
            const rows = this.filtered;
            if (!this.canvas.el || !rows.length) {
                return;
            }
            const chart = new Chart(this.canvas.el, this.chartConfig(rows));
            return () => chart.destroy();
        }, () => [this.props.section, this.table.id, this.prefs.query, this.prefs.metric, this.prefs.kind,
            this.prefs.scope, this.prefs.page, this.prefs.size, this.prefs.sort, this.prefs.asc]);
        let exported = this.props.exportSignal;
        useEffect(() => {
            if (this.props.exportSignal !== exported && this.props.canExport) {
                exported = this.props.exportSignal;
                this.exportRows();
            }
        }, () => [this.props.exportSignal]);
    }

    get table() {
        return this.props.section.tables.find((table) => table.id === this.prefs.table)
            || this.props.section.tables[0];
    }

    get metric() {
        return this.prefs.metric || this.table.metric;
    }

    get filtered() {
        const { columns, rows } = this.table;
        const q = this.prefs.query.trim().toLowerCase();
        if (!q) {
            return rows;
        }
        return rows.filter((row) => columns.some(({ key }) =>
            String(row[key] ?? "").toLowerCase().includes(q)));
    }

    get sorted() {
        const key = this.prefs.sort || (this.table.dated ? "name" : this.table.metric);
        const sign = this.prefs.asc ? 1 : -1;
        return [...this.filtered].sort((a, b) => {
            if (a[key] == null || b[key] == null) {
                return Number(a[key] == null) - Number(b[key] == null);
            }
            return sign * (typeOf(key) === "text" ? collator.compare(a[key], b[key]) : a[key] - b[key]);
        });
    }

    get page() {
        const rows = this.sorted;
        const size = this.prefs.size;
        const pages = Math.max(1, Math.ceil(rows.length / size));
        const current = Math.min(this.prefs.page, pages);
        const offset = (current - 1) * size;
        return { current, pages, total: rows.length, offset, rows: rows.slice(offset, offset + size) };
    }

    select(id) {
        Object.assign(this.prefs, { table: id, page: 1, metric: "", sort: "", query: "", asc: false, kind: "", scope: "top" });
    }

    sort(column) {
        this.prefs.asc = this.prefs.sort === column.key ? !this.prefs.asc : column.type === "text";
        this.prefs.sort = column.key;
        this.prefs.page = 1;
    }

    show(key, value, compact = false) {
        if (value == null) {
            return "—";
        }
        if (typeOf(key) === "money") {
            return this.props.format(value, key, compact);
        }
        if (typeOf(key) === "percent") {
            return (value * 100).toFixed(1) + "%";
        }
        if (typeOf(key) === "text") {
            return key === "mode" ? (value || "Unspecified").replaceAll("_", " ") : cleanName(value);
        }
        return compact ? this.props.format(value, "orders", true) : number(value);
    }

    open(row) {
        const t = this.table;
        const domain = row ? [...t.domain, ...t.where(row)] : t.domain;
        return this.props.open(row ? this.show("name", row.name) : t.title, t.model, domain, t.view);
    }

    chartConfig(rows) {
        const palette = chartPalette(this.canvas.el);
        const t = this.table;
        const key = this.metric;
        const type = this.prefs.kind || (t.dated ? "line" : "bar");
        let points = rows;
        if (!t.dated) {
            if (this.prefs.scope === "page") {
                points = this.page.rows;
            } else {
                points = rows.filter((r) => r[key] != null).sort((a, b) => b[key] - a[key]);
                if (this.prefs.scope !== "all") {
                    points = points.slice(0, 8);
                }
            }
        }
        const horizontal = !t.dated && type === "bar" && points.length <= 12;
        const labels = points.map((r) => this.show("name", r.name));
        const valueAxis = {
            border: { display: false }, grid: { color: palette.grid }, beginAtZero: type === "bar",
            ticks: { color: palette.tick, maxTicksLimit: 6, callback: (value) => this.show(key, value, true) },
        };
        const labelAxis = {
            border: { display: false }, grid: { display: false },
            ticks: { color: palette.tick, maxRotation: 0, autoSkip: true, maxTicksLimit: 8, callback: (index) => {
                const s = labels[index];
                const max = horizontal ? (this.canvas.el.clientWidth < 540 ? 13 : 32) : 11;
                return s.length > max ? s.slice(0, max) + "…" : s;
            } },
        };
        return {
            type, data: { labels, datasets: [{
                label: t.columns.find((col) => col.key === key).label,
                data: points.map((row) => row[key]), borderColor: palette.series,
                backgroundColor: type === "bar" ? palette.series : palette.fill,
                borderWidth: type === "line" ? 2 : 0, borderRadius: 5, maxBarThickness: 21,
                pointRadius: points.length > 40 ? 0 : 3, fill: true, tension: 0.2,
            }] },
            options: {
                indexAxis: horizontal ? "y" : "x", maintainAspectRatio: false, animation: false,
                interaction: { mode: "index", intersect: false },
                scales: horizontal ? { x: valueAxis, y: labelAxis } : { x: labelAxis, y: valueAxis },
                onClick: (ev, hits) => { if (hits.length) { this.open(points[hits[0].index]); } },
                plugins: {
                    legend: { display: false },
                    tooltip: { backgroundColor: palette.tooltip, padding: 12, callbacks: {
                        label: (ctx) => " " + ctx.dataset.label + "  " + this.show(key, ctx.raw),
                    } },
                },
            },
        };
    }

    exportRows() {
        const { columns, id } = this.table;
        const lines = [columns.map((col) => col.label).join(",")];
        for (const row of this.sorted) {
            lines.push(columns.map(({ key, type }) => {
                const value = row[key];
                if (value == null) {
                    return "";
                }
                if (type === "money") {
                    return value.toFixed(2);
                }
                return csv(type === "percent" ? this.show(key, value) : value);
            }).join(","));
        }
        downloadFile("\uFEFF" + lines.join("\r\n"), this.props.filename + "-" + id + ".csv", "text/csv;charset=utf-8");
    }
}
