# SFP · Project submission

Describe a device and SFP builds a design you can inspect. The agent chooses a controller, circuit blocks, board proportions and enclosure finish. KiCad generates the schematic and routed PCB, CadQuery fits the enclosure around the board, and Blender renders the assembly.

[![Watch the SFP project demo — black aluminium temperature monitor](./screenshots/hero.jpg)](https://media.githubusercontent.com/media/uniquepersun/SFP/main/AI%20Project%20Demo%20Video.mp4)

[Watch the project demo](https://media.githubusercontent.com/media/uniquepersun/SFP/main/AI%20Project%20Demo%20Video.mp4) · [GitHub repository](https://github.com/uniquepersun/SFP) · [Project report](./report.pdf)

## Explore two completed builds

| Brief | What the agent built | Design files |
|---|---|---|
| A wide USB-C board that measures its own PCB temperature, with one status LED | A 21-part ESP32-C3 board with an NTC divider and green indicator in a black aluminium enclosure. KiCad recorded zero ERC and DRC errors. The fit check measured zero solid interference. | [Schematic](./temperature_board/pcb_temperature_wide_usbc_board.kicad_sch) · [PCB](./temperature_board/pcb_temperature_wide_usbc_board.kicad_pcb) · [3D board](./temperature_board/board.glb) · [STEP and STL](./temperature_board/) |
| A wired desktop shortcut button | A Raspberry Pi Pico carrier with native USB, a button and a status LED. The model chose black plastic and a recessed lid groove. | [Editable design and renders](./sample_outputs/) · [Build report](./sample_outputs/report.md) |

![Temperature-board schematic](./temperature_board/pcb_temperature_wide_usbc_board.svg)

## The temperature board in SFP

**Isometric enclosure**

![Isometric enclosure](./screenshots/iso.jpg)

**Interactive 3D board**

![Interactive 3D board](./screenshots/board.jpg)

**Parts and quantity pricing**

![Parts and quantity pricing](./screenshots/cost.jpg)

**Front connector opening**

![Front connector opening](./screenshots/front.jpg)

**Live build transcript**

![Live build transcript](./screenshots/terminal.jpg)

**Product render gallery**

![Product render gallery](./screenshots/gallery.jpg)

## Run the project

The source, installer and evaluation results are included. From the extracted project folder, run `./install.sh` and then `./sfp`. Open [the setup guide](../TESTING_ON_ANOTHER_MAC.md) for the tool checks.
