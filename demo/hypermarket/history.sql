-- Historical import for demo/hypermarket/load.py, designated training databases only.
-- Existing orders keep their IDs and dates. The earlier window ends with zero net stock.
-- @step Catalog and vendor links
ANALYZE h_config; ANALYZE h_period; ANALYZE h_cart;
CREATE TEMP TABLE h_item ON COMMIT DROP AS
SELECT right(p.default_code,5)::int k, p.id pid,t.id tid,t.categ_id cat,t.uom_id uom,
       p.default_code sku,t.name->>'en_US' title,t.list_price::numeric(12,2) price,
       (p.standard_price->>cfg.cid::text)::numeric(12,2) cost,
       fam.id family_id, fam.name family_name, v.id vendor, v.lead_time_days lead, r.span
FROM h_config cfg
JOIN product_product p ON p.source_dataset_id=cfg.catalog_src
JOIN product_template t ON t.id=p.product_tmpl_id
JOIN product_category cat ON cat.id=t.categ_id
JOIN enterprise_product_family fam ON fam.source_record_id=cat.source_category_code AND fam.source_dataset_id=cfg.catalog_src
JOIN res_partner v ON v.ref='HM-V'||right(cat.source_category_code,4) AND v.source_dataset_id=cfg.catalog_src
JOIN h_period r ON r.fam=right(cat.source_category_code,3)::int;
ALTER TABLE h_item ADD PRIMARY KEY(k);
CREATE UNIQUE INDEX ON h_item(pid);
ANALYZE h_item;
CREATE TEMP TABLE h_buyer ON COMMIT DROP AS
SELECT CASE WHEN p.ref='HM-WALKIN' THEN 0 ELSE right(p.ref,5)::int END buyer, p.id partner
FROM res_partner p JOIN h_config c ON p.source_dataset_id=c.customers_src;
ALTER TABLE h_buyer ADD PRIMARY KEY(buyer);
ANALYZE h_buyer;

INSERT INTO product_supplier_info (company_id,product_id,supplier_id,supplier_product_code,lead_time_days,unit_cost,
    minimum_order_quantity,order_multiple,is_preferred,valid_from,source_dataset_id,source_record_id,is_active,
    create_uid,write_uid,create_date,write_date)
SELECT cid,pid,vendor,'SUP-'||sku,lead,cost,1,1,true,first_day-9,catalog_src,'V-'||sku,true,
       actor,actor,now(),now() FROM h_item CROSS JOIN h_config WHERE NOT earlier;
INSERT INTO product_supplierinfo (company_id,partner_id,product_tmpl_id,product_id,currency_id,sequence,price,delay,
    product_code,discount,min_qty,create_uid,write_uid,create_date,write_date)
SELECT cid,vendor,tid,pid,cur,1,cost,lead,'SUP-'||sku,0,1,actor,actor,now(),now() FROM h_item CROSS JOIN h_config WHERE NOT earlier;

UPDATE product_supplier_info s SET valid_from=c.first_day-9
FROM h_config c WHERE c.earlier AND s.source_dataset_id=c.catalog_src;

-- @step Order planning
CREATE TEMP TABLE h_lines ON COMMIT DROP AS
SELECT nextval('sale_order_line_id_seq')::int lid,b.n,b.d,b.pos,b.k,b.qty,b.pct,b.ret,i.pid,
       b.d+b.lag shipday, i.price*b.qty gross, round(i.price*b.qty*(100-b.pct)/100,2) net,
       i.cost*b.qty expense
FROM h_cart b JOIN h_item i USING(k);
CREATE INDEX ON h_lines(n);
ANALYZE h_lines;

CREATE TEMP TABLE h_so ON COMMIT DROP AS
WITH totals AS (
    SELECT n,sum(net) amount,sum(gross-net) discount FROM h_lines GROUP BY n
), detail AS (
    SELECT b.n,b.channel,b.buyer,p.partner,
           (first_day+b.d)+make_interval(mins=>b.minute_i) placed,b.lag,
           CASE b.channel WHEN 0 THEN 2 WHEN 1 THEN 150 ELSE 60 END eta
    FROM h_cart b JOIN h_buyer p USING(buyer) CROSS JOIN h_config WHERE b.pos=1
)
SELECT nextval('sale_order_id_seq')::int so,nextval('procurement_group_id_seq')::int gid,
       nextval('stock_picking_id_seq')::int picking,'HM-SO-'||lpad(n::text,6,'0') ref,
       n,channel,partner,buyer=0 anonymous,placed,
       placed+make_interval(mins=>eta) due,
       placed+make_interval(days=>lag,mins=>eta) done,amount,discount
FROM detail JOIN totals USING(n) ORDER BY n;
ALTER TABLE h_so ADD PRIMARY KEY(n);
ANALYZE h_so;
DROP TABLE h_cart;

