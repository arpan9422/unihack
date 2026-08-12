# Golden test fixtures
# ====================
# Owner: P3
# Source: derived from the real 200-item Input vs Delivery ground-truth dataset.
#
# IMPORTANT: Do NOT create files here from synthetic data.
# Each fixture must be hand-traced from actual Unilog labelled data.
#
# Files will be added in Phase 3 once the dataset profiler has run
# and representative cases have been selected.
#
# Naming convention:
#   product_{NNN}_normal.json     — standard extraction case
#   product_{NNN}_missing.json    — attribute missing in input
#   product_{NNN}_placeholder.json — placeholder brand/value
#   product_{NNN}_conflict.json   — conflicting sources
#   product_{NNN}_unit.json       — unit normalization case
