from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.osv import expression
from odoo.tools import SQL


PERIODS = {
    '7d': relativedelta(days=7),
    '30d': relativedelta(days=30),
    '90d': relativedelta(days=90),
    '12m': relativedelta(years=1),
    '3y': relativedelta(years=3),
}
DAY = timedelta(days=1)


def _midnight(tz, day):
    local = tz.localize(datetime.combine(day, time.min))
    return fields.Datetime.to_string(local.astimezone(pytz.utc).replace(tzinfo=None))


class Picking(models.Model):
    _inherit = 'stock.picking'

    ep_late = fields.Boolean(string='Completed after promise', compute='_compute_ep_late',
                             search='_search_ep_late')

    @api.depends('date_done', 'expected_delivery_date')
    def _compute_ep_late(self):
        for row in self:
            row.ep_late = bool(row.expected_delivery_date and row.date_done
                               and row.date_done > row.expected_delivery_date)

    def _search_ep_late(self, operator, value):
        if operator not in ('=', '!='):
            raise NotImplementedError()
        query = self._search([])
        # Compare columns in PostgreSQL, without collecting transfer IDs in Python.
        query.add_where(SQL('%s > %s', self._field_to_sql(self._table, 'date_done', query),
                            self._field_to_sql(self._table, 'expected_delivery_date', query)))
        return [('id', 'in' if bool(value) == (operator == '=') else 'not in', query)]


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # A non-stored related field lets read_group use the order date in the
    # user's timezone without copying timestamps onto millions of rows.
    ep_order_date = fields.Datetime(related='order_id.date_order', string='Pulse Order Date')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    @api.model
    def _ep_scope(self, period, warehouse_id, start, end):
        if not self.env.user.has_group('sales_team.group_sale_salesman'):
            raise AccessError(_('Sales access is required to open EnterprisePulse.'))
        company = self.env.company
        tz = pytz.timezone(self.env.context.get('tz') or self.env.user.tz or 'UTC')
        orders = self.with_context(tz=tz.zone)
        base = [('company_id', '=', company.id), ('state', '=', 'sale'),
                ('currency_id', '=', company.currency_id.id)]
        warehouses = self.env['stock.warehouse'].search([('company_id', '=', company.id)])
        activity = [] if period == 'custom' and warehouse_id is not None else orders._read_group(
            base + [('date_order', '<=', fields.Datetime.now())],
            ['warehouse_id'], ['__count', 'date_order:max'], order='__count DESC, warehouse_id',
        )
        latest = {wh.id: dt for wh, count, dt in activity if wh in warehouses}
        if warehouse_id is None:
            warehouse_id = next(iter(latest), 0)
        if type(warehouse_id) is not int or (warehouse_id and warehouse_id not in warehouses.ids):
            raise ValidationError(_('Select a warehouse in the active company.'))
        locations = warehouses
        if warehouse_id:
            base.append(('warehouse_id', '=', warehouse_id))
            locations = warehouses.browse(warehouse_id)
        last = latest.get(warehouse_id) if warehouse_id else max(latest.values(), default=None)
        anchor = fields.Datetime.context_timestamp(orders, last).date() if last else fields.Date.context_today(orders)
        if period == 'all':
            dates = [anchor] if last else []
            sources = [(orders, base, 'date_order'),
                       (self.env['inventory.stock.snapshot'],
                        [('company_id', '=', company.id), ('location_id', 'in', locations.lot_stock_id.ids)],
                        'snapshot_date')]
            for model, field in [('purchase.order', 'date_order'), ('stock.picking', 'date_done')]:
                if self._ep_allowed(model):
                    sources.append((self.env[model], self._ep_operations_domain(model, warehouse_id), field))
            for model, domain, field in sources:
                bounds, = model._read_group(domain + [(field, '<=', fields.Datetime.now())],
                                            [], [field + ':min', field + ':max'])
                dates.extend(fields.Datetime.context_timestamp(orders, dt).date() for dt in bounds if dt)
            start, end = min(dates or [anchor]), max(dates or [anchor])
            previous = start
        else:
            start, end, previous = self._ep_dates(period, anchor, start, end)
        stop = _midnight(tz, end + DAY)
        base.append(('date_order', '<', stop))
        current = base + [('date_order', '>=', _midnight(tz, start))]
        combined = base + [('date_order', '>=', _midnight(tz, previous))]
        return orders, warehouses, locations, warehouse_id, start, end, previous, current, combined, stop

    @api.model
    @api.readonly
    def get_ep_dashboard(self, period='30d', warehouse_id=None, start=None, end=None):
        """Return company-currency orders and their accessible lines for two periods."""
        (orders, warehouses, locations, warehouse_id, start, end, previous,
         current, combined, stop) = self._ep_scope(period, warehouse_id, start, end)
        lines = orders.env['sale.order.line']
        items = [('display_type', '=', False)]
        daily = defaultdict(lambda: {'orders': 0, 'revenue': 0, 'profit': 0})
        channels = defaultdict(lambda: {'orders': 0, 'revenue': 0})
        for dt, channel, count, revenue in orders._read_group(
            combined, ['date_order:day', 'sales_channel'], ['__count', 'amount_untaxed:sum'],
        ):
            day = dt.date()
            daily[day]['revenue'] += revenue
            daily[day]['orders'] += count
            if day >= start:
                channels[channel]['orders'] += count
                channels[channel]['revenue'] += revenue

        # Retain both order and line record rules, even for salespeople with
        # access only to their own orders. The subqueries stay in PostgreSQL.
        sold = discounts = returned = cost = 0
        if daily:
            for dt, profit, qty, discount, returns, expense in lines._read_group(
                items + [('order_id', 'in', orders._search(combined))],
                ['ep_order_date:day'], ['profit:sum', 'product_uom_qty:sum', 'discount_amount:sum',
                                       'returned_quantity:sum', 'cost_amount:sum'],
            ):
                daily[dt.date()]['profit'] = profit
                if dt.date() >= start:
                    sold += qty
                    discounts += discount
                    returned += returns
                    cost += expense

        products = []
        if channels:
            top = lines._read_group(
                items + [('order_id', 'in', orders._search(current)), ('product_id', '!=', False)],
                ['product_id'], ['product_uom_qty:sum', 'revenue:sum', 'profit:sum'],
                order='revenue:sum DESC, product_id', limit=5,
            )
            products = [
                {'id': p.id, 'name': p.name, 'code': p.default_code, 'units': units,
                 'revenue': revenue, 'profit': profit}
                for p, units, revenue, profit in top
            ]
        return {
            'currency': self.env.company.currency_id.name,
            'market_demo_admin': self.env.is_system() and bool(self.env.ref(
                'enterprise-pulse-ai-odoo.action_market_demo', raise_if_not_found=False)),
            'timezone': orders.env.context['tz'],
            'move_access': self._ep_allowed('stock.move'),
            'units': sold, 'discounts': discounts, 'returned': returned, 'cost': cost,
            'purchase_access': self._ep_allowed('purchase.order'),
            'shipping_access': self._ep_allowed('stock.picking'),
            'line_view': self.env.ref('enterprise-pulse-ai-odoo.view_ep_sale_items').id,
            'warehouses': [{'id': wh.id, 'name': wh.name, 'code': wh.code} for wh in warehouses],
            'warehouse_id': warehouse_id, 'period': period,
            'start': start, 'end': end, 'previous': previous, 'order_domain': current,
            'daily': {day.isoformat(): values for day, values in daily.items()},
            'channels': [{'name': name, **values} for name, values in channels.items()],
            'products': products,
            'inventory': orders._ep_inventory(locations.lot_stock_id, stop),
        }

    @api.model
    def _ep_dates(self, period, anchor, start, end):
        if period in PERIODS:
            stop = anchor + DAY
            start = stop - PERIODS[period]
            return start, anchor, start - PERIODS[period]
        if period == 'custom':
            try:
                start, end = fields.Date.to_date(start), fields.Date.to_date(end)
            except (TypeError, ValueError):
                start = None
            if start and end and start <= end <= start + relativedelta(years=3) - DAY:
                return start, end, start - (end - start) - DAY
        raise ValidationError(_('Select a valid date range of up to three years.'))

    @api.model
    def _ep_inventory(self, locations, stop):
        """Keep one closing batch per stock location, including weekly snapshots."""
        snapshots = self.env['inventory.stock.snapshot']
        base = [('company_id', '=', self.env.company.id), ('location_id', 'in', locations.ids),
                ('snapshot_date', '<', stop)]
        as_of = snapshots._read_group(base, ['location_id'], ['snapshot_date:max'])
        if not as_of:
            return False
        domain = expression.AND([base, expression.OR([
            [('location_id', '=', loc.id), ('snapshot_date', '=', fields.Datetime.to_string(stamp))]
            for loc, stamp in as_of
        ])])
        rows = snapshots.search_fetch(domain, ['available_quantity', 'reorder_point'], order='id')
        low = rows.filtered(lambda row: 0 < row.available_quantity <= row.reorder_point)
        dates = [fields.Datetime.context_timestamp(self, dt).date() for loc, dt in as_of]
        return {
            'first': min(dates), 'last': max(dates), 'total': len(rows),
            'available': sum(rows.mapped('available_quantity')),
            'out': len(rows.filtered(lambda row: row.available_quantity <= 0)),
            'low_ids': low.ids, 'domain': domain,
        }

    @api.model
    def _ep_allowed(self, model):
        return self.env[model].has_access('read')

    @api.model
    def _ep_operations_domain(self, model, warehouse_id):
        domain = [('company_id', '=', self.env.company.id)]
        if warehouse_id:
            domain.append(('picking_type_id.warehouse_id', '=', warehouse_id))
        if model == 'purchase.order':
            domain.extend([('currency_id', '=', self.env.company.currency_id.id),
                           ('state', 'in', ['purchase', 'done'])])
        else:
            domain.append(('state', '=', 'done'))
        return domain

    @api.model
    @api.readonly
    def get_ep_section(self, section, warehouse_id, start, end, period='custom'):
        """Load only the requested breakdown and keep all record rules active."""
        if period not in ('custom', 'all'):
            raise ValidationError(_('Unknown time range.'))
        (orders, warehouses, locations, warehouse_id, start, end, previous,
         current, combined, stop) = self._ep_scope(period, warehouse_id, start, end)
        if section == 'products':
            return orders._ep_products(current)
        if section == 'customers':
            return orders._ep_customers(current)
        if section == 'inventory':
            return orders._ep_stock_details(locations.lot_stock_id, start, end, stop)
        if section == 'operations':
            begin = _midnight(pytz.timezone(orders.env.context['tz']), start)
            result = {}
            if orders._ep_allowed('purchase.order'):
                domain = orders._ep_operations_domain('purchase.order', warehouse_id)
                result['purchasing'] = orders._ep_purchasing(
                    domain + [('date_order', '>=', begin), ('date_order', '<', stop)])
            if orders._ep_allowed('stock.picking'):
                domain = orders._ep_operations_domain('stock.picking', warehouse_id)
                result['delivery'] = orders._ep_shipping(
                    domain + [('date_done', '>=', begin), ('date_done', '<', stop)])
            return result
        raise ValidationError(_('Unknown dashboard section.'))

    @api.model
    def _ep_products(self, current):
        rows = self.env['sale.order.line']._read_group(
            [('order_id', 'in', self._search(current)), ('display_type', '=', False),
             ('product_id', '!=', False)], ['product_id'],
            ['product_uom_qty:sum', 'revenue:sum', 'profit:sum', 'cost_amount:sum',
             'returned_quantity:sum', 'discount_amount:sum'], order='revenue:sum DESC',
        )
        products = self.env['product.product'].browse([row[0].id for row in rows])
        products.fetch(['name', 'default_code', 'department_id'])
        departments = {dept.id: dept.name for dept in products.department_id}
        items = [
            dict(id=p.id, name=p.name, code=p.default_code or '', department=p.department_id.id,
                 category=departments.get(p.department_id.id, 'Unassigned'), units=qty,
                 revenue=revenue, profit=profit, cost=cost, returned=returns, discounts=discounts)
            for p, qty, revenue, profit, cost, returns, discounts in rows
        ]
        stores = [
            dict(id=wh.id, name=wh.name or 'Unassigned', code=wh.code, orders=count, revenue=amount)
            for wh, count, amount in self._read_group(
                current, ['warehouse_id'], ['__count', 'amount_untaxed:sum'])
        ]
        return {'products': items, 'stores': stores}

    @api.model
    def _ep_customers(self, current):
        rows = self._read_group(current, ['partner_id', 'is_anonymous'],
                                ['__count', 'amount_untaxed:sum', 'date_order:max'],
                                order='amount_untaxed:sum DESC')
        partners = self.env['res.partner'].browse([row[0].id for row in rows])
        partners.fetch(['name', 'customer_segment'])
        return {'customers': [
            dict(id=p.id, name=p.name, anonymous=bool(anonymous), orders=count, revenue=amount,
                 segment='Walk-in' if anonymous else (p.customer_segment or 'Unclassified'),
                 last=fields.Datetime.context_timestamp(self, last).date())
            for p, anonymous, count, amount, last in rows
        ]}

    @api.model
    def _ep_stock_details(self, locations, start, end, stop):
        stock = self._ep_inventory(locations, stop)
        snapshots = self.env['inventory.stock.snapshot']
        rows = snapshots.search_fetch(stock['domain'], [
            'product_id', 'location_id', 'available_quantity', 'on_hand_quantity',
            'reserved_quantity', 'reorder_point', 'safety_stock', 'lead_time_days',
        ], order='id') if stock else snapshots
        rows.product_id.fetch(['default_code', 'name'])
        risks = self.env['supply.risk.profile']
        base = [('company_id', '=', self.env.company.id), ('location_id', 'in', locations.ids)]
        scores = {}
        if risks.has_access('read'):
            for loc, dt in risks._read_group(base + [('risk_profile_date', '<=', end)],
                                             ['location_id'], ['risk_profile_date:max']):
                profiles = risks.search_fetch(base + [('location_id', '=', loc.id),
                    ('risk_profile_date', '=', dt)], ['product_id', 'potential_stockout_risk'], order='id')
                scores.update({(loc.id, r.product_id.id): r.potential_stockout_risk for r in profiles})
        levels = [
            dict(id=r.id, name=r.product_id.name, code=r.product_id.default_code or '',
                 location=r.location_id.complete_name, available=r.available_quantity,
                 onhand=r.on_hand_quantity, reserved=r.reserved_quantity, reorder=r.reorder_point,
                 safety=r.safety_stock, lead=r.lead_time_days,
                 risk=scores.get((r.location_id.id, r.product_id.id)))
            for r in rows
        ]
        begin = _midnight(pytz.timezone(self.env.context['tz']), start)
        history = base + [('snapshot_date', '>=', begin), ('snapshot_date', '<', stop)]
        balances = [
            dict(name=dt.date(), available=qty, onhand=onhand, reserved=reserved, records=count)
            for dt, qty, onhand, reserved, count in snapshots._read_group(
                history, ['snapshot_date:day'], ['available_quantity:sum', 'on_hand_quantity:sum',
                                                 'reserved_quantity:sum', '__count'],
                order='snapshot_date:day')
        ]
        return {'levels': levels, 'balances': balances, 'history_domain': history,
                'stock_domain': stock['domain'] if stock else [('id', '=', 0)]}

    @api.model
    def _ep_purchasing(self, domain):
        purchase = self.env['purchase.order']
        orders = purchase.search_fetch(domain, [
            'partner_id', 'date_order', 'date_planned', 'actual_receipt_date', 'amount_untaxed',
        ], order='id')
        vendors = {}
        daily = defaultdict(lambda: {'orders': 0, 'spend': 0})
        for po in orders:
            vendor = po.partner_id
            if vendor.id not in vendors:
                vendors[vendor.id] = dict(id=vendor.id, name=vendor.name, orders=0, spend=0,
                                          received=0, timed=0, late=0, lead=0)
            row = vendors[vendor.id]
            day = fields.Datetime.context_timestamp(self, po.date_order).date()
            for target in (row, daily[day.isoformat()]):
                target['orders'] += 1
                target['spend'] += po.amount_untaxed
            if po.actual_receipt_date:
                row['received'] += 1
                row['lead'] += (po.actual_receipt_date - po.date_order).total_seconds() / 86400
                if po.date_planned:
                    row['timed'] += 1
                    row['late'] += int(po.actual_receipt_date > po.date_planned)
        return {'vendors': list(vendors.values()), 'daily': dict(daily), 'domain': domain}

    @api.model
    def _ep_shipping(self, domain):
        picking = self.env['stock.picking']
        deliveries = domain + [('picking_type_id.code', '=', 'outgoing'), ('return_id', '=', False)]
        incoming = domain + [('picking_type_id.code', '=', 'incoming')]
        receipts = incoming + [('return_id', '=', False)]
        returns = incoming + [('return_id', '!=', False)]
        groups = ['carrier_name', 'shipping_mode']
        late = {(carrier, mode): n for carrier, mode, n in picking._read_group(
            deliveries + [('ep_late', '=', True)], groups, ['__count'])}
        carriers = [
            dict(name=carrier, mode=mode, deliveries=n, timed=timed, late=late.get((carrier, mode), 0))
            for carrier, mode, n, timed in picking._read_group(
                deliveries, groups, ['__count', 'expected_delivery_date:count'])
        ]
        daily = defaultdict(dict)
        for key, scope in [('deliveries', deliveries), ('receipts', receipts), ('returns', returns)]:
            for dt, n, units in picking._read_group(
                scope, ['date_done:day'], ['__count', 'quantity_received:sum'],
            ):
                row = daily[dt.date().isoformat()]
                row[key] = n
                if key == 'receipts':
                    row['units'] = units
        items = []
        if self._ep_allowed('stock.move'):
            items = [dict(id=p.id, name=p.name, code=p.default_code or '', returned=qty, moves=n)
                     for p, qty, n in self.env['stock.move']._read_group(
                         [('picking_id', 'in', picking._search(returns)), ('state', '=', 'done')],
                         ['product_id'], ['quantity:sum', '__count'], order='quantity:sum DESC')]
        return {'carriers': carriers, 'daily': dict(daily), 'items': items,
                'deliveries': deliveries, 'receipts': receipts, 'returns': returns}
