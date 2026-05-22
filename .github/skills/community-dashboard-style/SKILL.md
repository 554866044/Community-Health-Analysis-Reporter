---
name: community-dashboard-style
description: 'Use when building or revising the Community Health Analysis Reporter frontend dashboard. Preserves the reference HTML information architecture, editorial report feeling, KPI cards, callouts, chart captions, tables, floating navigation, and mobile drawer behavior.'
user-invocable: true
---

# Community Dashboard Style

## Purpose
Use this skill when implementing or refactoring dashboard pages for this project.

The goal is to preserve the visual and structural language of the reference report while keeping the runtime implementation component-based, typed, interactive, and backed by JSON APIs.

## When To Use
Use this skill for:
- report home page redesign
- dashboard section refactors
- KPI and summary card design
- chart-and-table composition
- responsive navigation patterns
- converting static report outputs into reusable frontend sections

Do not use this skill for:
- backend ingestion logic
- database schema design
- AI prompt engineering outside frontend content presentation

## Required Section Order
The default dashboard information architecture is:
1. Hero header
2. KPI cards
3. Summary
4. Data dashboard
5. Content structure analysis
6. Health assessment
7. Cross insights
8. Action strategy
9. Representative or top posts

Do not collapse the product into a generic admin shell. This page should read like a polished analysis report with interactive data modules.

## Visual Direction
- Overall feel: editorial, calm, professional, report-like
- Background: light neutral canvas, not dark mode by default
- Typography: readable, dense, high-information Chinese dashboard layout
- Layout rhythm: strong vertical sections, generous spacing, clean dividers
- Emphasis style: restrained color accents, not saturated enterprise gradients everywhere

## Core UI Patterns
- KPI cards should be compact, high-contrast, and scannable in one row on desktop.
- Summary should use short callouts before long-form analysis text.
- Every major chart should have a short caption that states the key takeaway.
- Dense tables are acceptable when paired with clear labels and good spacing.
- Warning and risk notices should use dedicated visual treatment, not plain paragraphs.
- Action strategy should look executable, not essay-only.

## Interaction Rules
- Keep a persistent section navigation pattern on desktop.
- Provide an accessible mobile drawer or equivalent compact navigation on small screens.
- Charts should support hover reading but must remain understandable without interaction.
- Loading, refreshing, and failed-analysis states must look deliberate and calm.
- Realtime updates should refresh content without disorienting layout jumps.

## Frontend Implementation Guidance
1. Start from the report JSON schema, not from generated HTML.
2. Map each report block to a dedicated section component.
3. Keep chart components native to the app.
4. Keep narrative cards and long-form markdown visually aligned.
5. Reuse tone classes for signal, trend, risk, opportunity, action, and warning states.
6. Preserve mobile readability for tables, cards, and section navigation.

## Design Constraints
- Do not use a generic SaaS admin template.
- Do not replace narrative sections with only charts.
- Do not hide analysis conclusions under tabs when the page is primarily a report.
- Do not embed external iframe charts as the default production rendering path.
- Do not overload the page with too many competing accent colors.

## References
Use the following reference when implementing or reviewing the page style:
- [Reference HTML style guide](./references/html-report-style.md)
