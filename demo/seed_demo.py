"""Opt-in EnterprisePulse example for Odoo 18. Load explicitly in an Odoo shell.

    exec(open('/mnt/extra-addons/enterprise-pulse-ai-odoo/demo/seed_demo.py').read())
    load_demo(env)
    env.cr.commit()

The caller controls the transaction. An exception must roll it back. No install
hook, cron, invoices, external files or notification services are required.
"""
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from random import Random

from odoo import Command, fields


PREFIX = "EP DEMO"
BRANCHES = [
    ("EPC", "C", "Cairo", "Nasr City", "Greater Cairo", 30.061, 31.344),
    ("EPA", "ALX", "Alexandria", "Smouha", "North Coast", 31.216, 29.948),
    ("EPG", "GZ", "Giza", "Dokki", "Greater Cairo", 30.039, 31.211),
]
# Family, supplier, contact, normal lead time, then SKU, name, unit cost, list price, kg.
CATALOG = [
    ("Coffee", "Al Manara Roastery", "Marwan Hamdy", 3, [
        ("COF-250", "Roasted Coffee 250 g", 76, 125, .25),
        ("COF-500", "Roasted Coffee 500 g", 132, 210, .5),
        ("ESP-250", "Espresso 250 g", 88, 140, .25),
        ("ARA-200", "Arabic Coffee 200 g", 70, 110, .2),
        ("DEC-250", "Decaf Coffee 250 g", 94, 150, .25),
        ("INS-100", "Instant Coffee 100 g", 52, 88, .1),
    ]),
    ("Tea and Herbs", "Valley Gardens", "Reem Gamal", 4, [
        ("TEA-100", "Black Tea 100 bags", 34, 58, .2),
        ("GRN-25", "Green Tea 25 bags", 18, 32, .05),
        ("MNT-30", "Mint Tea 30 bags", 15, 25, .06),
        ("HIB-250", "Hibiscus 250 g", 31, 50, .25),
        ("ANS-30", "Anise Tea 30 bags", 16, 28, .06),
        ("CHM-25", "Chamomile Tea 25 bags", 22, 36, .05),
    ]),
    ("Juices", "Coastal Fruits", "Nour Adel", 2, [
        ("ORG-1L", "Orange Juice 1 L", 17, 28, 1),
        ("MNG-1L", "Mango Juice 1 L", 21, 34, 1),
        ("APL-1L", "Apple Juice 1 L", 16, 27, 1),
        ("GVA-1L", "Guava Juice 1 L", 18, 30, 1),
        ("POM-1L", "Pomegranate Juice 1 L", 25, 42, 1),
        ("LMN-1L", "Mint Lemonade 1 L", 14, 24, 1),
    ]),
    ("Bakery", "Al Sanabel Bakery", "Shady Amin", 1, [
        ("TST-400", "Whole Grain Toast 400 g", 22, 36, .4),
        ("CRK-200", "Salted Crackers 200 g", 12, 20, .2),
        ("CKE-300", "Vanilla Cake 300 g", 31, 52, .3),
        ("BSC-150", "Oat Biscuits 150 g", 14, 23, .15),
        ("RUS-250", "Sesame Breadsticks 250 g", 16, 26, .25),
        ("BRD-350", "Toasted Bread 350 g", 20, 33, .35),
    ]),
    ("Nuts", "Al Bustan Trading", "Hala Fouad", 5, [
        ("ALM-200", "Almonds 200 g", 85, 120, .2),
        ("CSH-200", "Cashews 200 g", 96, 138, .2),
        ("PST-200", "Pistachios 200 g", 112, 165, .2),
        ("PNT-250", "Peanuts 250 g", 26, 43, .25),
        ("WAL-200", "Walnuts 200 g", 91, 143, .2),
        ("MIX-300", "Mixed Nuts 300 g", 124, 180, .3),
    ]),
    ("Cereals and Breakfast", "Grain Oasis", "Samir Yousry", 3, [
        ("OAT-500", "Oats 500 g", 38, 65, .5),
        ("GRN-350", "Granola 350 g", 61, 92, .35),
        ("CRN-375", "Corn Flakes 375 g", 47, 78, .375),
        ("HNY-250", "Honey 250 g", 48, 82, .25),
        ("JAM-300", "Strawberry Jam 300 g", 24, 39, .3),
        ("DAT-500", "Dates 500 g", 35, 55, .5),
    ]),
]
SOURCES = {
    "master": ("01 Retail catalog", "Products, branches, trading partners and supply terms", "transaction"),
    "buy": ("02 Procurement", "Purchase orders, receipts and supplier performance", "transaction"),
    "sale": ("03 Sales", "Confirmed order lines before financial returns", "transaction"),
    "stock": ("04 Stock ledger", "Completed movements and closing stock in units", "transaction"),
    "daily": ("05 Daily sales", "Daily sales by product and branch before returns", "daily"),
    "stores": ("06 Branch sales", "Order revenue after discounts by product family and store", "daily"),
    "context": ("07 Local context", "Calendar, promotions and simulated weather readings", "daily"),
}
MAPS = {
    "master": ("products", "sku:sku title:name price:unit_price cost:cost_price mass:weight"),
    "buy": ("purchase_orders", "po:po_id vendor:supplier_id ordered:order_date eta:expected_delivery_date total:total_amount"),
    "sale": ("sales_order_items", "order:order_id sku:product_id sold_qty:quantity unit_price:unit_price pct:discount net:revenue returns:returned_quantity"),
    "stock": ("inventory_movements", "sku:product_id site:location_id event:movement_type moved:quantity timestamp:movement_date"),
    "daily": ("sales_daily_aggregates", "day:date sku:product_id site:location_id net:sales_amount units:units_sold tickets:orders_count"),
    "stores": ("store_family_daily_sales", "day:date store:store_id group:product_family_id value:sales promo:on_promotion holiday:holiday_flag"),
    "context": ("weather.context", "site:location_id at:weather_date temp_c:temperature rain_mm:precipitation"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def at(day, hour=10):
    return datetime.combine(day, time(hour))


def build_plan(start):
    """Deterministic shopping baskets. Reserve COF-250 for the guide and DAT-500 for sell-out."""
    rng = Random(2708)
    orders = [(0, 0, start + timedelta(days=41), [(0, 10, 10)], 2, False)]
    for d in range(42):
        day = start + timedelta(days=d)
        for branch in range(3):
            for ticket in range(1 + int((d + branch) % 2 == 0)):
                items = []
                for sku in rng.sample(range(1, 35), rng.randint(1, 4)):
                    qty = rng.randint(1, 8) + (3 if day.weekday() in (4, 5) else 0)
                    pct = rng.choice([0, 0, 0, 5, 10, 15])
                    items.append((sku, qty, pct))
                if d == 41 and ticket == 0:
                    items.append((35, 5 + branch, 0))
                if d == 20 and ticket == 0:
                    items[0] = (items[0][0], items[0][1], 40)
                ret = min(items[0][1], 1 + branch) if len(orders) % 12 == 0 else 0
                orders.append((branch, rng.randrange(42), day, items, ret, False))
    for branch in range(3):
        orders.append((branch, branch + 1, start + timedelta(days=44),
                       [(6 + branch, 4, 0), (18 + branch, 2, 5)], 0, True))
    return orders


class RetailDemo:
    def __init__(self, env):
        self.env = env
        self.today = fields.Date.today()
        self.start = self.today - timedelta(days=44)
        self.first = self.start - timedelta(days=9)
        self.plan = build_plan(self.start)
        self.company = env.company
        self.money = self.company.currency_id
        self.src = {}
        self.rows = Counter()
        self.flows = []
        self.po_info = []
        self.stores = []
        self.warehouses = []
        self.products = []
        self.suppliers = []
        self.families = []

    def mark(self, source, ref):
        return dict(source_dataset_id=self.src[source].id, source_record_id='EP-' + ref)

    def add(self, model, source, record_key, **vals):
        return self.env[model].create({**self.mark(source, record_key), **vals})

    def setup(self):
        for key, (name, desc, grain) in SOURCES.items():
            self.src[key] = self.env['source.dataset'].create({
                'name': f'{PREFIX} | {name}', 'description': desc,
                'source_type': 'Synthetic Odoo demo', 'source_provider': 'EnterprisePulse Demo',
                'time_start': self.first, 'time_end': self.today, 'time_grain': grain,
                'file_format': 'sql', 'license': 'Fictional training data', 'status': 'mapped',
            })
        mappings = []
        for key, (table, columns) in MAPS.items():
            for pair in columns.split():
                col, target = pair.split(':')
                dtype, rule = 'decimal', 'Parse decimal in the company currency or indicated units'
                if target.endswith('_id'):
                    dtype, rule = 'integer', 'Resolve source code against the matching EP record'
                elif target in ('name', 'sku', 'movement_type'):
                    dtype, rule = 'text', 'Trim surrounding whitespace'
                elif target in ('date', 'order_date', 'expected_delivery_date', 'movement_date', 'weather_date'):
                    dtype, rule = ('date' if target == 'date' else 'datetime'), 'Parse ISO date or UTC timestamp'
                elif target == 'holiday_flag':
                    dtype, rule = 'boolean', 'Convert 0 / 1 to false / true'
                elif target in ('orders_count', 'on_promotion'):
                    dtype, rule = 'integer', 'Count distinct orders or promoted SKUs'
                mappings.append(dict(dataset_id=self.src[key].id, source_column_name=col,
                                     canonical_table=table, canonical_field=target, transformation_rule=rule,
                                     source_data_type='text', canonical_data_type=dtype,
                                     is_required=target not in ('discount', 'returned_quantity', 'holiday_flag'),
                                     validation_status='passed', mapping_version='1.0'))
        self.env['source.field.mapping'].create(mappings)
        self.env['data.quality.flag'].create([
            dict(dataset_id=self.src[source].id, canonical_table=MAPS[source][0],
                 canonical_field=field, source_record_id=f'EP-STAGING-{i:02}',
                 issue_type=issue, severity=level, description=desc, resolution_status=status,
                 resolution_notes=resolution)
            for i, (source, field, issue, level, desc, status, resolution) in enumerate([
                ('sale', 'product_id', 'bad_join', 'critical', 'Unknown product code in training data', 'open', 'Row held until the product is identified'),
                ('sale', 'order_id', 'duplicate', 'warning', 'Duplicate order line in source data', 'resolved', 'Duplicate excluded before aggregation'),
                ('stock', 'movement_date', 'invalid_date', 'warning', 'Invalid date format', 'resolved', 'Date format standardized'),
                ('stores', 'on_promotion', 'missing_value', 'info', 'Missing promotion indicator', 'accepted', 'Campaign reviewed manually'),
                ('buy', 'total_amount', 'outlier', 'warning', 'Delivery exceeds monthly average', 'accepted', 'Opening delivery for a new branch'),
                ('context', 'temperature', 'missing_value', 'info', 'Incomplete external reading', 'open', 'Reading excluded from the import'),
                ('master', 'sku', 'schema_mismatch', 'warning', 'Column heading differs from the data dictionary', 'resolved', 'Correct mapping added'),
            ], 1)
        ])
        eg = self.env.ref('base.eg')
        for i, (code, state, city, district, region, lat, lon) in enumerate(BRANCHES):
            province = self.env['res.country.state'].search([('code', '=', state), ('country_id', '=', eg.id)], limit=1)
            geo = dict(country_id=eg.id, state_id=province.id, market='Egypt', city=city,
                       region=region, latitude=lat, longitude=lon)
            wh = self.add('stock.warehouse', 'master', code, name=f'{PREFIX} | {district}',
                          code=code, company_id=self.company.id, location_type='Warehouse',
                          source_location_code=code, **geo)
            wh.lot_stock_id.write(dict(self.mark('master', code+'-STOCK'), **geo, location_type='Store',
                                       address=district, source_location_code=code+'-STOCK'))
            self.warehouses.append(wh)
            self.stores.append(self.add('enterprise.store', 'master', code+'-STORE',
                                        name=f'{PREFIX} | {district} Branch', store_type=('Flagship', 'Coastal', 'City')[i],
                                        location_id=wh.lot_stock_id.id, region=region, city=city, state_id=province.id))
        self.customers = self.env['res.partner'].create([
            dict(self.mark('master', f'C{i+1:03}'), name=f'{PREFIX} | {name}', country_id=eg.id,
                 city=BRANCHES[i % 3][2], email=f'ep-customer-{i+1:02}@example.invalid',
                 ref=f'EP-C{i+1:03}', is_company=i>=36, customer_rank=1,
                 customer_type='corporate' if i>=36 else 'individual',
                 customer_segment='Wholesale' if i>=36 else ('Loyalty' if i % 4 == 0 else 'Retail'),
                 segment='corporate' if i>=36 else ('consumer' if i % 3 else 'home_office'))
            for i, name in enumerate(
                [first+' '+last for last in ('Adel','Saeed','Helmy','Nour','Mourad','Samy')
                 for first in ('Salma','Omar','Sara','Ahmed','Hana','Youssef')]
                + ['Al Naseem Cafe','Al Rawda Market','Al Fanar Hotel','Al Waha Restaurant','Neighborhood Stores','El Shorouk Office'])
        ])
        root = self.add('product.category', 'master', 'CAT-ROOT', name=f'{PREFIX} | Supermarket',
                        source_category_code='EP-RTL', description='Retail training catalog')
        require(root.property_valuation == 'manual_periodic' and root.property_cost_method == 'standard',
                'This example uses standard unit costs and manual stock valuation.')
        depts = [self.add('enterprise.department', 'master', f'D{j}', name=f'{PREFIX} | {name}',
                          source_department_code=f'EP-D{j}', description='Retail sales department')
                 for j, name in enumerate(('Beverages', 'Food'))]
        for j, (family, vendor, contact, lead, items) in enumerate(CATALOG):
            cat = self.add('product.category', 'master', f'CAT{j}', name=family, parent_id=root.id,
                           source_category_code=f'EP-CAT-{j}', description=f'{family} range across all three branches')
            self.families.append(self.add('enterprise.product.family', 'master', f'F{j}',
                                          name=f'{PREFIX} | {family}', description='Product family for branch sales analysis'))
            supplier = self.add('res.partner', 'master', f'V{j+1:02}', name=f'{PREFIX} | {vendor}',
                                ref=f'EP-V{j+1:02}', supplier_type=family, supplier_rank=1,
                                contact_person=contact, lead_time_days=lead, country_id=eg.id,
                                city=BRANCHES[j % 3][2], is_company=True,
                                email=f'ep-vendor-{j+1}@example.invalid')
            self.suppliers.append(supplier)
            for sku, title, cost, price, kg in items:
                code = 'EP-' + sku
                template = self.add('product.template', 'master', 'T-'+sku, name=title,
                                    description=f'{PREFIX} | {family} • {title}', default_code=code,
                                    company_id=self.company.id,
                                    department_id=depts[int(j>=3)].id, categ_id=cat.id, weight=kg,
                                    type='consu', is_storable=True, source_product_code=code,
                                    shelf_life_days=(365, 365, 90, 30, 180, 270)[j], list_price=price,
                                    taxes_id=[Command.clear()], supplier_taxes_id=[Command.clear()])
                product = template.product_variant_id
                product.write(dict(self.mark('master', sku), standard_price=cost))
                self.products.append(product)
                self.add('product.supplier.info', 'master', 'V-'+sku, supplier_id=supplier.id,
                         product_id=product.id, supplier_product_code='SUP-'+sku, lead_time_days=lead,
                         unit_cost=cost, minimum_order_quantity=1, order_multiple=1, is_preferred=True,
                         valid_from=self.first, valid_to=self.today+timedelta(days=180))
        self.by_product = {p.id: i for i, p in enumerate(self.products)}
        self.rows['master'] = len(self.products)
        self.env['time.period'].generate_days(self.first, self.today).write(
            {'source_dataset_id': self.src['context'].id})


    def transfer(self, picking, kind, branch, placed, due, done):
        """Validate through stock, then apply the fictional business timestamp."""
        picking.ensure_one()
        loc = self.stores[branch].location_id
        key = picking.name.replace('/', '-')
        mode = 'freight' if kind == 'receipt' else ('express' if branch == 0 else 'standard')
        picking.write(dict(self.mark('stock', key), shipment_number=key, shipping_mode=mode,
                           scheduled_date=due, expected_delivery_date=due,
                           days_for_shipment_scheduled=(due.date()-placed.date()).days,
                           carrier_name=f'{PREFIX} | Nile Express', tracking_number='TRACK-'+key,
                           delivery_status='delivered' if done else 'expected',
                           delivery_notes=f'{PREFIX} | {kind} | {self.stores[branch].name}'))
        if kind == 'delivery':
            picking.action_assign()
            require(picking.state == 'assigned', f'Missing stock for {picking.name}')
        if done:
            for move in picking.move_ids:
                if move.quantity != move.product_uom_qty:
                    move.quantity = move.product_uom_qty
            picking.button_validate()
            require(picking.state == 'done', f'Unvalidated picking {picking.name}')
            picking.write(dict(date_done=done, actual_delivery_date=done, shipping_date=placed,
                               days_for_shipping_real=(done.date()-placed.date()).days))
        for i, move in enumerate(picking.move_ids, 1):
            stock_side = move.location_id if kind == 'delivery' else move.location_dest_id
            require(stock_side == loc, f'Unexpected location in {key}')
            ref = f'{key}-{i}'
            move.write(dict(self.mark('stock', ref), movement_type=kind, date=done or due,
                            movement_notes=f'{PREFIX} | {picking.origin}'))
            move.move_line_ids.write(dict(self.mark('stock', 'DETAIL-'+ref), date=done or due))
            if done:
                self.flows.append(dict(self.mark('stock', 'FLOW-'+ref), location_id=loc.id,
                                       product_id=move.product_id.id, flow_date=done,
                                       movement_type='outbound' if kind == 'delivery' else 'inbound',
                                       quantity=move.quantity, unit_of_measure_id=move.product_uom.id,
                                       demand_units=move.quantity if kind == 'delivery' else 0,
                                       unit_cost=move.product_id.standard_price, reference_id=picking.name))

    def purchase(self):
        # Two replenishment cycles. Plan enough to ship every basket and reserve the open orders.
        demand = Counter()
        for branch, _, day, basket, _, _ in self.plan:
            cycle = int((day-self.start).days >= 21)
            for sku, qty, _ in basket:
                demand[cycle, branch, sku] += qty
        batches = [(0, 0, self.start+timedelta(days=39), [(0, 30)])]
        for cycle in range(2):
            for branch in range(3):
                for j in range(len(CATALOG)):
                    basket = []
                    for sku in range(6*j, 6*j+6):
                        if not sku:
                            continue
                        buffer = 0 if sku == 35 else 4 + (sku*5 + branch*3 + cycle) % 21
                        qty = demand[cycle, branch, sku] + buffer
                        if qty:
                            basket.append((sku, qty))
                    batches.append((branch, j, self.start+timedelta(days=21*cycle-2), basket))
        for num, (branch, j, day, basket) in enumerate(batches, 1):
            wh = self.warehouses[branch]
            lead = self.suppliers[j].lead_time_days
            lag = int(num % 5 == 0)
            due = at(day, 12)
            done = due + timedelta(days=lag)
            placed = due - timedelta(days=lead)
            ref = f'PO-{num:04}'
            lines = []
            for sku, qty in basket:
                p = self.products[sku]
                lines.append(Command.create(dict(self.mark('buy', ref+'-'+str(sku)),
                                            product_id=p.id, product_qty=qty, product_uom=p.uom_id.id,
                                            date_planned=due, price_unit=p.standard_price,
                                            taxes_id=[Command.clear()])))
            po = self.add('purchase.order', 'buy', ref, name='EP-'+ref, partner_id=self.suppliers[j].id,
                          date_order=placed, order_line=lines, picking_type_id=wh.in_type_id.id,
                          location_id=wh.lot_stock_id.id, partner_ref='VENDOR-'+ref,
                          actual_receipt_date=done, receipt_reminder_email=False)
            po.button_confirm()
            po.date_approve = placed
            self.transfer(po.picking_ids, 'receipt', branch, placed, due, done)
            require(po.picking_ids.quantity_received == sum(q for _, q in basket), f'Bad receipt {ref}')
            self.po_info.append((po, j, done, lead+lag, lag))
        self.rows['buy'] = len(self.po_info)

    def sales(self):
        vals = []
        for num, (branch, buyer, day, basket, _, pending) in enumerate(self.plan, 1):
            wh = self.warehouses[branch]
            ref = f'SO-{num:04}'
            lines, discounts = [], 0
            for sku, qty, pct in basket:
                p = self.products[sku]
                discount = self.money.round(p.list_price * qty * pct / 100)
                discounts += discount
                lines.append(Command.create(dict(self.mark('sale', ref+'-'+str(sku)), product_id=p.id,
                                                 product_uom_qty=qty, price_unit=p.list_price,
                                                 discount=pct, discount_amount=discount,
                                                 location_id=wh.lot_stock_id.id, tax_id=[Command.clear()])))
            note = ('Guide example | 10 packs of coffee sold at a 10% discount, 2 packs returned' if num == 1 else
                    'Reserved for delivery' if pending else 'Sample branch sales order')
            vals.append(dict(self.mark('sale', ref), name='EP-'+ref, partner_id=self.customers[buyer].id,
                             date_order=at(day), commitment_date=at(day+timedelta(days=1+int(pending)), 14),
                             order_line=lines, warehouse_id=wh.id, location_id=wh.lot_stock_id.id,
                             discount_amount=discounts, note=f'{PREFIX} | {note}',
                             shipping_method='Express' if branch == 0 else 'Standard',
                             sales_channel='Wholesale' if buyer>=36 else ('Web', 'Store', 'Phone')[num % 3],
                             payment_status='not_paid'))
        orders = self.env['sale.order'].create(vals)
        orders.action_confirm()
        self.orders = orders
        for num, (so, spec) in enumerate(zip(orders, self.plan), 1):
            branch, _, day, basket, returned, pending = spec
            placed = at(day)
            so.date_order = placed
            due = so.commitment_date
            done = None if pending else due + timedelta(days=int(num % 9 == 0))
            delivery = so.picking_ids
            self.transfer(delivery, 'delivery', branch, placed, due, done)
            require(so.effective_date == (done or False), f'Unexpected delivery date for {so.name}')
            if returned:
                wizard = self.env['stock.return.picking'].with_context(
                    active_model='stock.picking', active_id=delivery.id, active_ids=delivery.ids).create({})
                product = self.products[basket[0][0]]
                selected = wizard.product_return_moves.filtered(lambda r: r.product_id == product)
                selected.ensure_one()
                selected.quantity = returned
                receipt = wizard._create_return()
                received = done + timedelta(days=1)
                self.transfer(receipt, 'return', branch, done, received, received)
                require(sum(so.order_line.mapped('returned_quantity')) == returned, f'Bad return for {so.name}')
            if num % 50 == 0:
                print(f'Processed {num} sales', flush=True)
        self.env['inventory.flow'].create(self.flows)
        self.rows['stock'] = len(self.flows)
        self.rows['sale'] = len(orders.order_line)
        guide = orders[0].order_line
        require((guide.revenue, guide.cost_amount, guide.profit, guide.returned_quantity) == (1125, 760, 365, 2),
                'Guide amounts do not match')


    def analytics(self):
        daily = defaultdict(list)
        families = Counter()
        promo = defaultdict(set)
        for so in self.orders:
            for line in so.order_line:
                branch = self.warehouses.index(so.warehouse_id)
                sku = self.by_product[line.product_id.id]
                daily[so.date_order.date(), branch, sku].append(line)
                group = so.date_order.date(), branch, sku // 6
                families[group] += line.revenue
                if line.discount:
                    promo[group].add(sku)
        aggregates, series, family_rows, offers = [], [], [], []
        for (day, branch, sku), lines in sorted(daily.items()):
            p = self.products[sku]
            units = sum(line.product_uom_qty for line in lines)
            gross = sum(line.price_unit * line.product_uom_qty for line in lines)
            net = self.money.round(sum(line.revenue for line in lines))
            key = f'{day}-{branch}-{p.default_code}'
            common = dict(date=day, product_id=p.id, category_id=p.categ_id.id,
                          location_id=self.stores[branch].location_id.id, units_sold=units)
            aggregates.append(dict(self.mark('daily', 'AGG-'+key), **common, sales_amount=net,
                                   discount_amount=self.money.round(gross-net),
                                   profit_amount=sum(line.profit for line in lines),
                                   order_count=len({line.order_id.id for line in lines}),
                                   customer_count=len({line.order_id.partner_id.id for line in lines})))
            series.append(dict(self.mark('daily', 'TS-'+key), **common, sales_amount=gross, revenue=net,
                               price=gross/units, promotion_indicator=gross>net,
                               seasonal_indicator='Weekend' if day.weekday() in (4, 5) else 'Weekday'))
            if gross > net:
                offers.append(dict(self.mark('context', 'PROMO-'+key), context_date=day, product_id=p.id,
                                   location_id=common['location_id'], promotion_flag=True,
                                   context_type='clearance' if gross-net >= .35*gross else 'promotion',
                                   campaign_id=f'EP-OFFER-{day}-{branch}', available_at=at(day, 7),
                                   discount_rate=round((gross-net)*100/gross, 2)))
        for (day, branch, j), net in sorted(families.items()):
            store, family = self.stores[branch], self.families[j]
            family_rows.append(dict(self.mark('stores', f'FAMILY-{day}-{branch}-{j}'), date=day,
                                    store_id=store.id, product_family_id=family.id,
                                    location_id=store.location_id.id, family_name=family.name,
                                    sales=self.money.round(net), onpromotion=len(promo[day, branch, j]),
                                    oil_price=round(67 + (day-self.start).days*.07 + day.day % 4, 2),
                                    holiday_flag=day.weekday() in (4, 5)))
        for model, rows in [('sales.daily.aggregate', aggregates), ('sales.time.series', series),
                            ('store.family.daily.sales', family_rows), ('commercial.context', offers)]:
            self.env[model].create(rows)
        self.rows.update(daily=len(aggregates), stores=len(family_rows))
        total = sum(self.orders.order_line.mapped('revenue'))
        for dataset in (aggregates, family_rows, series):
            key = 'sales_amount' if dataset is aggregates else 'sales' if dataset is family_rows else 'revenue'
            require(self.money.is_zero(sum(row[key] for row in dataset) - total), 'Sales totals differ')
        weather, windows = [], []
        for branch, store in enumerate(self.stores):
            for n in range(45):
                day = self.start+timedelta(days=n)
                rain = (n+branch*4) % 11 == 0
                weather.append(dict(self.mark('context', f'WEATHER-{branch}-{day}'), location_id=store.location_id.id,
                                    weather_date=at(day, 9), temperature=19+(n*3)%7-branch,
                                    precipitation=2+branch if rain else 0, wind_speed=9+n%6,
                                    weather_condition='Rain' if rain else 'Clear', is_forecast=False))
            for j, kind in enumerate(('store_sales', 'revenue', 'demand', 'replenishment')):
                span = (7, 14, 21, 28)[j]
                windows.append(dict(self.mark('context', f'WINDOW-{branch}-{kind}'), window_type=kind,
                                    forecast_origin=at(self.today), start_date=self.today+timedelta(days=1),
                                    end_date=self.today+timedelta(days=span), horizon_days=span,
                                    location_id=store.location_id.id,
                                    product_id=self.products[6*j+1].id if j>=2 else False))
        self.env['weather.context'].create(weather)
        self.env['sales.forecast.window'].create(windows)
        self.rows['context'] = len(weather)

    def inventory(self):
        """Replay executed movements, reconcile the last snapshot to live quants."""
        events = defaultdict(Counter)
        for flow in self.flows:
            key = flow['location_id'], flow['product_id']
            sign = -1 if flow['movement_type'] == 'outbound' else 1
            events[key][flow['flow_date'].date()] += sign*flow['quantity']
        snapshots, policies, observations, risks = [], [], [], []
        locs = [s.location_id.id for s in self.stores]
        quants = self.env['stock.quant'].search([('location_id', 'in', locs),
                                                 ('product_id', 'in', list(self.by_product))])
        on_hand, reserved = Counter(), Counter()
        for q in quants:
            key = q.location_id.id, q.product_id.id
            on_hand[key] += q.quantity
            reserved[key] += q.reserved_quantity
        for (loc, pid), changes in events.items():
            sku, branch = self.by_product[pid], locs.index(loc)
            vendor = self.suppliers[sku//6]
            level, safety = 14 + sku%6, 5 + sku%4
            key = f'{BRANCHES[branch][0]}-{self.products[sku].default_code}'
            base = dict(product_id=pid, location_id=loc)
            policies.append(dict(self.mark('stock', 'POL-'+key), **base, effective_from=self.first,
                                 service_level=.95, review_period_days=7, safety_stock=safety,
                                 reorder_point=level, minimum_stock=safety, maximum_stock=60,
                                 overstock_threshold=90, lead_time_days=vendor.lead_time_days))
            balance = 0
            first_move = min(changes)
            for d in range(-2, 45):
                day = self.start+timedelta(days=d)
                balance += changes[day]
                require(balance >= 0, f'Negative historical balance for {key} on {day}')
                if d not in (0, 7, 14, 21, 28, 35, 39, 42, 43, 44) or day < first_move:
                    continue
                hold = reserved[loc, pid] if day == self.today else 0
                snapshots.append(dict(self.mark('stock', f'SNAP-{key}-{day}'), **base,
                                      snapshot_date=at(day, 17), on_hand_quantity=balance, reserved_quantity=hold,
                                      available_quantity=balance-hold, outgoing_quantity=hold, reorder_point=level,
                                      safety_stock=safety, lead_time_days=vendor.lead_time_days,
                                      stockout_flag=balance-hold == 0))
            require(balance == on_hand[loc, pid], f'Ledger differs from stock.quant for {key}')
            if not sku:
                require(balance == 22, 'Expected 22 coffee packs after return')
            require(balance >= reserved[loc, pid], f'Excess reservation for {key}')
            if balance == 0:
                observations.append(dict(self.mark('stock', 'OUT-'+key), **base, observed_at=at(self.today, 17),
                                         stockout_flag=True, available_quantity=0, demand_signal=3+branch,
                                         observation_source='manual'))
        self.env['inventory.policy.params'].create(policies)
        records = self.env['inventory.stock.snapshot'].create(snapshots)
        self.env['stockout.observation'].create(observations)
        require(len(observations) == 3, 'Each branch must have a sell-out example')
        for snap in records.filtered(lambda r: r.snapshot_date.date() == self.today):
            vendor = self.suppliers[self.by_product[snap.product_id.id]//6]
            risk = .95 if snap.stockout_flag else .65 if snap.available_quantity < snap.reorder_point else .12
            risks.append(dict(self.mark('stock', 'RISK-'+snap.source_record_id), snapshot_id=snap.id,
                              product_id=snap.product_id.id, supplier_id=vendor.id, location_id=snap.location_id.id,
                              lead_time_days=vendor.lead_time_days, risk_profile_date=self.today,
                              lead_time_variability=.5, supplier_risk_score=.1+vendor.lead_time_days/20,
                              potential_stockout_risk=risk))
        self.env['supply.risk.profile'].create(risks)

    def vendor_kpis(self):
        by_month = defaultdict(list)
        for po, j, done, lead, lag in self.po_info:
            by_month[j, done.date().replace(day=1)].append((po, lead, lag))
        rows = []
        for (j, month), purchases in by_month.items():
            rows.append(dict(self.mark('buy', f'KPI-{month}-{j}'), supplier_id=self.suppliers[j].id,
                             period_start=month, total_cost=sum(po.amount_untaxed for po, _, _ in purchases),
                             total_quantity=sum(po.picking_ids.quantity_received for po, _, _ in purchases),
                             average_lead_time_days=sum(lead for _, lead, _ in purchases)/len(purchases),
                             on_time_delivery_rate=sum(lag == 0 for _, _, lag in purchases)/len(purchases),
                             defect_rate=0))
        self.env['supplier.monthly.kpi'].create(rows)

    def run(self):
        self.setup()
        self.purchase()
        print(f'Received {len(self.po_info)} purchase orders', flush=True)
        self.sales()
        self.analytics()
        self.inventory()
        self.vendor_kpis()
        for key, source in self.src.items():
            source.record_count = self.rows[key]
        self.env.flush_all()
        require(len(self.orders.filtered(lambda r: not r.effective_date)) == 3, 'Expected three open deliveries')
        require(sum(self.orders.order_line.mapped('returned_quantity')) == sum(spec[4] for spec in self.plan),
                'Return totals differ')
        print('Source record counts', dict(self.rows), flush=True)


def load_demo(env):
    """Seed once in a dedicated TEST database, never update an existing business document."""
    require(env.cr.dbname == 'TEST', 'This script is intended for TEST only.')
    env = env(context=dict(env.context, tracking_disable=True, mail_create_nosubscribe=True,
                           mail_notrack=True, mail_notify_force_send=False, skip_sms=True,
                           send_email=False, lang='en_US', tz='UTC'))
    env.cr.execute("SELECT pg_advisory_xact_lock(hashtext('enterprise_pulse.demo.retail'))")
    marker = env['source.dataset'].with_context(active_test=False).search([
        ('name', '=', f'{PREFIX} | {SOURCES["master"][0]}')])
    if marker:
        print('EP DEMO already loaded. No records added.')
        return
    require(not env.company.stock_move_email_validation, 'Delivery emails must be disabled in the sandbox.')
    for model, field, value in [('sale.order', 'name', 'EP-SO-'), ('purchase.order', 'name', 'EP-PO-'),
                                ('res.partner', 'name', PREFIX), ('product.product', 'default_code', 'EP-'),
                                ('source.dataset', 'name', PREFIX), ('enterprise.product.family', 'name', PREFIX)]:
        require(not env[model].with_context(active_test=False).search_count([(field, '=like', value+'%')]),
                f'Found a conflicting prefix in {model}')
    require(not env['stock.warehouse'].with_context(active_test=False).search_count([
        ('code', 'in', [branch[0] for branch in BRANCHES])]), 'A demo warehouse code is already in use.')
    with env.cr.savepoint():
        RetailDemo(env).run()