-- @step Replenishment
-- In the earlier window a returned pack replaces one pack on the next receipt.
-- It must be back before that cycle starts, and there must be demand for it.
CREATE TEMP TABLE h_needs ON COMMIT DROP AS
WITH cycles AS (
    SELECT l.k, (l.shipday/i.span)*i.span cycle, sum(l.qty)::int units,
           min(l.lid) FILTER (WHERE l.ret=1 AND l.shipday % i.span < i.span-1) candidate
    FROM h_lines l JOIN h_item i USING(k) GROUP BY 1,2
)
SELECT *, CASE WHEN lead(units) OVER (PARTITION BY k ORDER BY cycle)>1 THEN candidate END accepted
FROM cycles;
CREATE UNIQUE INDEX ON h_needs(accepted) WHERE accepted IS NOT NULL;
ANALYZE h_needs;
UPDATE h_lines l SET ret=0 WHERE (SELECT earlier FROM h_config) AND l.ret=1
    AND NOT EXISTS (SELECT FROM h_needs n WHERE n.accepted=l.lid);

CREATE TEMP TABLE h_buyline ON COMMIT DROP AS
WITH packed AS (
    SELECT k,cycle,units + CASE
        WHEN earlier THEN -lag((accepted IS NOT NULL)::int,1,0) OVER by_item
        WHEN row_number() OVER by_item=1 AND k%49<>0 THEN 4+(k*11)%35 ELSE 0 END qty
    FROM h_needs CROSS JOIN h_config WINDOW by_item AS (PARTITION BY k ORDER BY cycle)
)
SELECT nextval('purchase_order_line_id_seq')::int lid,p.k,i.pid,i.vendor,p.cycle,p.qty,p.qty*i.cost total
FROM packed p JOIN h_item i USING(k);
ANALYZE h_buyline;
CREATE TEMP TABLE h_po ON COMMIT DROP AS
WITH batches AS (
    SELECT (SELECT po_offset FROM h_config)+row_number() OVER(ORDER BY cycle,vendor) n,vendor,cycle,sum(qty) qty,sum(total) amount
    FROM h_buyline GROUP BY vendor,cycle
), dates AS (
    SELECT b.*,(first_day+b.cycle)+time '04:30' arrived,v.lead_time_days lead
    FROM batches b CROSS JOIN h_config JOIN res_partner v ON v.id=b.vendor
)
SELECT nextval('purchase_order_id_seq')::int po,nextval('procurement_group_id_seq')::int gid,
       nextval('stock_picking_id_seq')::int picking,'HM-PO-'||lpad(n::text,5,'0') ref,
       n,vendor,cycle,qty,amount,arrived done,
       arrived-make_interval(days=>lead+(n%8=0)::int) placed,
       arrived-make_interval(days=>(n%8=0)::int) due
FROM dates;
CREATE UNIQUE INDEX ON h_po(vendor,cycle);
ANALYZE h_po;
CREATE TEMP TABLE h_returns ON COMMIT DROP AS
SELECT nextval('stock_picking_id_seq')::int picking,s.n,l.lid,s.done+interval '1 day' done
FROM h_so s JOIN h_lines l USING(n) WHERE l.ret>0;
ANALYZE h_returns;

-- @step Purchase headers, lines and groups
INSERT INTO procurement_group(id,name,partner_id,create_uid,write_uid,create_date,write_date)
SELECT gid,ref,vendor,actor,actor,placed,done FROM h_po CROSS JOIN h_config;
INSERT INTO purchase_order (id,partner_id,currency_id,invoice_count,user_id,company_id,create_uid,write_uid,
    name,priority,partner_ref,state,invoice_status,amount_untaxed,amount_tax,amount_total,amount_total_cc,
    currency_rate,date_order,date_approve,date_planned,date_calendar_start,create_date,write_date,picking_type_id,
    group_id,receipt_status,effective_date,location_id,source_dataset_id,purchase_status,source_record_id,
    is_active,actual_receipt_date,expected_receipt_date,mail_reminder_confirmed,mail_reception_confirmed)
SELECT po,vendor,cur,0,actor,cid,actor,actor,ref,'0','INVREF-'||ref,'purchase','to invoice',
       amount,0,amount,amount,1,placed,placed,due,placed,placed,done,arrival,gid,'full',done,
       loc,purchase_src,'purchase',ref,true,done,due,false,false
FROM h_po CROSS JOIN h_config;
INSERT INTO purchase_order_line (id,sequence,product_uom,product_id,order_id,company_id,partner_id,currency_id,
    create_uid,write_uid,state,qty_received_method,name,product_qty,discount,price_unit,price_subtotal,price_total,
    qty_invoiced,qty_received,qty_received_manual,qty_to_invoice,date_planned,create_date,write_date,product_uom_qty,
    price_tax,product_packaging_qty,propagate_cancel,source_dataset_id,source_record_id,is_active,expected_receipt_date)
SELECT l.lid,l.k,i.uom,l.pid,h.po,cid,h.vendor,cur,actor,actor,'purchase','stock_moves',
       '['||sku||'] '||title,l.qty,0,cost,l.total,l.total,0,l.qty,0,l.qty,h.due,h.placed,h.done,l.qty,
       0,0,true,purchase_src,h.ref||'-'||i.sku,true,h.due
FROM h_buyline l JOIN h_po h USING(vendor,cycle) JOIN h_item i ON i.k=l.k CROSS JOIN h_config;

