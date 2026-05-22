# HTML Report Style Guide

This reference distills the design language from the provided community analysis report HTML into reusable frontend rules.

## Information Architecture
The reference page follows a report-first structure:
- title and subtitle
- KPI cards
- summary callout block
- dashboard tables and charts
- deep-dive narrative sections
- action checklist
- footer notes

This should remain the default mental model for the product.

## Visual Language
- White or warm-light background
- Dark neutral text
- Muted borders and table separators
- Soft category colors for tags and KPI surfaces
- Limited but meaningful semantic colors for trend, momentum, signal, risk, opportunity, and action

## Signature Components
### Hero Header
- Large page title
- Small subtitle with report timestamp or data scope
- KPI grid directly below hero content

### KPI Cards
- Four-up layout on desktop, stacked on mobile
- Tinted background surfaces instead of plain white boxes
- One primary number, one compact label, optional sublabel

### Summary Callout
- Light panel background
- Multiple short paragraphs with icons and inline emphasis
- Designed for fast executive reading before the detailed report

### Dashboard Blocks
- Each chart or table needs an explicit heading
- Charts should be wrapped in bordered cards
- Each chart should include a one-line interpretation below the visual
- Tables should remain highly legible and avoid excessive chrome

### Notice Boxes
- Warning box for attention items
- Risk box for urgent negative signals
- Callout panel for neutral or opportunity insights

### Action Section
- Render action items as a checklist-style list
- Each item should have priority or tone labeling
- The list should feel operational and trackable

## Navigation Pattern
- Desktop: floating section navigation
- Mobile: drawer navigation
- Both patterns should support long-form report reading without losing orientation

## Content Presentation Rules
- Put the conclusion close to the visual.
- Keep chart captions explicit and analytical.
- Use markdown or rich text blocks for long-form interpretation.
- Maintain a calm, report-like tone instead of promotional dashboard copy.

## Responsive Rules
- Preserve strong section separation on mobile.
- Collapse KPI cards from 4 columns to 2 and then 1.
- Ensure tables remain readable through spacing, stacking, or controlled overflow.

## What To Preserve
- report readability
- executive-summary feel
- data plus interpretation pairing
- semantic notice styles
- lightweight navigation for long pages

## What To Avoid
- generic analytics template aesthetics
- visually noisy gradients and oversized shadows
- isolated charts without conclusions
- frontend-only recomputation of backend metrics
- a chat-first interaction model for the main dashboard
