"""Install disabled-by-default transactional Torob catalog capture.

Revision ID: torob03cap01
Revises: torob02outbox01
"""

import sqlalchemy as sa
from alembic import op

revision = "torob03cap01"
down_revision = "torob02outbox01"
branch_labels = None
depends_on = None

# These functions deliberately never perform external I/O. Capture and product
# edits either commit together or both roll back. All names are schema-qualified.
# The origin is a Karzar-specific invariant; W3B must check it against runtime
# TOROB_PUBLIC_SITE_ORIGIN before enabling dispatch or capture.
SQL_FUNCTIONS = (
    """
    CREATE FUNCTION public.torob_capture_enabled() RETURNS boolean
    LANGUAGE sql VOLATILE SECURITY INVOKER SET search_path = pg_catalog, public
    AS $$
      SELECT COALESCE((SELECT enabled FROM public.torob_capture_control WHERE id = 1), false)
    $$;
    """,
    r"""
    CREATE FUNCTION public.torob_capture_url(pid integer, slug text) RETURNS text
    LANGUAGE plpgsql IMMUTABLE STRICT SECURITY INVOKER SET search_path = pg_catalog, public
    AS $$
    DECLARE
      octets bytea;
      b integer;
      i integer;
      result text := 'https://www.karzartools.com/product/';
    BEGIN
      -- Equivalent to the slug checks in presenter.page_url. PostgreSQL text
      -- cannot contain NUL. The whitespace set matches Python str.strip().
      IF pid <= 0 OR length(slug) > 255
        OR translate(slug, U&'\0009\000A\000B\000C\000D\001C\001D\001E\001F\0020\0085\00A0\1680\2000\2001\2002\2003\2004\2005\2006\2007\2008\2009\200A\2028\2029\202F\205F\3000', '') = ''
        OR slug IN ('.', '..') OR strpos(slug, '/') > 0 OR strpos(slug, chr(92)) > 0
        OR (slug COLLATE "C" ~ '^[0-9]+$' AND slug <> pid::text)
      THEN
        RETURN NULL;
      END IF;
      octets := convert_to(slug, 'UTF8');
      FOR i IN 0..length(octets)-1 LOOP
        b := get_byte(octets, i);
        IF b BETWEEN 65 AND 90 OR b BETWEEN 97 AND 122 OR b BETWEEN 48 AND 57
          OR b IN (45, 46, 95, 126) THEN
          result := result || chr(b);
        ELSE
          result := result || '%' || upper(lpad(to_hex(b), 2, '0'));
        END IF;
      END LOOP;
      IF length(result) > 1500 THEN RETURN NULL; END IF;
      RETURN result;
    END;
    $$;
    """,
    """
    CREATE FUNCTION public.torob_capture_record(pid integer, old_slug text, new_slug text)
    RETURNS void LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public
    AS $$
    DECLARE
      old_url text := public.torob_capture_url(pid, old_slug);
      new_url text := public.torob_capture_url(pid, new_slug);
      stamp timestamptz;
      candidate text;
      invalid_url boolean := (old_slug IS NOT NULL AND old_url IS NULL)
                          OR (new_slug IS NOT NULL AND new_url IS NULL);
    BEGIN
      IF old_slug IS NULL AND new_slug IS NULL THEN RETURN; END IF;
      stamp := clock_timestamp();
      -- No FK: capture evidence survives hard deletion. Store no private
      -- product data, just the identity/version and invalid URL diagnostic.
      INSERT INTO public.torob_product_change AS change
        (product_id, revision, changed_at, invalid_source_url)
      VALUES (pid, 1, stamp, invalid_url)
      ON CONFLICT (product_id) DO UPDATE SET
        revision = change.revision + 1,
        changed_at = greatest(change.changed_at, excluded.changed_at),
        invalid_source_url = excluded.invalid_source_url,
        updated_at = clock_timestamp();

      -- A rename must preserve both identities; equality deduplicates an
      -- unchanged URL. Stable ordering reduces contention in the same product.
      FOR candidate IN
        SELECT DISTINCT url COLLATE "C"
        FROM unnest(ARRAY[old_url, new_url]) AS urls(url)
        WHERE url IS NOT NULL ORDER BY 1
      LOOP
        INSERT INTO public.torob_outbox AS outbox
          (product_id, page_url, revision, status, attempts, next_attempt_at, created_at, updated_at)
        VALUES (pid, candidate, 1, 'pending', 0, clock_timestamp(), clock_timestamp(), clock_timestamp())
        ON CONFLICT ON CONSTRAINT uq_torob_outbox_product_url DO UPDATE SET
          revision = outbox.revision + 1,
          status = 'pending', attempts = 0, next_attempt_at = clock_timestamp(),
          lease_token = NULL, lease_until = NULL, accepted_at = NULL, last_error = NULL,
          updated_at = clock_timestamp();
      END LOOP;
    END;
    $$;
    """,
    """
    CREATE FUNCTION public.torob_capture_product_trigger() RETURNS trigger
    LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public
    AS $$
    DECLARE
      before_slug text;
      after_slug text;
    BEGIN
      -- updated_at alone, deprecated stock_quantity and admin-only attributes
      -- are not presented by the W1 Torob API; avoid notification churn.
      IF TG_OP = 'UPDATE' THEN
        IF ROW(OLD.id, OLD.slug, OLD.sku, OLD.name, OLD.base_price, OLD.original_price,
               OLD.is_available, OLD.is_active, OLD.deleted_at, OLD.category_id,
               OLD.warranty_text, OLD.short_description, OLD.specifications, OLD.created_at)
           IS NOT DISTINCT FROM
           ROW(NEW.id, NEW.slug, NEW.sku, NEW.name, NEW.base_price, NEW.original_price,
               NEW.is_available, NEW.is_active, NEW.deleted_at, NEW.category_id,
               NEW.warranty_text, NEW.short_description, NEW.specifications, NEW.created_at)
        THEN RETURN NULL; END IF;
      END IF;
      IF NOT public.torob_capture_enabled() THEN RETURN NULL; END IF;
      IF TG_OP <> 'INSERT' THEN
        IF OLD.is_active IS TRUE AND OLD.deleted_at IS NULL THEN before_slug := OLD.slug; END IF;
      END IF;
      IF TG_OP <> 'DELETE' THEN
        IF NEW.is_active IS TRUE AND NEW.deleted_at IS NULL THEN after_slug := NEW.slug; END IF;
      END IF;
      IF TG_OP = 'UPDATE' THEN
        IF OLD.id <> NEW.id THEN
          PERFORM public.torob_capture_record(OLD.id, before_slug, NULL);
          PERFORM public.torob_capture_record(NEW.id, NULL, after_slug);
          RETURN NULL;
        END IF;
      END IF;
      IF TG_OP = 'DELETE' THEN
        PERFORM public.torob_capture_record(OLD.id, before_slug, NULL);
      ELSE
        PERFORM public.torob_capture_record(NEW.id, before_slug, after_slug);
      END IF;
      RETURN NULL;
    END;
    $$;
    """,
    """
    CREATE FUNCTION public.torob_capture_image_trigger() RETURNS trigger
    LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public
    AS $$
    DECLARE
      old_pid integer;
      new_pid integer;
      p record;
    BEGIN
      IF TG_OP = 'UPDATE' THEN
        IF ROW(OLD.id, OLD.product_id, OLD.image_url, OLD.image_role, OLD.is_primary, OLD.display_order)
           IS NOT DISTINCT FROM
           ROW(NEW.id, NEW.product_id, NEW.image_url, NEW.image_role, NEW.is_primary, NEW.display_order)
        THEN RETURN NULL; END IF;
      END IF;
      IF NOT public.torob_capture_enabled() THEN RETURN NULL; END IF;
      IF TG_OP <> 'INSERT' THEN old_pid := OLD.product_id; END IF;
      IF TG_OP <> 'DELETE' THEN new_pid := NEW.product_id; END IF;
      FOR p IN
        SELECT id, slug FROM public.products
        WHERE id IN (old_pid, new_pid) AND is_active IS TRUE AND deleted_at IS NULL
        ORDER BY id
      LOOP
        PERFORM public.torob_capture_record(p.id, NULL, p.slug);
      END LOOP;
      RETURN NULL;
    END;
    $$;
    """,
    """
    CREATE FUNCTION public.torob_capture_category_trigger() RETURNS trigger
    LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public
    AS $$
    DECLARE p record;
    BEGIN
      IF OLD.name IS NOT DISTINCT FROM NEW.name OR NOT public.torob_capture_enabled()
      THEN RETURN NULL; END IF;
      FOR p IN
        SELECT id, slug FROM public.products
        WHERE category_id = NEW.id AND is_active IS TRUE AND deleted_at IS NULL
        ORDER BY id
      LOOP
        PERFORM public.torob_capture_record(p.id, NULL, p.slug);
      END LOOP;
      RETURN NULL;
    END;
    $$;
    """,
)


