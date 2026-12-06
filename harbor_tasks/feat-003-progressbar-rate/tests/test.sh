#!/bin/bash
set -u

mkdir -p /logs/verifier

cp /tests/test_feat_003_feature.py /app/tests/test_feat_003_feature.py

cd /app
export PYTHONPATH=/app/src

feature_status=0
regression_status=0

echo "=== FEATURE TESTS ==="
pytest tests/test_feat_003_feature.py -v -W error || feature_status=$?

echo "=== REGRESSION TESTS ==="
pytest \
  tests/test_termui.py::test_progressbar_format_pos \
  tests/test_termui.py::test_progressbar_format_progress_line \
  tests/test_termui.py::test_progressbar_format_progress_line_with_show_func \
  tests/test_termui.py::test_progressbar_update \
  tests/test_termui.py::test_progressbar_update_with_item_show_func \
  tests/test_termui.py::test_progressbar_lands_on_final_position \
  tests/test_termui.py::test_progressbar_yields_all_items \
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
