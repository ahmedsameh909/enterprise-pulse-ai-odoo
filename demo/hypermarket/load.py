"""Opt-in hypermarket training data. Never called on install or upgrade."""
import csv
import re
from collections import Counter
from datetime import timedelta
from pathlib import Path
from random import Random

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.modules.module import get_module_path

BASE = Path(get_module_path('enterprise-pulse-ai-odoo')) / 'demo' / 'hypermarket'
CUSTOMERS = 10000
DAYS = 90
TICKETS = 108000
EARLIER_TICKETS = 300000
PREFIX = 'HM | '
MARKET = 'El Midan Hypermarket'
DISTRICT = 'Fifth Settlement'
BRANDS = ['Waha', 'Rokn', 'Loza', 'Nahr', 'Aseel']
SUPPLIERS = ['Al Mada', 'Al Nada', 'Al Karma', 'Al Waha', 'Al Gesr', 'Al Safwa',
             'Al Eshraq', 'Al Morgan', 'Al Nakheel', 'Al Delta', 'Al Obour', 'Al Fagr']
TOWNS = ['New Cairo', 'El Rehab', 'Nasr City', 'El Shorouk', 'Heliopolis', 'Madinaty']
FIRST_NAMES = ('Sara Mohamed Mariam Ali Hana Youssef Mona Karim Reem Omar Donia Hassan Heba Seif Nada '
               'Malek Rania Eyad Amal Hazem Salma Yassin Nehad Fares Noha').split()
MIDDLE_NAMES = ('Adel Mahmoud Samir Yousry Saeed Mourad Gamal Yasser Khaled Nour Ahmed Salah Nabil Hatem '
                'Sherif Samy Tarek Mazen Fouad Walid').split()
LAST_NAMES = ('Mansour Farid Hashem Helmy Radwan Taha ElSayed Mokhtar Farouk Osman Abdelaziz Saad Ragab '
              'Shawky Abdelsalam Emad Awad ElSawy Lotfy Mahmoud').split()
