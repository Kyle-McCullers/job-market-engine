# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A standalone, client-side business school preference ranking tool built for Kyle McCullers' academic job market preparation. Uses pairwise comparisons (merge sort algorithm) to generate a personalized ranking of ~60 business schools.

## Running the Tool

No build process — open any `.html` file directly in a browser. No dependencies, no server required.

## File Versions

There are multiple HTML file iterations representing different versions:

- `business_school_ranker.html` — Basic version: ranks all 60 schools in a single continuous flow
- `business_school_ranker_enhanced.html` — Advanced version with pre-filtering by location (US/Europe) and tier (Elite/Top/Strong/Solid), plus region-color-coded cards and multi-tier sequential ranking
- `business_school_ranker_filtered.html` — Intermediate version between the two above
- `*_1.html` files — Earlier backup variants

The enhanced version is the most feature-complete.

## Architecture

Each file is fully self-contained (HTML + CSS + JS in one file). The core pattern across all versions:

**Data layer**: An array of school objects with metadata (name, location, tier, region, rank number). The enhanced version adds `tier` and `region` fields for filtering.

**Algorithm**: Async merge sort — the `merge()` step pauses at each comparison and returns a Promise that resolves when the user clicks a choice button. This drives the entire UI interaction loop.

**State**: Minimal — the enhanced version tracks `filterSelections`, a `completedTiers` Set, and `allRankedSchools[]` for cumulative cross-tier results.

**Flow (enhanced version)**:
1. User selects location + tier filters → `startComparisons()`
2. `mergeSort()` recursively splits and merges, calling `compare()` at each merge step
3. `compare()` renders two school cards and waits for a click
4. After all comparisons, `displayResults()` shows ranking and offers next-tier selection

## School Data

50 US schools (across 4 tiers: Elite top-7, Top 8–20, Strong 21–35, Solid 36–50) + 10 European schools. Tier boundaries and school assignments are hardcoded in the `allSchools` array.
