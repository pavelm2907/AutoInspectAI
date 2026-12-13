-- Seed from the supplied historical export; run by PostgreSQL only on first init.
\copy public.repair_labor_prices (provider, source_url, category, operation_name, price_kind, price_min, price_max, source_price, unit_note, checked_on, city, currency) FROM '/seed/repair_labor_prices.csv' WITH (FORMAT csv, HEADER true, NULL 'NULL', ENCODING 'UTF8')
