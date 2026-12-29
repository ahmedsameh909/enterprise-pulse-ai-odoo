/** @odoo-module **/

const { DateTime } = luxon;
const formatter = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const channelColors = ["var(--ep-series)", "#b4a0df", "var(--ep-plum)", "#d9a5c3", "#564276", "#8f90bd", "#b79aaf"];

export const number = (value) => formatter.format(value);
export const date = (iso) => DateTime.fromISO(iso, { zone: "utc", locale: "en-US" });
export const shortDate = (iso) => date(iso).toFormat("MMM d, yyyy");
export const periods = [
    ["7d", "Last 7 days"], ["30d", "Last 30 days"], ["90d", "Last 90 days"],
    ["12m", "Last 12 months"], ["3y", "Last 3 years"], ["all", "All history"], ["custom", "Custom dates"],
];
export const metrics = [
    { key: "revenue", label: "Total revenue", icon: "wallet" },
    { key: "orders", label: "Sales orders", icon: "bag" },
    { key: "profit", label: "Gross profit", icon: "trend" },
    { key: "average", label: "Avg. order value", icon: "receipt" },
];

function totals() {
    return { revenue: 0, orders: 0, profit: 0, average: 0 };
}

function add(target, row) {
    target.revenue += row.revenue;
    target.profit += row.profit;
    target.orders += row.orders;
    target.average = target.orders ? target.revenue / target.orders : 0;
}

// Include idle trading days. Weekly buckets start on the selected first day.
// For monthly totals the first and last calendar months can be partial.
function series(daily, from, until, interval) {
    const total = totals();
    const points = [];
    let day = from;
    while (day < until) {
        const next = interval === "month" ? day.startOf("month").plus({ months: 1 })
            : day.plus({ days: interval === "week" ? 7 : 1 });
        const point = { ...totals(), date: day.toISODate(),
            label: day.toFormat(interval === "month" ? "MMM yyyy" : "MMM d") };
        while (day < until && day < next) {
            const row = daily[day.toISODate()];
            if (row) {
                add(point, row);
            }
            day = day.plus({ days: 1 });
        }
        point.last = day.minus({ days: 1 }).toISODate();
        add(total, point);
        points.push(point);
    }
    return { total, points };
}

function spark(points, key) {
    const values = points.map((row) => row[key]);
    const min = Math.min(...values);
    const span = Math.max(...values) - min;
    const coords = values.map((value, i) => [
        i * 100 / Math.max(values.length - 1, 1),
        span ? 36 - (value - min) / span * 32 : 22,
    ]);
    if (coords.length === 1) {
        coords.push([100, 22]);
    }
    let path = "M" + coords[0];
    for (let i = 1; i < coords.length; i++) {
        const [x, y] = coords[i];
        const [px, py] = coords[i - 1];
        const mid = (x + px) / 2;
        path += ` C${mid} ${py} ${mid} ${y} ${x} ${y}`;
    }
    return path;
}

export function summarize(data) {
    const start = date(data.start);
    const until = date(data.end).plus({ days: 1 });
    const length = until.diff(start, "days").days;
    const interval = length > 120 ? "month" : length > 45 ? "week" : "day";
    const now = series(data.daily, start, until, interval);
    const prior = series(data.daily, date(data.previous), start, interval);
    const cards = metrics.map((metric) => {
        const key = metric.key;
        const value = now.total[key];
        const before = prior.total[key];
        const change = before ? (value - before) / Math.abs(before) * 100 : null;
        return { ...metric, value, before, change, path: spark(now.points, key) };
    });
    return { now, prior, cards, interval };
}

export function channelMix(channels, key) {
    const rows = [...channels].sort((a, b) => b[key] - a[key]);
    const total = rows.reduce((sum, row) => sum + row[key], 0);
    let offset = 0;
    const slices = rows.map((row, index) => {
        const share = total ? row[key] / total * 100 : 0;
        const gap = rows.length > 1 ? Math.min(0.65, share / 4) : 0;
        const slice = { ...row, share, offset: -offset, arc: (share - gap) + " 100",
            color: channelColors[index % channelColors.length] };
        offset += share;
        return slice;
    });
    return { total, slices };
}

// Canvas needs resolved colors. Read the dashboard's own palette once per chart.
export function chartPalette(canvas) {
    const style = getComputedStyle(canvas);
    const color = (name) => style.getPropertyValue("--ep-" + name).trim();
    return {
        series: color("series"), comparison: color("comparison"), fill: color("fill"), fade: color("fade"),
        grid: color("divider"), tick: color("muted"), tooltip: color("ink"),
    };
}

function areaFill({ chart }, palette) {
    const area = chart.chartArea;
    if (!area) {
        return "transparent";
    }
    const gradient = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
    gradient.addColorStop(0, palette.fill);
    gradient.addColorStop(1, palette.fade);
    return gradient;
}

export function chartConfig(canvas, summary, metric, format, bars = false) {
    const palette = chartPalette(canvas);
    const current = summary.now.points;
    const previous = summary.prior.points;
    const datasets = [{
        label: "Selected period", data: current.map((p) => p[metric]),
        borderColor: palette.series, backgroundColor: (ctx) => areaFill(ctx, palette), fill: true, borderWidth: 2.7,
    }];
    if (summary.prior.total.orders) {
        datasets.push({
            label: "Previous period", data: previous.map((p) => p[metric]),
            borderColor: palette.comparison, borderDash: [5, 5], borderWidth: 2, fill: false,
        });
    }
    const labels = (previous.length > current.length && datasets.length > 1 ? previous : current)
        .map((p, i) => current[i]?.label || "");
    const tick = { color: palette.tick, font: { family: "Pulse Lato, sans-serif", size: 12 }, padding: 8 };
    return {
        type: bars ? "bar" : "line", data: { labels, datasets: bars ? datasets.map((dataset) => ({
            ...dataset, backgroundColor: dataset.borderColor, borderWidth: 0, borderRadius: 4,
        })) : datasets },
        options: {
            animation: false, responsive: true, maintainAspectRatio: false, locale: "en-US",
            interaction: { intersect: false, mode: "index" },
            elements: {
                line: { cubicInterpolationMode: "monotone" },
                point: { radius: current.length < 10 ? 3 : 0, hoverRadius: 5,
                    hoverBorderWidth: 2, hoverBorderColor: "#fff", backgroundColor: palette.series },
            },
            scales: {
                x: { border: { display: false }, grid: { display: false },
                    ticks: { ...tick, maxRotation: 0, autoSkip: false },
                    afterBuildTicks(scale) {
                        const count = Math.min(8, Math.max(3, Math.floor(scale.chart.width / 88)));
                        const last = scale.ticks.length - 1;
                        if (last >= count) {
                            scale.ticks = Array.from({ length: count },
                                (_, i) => scale.ticks[Math.round(i * last / (count - 1))]);
                        }
                    },
                },
                y: { border: { display: false }, grid: { color: palette.grid, drawTicks: false },
                    ticks: { ...tick, maxTicksLimit: 6, callback: (v) => format(v, metric, true) } },
            },
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: palette.tooltip, padding: 12, cornerRadius: 9,
                    bodySpacing: 7, boxPadding: 5, usePointStyle: true,
                    callbacks: {
                        title: () => "",
                        label: ({ datasetIndex, dataIndex, raw }) => {
                            const p = (datasetIndex ? previous : current)[dataIndex];
                            const range = p.date === p.last ? shortDate(p.date)
                                : date(p.date).toFormat("MMM d") + " – " + shortDate(p.last);
                            return range + "   " + format(raw, metric);
                        },
                    },
                },
            },
        },
    };
}