-- @step Sales headers
INSERT INTO procurement_group (id,name,partner_id,move_type,create_uid,write_uid,create_date,write_date)
SELECT gid,ref,partner,'direct',actor,actor,placed,done FROM h_so CROSS JOIN h_config;
INSERT INTO sale_order (id,company_id,partner_id,partner_invoice_id,partner_shipping_id,currency_id,user_id,
    team_id,create_uid,write_uid,name,state,invoice_status,validity_date,currency_rate,amount_untaxed,amount_tax,
    amount_total,locked,require_signature,require_payment,create_date,commitment_date,date_order,write_date,
    prepayment_percent,warehouse_id,procurement_group_id,picking_policy,delivery_status,effective_date,
    location_id,source_dataset_id,order_status,sales_channel,payment_status,source_record_id,discount_amount,
    delivery_amount,is_anonymous,is_active,shipping_method)
SELECT so,cid,partner,partner,partner,cur,actor,team,actor,actor,ref,'sale','to invoice',placed::date+30,
       1,amount,0,amount,false,false,false,placed,due,placed,done,1,wh,gid,'direct','full',done,loc,
       sales_src,'sale',CASE channel WHEN 0 THEN 'Hypermarket' WHEN 1 THEN 'Online' ELSE 'Click & Collect' END,
       'not_paid',ref,discount,0,anonymous,true,
       CASE channel WHEN 0 THEN 'In store' WHEN 1 THEN 'Home delivery' ELSE 'Pickup' END
FROM h_so CROSS JOIN h_config;
UPDATE procurement_group g SET sale_id=s.so FROM h_so s WHERE g.id=s.gid;
-- @step Sales lines
INSERT INTO sale_order_line (id,order_id,sequence,company_id,currency_id,order_partner_id,salesman_id,product_id,
    product_uom,create_uid,write_uid,state,qty_delivered_method,invoice_status,name,product_uom_qty,price_unit,
    discount,price_subtotal,price_total,price_reduce_taxexcl,price_reduce_taxinc,qty_delivered,qty_invoiced,
    qty_to_invoice,untaxed_amount_invoiced,untaxed_amount_to_invoice,is_downpayment,is_expense,create_date,write_date,
    technical_price_unit,price_tax,product_packaging_qty,customer_lead,warehouse_id,location_id,source_dataset_id,
    source_record_id,discount_amount,discount_rate,revenue,cost_amount,profit,is_active,profit_margin,returned_quantity)
SELECT l.lid,h.so,l.pos*10,cid,cur,h.partner,actor,l.pid,i.uom,actor,actor,'sale','stock_move','to invoice',
       '['||sku||'] '||title,l.qty,i.price,l.pct,l.net,l.net,l.net/l.qty,l.net/l.qty,l.qty-l.ret,0,l.qty,0,l.net,
       false,false,h.placed,h.done,i.price,0,0,0,wh,loc,sales_src,h.ref||'-'||l.pos,
       l.gross-l.net,l.pct,l.net,l.expense,l.net-l.expense,true,coalesce((l.net-l.expense)/nullif(l.net,0),0),l.ret
FROM h_lines l JOIN h_so h USING(n) JOIN h_item i USING(k) CROSS JOIN h_config;

-- @step Receipts, shipments and returns
CREATE TEMP TABLE h_pick ON COMMIT DROP AS
SELECT p.picking,p.gid,p.vendor partner,p.ref origin,p.placed,p.due,p.done,NULL::int so,
       NULL::int back,vendor_loc src,loc dst,arrival typ,'receipt' kind,'freight' mode,p.qty received,
       'HM-IN-'||lpad(p.n::text,5,'0') ref,NULL::int route
FROM h_po p CROSS JOIN h_config
UNION ALL
SELECT s.picking,s.gid,s.partner,s.ref,s.placed,s.due,s.done,s.so,NULL,loc,customer_loc,dispatch,'delivery',
       CASE WHEN s.channel=1 THEN 'express' ELSE 'same_day' END,0,'HM-OUT-'||lpad(s.n::text,6,'0'),rule
FROM h_so s CROSS JOIN h_config
UNION ALL
SELECT r.picking,s.gid,s.partner,'Return of HM-OUT-'||lpad(s.n::text,6,'0'),s.done,r.done,r.done,s.so,s.picking,
       customer_loc,loc,arrival,'return','standard',0,'HM-RET-'||lpad(s.n::text,6,'0'),rule
FROM h_returns r JOIN h_so s USING(n) CROSS JOIN h_config;
ALTER TABLE h_pick ADD PRIMARY KEY(picking);
ANALYZE h_pick;
INSERT INTO stock_picking (id,return_id,group_id,location_id,location_dest_id,picking_type_id,partner_id,
    company_id,user_id,create_uid,write_uid,name,origin,move_type,state,priority,has_deadline_issue,printed,is_locked,
    scheduled_date,date_deadline,date,date_done,create_date,write_date,sale_id,source_dataset_id,shipment_number,
    shipping_mode,delivery_status,carrier_name,tracking_number,source_record_id,delivery_notes,is_active,shipping_date,
    expected_delivery_date,actual_delivery_date,days_for_shipment_scheduled,days_for_shipping_real,quantity_received)
SELECT picking,back,gid,src,dst,typ,partner,cid,actor,actor,actor,ref,origin,'direct','done','0',false,false,true,
       due,due,placed,done,placed,done,so,stock_src,ref,mode,'delivered',
       CASE mode WHEN 'express' THEN 'HM Express' WHEN 'freight' THEN 'HM Supply' ELSE 'HM1' END,
       'TR-'||ref,ref,'HM | '||kind,true,placed,due,done,extract(epoch from due-placed)/86400,
       extract(epoch from done-placed)/86400,received
