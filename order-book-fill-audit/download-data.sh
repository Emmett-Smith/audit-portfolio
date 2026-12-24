#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p data
archive=data/GOOG-sample.zip
curl -fsSL --retry 2 -o "$archive" https://php.lobsterdata.com/info/sample/LOBSTER_SampleFile_GOOG_2012-06-21_1.zip
printf '%s  %s\n' 34ec126261ac19831972f47edd8ab874d52d93b54a9ab623ee4ce89d3f90f5cc "$archive" | shasum -a 256 -c -
unzip -o "$archive" 'GOOG*message_1.csv' 'GOOG*orderbook_1.csv' -d data
