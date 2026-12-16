---
title: Category Registry and Query Engine for AD-Growth v5.0.0-category-blitz
doc_type: architecture
module: category-blitz
topic: registry-and-queries
status: stable
created: 2026-12-17
updated: 2026-12-17
owner: self
source: human+ai
---

# Category Registry and Query Engine

This document outlines the architecture for the `category_registry.py` and `category_queries.py` modules, which provide the 32-brand competitor registry and multi-language query compiler for the `v5.0.0-category-blitz` release.

## 1. Category Registry (`ad_growth/category_registry.py`)

- Contains Momcozy benchmarks and 32 competitor brand definitions.
- Provides structured competitor configurations including markets, threat tiers, stock anchors, and negative filter terms.
- Ensures zero `KeyError` by providing safe SKU anchors.

## 2. Category Query Engine (`ad_growth/category_queries.py`)

- Compiles localized search queries for three battlegrounds across US, UK, DE, and FR markets.
- Implements tri-key routing:
    - `exa_lp_direct`: Direct LP scanning.
    - `exa_editorial_radar`: External content/review radar with domain exclusion.
    - `monid_serp_and_ads`: Paid advertising SERP intelligence with negative term filtering.
- Implements domain authority checks for European localized landings.
