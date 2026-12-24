#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p data
archive=data/CMAPSSData.zip
curl -fsSL --retry 2 -o "$archive" https://data.nasa.gov/docs/legacy/CMAPSSData.zip
printf '%s  %s\n' 74bef434a34db25c7bf72e668ea4cd52afe5f2cf8e44367c55a82bfd91a5a34f "$archive" | shasum -a 256 -c -
