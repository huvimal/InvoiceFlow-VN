# Offline OCR results

Engine: Tesseract 5.3.4, rules tesseract-layout-v2. All invoices are synthetic.

## By dataset

| Set | Invoices | Fields correct | Fully correct | All numbers correct |
| --- | ---: | ---: | ---: | ---: |
| Shop invoices, 3 layouts (development) | 12 | 97.9% | 9/12 | 11/12 |
| Freight statements (development) | 12 | 99.6% | 11/12 | 12/12 |
| Shop invoices, 2 other layouts (held out) | 8 | 93.8% | 3/8 | 6/8 |
| Freight service invoices (held out) | 12 | 94.7% | 9/12 | 12/12 |

## When the image gets worse (held-out sets)

| Damage | Fields correct | Invoices with a wrong number | Caught by arithmetic | Missed (silent) | Fixed by the single suggestion |
| --- | ---: | ---: | ---: | ---: | ---: |
| original | 94.4% | 2/20 | 2 | 0 | 0 |
| shadow | 93.0% | 3/20 | 3 | 0 | 0 |
| JPEG quality 20 | 92.8% | 5/20 | 5 | 0 | 0 |
| rotated 4° | 93.2% | 8/20 | 8 | 0 | 1 |
| blur radius 2.5 | 8.6% | 20/20 | 20 | 0 | 0 |
| 700 px wide | 85.0% | 2/20 | 2 | 0 | 0 |
| 500 px wide | 77.6% | 11/20 | 11 | 0 | 0 |
| phone photo (shadow, 2° tilt, 900 px, JPEG 50) | 81.3% | 11/20 | 11 | 0 | 4 |

## Errors on undamaged held-out invoices

- INV-014: subtotal expected `725000`, got `None`; lines[1].description expected `Sổ tay`, got `Số tay`
- INV-015: lines[3].description expected `Sổ tay`, got `Số tay`
- INV-017: lines[1].description expected `Sổ tay`, got `Số tay`
- INV-018: invoice_date expected `2026-10-18`, got `None`; tax expected `0`, got `9`; lines[2].quantity expected `1`, got `None`
- INV-019: lines[2].description expected `Sổ tay`, got `Số tay`
- service-05: lines[0].description expected `Bình Dương - Vũng Tàu, xe 8 tấn`, got `1 Bình Dương - Vũng Tàu, xe 8 tấn`; lines[1].description expected `Long An - Tây Ninh, container 40ft`, got `2 Long An - Tây Ninh, container 40ft`; lines[2].description expected `Đồng Nai - Đà Lạt, xe lạnh`, got `3 Đồng Nai - Đà Lạt, xe lạnh`; lines[3].description expected `Bình Dương - Vũng Tàu, container 40ft`, got `s Bình Dương - Vũng Tàu, container 40ft`; lines[4].description expected `TP.HCM - Cần Thơ, xe 15 tấn`, got `5 TP.HCM - Cần Thơ, xe 15 tấn`
- service-08: lines[0].description expected `Đồng Nai - Đà Lạt, xe 15 tấn`, got `1 Đồng Nai - Đà Lạt, xe 15 tấn`; lines[1].description expected `TP.HCM - Phan Thiết, xe lạnh`, got `2 TP.HCM - Phan Thiết, xe lạnh`; lines[2].description expected `TP.HCM - Phan Thiết, xe 15 tấn`, got `3 TP.HCM - Phan Thiết, xe 15 tấn`; lines[3].description expected `Bình Dương - Vũng Tàu, container 40ft`, got `s Bình Dương - Vũng Tàu, container 40ft`; lines[4].description expected `Bình Dương - Vũng Tàu, xe 15 tấn`, got `5 Bình Dương - Vũng Tàu, xe 15 tấn`; lines[5].description expected `TP.HCM - Phan Thiết, xe lạnh`, got `6 TP.HCM - Phan Thiết, xe lạnh`
- service-11: lines[0].description expected `TP.HCM - Phan Thiết, xe lạnh`, got `1 TP.HCM - Phan Thiết, xe lạnh`; lines[1].description expected `Đồng Nai - Đà Lạt, xe 15 tấn`, got `2 Đồng Nai - Đà Lạt, xe 15 tấn`; lines[2].description expected `Đồng Nai - Đà Lạt, xe lạnh`, got `3 Đồng Nai - Đà Lạt, xe lạnh`; lines[3].description expected `Đồng Nai - Đà Lạt, xe lạnh`, got `4 Đồng Nai - Đà Lạt, xe lạnh`; lines[4].description expected `TP.HCM - Phan Thiết, xe lạnh`, got `5 TP.HCM - Phan Thiết, xe lạnh`