FEEDS = {
    'catalog': ('01 Catalog', 'Products, stores and departments', 'transaction'),
    'customers': ('02 Loyalty', 'Loyalty members and the shared walk-in account', 'transaction'),
    'purchase': ('03 Purchasing', 'Purchases and goods receipts', 'transaction'),
    'sales': ('04 Baskets', 'Order lines for in-store and online sales', 'transaction'),
    'stock': ('05 Movements', 'Stock receipts, deliveries and physical returns', 'transaction'),
    'daily': ('06 Daily', 'Daily product sales after discounts and before returns', 'daily'),
    'family': ('07 Families', 'Daily revenue by product family', 'daily'),
    'context': ('08 Local context', 'Campaign dates and simulated weather', 'daily'),
    'balance': ('09 Inventory', 'Week-end and final-day stock balances', 'weekly'),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def is_sandbox(env):
    """A copied opt-in parameter must not authorize a differently named database."""
    params = env['ir.config_parameter'].sudo()
    return bool(
        re.fullmatch(r'(test|demo|sandbox|training)(?:[_-]?[0-9]+)?', env.cr.dbname, re.I)
        or env.ref('base.module_base').sudo().demo
        or str(params.get_param('database.is_neutralized')).lower() == 'true'
        or params.get_param('enterprise_pulse.demo_database') == env.cr.dbname
    )


def validate_target(env):
    check(env.is_system(), 'Only a Settings administrator can load training data.')
    check(is_sandbox(env), 'This database has not been designated for training.')
    check(env.company.currency_id.rounding == .01, 'Expected a company currency with two decimal places.')
    module = env['ir.module.module'].sudo().search([('name', '=', 'enterprise-pulse-ai-odoo')])
    check(module.latest_version in ('18.0.1.2.0', '18.0.1.3.0', '18.0.1.4.0'),
          'Review the import against the new schema first')


def demo_env(env):
    validate_target(env)
    env.cr.execute("SELECT pg_advisory_xact_lock(hashtext('ep.training.hypermarket'))")
    return env(context=dict(env.context, lang='en_US', tz='UTC', tracking_disable=True, mail_notrack=True,
                            mail_create_nosubscribe=True, mail_notify_force_send=False, skip_sms=True, send_email=False))


def barcode(i):
    base = f'27001{i:07d}'
    return base + str(-sum((3 if j % 2 else 1)*int(n) for j, n in enumerate(base)) % 10)


def catalog():
    with (BASE / 'catalog.csv').open(encoding='utf-8') as f:
        families = list(csv.DictReader(f, delimiter='|'))
    counts = Counter(row['department'] for row in families)
    check(len(counts) == 24 and set(counts.values()) == {5}, 'Expected 24 departments of 5 families')
    for row in families:
        row['assortment'] = row['assortment'].split(',')
        row['pack'] = row['pack'].split(',')
        check(len(row['assortment']) == 5 and len(row['pack']) == 2, 'Malformed family')
    return families


def customer_name(n):
    group, first = divmod(n, len(FIRST_NAMES))
    last, middle = divmod(group, len(MIDDLE_NAMES))
    return f'{PREFIX}{FIRST_NAMES[first]} {MIDDLE_NAMES[middle]} {LAST_NAMES[last]}'


def supplier_name(j, family):
    return f'{PREFIX}{SUPPLIERS[j % len(SUPPLIERS)]} • {family} Supply'


def check_existing(env):
    """Only resume our own verified feed and warehouse in the selected company."""
    feeds = env['source.dataset'].with_context(active_test=False).search([('name', '=like', PREFIX+'%')])
    warehouses = env['stock.warehouse'].with_context(active_test=False).search([('code', '=', 'HM1')])
    if not feeds and not warehouses:
        return 'catalog'
    by_name = {feed.name: feed for feed in feeds}
    check(len(feeds) == len(FEEDS) and set(by_name) == {PREFIX+entry[0] for entry in FEEDS.values()}
          and all(f.active and f.source_type == 'Synthetic hypermarket' for f in feeds),
          'Conflicting or incomplete HM1 warehouse or training datasets.')
    products = by_name[PREFIX+FEEDS['catalog'][0]]
    loyalty = by_name[PREFIX+FEEDS['customers'][0]]
    sales = by_name[PREFIX+FEEDS['sales'][0]]
    check(len(warehouses) == 1 and warehouses.active and warehouses.source_dataset_id == products
          and warehouses.company_id == env.company, 'HM1 is missing or belongs to another company or dataset.')
    check(products.status == loyalty.status == 'mapped' and products.record_count == 6000
          and loyalty.record_count == CUSTOMERS+1, 'The HM1 catalog is incomplete.')
    if sales.status == 'registered':
        return 'recent'
    check(all(f.status == 'mapped' for f in feeds) and sales.time_end, 'Unexpected market feed status.')
    complete = sales.time_start == sales.time_end + timedelta(days=1) - relativedelta(years=3)
    check(complete or sales.time_start == sales.time_end - timedelta(days=DAYS-1), 'Unexpected market history dates.')
    orders = env['sale.order'].search_count([('source_dataset_id', '=', sales.id),
                                            ('warehouse_id', '=', warehouses.id)])
    check(orders == TICKETS + (EARLIER_TICKETS if complete else 0), 'Unexpected number of HM1 sales orders.')
    return 'done' if complete else 'history'


def create_master(env):
    env = demo_env(env)
    company = env.company
    rows = catalog()
    end = fields.Date.today()
    start = end - timedelta(days=DAYS-1)
    if check_existing(env) != 'catalog':
        print('HM master already loaded')
        return
    for model, field, value in [('product.product', 'default_code', 'HM-'), ('sale.order', 'name', 'HM-'),
                                ('purchase.order', 'name', 'HM-'), ('res.partner', 'ref', 'HM-'),
                                ('stock.warehouse', 'code', 'HM1'), ('source.dataset', 'name', PREFIX),
                                ('enterprise.product.family', 'name', PREFIX)]:
        check(not env[model].with_context(active_test=False).search_count([(field, '=like', value+'%')]),
              f'Conflicting {model} records')
    feeds = {key: env['source.dataset'].create(dict(
        name=PREFIX+label, source_type='Synthetic hypermarket', description=desc, time_grain=grain,
        source_provider='EnterprisePulse training', file_format='sql', status='registered',
        time_start=start-timedelta(days=9) if key == 'purchase' else start,
        time_end=end, license='Fictional training data'))
        for key, (label, desc, grain) in FEEDS.items()}

    def tag(code, source='catalog'):
        return dict(source_dataset_id=feeds[source].id, source_record_id='HM-'+code)

    eg = env.ref('base.eg')
    state = env['res.country.state'].search([('country_id', '=', eg.id), ('code', '=', 'C')], limit=1)
    geo = dict(country_id=eg.id, state_id=state.id, market='Egypt', city='New Cairo',
               region='Greater Cairo', latitude=30.027, longitude=31.49)
    wh = env['stock.warehouse'].create(dict(tag('WH'), **geo, name=PREFIX+MARKET,
                                          code='HM1', location_type='Warehouse', source_location_code='HM1'))
    wh.lot_stock_id.write(dict(tag('STORE'), **geo, location_type='Hypermarket', address=DISTRICT,
                               source_location_code='HM1-STOCK'))
    env['enterprise.store'].create(dict(tag('BRANCH'), location_id=wh.lot_stock_id.id, city=geo['city'],
                                       state_id=state.id, region=geo['region'], name=f'{PREFIX}{MARKET} • {DISTRICT}',
                                       store_type='Hypermarket'))
    root = env['product.category'].create(dict(tag('ROOT'), name=PREFIX+MARKET, source_category_code='HM'))
    check(root.property_valuation == 'manual_periodic' and root.property_cost_method == 'standard',
          'Expected standard costing with manual periodic valuation')
    depts, parents, templates = {}, {}, []
    for j, row in enumerate(rows):
        dep, family = row['department'], row['family']
        if dep not in depts:
            ref = f'D{len(depts)+1:02}'
            depts[dep] = env['enterprise.department'].create(dict(tag(ref), name=PREFIX+dep,
                                                                 source_department_code='HM-'+ref))
            parents[dep] = env['product.category'].create(dict(tag('CAT-'+ref), name=dep, parent_id=root.id,
                                                               source_category_code='HM-'+ref))
        code = f'F{j+1:03}'
        cat = env['product.category'].create(dict(tag('CAT-'+code), name=family, parent_id=parents[dep].id,
                                                   source_category_code='HM-'+code))
        env['enterprise.product.family'].create(dict(tag(code), name=PREFIX+family, description=dep))
        lead = min(1+j % 7, int(row['restock_days']))
        env['res.partner'].create(dict(tag('V'+code), ref='HM-V'+code, is_company=True, supplier_rank=1,
                                       name=supplier_name(j, family), supplier_type=dep,
                                       lead_time_days=lead, contact_person=f'Supply Manager {j+1}',
                                       email=f'v{j+1}@hyper.example.invalid', city=TOWNS[j % len(TOWNS)],
                                       country_id=eg.id, state_id=state.id))
        for item, name in enumerate(row['assortment']):
            for brand, label in enumerate(BRANDS):
                for size, pack in enumerate(row['pack']):
                    i = j*50+item*10+brand*2+size+1
                    price = round(float(row['price_usd'])*(.89+.055*item)*(.84+.08*brand)*(1.84 if size else 1), 2)
                    cost = round(price*(.61+((i*23) % 22)/100), 2)
                    templates.append(dict(tag('T'+str(i)), name=f'{name} • {label} • {pack}',
                                          description=f'{PREFIX}{dep} / {family} / {name} / {pack}',
                                          company_id=company.id, categ_id=cat.id, department_id=depts[dep].id,
                                          type='consu', is_storable=True, invoice_policy='order',
                                          default_code=f'HM-{i:05}', source_product_code=f'HM-{i:05}',
                                          barcode=barcode(i), weight=float(row['kg'])*(size+1),
                                          shelf_life_days=int(row['restock_days'])*3 if j < 70 else 0,
                                          list_price=price, standard_price=cost,
                                          taxes_id=[Command.clear()], supplier_taxes_id=[Command.clear()]))
    for i in range(0, len(templates), 250):
        created = env['product.template'].create(templates[i:i+250])
        variants = created.product_variant_id
        check(len(variants) == 250 and all(p.standard_price > 0 and p.is_storable for p in variants),
              'Bad cost or variant')
        env.flush_all()
        if i % 1000 == 0:
            print('Catalog', i+250, flush=True)
        env.invalidate_all()
    env.cr.execute("""
        UPDATE product_product p SET is_active=true,source_dataset_id=t.source_dataset_id,source_record_id=p.default_code
        FROM product_template t WHERE t.id=p.product_tmpl_id AND t.source_dataset_id=%s
    """, [feeds['catalog'].id])
    check(env.cr.rowcount == 6000, 'Wrong catalog size')
    check(len(FIRST_NAMES)*len(MIDDLE_NAMES)*len(LAST_NAMES) >= CUSTOMERS, 'Not enough training names')
    for offset in range(0, CUSTOMERS, 500):
        contacts = []
        for n in range(offset, offset+500):
            code = f'C{n+1:05}'
            tier = 'Gold' if n % 10 == 0 else ('Silver' if n % 3 == 0 else 'Standard')
            contacts.append(dict(tag(code, 'customers'), name=customer_name(n), ref='HM-'+code, customer_rank=1,
                                 country_id=eg.id, state_id=state.id, city=TOWNS[n % len(TOWNS)],
                                 customer_type='individual', segment='consumer', customer_segment=tier,
                                 email=f'{code}@hyper.example.invalid'))
        env['res.partner'].create(contacts)
        env.invalidate_all()
        if offset % 2500 == 0:
            print('Loyalty', offset+500, flush=True)
    env['res.partner'].create(dict(tag('WALKIN', 'customers'), name='Walk-in', ref='HM-WALKIN',
                                   customer_rank=1, customer_type='consumer', customer_segment='Walk-in'))
    feeds['catalog'].write(dict(status='mapped', record_count=6000))
    feeds['customers'].write(dict(status='mapped', record_count=CUSTOMERS+1))
    env['time.period'].generate_days(start-timedelta(days=9), end).write({'source_dataset_id':feeds['context'].id})
    env.flush_all()
    print('HM master ready', wh.code, start, end, flush=True)


def baskets(start, count, *, duration=DAYS, earlier=False):
    """Emit compact integer facts. One visitor has one transaction and a set of distinct products."""
    from io import StringIO
    rng = Random(18122023 if earlier else 18122026)
    # Sales weight by aisle, with both weekly and payday peaks.
    weights = [10, 10, 7, 15, 13, 9, 5, 5, 6, 5, 11, 5, 5, 5, 4, 3, 3, 2, 3, 1, 1, 1, 1, 1]
    days = [start+timedelta(days=x) for x in range(duration)]
    traffic = [(140 if d.weekday() in (4, 5) else 95) + (22 if d.day in (1, 2, 27, 28) else 0)
               + (45 if i in (30, 60, 75) else 0) + rng.randrange(18) for i, d in enumerate(days)]
    if earlier:
        # Growing traffic and recurring campaigns in the earlier trading years.
        traffic = [v * (1 + 2*i/duration + 4*(i/duration)**10)
                   * (1.25 if d.month in (3, 11, 12) else 1)
                   for i, (v, d) in enumerate(zip(traffic, days))]
    total, running = sum(traffic), 0
    daily = []
    for v in traffic:
        running += v
        daily.append(round(count * running / total))
    rotation = list(range(1, 6001))
    rng.shuffle(rotation)
    stream = StringIO()
    ticket_offset = TICKETS if earlier else 0
    n = 0
    for day, limit in enumerate(daily):
        while n < limit:
            n += 1
            channel = rng.choices([0, 1, 2], weights=[83, 12, 5])[0]  # store / online / pickup
            buyer = 0 if channel == 0 and rng.random() < .48 else rng.randint(1, CUSTOMERS)
            minute = rng.randint(360, 1100 if day < duration-2 else 660)
            lag = 0 if not channel or day == duration-1 else rng.choices([0, 1], [60, 40])[0]
            if earlier:
                size = rng.choices([1, 2, 3, 4, 6, 9], [15, 24, 23, 18, 14, 6])[0]
            else:
                size = rng.choices([2, 4, 6, 8, 11, 16], [14, 22, 25, 20, 14, 5])[0]
            cart = {}
            if n <= len(rotation):
                cart[rotation[n-1]] = 1
            while len(cart) < size:
                if rng.random() < .30:
                    sku = rng.choice([1, 251, 301, 501, 751, 951, 1001, 1251, 1301, 1451, 2501, 2601])
                    sku += rng.choices([0, 1, 2, 3, 4], [60, 20, 10, 5, 5])[0]
                else:
                    aisle = rng.choices(range(24), weights=weights)[0]
                    sku = aisle*250 + rng.randrange(25)*10 + int(10*rng.random()**1.7) + 1
                cart[sku] = rng.choices([1, 2, 3, 4, 6], [65, 23, 7, 4, 1])[0]
            returned = 0
            if day+lag < duration-1 and n % 43 == 0:
                returned = next((k for k in cart if k > 1250), 0)
            if not earlier and n == count-1:
                cart, buyer, channel, minute, lag = {751: 2, 1001: 1, 1251: 3, 5751: 1}, 1, 0, 689, 0
            if not earlier and n == count:
                cart, buyer, channel, minute, lag = {251: 2, 751: 4, 1001: 2, 1251: 1, 2751: 1, 3501: 2, 5751: 1}, 2, 0, 690, 0
            for seq, (sku, qty) in enumerate(cart.items(), 1):
                promo = (sku*19+day*7) % 61
                pct = (10, 15, 20, 5)[promo % 4] if promo < (19 if days[day].weekday() in (4, 5) else 9) else 0
                if not earlier and n == count-1 and sku == 5751:
                    pct = 45
                if not earlier and n == count and sku in (751, 3501):
                    pct = 15
                stream.write(f'{n+ticket_offset}\t{day}\t{buyer}\t{channel}\t{minute}\t{lag}\t'
                             f'{seq}\t{sku}\t{qty}\t{pct}\t{int(sku==returned)}\n')
    stream.seek(0)
    return stream


def link_receipts(env):
    """Rebuild Odoo's stored receipt links from the imported purchase lines and moves."""
    env = demo_env(env)
    feed = env['source.dataset'].search([('name', '=', PREFIX + FEEDS['purchase'][0])]).ensure_one()
    orders = env['purchase.order'].search([('source_dataset_id', '=', feed.id), ('name', '=like', 'HM-PO-%')])
    check(orders, 'No hypermarket purchases')
    env.add_to_compute(orders._fields['picking_ids'], orders)
    env.flush_all()
    for order in orders:
        receipt = order.picking_ids
        check(len(receipt) == 1 and receipt.state == 'done' and
              receipt.name == order.name.replace('HM-PO-', 'HM-IN-'), f'Missing receipt for {order.name}')
    print('Checked receipt links', len(orders), flush=True)


def history(env, *, pilot=False, earlier=False):
    """Load one verified history window in the current sandbox transaction."""
    env = demo_env(env)
    cr = env.cr
    feeds = {key: env['source.dataset'].search([('name', '=', PREFIX+label)]).ensure_one()
             for key, (label, _, _) in FEEDS.items()}
    end = feeds['sales'].time_end
    first = feeds['sales'].time_start
    if earlier:
        check(all(feed.status == 'mapped' and feed.source_type == 'Synthetic hypermarket'
                  for feed in feeds.values()), 'Load the initial 90 days first')
        # Anchor to the existing demo, even when run on a later date.
        target = end + timedelta(days=1) - relativedelta(years=3)
        if first == target:
            print('HM three-year history already loaded')
            return
        check(first == end - timedelta(days=DAYS-1), 'Unexpected existing date range')
        first, end = target, first - timedelta(days=1)
    elif feeds['sales'].status == 'mapped':
        print('HM transactions already loaded')
        return
    wh = env['stock.warehouse'].search([('code', '=', 'HM1')]).ensure_one()
    store = env['enterprise.store'].search([('location_id', '=', wh.lot_stock_id.id)]).ensure_one()
    check(wh.delivery_steps == 'ship_only' and wh.reception_steps == 'one_step', 'Expected single-step logistics')
    check(wh.company_id == env.company and wh.lot_stock_id.usage == 'internal', 'Wrong warehouse')
    for model, key, expected in [('sale.order', 'sales', TICKETS),
                                 ('purchase.order', 'purchase', feeds['purchase'].record_count),
                                 ('stock.picking', 'stock', None)]:
        records = env[model].with_context(active_test=False)
        domain = [('name', '=like', 'HM-%')]
        if earlier:
            check(not records.search_count(domain+[('source_dataset_id', '!=', feeds[key].id)]),
                  f'Unrelated HM records in {model}')
            if expected:
                check(records.search_count(domain) == expected, f'Unexpected {model} count')
        else:
            check(not records.search_count(domain), f'Conflicting {model}')
    if not earlier:
        check(not env['stock.move'].search_count([('warehouse_id', '=', wh.id)]), 'HM1 already has stock moves')
    elif pilot:
        end = first + timedelta(days=13)
    count = 1300 if pilot else (EARLIER_TICKETS if earlier else TICKETS)
    cl = env.ref('stock.stock_location_customers')
    supplier = env.ref('stock.stock_location_suppliers')
    rule = env['stock.rule'].search([('warehouse_id', '=', wh.id), ('action', '=', 'pull'),
                                     ('procure_method', '=', 'make_to_stock'),
                                     ('location_dest_id', '=', cl.id), ('location_src_id', '=', wh.lot_stock_id.id)])
    args = dict(cid=env.company.id, cur=env.company.currency_id.id, actor=env.ref('base.user_admin').id,
                wh=wh.id, loc=wh.lot_stock_id.id, store=store.id, arrival=wh.in_type_id.id, dispatch=wh.out_type_id.id,
                vendor_loc=supplier.id, customer_loc=cl.id, rule=rule.ensure_one().id,
                team=env['crm.team'].search([('company_id', 'in', [False,env.company.id])], limit=1).id or None,
                **{key+'_src':src.id for key,src in feeds.items()})
    if earlier:
        args.update(po_offset=feeds['purchase'].record_count, previous_moves=feeds['stock'].record_count)
    else:
        args.update(po_offset=0, previous_moves=0)
    cr.execute("SET LOCAL work_mem='96MB'; SET LOCAL jit=off")
    cr.execute('CREATE TEMP TABLE h_config ON COMMIT DROP AS SELECT '+
               ','.join('%s::int AS '+key for key in args)+',%s::date AS first_day,%s::date AS last_day,%s::boolean AS earlier',
               [*args.values(), first, end, earlier])
    cr.execute('CREATE TEMP TABLE h_period(fam int, span int) ON COMMIT DROP')
    cr.executemany('INSERT INTO h_period VALUES (%s,%s)',
                   [(i,int(row['restock_days'])) for i,row in enumerate(catalog(), 1)])
    cr.execute("""CREATE TEMP TABLE h_cart(n int,d int,buyer int,channel int,minute_i int,lag int,
                pos int,k int,qty int,pct int,ret int) ON COMMIT DROP""")
    cr.copy_from(baskets(first, count, duration=(end-first).days+1, earlier=earlier), 'h_cart')
    print('Baskets staged', count, flush=True)
    for block in (BASE / 'history.sql').read_text().split('-- @step ')[1:]:
        label, stmt = block.split('\n', 1)
        print(label, flush=True)
        cr.execute(stmt)
    if earlier:
        env['time.period'].generate_days(first-timedelta(days=9), end).write(
            {'source_dataset_id': feeds['context'].id})
        for key, feed in feeds.items():
            feed.time_start = first - timedelta(days=9 if key == 'purchase' else 0)
        env.flush_all()
    cr.execute('SELECT count(*), sum(amount_total) FROM sale_order WHERE source_dataset_id=%s', [feeds['sales'].id])
    orders, total = cr.fetchone()
    check(orders == count + (TICKETS if earlier else 0), 'Ticket count mismatch')
    if not pilot:
        cr.execute('SELECT count(DISTINCT placed::date), min(placed::date), max(placed::date) FROM h_so')
        check(cr.fetchone() == ((end-first).days+1, first, end), 'Missing or out-of-range trading days')
    cr.execute('SELECT count(*) FROM h_item')
    check(cr.fetchone()[0] == 6000, 'Missing catalog rows')
    cr.execute('SELECT count(*) FROM h_summary')
    balanced = cr.fetchone()[0]
    check(pilot or balanced == 6000, "Not all products have balances")
    for key, table in [('sales','h_lines'), ('stock','h_moves'), ('purchase','h_po'), ('daily','h_daily'),
                       ('family','store_family_daily_sales'), ('balance','inventory_stock_snapshot'),
                       ('context','weather_context')]:
        if table.startswith('h_'):
            cr.execute('SELECT count(*) FROM '+table)
        else:
            cr.execute('SELECT count(*) FROM '+table+' WHERE source_dataset_id=%s', [feeds[key].id])
        rows = cr.fetchone()[0]
        if earlier and table.startswith('h_'):
            rows += feeds[key].record_count
        feeds[key].write(dict(status='mapped', record_count=rows))
        print(key, rows, flush=True)
    env.flush_all()
    print('Checked', orders, 'orders, total', total, flush=True)
    if pilot:
        cr.rollback()
        print('Pilot rolled back')


def extend_history(env, *, pilot=False):
    """Prepend the missing days to a complete 90-day sandbox fixture."""
    history(env, pilot=pilot, earlier=True)