FROM h_pick CROSS JOIN h_config WHERE back IS NULL ORDER BY done;
-- Returns have a foreign key to the original delivery.
INSERT INTO stock_picking (id,return_id,group_id,location_id,location_dest_id,picking_type_id,partner_id,
    company_id,user_id,create_uid,write_uid,name,origin,move_type,state,priority,has_deadline_issue,printed,is_locked,
    scheduled_date,date_deadline,date,date_done,create_date,write_date,sale_id,source_dataset_id,shipment_number,
    shipping_mode,delivery_status,carrier_name,tracking_number,source_record_id,delivery_notes,is_active,shipping_date,
    expected_delivery_date,actual_delivery_date,days_for_shipment_scheduled,days_for_shipping_real,quantity_received)
SELECT picking,back,gid,src,dst,typ,partner,cid,actor,actor,actor,ref,origin,'direct','done','0',false,false,true,
       due,due,placed,done,placed,done,so,stock_src,ref,mode,'delivered','HM1','TR-'||ref,ref,
       'HM | return',true,placed,due,done,1,1,0 FROM h_pick CROSS JOIN h_config WHERE back IS NOT NULL;

INSERT INTO purchase_order_stock_picking_rel(purchase_order_id,stock_picking_id)
SELECT po,picking FROM h_po;

-- @step Movement plan
CREATE TEMP TABLE h_moves ON COMMIT DROP AS
SELECT nextval('stock_move_id_seq')::int mid, data.*,NULL::int prior
FROM (
    SELECT p.picking,l.k,l.pid,l.qty,l.lid pol,NULL::int sol,1 sign,p.done
    FROM h_buyline l JOIN h_po p USING(vendor,cycle)
    UNION ALL
    SELECT s.picking,l.k,l.pid,l.qty,NULL,l.lid,-1,s.done FROM h_lines l JOIN h_so s USING(n)
) data ORDER BY done;
INSERT INTO h_moves
SELECT nextval('stock_move_id_seq')::int,r.picking,m.k,m.pid,1,NULL,r.lid,1,r.done,m.mid
FROM h_returns r JOIN h_moves m ON r.lid=m.sol;
CREATE UNIQUE INDEX ON h_moves(mid);
ANALYZE h_moves;
-- @step Stock moves
INSERT INTO stock_move (id,sequence,company_id,product_id,product_uom,location_id,location_dest_id,location_final_id,
    partner_id,picking_id,group_id,rule_id,picking_type_id,origin_returned_move_id,warehouse_id,create_uid,write_uid,
    name,priority,state,origin,procure_method,reference,reservation_date,description_picking,product_qty,
    product_uom_qty,quantity,picked,scrapped,propagate_cancel,is_inventory,additional,date,date_deadline,
    create_date,write_date,price_unit,to_refund,purchase_line_id,sale_line_id,source_dataset_id,movement_type,
    source_record_id,is_active,movement_notes)
SELECT m.mid,10,cid,m.pid,i.uom,p.src,p.dst,p.dst,CASE WHEN m.sol IS NOT NULL THEN p.partner END,
       p.picking,p.gid,p.route,p.typ,m.prior,wh,actor,actor,'['||i.sku||'] '||i.title,'0','done',p.origin,
       'make_to_stock',p.ref,p.placed::date,i.title,m.qty,m.qty,m.qty,true,false,m.pol IS NOT NULL,false,false,
       m.done,p.due,p.placed,m.done,CASE WHEN m.sign=1 THEN i.cost ELSE 0 END,m.prior IS NOT NULL,m.pol,m.sol,
       stock_src,p.kind,p.ref||'-'||i.sku,true,'HM | '||p.origin
FROM h_moves m JOIN h_pick p USING(picking) JOIN h_item i ON i.k=m.k CROSS JOIN h_config
ORDER BY m.mid;
INSERT INTO stock_move_move_rel(move_orig_id,move_dest_id)
SELECT prior,mid FROM h_moves WHERE prior IS NOT NULL;

-- @step Shipment details
INSERT INTO stock_move_line (picking_id,move_id,company_id,product_id,product_uom_id,location_id,location_dest_id,
    create_uid,write_uid,state,reference,description_picking,quantity,quantity_product_uom,picked,date,create_date,
    write_date,source_dataset_id,source_record_id,is_active)
SELECT p.picking,m.mid,cid,i.pid,i.uom,p.src,p.dst,actor,actor,'done',p.ref,i.title,m.qty,m.qty,true,m.done,
       p.placed,m.done,stock_src,p.ref||'-'||i.sku,true
FROM h_moves m JOIN h_pick p USING(picking) JOIN h_item i USING(k) CROSS JOIN h_config;

-- @step Daily movements and closing quantities
CREATE TEMP TABLE h_balance ON COMMIT DROP AS
SELECT k,done::date AS event_day,sum(qty*sign)::int delta FROM h_moves GROUP BY k,done::date;
ANALYZE h_balance;
CREATE TEMP TABLE h_summary ON COMMIT DROP AS
SELECT k, min(done) opened, sum(qty*sign)::int remaining, sum(qty) FILTER(WHERE pol IS NOT NULL)::int incoming,
       sum(qty) FILTER(WHERE sign=-1)::int shipped, coalesce(sum(qty) FILTER(WHERE prior IS NOT NULL),0)::int returned
