#!/bin/bash
set -u

mkdir -p /logs/verifier

cp /tests/test_feat_002_feature.py /app/tests/test_types/test_feat_002_feature.py

cd /app
export PYTHONPATH=/app/src

feature_status=0
regression_status=0

echo "=== FEATURE TESTS ==="
pytest tests/test_types/test_feat_002_feature.py -v -W error || feature_status=$?

echo "=== REGRESSION TESTS ==="
pytest \
  tests/test_commands.py::test_auto_shorthelp \
  tests/test_commands.py::test_invoked_subcommand \
  tests/test_commands.py::test_aliased_command_canonical_name \
  tests/test_commands.py::test_group_add_command_name \
  tests/test_commands.py::test_unknown_command \
  tests/test_commands.py::test_suggest_possible_commands \
  tests/test_command_decorators.py::test_custom_command_no_parens \
  tests/test_command_decorators.py::test_group_no_parens \
  tests/test_chain.py::test_basic_chaining \
  tests/test_chain.py::test_chaining_help \
  tests/test_chain.py::test_chaining_with_options \
  tests/test_chain.py::test_chaining_with_arguments \
  tests/test_normalization.py::test_command_normalization \
  tests/test_shell_completion.py::test_group \
  tests/test_shell_completion.py::test_nested_group \
  tests/test_shell_completion.py::test_chained \
  tests/test_info_dict.py::test_command \
  tests/test_formatting.py::test_formatting_usage_error_nested \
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
