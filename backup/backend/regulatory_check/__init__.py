"""Regulatory check: PDF requirements, ATLAS JSON-LD and system matching.

The package turns an uploaded regulatory document into:

* ``regulatory.jsonld`` — the ATLAS requirement schema, the page source,
* ``canonical.json`` plus ``lineage.nt``/``lineage.jsonld`` — only the rules
  whose target system, table and column are fully known,
* ``comparison.json`` — the last matching result against the system metadata.

See :mod:`modules.regulatory_check.service` for the run pipeline.
"""

__all__: list[str] = []