FROM h_moves GROUP BY k;
CREATE UNIQUE INDEX ON h_summary(k);
ANALYZE h_summary;

-- @step Stock balances
-- A fully returned product has no customer quant. Odoo can also remove a
-- zero store quant between stages. Restore only missing zero starting points
-- before adding the older movements. The cutover audit still checks all sites.
INSERT INTO stock_quant(product_id,company_id,location_id,create_uid,write_uid,inventory_date,quantity,reserved_quantity,
    inventory_diff_quantity,inventory_quantity_set,in_date,create_date,write_date)
SELECT i.pid,CASE WHEN q.place=loc THEN cid END,q.place,actor,actor,
       CASE WHEN q.place=loc THEN make_date(extract(year from last_day)::int,12,31) END,
       CASE WHEN earlier THEN 0 ELSE q.units END,0,CASE WHEN earlier THEN 0 ELSE -q.units END,false,opened,opened,now()
FROM h_summary s JOIN h_item i USING(k) CROSS JOIN h_config
CROSS JOIN LATERAL (VALUES(loc,s.remaining),(vendor_loc,-s.incoming),(customer_loc,s.shipped-s.returned)) q(place,units)
WHERE (NOT earlier AND (q.units<>0 OR q.place=loc))
   OR (earlier AND q.place IN (loc,customer_loc) AND NOT EXISTS (
       SELECT FROM stock_quant existing WHERE existing.product_id=i.pid AND existing.location_id=q.place
   ));
-- All earlier receipts have been consumed at the original opening date.
-- Only the external locations accumulate a net change.
UPDATE stock_quant q SET quantity=q.quantity+d.units,
    inventory_diff_quantity=q.inventory_diff_quantity-d.units
FROM h_summary s JOIN h_item i USING(k) CROSS JOIN h_config c
CROSS JOIN LATERAL (VALUES(c.vendor_loc,-s.incoming),(c.customer_loc,s.shipped-s.returned)) d(place,units)
WHERE c.earlier AND q.product_id=i.pid AND q.location_id=d.place;

-- @step Periodic stock valuation
-- With fixed unit cost, the remaining value belongs to the newest inbound layers.
WITH layers AS (
    SELECT m.mid,least(m.qty,greatest(0,s.remaining-
        coalesce(sum(m.qty) OVER (PARTITION BY m.k ORDER BY done DESC,mid DESC
        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),0))) rem
    FROM h_moves m JOIN h_summary s USING(k) WHERE sign=1
)
INSERT INTO stock_valuation_layer (company_id,product_id,categ_id,stock_move_id,create_uid,write_uid,description,
    quantity,unit_cost,value,remaining_qty,remaining_value,create_date,write_date)
SELECT cid,m.pid,i.cat,m.mid,actor,actor,p.ref||' - '||i.title,m.qty*m.sign,i.cost,m.qty*m.sign*i.cost,
       coalesce(l.rem,0),l.rem*i.cost,m.done,m.done
FROM h_moves m JOIN h_item i USING(k) JOIN h_pick p USING(picking) LEFT JOIN layers l USING(mid)
CROSS JOIN h_config ORDER BY m.done,m.mid;

-- @step Inventory flows
INSERT INTO inventory_flow(source_dataset_id,company_id,product_id,location_id,unit_of_measure_id,
    create_uid,write_uid,source_record_id,movement_type,reference_id,is_active,flow_date,create_date,
    write_date,quantity,demand_units,unit_cost)
SELECT stock_src,cid,m.pid,loc,i.uom,actor,actor,p.ref||'-'||sku,CASE sign WHEN -1 THEN 'outbound' ELSE 'inbound' END,
       p.ref,true,m.done,m.done,m.done,m.qty,CASE sign WHEN -1 THEN m.qty ELSE 0 END,i.cost
FROM h_moves m JOIN h_item i USING(k) JOIN h_pick p USING(picking) CROSS JOIN h_config;

-- @step Daily and department-level analysis
CREATE TEMP TABLE h_daily ON COMMIT DROP AS
SELECT l.k,o.placed::date AS business_day,count(*) tickets,count(DISTINCT o.partner) customers,
       sum(l.qty) units,sum(l.gross) gross,sum(l.net) net,sum(l.net-l.expense) profit
FROM h_lines l JOIN h_so o USING(n) GROUP BY 1,2;
ANALYZE h_daily;
INSERT INTO sales_daily_aggregate(source_dataset_id,company_id,location_id,product_id,category_id,currency_id,
    order_count,customer_count,create_uid,write_uid,source_record_id,date,sales_amount,discount_amount,
    profit_amount,is_active,create_date,write_date,units_sold)
SELECT daily_src,cid,loc,pid,cat,cur,tickets,customers,actor,actor,sku||'-'||business_day,business_day,
       net,gross-net,profit,true,now(),now(),units FROM h_daily d JOIN h_item i USING(k) CROSS JOIN h_config;
INSERT INTO public.sales_time_series(source_dataset_id,company_id,location_id,product_id,category_id,create_uid,
    write_uid,source_record_id,date,sales_amount,units_sold,revenue,price,promotion_indicator,
    seasonal_indicator,is_active,create_date,write_date)
