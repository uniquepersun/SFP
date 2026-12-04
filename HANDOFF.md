# SFP maintainer handoff

Start with the [project overview](README.md) and [submission guide](docs/SUBMISSION.md). The ESP32-C3 temperature monitor and Raspberry Pi Pico shortcut carrier each include the architecture decision and editable electronics.

## Rebuild the submission

Run `python3 docs/build_report.py` on a Mac with Chrome, then `python3 docs/make_submission.py`. The second command packages the tracked source, screenshots, drawings, models and report in SFP.zip and checks its size and integrity. The README poster links to the Git LFS copy of the supplied recording. Use Git LFS when updating the MP4.

## Verify a build

Use `./sfp doctor` to check the toolchain. Run `./sfp` and enter one of the briefs in the README. Compare its architecture, schematic, PCB, enclosure and gallery with the corresponding saved run. The original evaluation is archived under `engine/eval/results/`.
