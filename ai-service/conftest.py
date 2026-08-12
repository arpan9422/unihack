"""
pytest configuration for the ai-service evaluation package.

This conftest.py ensures that `evaluation` is importable when running
pytest from the ai-service/ directory.
"""
import sys
import os

# Add the ai-service/ directory to sys.path so that
# `from evaluation.xxx import yyy` works in tests.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