SELECT daily_src,cid,loc,pid,cat,actor,actor,sku||'-'||business_day,business_day,gross,units,net,price,
       gross>net,CASE WHEN (business_day-first_day)%365 IN (30,60,75) THEN 'Festival'
           WHEN extract(isodow FROM business_day) IN (5,6) THEN 'Weekend' ELSE 'Weekday' END,true,now(),now()
FROM h_daily d JOIN h_item i USING(k) CROSS JOIN h_config;
INSERT INTO store_family_daily_sales(source_dataset_id,company_id,location_id,store_id,product_family_id,
    family_name,create_uid,write_uid,source_record_id,date,sales,onpromotion,oil_price,holiday_flag,
    is_active,create_date,write_date)
SELECT family_src,cid,loc,store,family_id,family_name,actor,actor,'HM-FAM-'||family_id||'-'||business_day,
       business_day,sum(net),count(*) FILTER(WHERE gross>net),65+(business_day-first_day)%12*.4,
       (business_day-first_day)%365 IN (30,60,75),true,now(),now()
FROM h_daily JOIN h_item USING(k) CROSS JOIN h_config
GROUP BY family_src,cid,loc,store,family_id,family_name,actor,business_day,first_day;
INSERT INTO commercial_context(source_dataset_id,company_id,product_id,location_id,create_uid,write_uid,
    source_record_id,context_type,campaign_id,context_date,is_active,promotion_flag,is_known_in_advance,
    available_at,create_date,write_date,discount_rate)
SELECT context_src,cid,pid,loc,actor,actor,sku||'-'||business_day,
       CASE WHEN gross-net>=gross*.35 THEN 'clearance' ELSE 'promotion' END,
       'HM-DEAL-'||business_day,business_day,true,true,true,business_day-interval '2 days',
       now(),now(),round(100*(gross-net)/gross,2)
FROM h_daily JOIN h_item USING(k) CROSS JOIN h_config WHERE gross>net;
-- @step Monthly supplier totals
-- The cutover month has receipts on both sides. Recompute its weighted averages.
CREATE TEMP TABLE h_kpi ON COMMIT DROP AS
SELECT po.partner_id vendor, date_trunc('month',po.effective_date)::date period,
       sum(po.amount_total) cost, sum(p.quantity_received) qty,
       avg(po.effective_date::date-po.date_order::date) lead_days,
       avg((po.effective_date<=po.date_planned)::int) on_time
FROM h_config c JOIN purchase_order po ON po.source_dataset_id=c.purchase_src
JOIN purchase_order_stock_picking_rel r ON r.purchase_order_id=po.id
JOIN stock_picking p ON p.id=r.stock_picking_id
WHERE po.effective_date>=date_trunc('month',c.first_day::timestamp)
  AND po.effective_date<date_trunc('month',c.last_day::timestamp)+interval '1 month'
GROUP BY 1,2;
UPDATE supplier_monthly_kpi k SET total_cost=m.cost, total_quantity=m.qty,
    average_lead_time_days=m.lead_days, on_time_delivery_rate=m.on_time
FROM h_kpi m CROSS JOIN h_config c
WHERE k.source_dataset_id=c.purchase_src AND k.supplier_id=m.vendor AND k.period_start=m.period;
INSERT INTO supplier_monthly_kpi(source_dataset_id,company_id,supplier_id,create_uid,write_uid,source_record_id,
    period_start,is_active,create_date,write_date,total_cost,total_quantity,average_lead_time_days,
    on_time_delivery_rate,defect_rate)
SELECT purchase_src,cid,vendor,actor,actor,'HM-KPI-'||vendor||'-'||period,
       period,true,now(),now(),cost,qty,lead_days,on_time,0
FROM h_kpi m CROSS JOIN h_config c WHERE NOT EXISTS (
    SELECT FROM supplier_monthly_kpi k WHERE k.source_dataset_id=c.purchase_src
        AND k.supplier_id=m.vendor AND k.period_start=m.period);

-- @step Snapshot reconciliation
CREATE TEMP TABLE h_levels ON COMMIT DROP AS
SELECT s.k,s.remaining,greatest(3,ceil(s.shipped::numeric/(last_day-first_day+1)*(i.lead+2))) reorder,
       greatest(1,ceil(s.shipped::numeric/(last_day-first_day+1)*2)) safety
FROM h_summary s JOIN h_item i USING(k) CROSS JOIN h_config;
CREATE TEMP TABLE h_running ON COMMIT DROP AS
SELECT b.k,b.event_day,sum(delta) OVER (PARTITION BY k ORDER BY event_day) units
FROM h_balance b;
INSERT INTO inventory_stock_snapshot (source_dataset_id,company_id,product_id,location_id,create_uid,
    write_uid,source_record_id,is_active,backorder_flag,stockout_flag,snapshot_date,create_date,write_date,
    on_hand_quantity,reserved_quantity,available_quantity,incoming_quantity,outgoing_quantity,reorder_point,
    safety_stock,lead_time_days)
