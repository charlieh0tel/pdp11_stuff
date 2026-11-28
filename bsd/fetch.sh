#!/bin/bash
#
# Downloads a 2.11BSD distribution tape to OUT unless it is already present,
# and verifies its checksum.
#
# Usage: fetch.sh PATCHLEVEL SHA256 OUT

set -o errexit
set -o nounset
set -o pipefail

if [[ "$#" -ne 3 ]]; then
  echo "usage: $0 PATCHLEVEL SHA256 OUT" >&2
  exit 2
fi

readonly URL_BASE="https://www.tuhs.org/Archive/Distributions/UCB/2BSD"
readonly DIR="2.11BSD_patch$1"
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
    "${URL_BASE}/${DIR}/tape0.bz2" | bunzip2 > "${TMP}"
  verify "${TMP}"
  mv "${TMP}" "${OUT}"
}

main "$@"
