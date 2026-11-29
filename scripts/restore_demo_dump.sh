# Run inside the PostgreSQL container. stdin is a verified pg_dump file; stdout is SQL.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cat > "$work/snapshot.dump"
pg_restore --list "$work/snapshot.dump" > "$work/contents"

# The schema already exists, so parent cases must precede case_versions and reviews.
# Keep the rest of the archive order, including the journal sequence value.
awk '
    $4 == "TABLE" && $5 == "DATA" && $6 == "public" && $7 == "cases" { print; next }
    { other[++n] = $0 }
    END { for (i = 1; i <= n; i++) print other[i] }
' "$work/contents" > "$work/ordered"
pg_restore --use-list="$work/ordered" --data-only --no-owner --no-privileges --file=- "$work/snapshot.dump"