WITH calendar AS (
    SELECT l.k,d::date dt,b.delta FROM h_levels l CROSS JOIN h_config c
    CROSS JOIN LATERAL generate_series(c.first_day,c.last_day,'1 day'::interval) AS d
    LEFT JOIN h_balance b ON b.k=l.k AND b.event_day=d::date
), states AS (
    SELECT k,dt,sum(coalesce(delta,0)) OVER(PARTITION BY k ORDER BY dt) units FROM calendar
)
SELECT balance_src,cid,pid,loc,actor,actor,'SNAP-'||sku||'-'||dt,true,false,units=0,
       dt + CASE WHEN dt=last_day THEN time '16:00' ELSE time '21:30' END,
       now(),now(),units,0,units,0,0,reorder,safety,lead
FROM states JOIN h_item USING(k) JOIN h_levels USING(k) CROSS JOIN h_config
WHERE (dt-first_day)%7=6 OR dt=last_day;
INSERT INTO inventory_policy_params(source_dataset_id,company_id,product_id,location_id,review_period_days,
    create_uid,write_uid,source_record_id,policy_version,effective_from,is_active,create_date,write_date,
    service_level,safety_stock,reorder_point,minimum_stock,maximum_stock,overstock_threshold,lead_time_days)
SELECT balance_src,cid,pid,loc,span,actor,actor,'POL-'||sku,'HM-v1',first_day,true,now(),now(),
       .96,safety,reorder,safety,3*reorder+10,4*reorder+15,lead
FROM h_item JOIN h_levels USING(k) CROSS JOIN h_config WHERE NOT earlier;
INSERT INTO stockout_observation(source_dataset_id,company_id,product_id,location_id,create_uid,write_uid,
    source_record_id,observation_source,is_active,stockout_flag,observed_at,create_date,write_date,
    available_quantity,demand_signal)
SELECT balance_src,cid,pid,loc,actor,actor,'OUT-'||sku,'manual',true,true,last_day+time '16:00',
       now(),now(),0,1+k%5 FROM h_levels JOIN h_item USING(k) CROSS JOIN h_config WHERE NOT earlier AND remaining=0;
INSERT INTO supply_risk_profile(source_dataset_id,company_id,product_id,supplier_id,location_id,snapshot_id,
    create_uid,write_uid,source_record_id,risk_profile_date,is_active,create_date,write_date,
    lead_time_days,lead_time_variability,supplier_risk_score,potential_stockout_risk)
SELECT balance_src,cid,pid,vendor,loc,s.id,actor,actor,'RISK-'||sku,last_day,true,now(),now(),
       i.lead,0.33,.125,CASE WHEN l.remaining=0 THEN .95 WHEN l.remaining<l.reorder THEN .65 ELSE .12 END
FROM h_config c JOIN inventory_stock_snapshot s ON s.source_dataset_id=c.balance_src AND s.snapshot_date::date=c.last_day
JOIN h_item i ON i.pid=s.product_id JOIN h_levels l USING(k) WHERE NOT earlier;

-- @step Store context
INSERT INTO weather_context(source_dataset_id,location_id,create_uid,write_uid,source_record_id,weather_condition,
    is_active,is_forecast,weather_date,create_date,write_date,temperature,precipitation,wind_speed)
SELECT context_src,loc,actor,actor,'HM-WEATHER-'||CASE WHEN earlier THEN (first_day+d)::text ELSE d::text END,CASE WHEN d%17=0 THEN 'Rain' ELSE 'Clear' END,
       true,false,(first_day+d)+time '10:00',now(),now(),CASE WHEN earlier THEN 24-9*cos(2*pi()*(extract(doy FROM first_day+d)-15)/365.25)
           ELSE 32-d*.14 END+sin(d)*2,
       CASE WHEN d%17=0 THEN 3 ELSE 0 END,9+d%11
FROM h_config,generate_series(0,last_day-first_day) d;
INSERT INTO sales_forecast_window(source_dataset_id,company_id,location_id,horizon_days,create_uid,write_uid,
    source_record_id,window_type,start_date,end_date,forecast_origin,is_active,create_date,write_date)
SELECT context_src,cid,loc,t,actor,actor,'HM-HORIZON-'||w||'-'||t,w,last_day+1,last_day+t,last_day,
       true,now(),now()
FROM h_config,unnest(ARRAY[7,14,28,56]) t,unnest(ARRAY['demand','revenue','replenishment','inventory','store_sales']) w WHERE NOT earlier;

-- @step Source documentation
INSERT INTO source_field_mapping(dataset_id,create_uid,write_uid,source_column_name,canonical_table,
    canonical_field,source_data_type,canonical_data_type,availability,mapping_version,validation_status,
    transformation_rule,is_required,create_date,write_date)
SELECT f.dataset,actor,actor,split_part(t,':',1),f.dest,split_part(t,':',2),'text',split_part(t,':',3),
       'available','HM-1','passed',
       CASE split_part(t,':',3) WHEN 'id' THEN 'Resolve the HM reference in the master data'
            WHEN 'decimal' THEN 'Normalize quantity or amount in company currency'
            WHEN 'date' THEN 'Convert to the business day' ELSE 'Trim and validate' END,
       true,now(),now()
