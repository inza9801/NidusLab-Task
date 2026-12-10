# Table extraction report

- PDF pages scanned: 48
- Numbered table captions: 15
- Full-page layout grid candidates (includes false positives): 26
- Caption-linked tables extracted: 15

| Label | Page | Status | Columns | Rows | Preview |
| --- | ---: | --- | ---: | ---: | --- |
| 1.2.1 | 6 | extracted | 6 | 6 | [open](previews/table_1.2.1_page_6.png) |
| 1.3.1 | 7 | extracted | 4 | 5 | [open](previews/table_1.3.1_page_7.png) |
| 2.3.1 | 13 | extracted | 4 | 6 | [open](previews/table_2.3.1_page_13.png) |
| 3.5.1 | 18 | extracted | 4 | 6 | [open](previews/table_3.5.1_page_18.png) |
| 4.4.1 | 22 | extracted | 3 | 7 | [open](previews/table_4.4.1_page_22.png) |
| 5.3.1 | 25 | extracted | 3 | 4 | [open](previews/table_5.3.1_page_25.png) |
| 5.3.2 | 26 | extracted | 3 | 6 | [open](previews/table_5.3.2_page_26.png) |
| 5.5.1 | 28 | extracted | 4 | 4 | [open](previews/table_5.5.1_page_28.png) |
| 6.1.1 | 30 | extracted | 3 | 5 | [open](previews/table_6.1.1_page_30.png) |
| 6.2.1 | 31 | extracted | 3 | 7 | [open](previews/table_6.2.1_page_31.png) |
| 7.2.1 | 35 | extracted | 3 | 6 | [open](previews/table_7.2.1_page_35.png) |
| 7.3.1 | 36 | extracted | 3 | 4 | [open](previews/table_7.3.1_page_36.png) |
| 8.2.1 | 40 | extracted | 3 | 6 | [open](previews/table_8.2.1_page_40.png) |
| 9.3.1 | 46 | extracted | 4 | 6 | [open](previews/table_9.3.1_page_46.png) |
| A.1.1 | 47 | extracted | 5 | 9 | [open](previews/table_A.1.1_page_47.png) |

## Limitations

- Full-page grid detection includes false positives such as callout boxes and diagrams; only grids linked to numbered table captions are accepted.
- Cell boundaries are inferred from text alignment where the PDF does not provide ruled table lines.
- Header rows were assessed against rendered page crops; ambiguous or unreviewed headers are not guessed.
- Some source glyphs are not decoded consistently as text; use the rendered previews to verify those cells.
