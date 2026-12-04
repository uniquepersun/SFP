# SFP demo · Wired desktop shortcut button

The submitted walkthrough follows the saved build in `docs/sample_outputs/`. Its original brief appears in `prompt.txt`.

1. Show the brief. The user requests a wired USB shortcut button with one onboard button, one status LED and a hero image. The controller and industrial design are delegated to the agent.
2. Open the architecture and schematic. The NVIDIA planner selects the original Raspberry Pi Pico for native USB. KiCad renders the circuit built from the Pico, button and LED blocks.
3. Open the PCB. The routed carrier passed ERC and DRC with zero errors. Its engineering report records three DRC warnings.
4. Show the enclosure and hero image. The case measures 68.1 × 83.1 × 14.6 mm with zero modeled interference. The planner chose black plastic and a recessed perimeter groove.
5. Open the results overview. The three previews lead to detailed views. Download the run to inspect its editable design files and mechanical exports.
