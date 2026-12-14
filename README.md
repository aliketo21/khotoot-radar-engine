# khotoot-radar-engine — PUBLIC

Open-source collection, processing and analysis engine of **KHOTOOT // RADAR**, the open-source intelligence and data platform of the Khotoot institution.
محرّك رادار خطوط المفتوح المصدر: جمع البيانات المفتوحة ومعالجتها وتحليلها.

Coverage: political, security, military, economic, geopolitical, environmental, technological, humanitarian, social and media developments. Iraq is the priority, not a limit. Security and military work is strategic, historical and journalistic analysis only.

## Principles
- **Zero additional cost:** runs only on free GitHub Actions standard runners and free, documented data sources.
- **No secrets here:** this repository holds no credentials. Sources that need a key are collected in the private core repository.
- **Provenance & reproducibility:** every output records source, retrieval time, licence, collector version and checksum.
- **Operational independence:** pipelines run in GitHub Actions, not inside any AI session.

## Layout
```
collectors/          one module per source (public, redistributable sources only)
pipelines/           clean → validate → tag → package
analysis/            reusable analytical code
schemas/             source-registry.schema.json (canonical)
tools/               validate_registry.py
tests/
docs/
workflow-templates/  INACTIVE templates; no workflow runs automatically yet
```

## Licence
Code: MIT (see `LICENSE`). Data collected by this engine keeps its source licence; see each source's registry entry.
