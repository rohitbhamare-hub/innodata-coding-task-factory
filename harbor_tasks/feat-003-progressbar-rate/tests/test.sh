#!/bin/bash
set -e

cp /tests/test_feat_003_feature.py /app/tests/test_feat_003_feature.py

cd /app
export PYTHONPATH=/app/src

if pytest tests/test_feat_003_feature.py -v -W error; then
    echo 1 > /logs/verifier/reward.txt
else
    echo 0 > /logs/verifier/reward.txt
fi