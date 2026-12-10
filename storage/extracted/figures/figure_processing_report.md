# Figure extraction report

- PDF pages scanned: 48
- Captioned figures inventoried: 18
- Vision model: `qwen2.5vl:3b`
- Vision descriptions completed: 18
- Tesseract OCR attempts: 0
- OCR failures: 0
- Figures flagged for manual review: 8

| Figure | Page | Processing | Text comparison | Manual review | Crop |
| --- | ---: | --- | --- | --- | --- |
| 1.5.1 | 8 | described | consistent | yes | [open](crops/figure_1.5.1_page_8.png) |
| 2.2.1 | 12 | described | consistent | no | [open](crops/figure_2.2.1_page_12.png) |
| 2.3.1 | 13 | described | consistent | no | [open](crops/figure_2.3.1_page_13.png) |
| 3.2.1 | 16 | described | consistent | no | [open](crops/figure_3.2.1_page_16.png) |
| 3.3.1 | 17 | described | consistent | no | [open](crops/figure_3.3.1_page_17.png) |
| 3.4.1 | 18 | described | disagreement | yes | [open](crops/figure_3.4.1_page_18.png) |
| 4.1.1 | 21 | described | disagreement | yes | [open](crops/figure_4.1.1_page_21.png) |
| 5.2.1 | 25 | described | disagreement | yes | [open](crops/figure_5.2.1_page_25.png) |
| 5.3.1 | 27 | described | consistent | no | [open](crops/figure_5.3.1_page_27.png) |
| 5.5.1 | 27 | described | disagreement | yes | [open](crops/figure_5.5.1_page_27.png) |
| 6.1.1 | 29 | described | consistent | no | [open](crops/figure_6.1.1_page_29.png) |
| 7.1.1 | 33 | described | consistent | no | [open](crops/figure_7.1.1_page_33.png) |
| 7.1.2 | 34 | described | consistent | no | [open](crops/figure_7.1.2_page_34.png) |
| 7.3.1 | 36 | described | consistent | no | [open](crops/figure_7.3.1_page_36.png) |
| 8.1.1 | 39 | described | consistent | yes | [open](crops/figure_8.1.1_page_39.png) |
| 8.2.1 | 39 | described | consistent | no | [open](crops/figure_8.2.1_page_39.png) |
| 9.1.1 | 43 | described | disagreement | yes | [open](crops/figure_9.1.1_page_43.png) |
| 9.3.1 | 45 | described | disagreement | yes | [open](crops/figure_9.3.1_page_45.png) |

## Processing failures

- Figure 3.4.1 (page 18), text_comparison: disagreement
- Figure 4.1.1 (page 21), text_comparison: disagreement
- Figure 5.2.1 (page 25), text_comparison: disagreement
- Figure 5.5.1 (page 27), text_comparison: disagreement
- Figure 8.1.1 (page 39), description_validation: Numeric-only branch/edge entries were omitted; review the original crop.
- Figure 9.1.1 (page 43), text_comparison: disagreement
- Figure 9.3.1 (page 45), text_comparison: disagreement

## Limitations

- Vector clusters are associated with captions by page geometry; verify each stored crop before relying on its description.
- PDF text-layer extraction is preferred over OCR when figure labels are selectable; Tesseract is attempted only when native text is insufficient.
- Vision descriptions are grounded to the crop and should be manually reviewed when text disagreement, unreadable content, or uncertainty is flagged.
