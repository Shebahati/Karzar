#!/usr/bin/env bash
set -euo pipefail
POST=$(docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc "SELECT version_num FROM alembic_version;")
echo "ALEMBIC_VERSION=$POST"
test "$POST" = "j0k1l2m3n4o5"

ACQ=$(docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc \
  "SELECT count(*) FROM information_schema.columns WHERE table_name='orders' AND column_name LIKE 'acquisition_%';")
echo "ACQUISITION_COLUMNS=$ACQ"
test "$ACQ" = "8"

IDX=$(docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc \
  "SELECT count(*) FROM pg_indexes WHERE indexname='ix_orders_acquisition_source';")
echo "IX_ACQUISITION=$IDX"
test "$IDX" = "1"

docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc \
  "SELECT count(*) FROM information_schema.tables WHERE table_name IN ('hero_design_revisions','hero_design_published','brand_price_operations');" | \
  while read -r n; do echo "HERO_BRAND_TABLES=$n"; test "$n" -ge 3; done

echo "orders=$(docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc 'SELECT count(*) FROM orders')"
echo "max_order=$(docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc 'SELECT max(id) FROM orders')"
echo "paid_orders=$(docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc "SELECT count(*) FROM orders WHERE payment_status='paid'")"
echo "recon_orders=$(docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc "SELECT count(*) FROM orders WHERE payment_status='reconciliation_required'")"

docker exec lathe_postgres psql -U karzar_staging -d karzar_staging -tAc \
  "SELECT count(*) FROM pg_locks l JOIN pg_stat_activity a ON l.pid=a.pid WHERE a.datname='karzar_staging' AND l.mode LIKE '%Exclusive%';" | \
  while read -r n; do echo "EXCLUSIVE_LOCKS=$n"; done

echo "PHASE5_VERIFY_OK=1"
