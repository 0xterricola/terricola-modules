#!/usr/bin/env bash
# Verify actual independently built portable variants against a verified merged
# manifest. Nested paths follow the exact pinned official action artifact names.
# For a build-only record also emit exact artifact identity and verified bytes.
set -euo pipefail
manifest="${1:?merged manifest JSON}"
dir="${2:?directory containing nested per-variant artifact folders}"
arts="${3:-}"
run="${4:-}"
out="${5:-}"
die() { echo "STOP (variant packages): $*" >&2; exit 1; }
[[ $# == 2 || ( $# == 5 && -n "$arts" && -n "$run" && -n "$out" ) ]] || die "expected manifest, directory [, artifact list JSON, run ID, output]"
python3 scripts/check-release-variants.py --manifest "$manifest"
name="$(jq -er '.name' "$manifest")"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
for variant in darwin-arm64 linux-amd64; do
    artifact="$dir/lgx-$name-$variant"
    f="$artifact/$name-$variant.lgx"
    python3 scripts/check-release-variants.py --artifact-dir "$artifact" --artifact-file "$name-$variant.lgx"
    lgx verify "$f" >/dev/null || die "$name/$variant does not verify"
    sig="$(lgx signature "$f")" || die "$name/$variant signature inspection failed"
    [[ -z "$sig" ]] || die "$name/$variant must be unsigned"
    lgx manifest "$f" --json > "$tmp/$variant.json"
    if [[ -n "$arts" ]]; then
        python3 scripts/check-release-variants.py --manifest "$manifest" \
            --variant "$variant" --single "$tmp/$variant.json" \
            --artifacts "$arts" --run "$run" --package "$f" > "$tmp/$variant.evidence.json"
    else
        python3 scripts/check-release-variants.py --manifest "$manifest" \
            --variant "$variant" --single "$tmp/$variant.json"
    fi
done
if [[ -n "$arts" ]]; then
    jq -S -n --slurpfile mac "$tmp/darwin-arm64.evidence.json" --slurpfile linux "$tmp/linux-amd64.evidence.json" \
      '{"darwin-arm64": $mac[0], "linux-amd64": $linux[0]}' > "$tmp/record.json"
    python3 scripts/check-release-variants.py --manifest "$manifest" --record-json "$(cat "$tmp/record.json")"
    cp "$tmp/record.json" "$out"
fi
