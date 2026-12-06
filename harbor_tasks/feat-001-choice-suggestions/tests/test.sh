#!/bin/bash
set -u

mkdir -p /logs/verifier

cp /tests/test_feat_001_feature.py /app/tests/test_types/test_feat_001_feature.py

cd /app
export PYTHONPATH=/app/src

feature_status=0
regression_status=0

echo "=== FEATURE TESTS ==="
pytest tests/test_types/test_feat_001_feature.py -v -W error || feature_status=$?

echo "=== REGRESSION TESTS ==="
pytest \
  tests/test_types/test_Choice.py::test_choice_get_invalid_choice_message \
  tests/test_basic.py::test_choice_option \
  tests/test_basic.py::test_choice_argument \
  tests/test_basic.py::test_choice_argument_enum \
  tests/test_basic.py::test_choice_argument_custom_type \
  tests/test_basic.py::test_choice_argument_none \
  tests/test_basic.py::test_choice_argument_optional_metavar \
  tests/test_normalization.py::test_choice_normalization \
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
