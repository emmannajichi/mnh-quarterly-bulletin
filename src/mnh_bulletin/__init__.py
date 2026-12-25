"""This package builds a quarterly maternal and newborn health bulletin from HMIS exports.

The order of the modules is the order of a run: sources (read, fingerprint),
parse (type every cell), checks (find problems), prepare (decide what each
problem means for the bulletin), metrics (compute, with intervals), pipeline
(tie them together), load (PostgreSQL) and cli (one command).
"""

__version__ = "0.1.0"
