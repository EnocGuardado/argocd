#!/bin/sh
# Save one Raft snapshot, check it, and delete the oldest ones.
# Snapshots stay encrypted: reading one takes the unseal shares.
set -eu

partial="$SNAPSHOT_DIR/.partial"
name="openbao-$(date -u +%Y%m%dT%H%M%SZ).snap"

BAO_TOKEN=$(bao write -field=token auth/kubernetes/login role=snapshot jwt=@"$TOKEN_FILE")
export BAO_TOKEN
bao operator raft snapshot save "$partial"

# The archive contains checksums of its own files.
check=$(mktemp -d)
tar -xzf "$partial" -C "$check"
(cd "$check" && sha256sum -c SHA256SUMS)
rm -rf "$check"

# Only a complete and checked snapshot gets its final name.
mv "$partial" "$SNAPSHOT_DIR/$name"

# Names sort by date. This runs last, so a failed snapshot never deletes an old one.
find "$SNAPSHOT_DIR" -name 'openbao-*.snap' | sort -r | tail -n "+$((KEEP + 1))" | while read -r old; do
  rm "$old"
  echo "Deleted $(basename "$old")"
done

echo "Saved $name, $(wc -c < "$SNAPSHOT_DIR/$name") bytes"