def _timestamps():
    return (
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def upgrade() -> None:
    # Bound DDL lock waits; a busy catalog should postpone rollout, not hang it.
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "torob_capture_control",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
        sa.CheckConstraint("id = 1", name="ck_torob_capture_control_singleton"),
    )
    op.execute("INSERT INTO public.torob_capture_control (id) VALUES (1)")
    op.create_table(
        "torob_product_change",
        sa.Column("product_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("revision", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("invalid_source_url", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
        sa.CheckConstraint("revision > 0", name="ck_torob_product_change_revision"),
    )
    for statement in SQL_FUNCTIONS:
        op.execute(statement)
    op.execute("""
        CREATE TRIGGER torob_capture_product AFTER INSERT OR UPDATE OR DELETE
        ON public.products FOR EACH ROW EXECUTE FUNCTION public.torob_capture_product_trigger()
    """)
    op.execute("""
        CREATE TRIGGER torob_capture_image AFTER INSERT OR UPDATE OR DELETE
        ON public.product_images FOR EACH ROW EXECUTE FUNCTION public.torob_capture_image_trigger()
    """)
    op.execute("""
        CREATE TRIGGER torob_capture_category AFTER UPDATE OF name
        ON public.categories FOR EACH ROW EXECUTE FUNCTION public.torob_capture_category_trigger()
    """)


def downgrade() -> None:
    # Do not destroy captured evidence. Disable only with explicit authorization;
    # if evidence exists this revision must remain installed.
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("LOCK TABLE public.categories, public.products, public.product_images IN ACCESS EXCLUSIVE MODE")
    op.execute("LOCK TABLE public.torob_capture_control, public.torob_product_change IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM public.torob_capture_control WHERE enabled)
             OR EXISTS (SELECT 1 FROM public.torob_product_change) THEN
            RAISE EXCEPTION 'Cannot downgrade Torob capture: enabled or capture history exists';
          END IF;
        END $$;
    """)
    op.execute("DROP TRIGGER torob_capture_category ON public.categories")
    op.execute("DROP TRIGGER torob_capture_image ON public.product_images")
    op.execute("DROP TRIGGER torob_capture_product ON public.products")
    for signature in (
        "torob_capture_category_trigger()", "torob_capture_image_trigger()",
        "torob_capture_product_trigger()", "torob_capture_record(integer, text, text)",
        "torob_capture_url(integer, text)", "torob_capture_enabled()",
    ):
        op.execute("DROP FUNCTION public." + signature)
    op.drop_table("torob_product_change")
    op.drop_table("torob_capture_control")
