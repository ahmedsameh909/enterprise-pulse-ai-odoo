/** @odoo-module **/

import { date } from "./metrics";

const MONEY = new Set(["revenue", "profit", "spend", "average", "cost", "discounts"]);
const PERCENT = new Set(["margin", "risk", "ontime"]);
const TEXT = new Set(["name", "code", "segment", "category", "location", "status", "mode", "last"]);
const labels = {
    name: "Name", code: "Code", orders: "Orders", revenue: "Revenue", profit: "Gross profit",
    discounts: "Discounts", returned: "Units returned", cost: "Cost", average: "Avg. order",
    units: "Units sold", margin: "Margin", category: "Department", products: "Products",
    last: "Last purchase", segment: "Segment", customers: "Customers", available: "Available",
    reorder: "Reorder point", onhand: "On hand", safety: "Safety stock", reserved: "Reserved",
    risk: "Stockout risk", location: "Location", lead: "Lead days", status: "Status",
    records: "Records", spend: "Spend", received: "Received", late: "Late", ontime: "On time",
    deliveries: "Deliveries", receipts: "Receipts", returns: "Returns", mode: "Shipping mode",
    moves: "Return lines", inbound: "Units received", gap: "Shortfall",
};

export function typeOf(key) {
    return MONEY.has(key) ? "money" : PERCENT.has(key) ? "percent" : TEXT.has(key) ? "text" : "number";
}
export const cleanName = (value) => String(value || "Unspecified").replace(/^(HM|EP DEMO) \| /, "");
export const sum = (rows, key) => rows.reduce((n, row) => n + (row[key] || 0), 0);
const ratio = (a, b) => b ? a / b : null;
const card = (label, value, key, icon, table) => ({ label, value, key, icon, table });
const scoped = (domain, prefix) => domain.map(([k, op, val]) => [prefix + k, op, val]);
const byId = (field) => (row) => [[field, "=", row.id]];
const average = (row) => ({ ...row, average: ratio(row.revenue, row.orders) });
const margin = (row) => ({ ...row, margin: ratio(row.profit, row.revenue) });

function table(id, title, first, rows, keys, metric, model, domain, where, view = false) {
    const columns = ["name", ...keys.split(" ")].map((key) => ({
        key, label: key === "name" ? first : labels[key], type: typeOf(key),
    }));
    return { id, title, rows, columns, metric, model, domain, where, view, dated: first === "Date" };
}

function byGroup(rows, group, fields, count) {
    const grouped = new Map();
    for (const row of rows) {
        const key = row[group];
        if (!grouped.has(key)) {
            grouped.set(key, { id: key, name: row.category || key, [count]: 0 });
        }
        const item = grouped.get(key);
        item[count]++;
        for (const field of fields) {
            item[field] = (item[field] || 0) + row[field];
        }
    }
    return [...grouped.values()];
}

// Derive local day boundaries with the same timezone as the report's ORM groups.
function dayFilter(field, zone) {
    return (row) => {
        const day = luxon.DateTime.fromISO(row.name, { zone }).startOf("day");
        const utc = (dt) => dt.toUTC().toFormat("yyyy-MM-dd HH:mm:ss");
        return [[field, ">=", utc(day)], [field, "<", utc(day.plus({ days: 1 }))]];
    };
}

function dailyRows(data, values) {
    const rows = [];
    const end = date(data.end);
    for (let day = date(data.start); day <= end; day = day.plus({ days: 1 })) {
        const name = day.toISODate();
        rows.push({ name, ...values(name) });
    }
    return rows;
}