FROM h_config CROSS JOIN LATERAL (VALUES
    (catalog_src,'products','code:sku:text title:name:text price:unit_price:decimal cost:cost_price:decimal'),
    (customers_src,'customers','buyer:customer_id:id customer:name:text tier:segment:text'),
    (purchase_src,'purchase_orders','po:po_id:id supplier:supplier_id:id placed:order_date:date value:total_amount:decimal'),
    (sales_src,'sales_order_items','ticket:order_id:id sku:product_id:id qty:quantity:decimal pct:discount:decimal net:revenue:decimal returned:returned_quantity:decimal'),
    (stock_src,'inventory_movements','site:location_id:id sku:product_id:id event:movement_type:text qty:quantity:decimal'),
    (daily_src,'sales_daily_aggregates','site:location_id:id date:date:date sku:product_id:id units:units_sold:decimal net:sales_amount:decimal'),
    (family_src,'store_family_daily_sales','branch:store_id:id dept:product_family_id:id net:sales:decimal date:date:date'),
    (balance_src,'inventory_stock','product:product_id:id site:location_id:id remaining:quantity_on_hand:decimal'),
    (context_src,'weather.context','site:location_id:id weather:weather_condition:text degree:temperature:decimal')
) f(dataset,dest,cols) CROSS JOIN LATERAL unnest(string_to_array(cols,' ')) t WHERE NOT earlier;

-- @step Reconcile before allowing a commit
DO $audit$
DECLARE
    expected_net numeric;
    latest int;
BEGIN
    SELECT sum(net) INTO expected_net FROM h_lines;
    IF (SELECT earlier FROM h_config) THEN
        -- The full set of sales representations must still balance.
        expected_net := expected_net + (SELECT sum(amount_total) FROM sale_order o JOIN h_config c
            ON o.source_dataset_id=c.sales_src WHERE o.date_order>=c.last_day+1);
        IF EXISTS (
            SELECT FROM h_summary s JOIN h_item i USING(k) CROSS JOIN h_config c
            LEFT JOIN stock_quant q ON q.product_id=i.pid
                AND q.location_id IN (c.loc,c.vendor_loc,c.customer_loc)
            GROUP BY i.pid,s.remaining
            HAVING s.remaining<>0 OR count(q.id)<>3 OR count(DISTINCT q.location_id)<>3
                OR sum(q.quantity)<>0 OR sum(q.reserved_quantity)<>0
        ) THEN RAISE EXCEPTION 'Invalid balance at the historical cutover'; END IF;
    END IF;
    IF EXISTS (SELECT FROM h_po p LEFT JOIN purchase_order_stock_picking_rel r ON r.purchase_order_id=p.po
               WHERE r.stock_picking_id IS DISTINCT FROM p.picking)
    THEN RAISE EXCEPTION 'Missing receipt link'; END IF;
    IF expected_net IS NULL OR expected_net<=0 OR
        (SELECT count(*) FROM h_running WHERE units<0)>0 OR
        (SELECT count(*) FROM h_returns)<>(SELECT sum(ret) FROM h_lines)
    THEN RAISE EXCEPTION 'Invalid sales, returns or stock balance'; END IF;
    IF EXISTS (
        SELECT 1 FROM h_config c
        WHERE expected_net IS DISTINCT FROM (SELECT sum(amount_total) FROM sale_order WHERE source_dataset_id=c.sales_src)
           OR expected_net IS DISTINCT FROM (SELECT sum(revenue) FROM sale_order_line WHERE source_dataset_id=c.sales_src)
           OR expected_net IS DISTINCT FROM (SELECT sum(sales_amount) FROM sales_daily_aggregate WHERE source_dataset_id=c.daily_src)
           OR expected_net IS DISTINCT FROM (SELECT sum(revenue::numeric) FROM public.sales_time_series WHERE source_dataset_id=c.daily_src)
           OR expected_net IS DISTINCT FROM (SELECT sum(sales::numeric) FROM public.store_family_daily_sales WHERE source_dataset_id=c.family_src)
           OR (SELECT sum(amount_total) FROM purchase_order WHERE source_dataset_id=c.purchase_src)
              IS DISTINCT FROM (SELECT sum(price_subtotal) FROM purchase_order_line WHERE source_dataset_id=c.purchase_src)
    ) THEN RAISE EXCEPTION 'Sales or purchase totals differ'; END IF;
    IF EXISTS (
        SELECT 1 FROM h_summary s JOIN h_item i USING(k) CROSS JOIN h_config c
        LEFT JOIN stock_quant q ON q.location_id=c.loc AND q.product_id=i.pid
        LEFT JOIN inventory_stock_snapshot z ON z.location_id=c.loc AND z.product_id=i.pid
            AND z.snapshot_date::date=c.last_day
        WHERE (NOT c.earlier AND s.remaining IS DISTINCT FROM q.quantity) OR s.remaining IS DISTINCT FROM z.on_hand_quantity
    ) THEN RAISE EXCEPTION 'Stock differs from the snapshot'; END IF;
    SELECT count(*)+(SELECT previous_moves FROM h_config) INTO latest FROM h_moves;
    IF latest<>(SELECT count(*) FROM stock_move CROSS JOIN h_config WHERE source_dataset_id=stock_src)
        OR latest<>(SELECT count(*) FROM stock_move_line CROSS JOIN h_config WHERE source_dataset_id=stock_src)
        OR latest<>(SELECT count(*) FROM stock_valuation_layer v JOIN h_item i ON v.product_id=i.pid)
    THEN RAISE EXCEPTION 'Movement coverage failed'; END IF;
END
$audit$;

