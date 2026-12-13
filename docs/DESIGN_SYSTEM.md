# HospitalScope design system

HospitalScope is an independent research platform for public federal evidence and fictional scenario experiments. The interface draws on printed atlases and analytical publications. Ruled sections, editorial headings and wide tables give priority to the source material and analytical controls.

## Identity and typography

The original mark is three nested planes and a centered observation area. It represents stacked geographic and institutional evidence. Use the outline mark beside the HospitalScope wordmark and as the site favicon. The same geometry works in a single ink. [Original SVG](../public/hospitalscope.svg)

Georgia or the system serif serves page and section headings. The existing self-hosted Inter Variable serves body text, labels and controls. Tables align comparable measurements with tabular numerals. Use normal case for research headings and preserve original source capitalization for reported data. There are no new font downloads.

## Shared tokens

| Purpose                      | Value     |
| ---------------------------- | --------- |
| Text                         | `#29233a` |
| Muted text                   | `#625b6d` |
| Violet action and navigation | `#634590` |
| Keyboard focus               | `#7545ac` |
| Canvas                       | `#f8f6f0` |
| Main surface                 | `#fffdf8` |
| Ruled lines                  | `#dad4cb` |
| Selected surface             | `#ece7f2` |
| Warning text                 | `#794b17` |

Use the shared variables in `src/ui/research.css` for page gutters, max width, main surface, text, emphasis and panel radius. Start section spacing at 16 or 24 pixels and use fine borders for table groups. Prefer an uninterrupted analytical surface for related fields. Keep controls near the result they change. Keep narrow tables legible in named, keyboard-scrollable regions.

## Navigation and data views

A horizontal header groups Overview, Providers, Population, Finance, Simulations, and Research & Methods. The last two use native disclosures. Their links expose the active route. A mobile disclosure expands beneath the same header at 940 pixels and below. Escape closes the active disclosure and restores focus. Page changes focus the primary heading. Existing fragments, legacy bare entry and exact CCN links retain their destinations.

Provider browsing prioritizes the federal directory table, with an evidence strip, report filters and dated profiles. Population gives the atlas the widest column and can place its full geographic list below an expanded map. Census map bins retain the approved cut points and use an ordered violet palette. An outlined selection and a dashed unavailable style distinguish geometry without relying on hue. The directory is a keyboard-accessible alternative.

Finance uses ruled research tables and contextual views. Historical and peer chart symbols, legends and data tables explain observation status in text and shape. Do not connect periods across incompatible evidence. Show exact values in the table even if a chart uses approximate coordinates. Synthetic views keep the fictional evidence label at the top and retain their shape-coded facilities and accessible controls.

Use semantic headings, programmatic labels, status and alert regions, visible keyboard focus, and the user's reduced-motion preference. Verify contrast, narrow layouts and named table or list alternatives when extending data views. Use only approved public evidence or fictional fixtures for screenshots.
