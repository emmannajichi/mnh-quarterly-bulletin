"""This package builds a quarterly maternal and newborn health bulletin from HMIS exports.

A run goes through these modules in this order: cli (the one command), pipeline (ties the steps
together), sources (reads and fingerprints the files), parse (types every cell, by the rules in
schema), labels (asks whether the month labels slipped), checks (finds problems, with the help of
borders and reference), prepare (decides what each problem means for the bulletin), metrics
(computes the figures, with their margins of chance), bulletin (writes the page, in the look that
style sets) and load (fills PostgreSQL for the dashboard).
"""
