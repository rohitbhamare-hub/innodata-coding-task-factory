#!/bin/bash
set -u

mkdir -p /logs/verifier

cp /tests/test_feat_005_feature.py /app/tests/test_feat_005_feature.py

cd /app
export PYTHONPATH=/app/src

feature_status=0
regression_status=0

echo "=== FEATURE TESTS ==="
pytest tests/test_feat_005_feature.py -v -W error || feature_status=$?

echo "=== REGRESSION TESTS ==="
pytest \
  tests/test_formatting.py::test_basic_functionality \
  tests/test_formatting.py::test_formatting_empty_help_lines \
  tests/test_formatting.py::test_formatting_usage_error_nested \
  tests/test_formatting.py::test_help_formatter_write_text \
  tests/test_formatting.py::test_help_formatter_write_usage \
  tests/test_formatting.py::test_command_write_usage_no_args \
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
