# USB-C temperature monitor

> A wide USB-C board that measures its own PCB temperature, with one status LED

The ESP32-C3 samples an onboard NTC divider. A green LED exposes status and USB-C supplies power. The generated 21-part board passed ERC and DRC with zero errors. KiCad recorded three ERC warnings and six DRC warnings. The 78 × 45.5 × 18.1 mm case had zero modeled interference.

## Estimated cost (estimate, not a quote)

BOM per board (parts only): **$23.10** at 1, **$6.33** at 10, **$3.87** at 100 boards. 6 JLC extended part(s) add a one-time setup fee of $3 each, included above. **2 line(s) could not be priced.**

| Qty | Part | Matched | Unit @1 | Flags |
|---|---|---|---|---|
| 1 | USB-C power (J1) | USB4125-GF-A-0190 C5246813 | $0.9178 | JLC extended part (setup fee) |
| 2 | 5.1k (R1, R2) | 0603WAF5101T5E C23186 | $0.0015 |  |
| 1 | AMS1117-3.3 (U1) | AMS1117-3.3 C6186 | $0.2016 |  |
| 2 | 10uF (C1, C4) | CL21A106KAYNNNE C15850 | $0.0222 |  |
| 1 | 22uF (C2) | CL21A226MAQNNNE C45783 | $0.0928 |  |
| 1 | ESP32-C3-WROOM-02 (U2) | ESP32-C3-WROOM-02-N4 C2934560 | $3.0449 | JLC extended part (setup fee) |
| 5 | 10k (R3, R4, R5...) | RCA0310KJLF C22369937 | $0.0011 | JLC extended part (setup fee) |
| 1 | 100nF (C3) | CC0603KRX7R9BB104 C14663 | $0.0051 |  |
| 1 | 1uF (C5) | CL10A105KB8NNNC C15849 | $0.0087 |  |
| 1 | RESET (SW1) | PTS810SJG250SMTRLFS C221895 | $0.3747 | JLC extended part (setup fee) |
| 1 | BOOT (SW2) | PTS810SJG250SMTRLFS C221895 | $0.3747 | JLC extended part (setup fee) |
| 1 | UART (J2) | 254PZ-1x3P-V C53055673 | $0.0204 | JLC extended part (setup fee); low stock (877) |
| 1 | 10k NTC (TH1) | - | - | no in-stock match found: not priced |
| 1 | 1k (R8) | 0603WAF1001T5E C21190 | $0.0015 |  |
| 1 | green (D1) | - | - | no in-stock match found: not priced |

Enclosure material cost (print time and shipping excluded):

| Option | Plastic | Material cost | Assumption |
|---|---|---|---|
| 3D printed PLA | 6.3 g | $0.13 | $20.0/kg, 1.24 g/cm3, 25% infill |
| 3D printed PETG | 6.5 g | $0.14 | $22.0/kg, 1.27 g/cm3, 25% infill |
| 3D printed resin (SLA) | 22.5 g | $0.79 | $35.0/kg, 1.1 g/cm3 |

Estimate from the cheapest in-stock keyword match; verify part numbers before ordering. Excludes PCB fabrication and assembly labour.
CNC aluminium is not priced.

