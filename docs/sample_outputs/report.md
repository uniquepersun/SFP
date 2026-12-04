# usb_hid_shortcut_button

A compact wired USB HID desktop shortcut button using a Raspberry Pi Pico carrier, one onboard push button, and one onboard green status LED.

## Blocks
- pico_core 
- user_button {'label': 'USER'}
- status_led {'label': 'green'}

## Checks
- ERC: 0 errors, 0 warnings
- DRC: 0 errors, 3 warnings
- Enclosure: [68.1, 83.1, 14.6] mm, fit interference 0.00 mm3
- Components: 5

## Notes from the architect
- The Raspberry Pi Pico (RP2040) provides native USB data for HID keyboard emulation over micro-USB; no external WiFi/BLE radio is used. Firmware must be written separately to map the USER button press to USB HID keycodes and drive the green status LED.

## Engineering review
- The fit check uses footprint-based component height estimates.
- Placement and routing are automatic: review the PCB before ordering.

## Renders
Open renders/index.html

## Warnings (3)
- isolated_copper: Isolated copper fill
- silk_over_copper: Silkscreen clipped by solder mask
- silk_overlap: Silkscreen clearance
