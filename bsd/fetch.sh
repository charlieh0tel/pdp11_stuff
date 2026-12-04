#!/bin/bash
#
# Downloads a bzip2'd 2.11BSD distribution tape from URL and decompresses it
# to OUT unless OUT is already present, and verifies OUT's checksum.
#
# Usage: fetch.sh URL SHA256 OUT

set -o errexit
set -o nounset
set -o pipefail

if [[ "$#" -ne 3 ]]; then
  echo "usage: $0 URL SHA256 OUT" >&2
  exit 2
fi

readonly URL="$1"
readonly SHA256="$2"
readonly OUT="$3"
readonly TMP="${OUT}.tmp"

verify() {
  echo "${SHA256}  $1" | sha256sum --check --quiet
}

main() {
  if [[ -s "${OUT}" ]]; then
    verify "${OUT}"
    exit 0
  fi

  trap 'rm -f "${TMP}"' EXIT

  curl --fail --location --silent --show-error \
    "${URL}" | bunzip2 > "${TMP}"
  verify "${TMP}"
  mv "${TMP}" "${OUT}"
}

main "$@"
