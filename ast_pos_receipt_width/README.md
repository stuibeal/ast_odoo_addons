# AST POS Receipt Width — Odoo 19 / OCB

Configure receipt rendering width separately for each POS (`pos.config`).

## Installation

1. Unpack `ast_pos_receipt_width` under `/opt/odoo/custom-addons/`.
2. Restore the original OCB receipt CSS (`.pos-receipt-print { width: 512px; ... }`) if you previously changed it to 576px.
3. Restart Odoo, update Apps list, install **AST POS Receipt Width**.
4. Open the POS configuration and locate **AST Receipt Printer Profile**.
5. Close/reopen the POS browser tab after changing settings; refresh assets if necessary.

## Settings

- **Paper width:** 58 mm / 80 mm.
- **Printer resolution:** 180 / 203 / 300 dpi.
- **Printable width:** actual printable area in mm (not paper width).
- **Override raster width:** 0 = automatic; positive integer = exact raster pixels.
- **Effective raster width:** resulting CSS/canvas width.

Calculation: `round(printable_mm * dpi / 25.4)`.

Initial defaults: 80 mm, 180 dpi, 72 mm printable, **512 px override** to preserve Odoo behavior.

Examples:
- Epson TM-m30III on 80 mm: paper 80, DPI 203, override **576** (precise).
- Common 58 mm printer at 203 dpi: paper 58, DPI 203, printable width **48 mm**, override **384** (or 0 for calculated ~384).

## Important

- Changing DPI does not alter the physical printer's DPI; it changes the calculated raster width.
- The 58 mm / 80 mm setting does not physically change printer paper mode or reflow every custom receipt component; check QR and long-text layouts on 58 mm.
- Printer capabilities differ. Verify supported maximum raster width with the hardware manual.
- CSS is applied to the temporary print receipt. This module does not change receipt preview or emailed receipt images.
- This version assumes Odoo 19 POS registers the `pos` service and loads `pos.config` using `_load_pos_data_fields`. Test on a staging POS before production.
