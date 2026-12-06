#!/bin/bash
set -u

mkdir -p /logs/verifier

cp /tests/test_feat_004_feature.py /app/tests/test_feat_004_feature.py

cd /app
export PYTHONPATH=/app/src

feature_status=0
regression_status=0

echo "=== FEATURE TESTS ==="
pytest tests/test_feat_004_feature.py -v -W error || feature_status=$?

echo "=== REGRESSION TESTS ==="
pytest \
  tests/test_basic.py::test_datetime_argument_optional_metavar \
  tests/test_basic.py::test_datetime_option_default \
  tests/test_basic.py::test_datetime_option_custom \
  tests/test_info_dict.py::test_parameter \
  tests/test_imports.py::test_light_imports \
  -v -W error || regression_status=$?

echo "FEATURE_STATUS=${feature_status}"
echo "REGRESSION_STATUS=${regression_status}"

if [ "$feature_status" -eq 0 ] && [ "$regression_status" -eq 0 ]; then
    echo 1 > /logs/verifier/reward.txt
    exit 0
else
    echo 0 > /logs/verifier/reward.txt
    exit 1
fi
