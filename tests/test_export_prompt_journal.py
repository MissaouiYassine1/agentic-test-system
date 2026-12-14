"""Test for the prompt journal export script."""

import json
import os
import tempfile

import pytest


def _read_journal(path: str) -> list[dict]:
    """Read a JSONL file and return list of dicts."""
    entries = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries


def test_export_keeps_required_fields():
    """Test that export keeps only the specified fields."""
    from aitest.eval.export_prompt_journal import main

    # Create a temporary input file
    tmp_input = tempfile.mktemp(suffix=".jsonl")
    with open(tmp_input, "w", encoding="utf-8") as f:
        # Write two sample entries
        f.write(json.dumps({
            "timestamp": "2024-01-01T00:00:00",
            "technique": "sql_injection",
            "mode": "react",
            "system": "You are a security tester...",
            "prompt": "Inject via...",
            "response": {"attack": "SQL injection"},
            "valid_first_try": True,
            "extra_field": "should be dropped",
        }, ensure_ascii=False) + "\n")
        f.write(json.dumps({
            "timestamp": "2024-01-01T00:00:01",
            "technique": "broken_access_control",
            "mode": "linear",
            "system": "You are a security tester...",
            "prompt": "Test access...",
            "response": {"access": "denied"},
            "valid_first_try": False,
            "another_extra": 123,
        }, ensure_ascii=False) + "\n")

    # Create a temporary output file
    tmp_output = tempfile.mktemp(suffix=".jsonl")

    try:
        # Temporarily patch the module's paths
        import aitest.eval.export_prompt_journal as mod
        orig_input = mod.INPUT_FILE
        orig_output = mod.OUTPUT_FILE
        mod.INPUT_FILE = tmp_input
        mod.OUTPUT_FILE = tmp_output

        try:
            main()
        finally:
            mod.INPUT_FILE = orig_input
            mod.OUTPUT_FILE = orig_output

        # Read and verify the output
        entries = _read_journal(tmp_output)
        assert len(entries) == 2, f"Expected 2 entries, got {len(entries)}"

        for entry in entries:
            # All kept fields must be present
            for field in ["timestamp", "technique", "mode", "system", "prompt", "response", "valid_first_try"]:
                assert field in entry, f"Missing field: {field}"

            # Extra fields must NOT be present
            assert "extra_field" not in entry
            assert "another_extra" not in entry

        # Count valid_first_try
        valid = sum(1 for e in entries if e.get("valid_first_try"))
        assert valid == 1, f"Expected 1 valid_first_try, got {valid}"

    finally:
        for f in [tmp_input, tmp_output]:
            if os.path.exists(f):
                os.unlink(f)


def test_export_missing_input():
    """Test that export handles missing input gracefully."""
    from aitest.eval.export_prompt_journal import main

    import aitest.eval.export_prompt_journal as mod
    orig_input = mod.INPUT_FILE

    try:
        mod.INPUT_FILE = "nonexistent_file.jsonl"
        try:
            main()
            assert False, "Expected SystemExit or exception"
        except (SystemExit, FileNotFoundError):
            pass  # Expected
    finally:
        mod.INPUT_FILE = orig_input