function products(data, details) {
    const items = details.products.map(margin);
    const departments = byGroup(items, "department",
        ["revenue", "units", "returned", "cost", "profit", "discounts"], "products").map(margin);
    const domain = [...scoped(data.order_domain, "order_id."), ["display_type", "=", false], ["product_id", "!=", false]];
    const values = "units revenue cost profit margin discounts returned";
    const days = dailyRows(data, (day) => average(margin(data.daily[day] || { orders: 0, revenue: 0, profit: 0 })));
    const lines = "sale.order.line";
    const sales = "sale.order";
    const cols = "orders revenue average";
    return {
        note: "Confirmed orders by order date. Units and returns are attributed to the original sale.",
        cards: [
            card("Products sold", items.length, "products", "box", "items"),
            card("Departments", departments.length, "products", "grid", "departments"),
            card("Sales orders", data.summary.now.total.orders, "orders", "bag", "daily"),
            card("Gross profit", data.summary.now.total.profit, "profit", "trend", "items"),
        ],
        tables: [
            table("items", "Products", "Product", items, "code category " + values, "revenue",
                lines, domain, byId("product_id"), data.line_view),
            table("departments", "Departments", "Department", departments, "products " + values, "revenue",
                lines, domain, byId("product_id.department_id"), data.line_view),
            table("daily", "Daily sales", "Date", days, cols + " profit margin", "revenue",
                sales, data.order_domain, dayFilter("date_order", data.timezone)),
            table("channels", "Channels", "Channel", data.channels.map(average), cols, "orders",
                sales, data.order_domain, (row) => [["sales_channel", "=", row.name]]),
            table("stores", "Warehouses", "Warehouse", details.stores.map(average), "code " + cols, "revenue",
                sales, data.order_domain, byId("warehouse_id")),
        ],
    };
}

function customers(data, details) {
    const known = details.customers.filter((row) => !row.anonymous).map(average);
    const walkIn = details.customers.filter((row) => row.anonymous).map(average);
    const repeat = known.filter((row) => row.orders > 1);
    const segments = byGroup(known, "segment", ["orders", "revenue"], "customers").map(average);
    const model = "sale.order";
    const knownDomain = [...data.order_domain, ["is_anonymous", "=", false]];
    const partner = byId("partner_id");
    const cols = "segment orders revenue average last";
    return {
        note: "Repeat customers placed two or more orders in this period. Walk-in orders are shown separately.",
        cards: [
            card("Active customers", known.length, "customers", "users", "known"),
            card("Repeat customers", repeat.length, "customers", "refresh", "repeat"),
            card("Customer revenue", sum(known, "revenue"), "revenue", "wallet", "segments"),
            card("Walk-in orders", sum(walkIn, "orders"), "orders", "store", "anonymous"),
        ],
        tables: [
            table("known", "Customers", "Customer", known, cols, "revenue", model, knownDomain, partner),
            table("repeat", "Repeat customers", "Customer", repeat, cols, "orders", model,
                [...knownDomain, ["partner_id", "in", repeat.map((r) => r.id)]], partner),
            table("segments", "Segments", "Segment", segments, "customers orders revenue average", "revenue",
                model, knownDomain, (row) => [["partner_id.customer_segment", "=", row.name === "Unclassified" ? false : row.name]]),
            table("anonymous", "Walk-ins", "Account", walkIn, "orders revenue average last", "orders",
                model, [...data.order_domain, ["is_anonymous", "=", true]], partner),
        ],
    };
}

function inventory(data, details) {
    const levels = details.levels.map((row) => ({
        ...row,
        status: row.available <= 0 ? "Out of stock" : row.available <= row.reorder ? "Low stock" : "Healthy",
        gap: Math.max(0, row.reorder - row.available),
    }));
    const cols = "code location status available onhand reserved reorder gap safety lead risk";
    const filtered = (id, title, status, metric) => {
        const subset = status ? levels.filter((row) => row.status === status) : levels;
        const domain = status ? [["id", "in", subset.map((r) => r.id)]] : details.stock_domain;
        return table(id, title, "Product", subset, cols, metric, "inventory.stock.snapshot", domain, byId("id"));
    };
    const stock = data.inventory;
    return {
        note: stock ? "Latest stock by location through " + stock.last +
            ". Shortfall measures units below the reorder point. Risk uses the latest available profile through the end date."
            : "No inventory snapshot is available by the end of the period.",
        cards: [
            card("Available units", stock?.available || 0, "available", "box", "stock"),
            card("Low stock", stock?.low_ids?.length || 0, "records", "alert", "low"),
            card("Out of stock", stock?.out || 0, "records", "alert", "out"),
            card("Snapshot dates", details.balances.length, "records", "calendar", "history"),
        ],
        tables: [
            filtered("stock", "Stock levels", null, "available"),
            filtered("low", "Low stock", "Low stock", "gap"),
            filtered("out", "Out of stock", "Out of stock", "gap"),
            table("history", "Stock history", "Date", details.balances,
                "records onhand reserved available", "available", "inventory.stock.snapshot",
                details.history_domain, dayFilter("snapshot_date", data.timezone)),
        ],
    };
}

