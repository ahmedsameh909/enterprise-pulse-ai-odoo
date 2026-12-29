# Hypermarket training data for EnterprisePulse

[دليل التحميل بالعربية](README-AR.md)

The fictional **El Midan Hypermarket • Fifth Settlement** store uses warehouse `HM1` and the prefix `HM-`. The fixture generates data locally. It never connects to another Odoo database. The data is in English, with Egyptian names written in Latin characters.

## Load from the dashboard

1. Install or upgrade Enterprise Pulse to `18.0.1.4.0`. Installation and upgrades never start the import. Back up the dedicated training database and allow several GB of free space for data, temporary tables and transaction logs.
2. Open the training database and select the intended company. The loader supports one market per database. It needs a currency with 0.01 rounding, standard costing, manual periodic stock valuation and single-step receipts and deliveries. Catalog prices use the same illustrative figures in the company currency, without exchange-rate conversion.
3. Sign in as a Settings administrator and open **EnterprisePulse → Dashboard → Load Demo Market Data**. The same window is available under **External Datasets (Canonical Mapping)**. Confirm the displayed company and type the exact database name. Press **Load Demo Market Data** once.
4. Use **Refresh status** to check progress. You can close the window or browser while Odoo is running. In order, the three stages create the catalog and customers, load 108,000 orders from the last 90 days, and add 300,000 earlier orders. Depending on database performance this can take many minutes. Keep the Odoo service running.
5. After completion choose warehouse **HM1** and **Last 3 years**. A second request is blocked during the import and after completion, including on databases populated by the original script.

The loader recognizes Odoo databases with demo data enabled, neutralized databases and dedicated names such as `TEST`, `TEST_2`, `demo`, `sandbox` or `training` with an optional numeric suffix. For a differently named sandbox, turn on developer mode and open **Settings → Technical → Parameters → System Parameters**. Set `enterprise_pulse.demo_database` to the exact current database name in that sandbox only. Never designate a live database. Remove the parameter when training is finished.

Each stage commits independently. If a worker is interrupted, allow a minute, reopen the window and confirm the same database and company. The loader checks existing datasets, warehouse and order counts, then skips completed work. A failed step rolls back, while earlier committed steps remain. Check the server log if the window reports a failure. A backup is required to restore the original database. Avoid deleting individual stock or valuation records.

## A short demonstration

Open **EnterprisePulse → Dashboard**. Choose **El Midan Hypermarket** and **Last 3 years** for all 408,000 confirmed orders. This period ends on the latest sale date in the warehouse. Select a channel to open its orders or a product to see its sales lines.

1. Open **Core Business Entities → Products** and search for `HM-00751`. Check that **Whole Milk • Waha • 1 L** belongs to **Dairy & Eggs** and the **Milk** product family.
2. Under **Sales & Orders → Sales Orders**, open `HM-SO-108000`. Compare the seven lines with the total, then follow the delivery to `HM-OUT-108000`.
3. On `HM-SO-107999` find the 45% clearance discount and the negative line profit.
4. In **Delivery / Returns → Returns**, filter by `HM-RET-`. The matching digits identify the original order and delivery.
5. Open **Inventory → Inventory Stock** for the same product. Compare its latest snapshot with the on-hand quantity at HM1. In the opening fixture there are no outstanding reservations at this warehouse.
6. In **Dashboards → Sales**, select **Last 3 Years** to see the sales trend. The original TEST database also includes 193 separate EP DEMO orders. The dashboard import creates only HM1 data. For the exact HM1 total, open **Sales Orders**, filter by warehouse `HM1` and use the full date range. The relative dashboard filter covers 1,095 days including today, so it moves with the calendar.
7. Use **Time Series & Store Sales** to compare gross sales, revenue after discount and the store totals. The [Arabic guide](../../docs/Enterprise-Pulse-Data-Guide-AR.html#hyper) shows the full store history by month. Select a month for daily figures or search for an English product name, SKU or barcode.

## Scope

- The 120 families in `catalog.csv` each define five items. The file uses pipes between columns and commas within the assortment and pack lists. Five fictional brands and two packs per item produce 6,000 distinct sellable products. The order of families, items, brands and packs determines each SKU and barcode. Prices are illustrative company-currency amounts and every quantity counts packs.
- Department, category, product, customer, supplier, calendar, warehouse and store records are generated using the Odoo ORM. Each family has one supplier. The loyalty list has 10,000 entries and one shared walk-in account.
- `history.sql` is a set-based PostgreSQL import of simulated historical orders and operations. It is specific to this test schema. It inserts completed order, procurement, picking, movement, detail, balance and valuation records without running the normal per-order workflow. It creates no invoices, refunds, payments, POS sessions, emails or text messages. These training rows affect test sales, stock, valuation and unbilled-order totals.
- The original TEST snapshot covers December 20, 2023 through December 19, 2026, including leap day. The original 108,000 orders cover the latest 90 days. The extension adds 300,000 orders on the preceding days across the same three channels. Earlier orders start at `HM-SO-108001` to preserve all original references. Sort by order date to follow the timeline.
- Earlier baskets are smaller on average, with growing traffic, weekend peaks and seasonal demand. Each receipt covers a replenishment cycle. In the earlier period a returned pack replaces a unit on a later receipt. This leaves zero stock at the original opening date and preserves the latest HM1 counts and valuation. The original 90 days include opening buffer stock. Stock valuation uses fixed unit cost.
- Revenue uses requested quantities after line discounts with no tax. Physical returns reduce delivered quantity and restore stock. They do not change historical order revenue. Daily counts of distinct customers treat anonymous shoppers as one account per product and day. Only combinations with sales appear in the sales series. Weather, supply risk and campaign context are illustrative. No AI models are involved.
- The loader checks sales across five representations, movement and return counts, snapshot quantities and nonnegative historical balances before the caller commits. The separate catalog stage can be reused after a failed history load. Repeating a complete import skips each existing stage.

## Optional maintenance from an Odoo shell

Use this only in a compatible training database when a manual run is needed. The same database safeguards apply. Run each step in order and roll back any failed transaction. Keep the automatic loader idle during the manual run.

```python
from importlib import import_module
market = import_module("odoo.addons.enterprise-pulse-ai-odoo.demo.hypermarket.load")
market.create_master(env)
env.cr.commit()
market.history(env, pilot=True)  # Automatically rolls back the 1,300-order trial
market.history(env)
env.cr.commit()
market.extend_history(env, pilot=True)  # Rolls back a 14-day trial
market.extend_history(env)
env.cr.commit()
```

When the 90-day dataset is already present, load the script and run only the extension steps. The three-year interval is anchored to the existing last sale date. The extension checks that the original import has completed, skips a completed extension, and reuses the original products, customers, suppliers and source datasets.

On an exception roll back the current transaction. To restore the entire pre-import state use the matching test backup. Do not delete individual stock or valuation rows.

