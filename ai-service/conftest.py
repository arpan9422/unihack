"""
pytest configuration for the ai-service package.

Ensures the ai-service/ directory is importable when running pytest so
``from app.xxx import yyy`` works from the repository root.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))