export function purchasing(data, raw) {
    const vendors = raw.vendors.map((row) => ({
        ...row, lead: ratio(row.lead, row.received), average: ratio(row.spend, row.orders),
        ontime: ratio(row.timed - row.late, row.timed),
    }));
    const days = dailyRows(data, (day) => raw.daily[day] || { orders: 0, spend: 0 });
    const timed = sum(vendors, "timed");
    return {
        note: "Confirmed purchases by order date, excluding tax. On-time rates use receipts with both planned and actual dates.",
        cards: [
            card("Purchase spend", sum(vendors, "spend"), "spend", "wallet", "vendors"),
            card("Purchase orders", sum(vendors, "orders"), "orders", "receipt", "buydays"),
            card("Active suppliers", vendors.length, "orders", "users", "vendors"),
            card("On-time receipts", ratio(timed - sum(vendors, "late"), timed), "ontime", "truck", "vendors"),
        ],
        tables: [
            table("vendors", "Suppliers", "Supplier", vendors, "orders spend average received late ontime lead",
                "spend", "purchase.order", raw.domain, byId("partner_id")),
            table("buydays", "Daily purchasing", "Date", days, "orders spend", "spend",
                "purchase.order", raw.domain, dayFilter("date_order", data.timezone)),
        ],
    };
}

export function delivery(data, raw) {
    const carriers = raw.carriers.map((row) => ({ ...row, ontime: ratio(row.timed - row.late, row.timed) }));
    const days = dailyRows(data, (day) => {
        const v = raw.daily[day] || {};
        return { deliveries: v.deliveries || 0, returns: v.returns || 0, receipts: v.receipts || 0, inbound: v.units || 0 };
    });
    const group = (r) => [["carrier_name", "=", r.name], ["shipping_mode", "=", r.mode]];
    const model = "stock.picking";
    const byDay = dayFilter("date_done", data.timezone);
    const late = [...raw.deliveries, ["ep_late", "=", true]];
    return {
        note: "Completed transfers by completion date. A delivery is late when it finishes after the promised time.",
        cards: [
            card("Deliveries", sum(days, "deliveries"), "orders", "truck", "carriers"),
            card("Late deliveries", sum(carriers, "late"), "orders", "alert", "late"),
            card("Customer returns", sum(days, "returns"), "orders", "undo", "returns"),
            card("Supplier receipts", sum(days, "receipts"), "orders", "box", "receipts"),
        ],
        tables: [
            table("carriers", "Carriers", "Carrier", carriers, "mode deliveries late ontime", "deliveries",
                model, raw.deliveries, group),
            table("late", "Late deliveries", "Carrier", carriers.filter((r) => r.late), "mode late",
                "late", model, late, group),
            table("dispatch", "Daily deliveries", "Date", days, "deliveries", "deliveries", model, raw.deliveries, byDay),
            table("returns", "Returns", "Date", days, "returns", "returns", model, raw.returns, byDay),
            table("receipts", "Receipts", "Date", days, "receipts inbound", "inbound", model, raw.receipts, byDay),
            ...(data.move_access ? [table("returned", "Returned products", "Product", raw.items,
                "code moves returned", "returned", "stock.move",
                [...scoped(raw.returns, "picking_id."), ["state", "=", "done"]], byId("product_id"))] : []),
        ],
    };
}

export const sections = { products, customers, inventory, purchasing, delivery };
