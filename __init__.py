from . import models


def uninstall_hook(env):
    # Leave unrelated objects in the schema untouched.
    env.cr.execute("""
        DROP VIEW IF EXISTS
            enterprise_pulse.companies, enterprise_pulse.locations,
            enterprise_pulse.product_categories, enterprise_pulse.products,
            enterprise_pulse.customers, enterprise_pulse.suppliers,
            enterprise_pulse.purchase_orders, enterprise_pulse.purchase_order_items,
            enterprise_pulse.supplier_deliveries, enterprise_pulse.sales_orders,
            enterprise_pulse.sales_order_items, enterprise_pulse.inventory_stock,
            enterprise_pulse.inventory_movements, enterprise_pulse.sales_daily_aggregates,
            enterprise_pulse.sales_time_series, enterprise_pulse.stores,
            enterprise_pulse.product_family, enterprise_pulse.store_family_daily_sales,
            enterprise_pulse.source_datasets, enterprise_pulse.source_field_mappings
    """)
