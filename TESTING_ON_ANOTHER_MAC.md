# Testing the installer on another Mac (checklist)

Only one Apple Silicon Mac could be tested during development, so this checklist is the real proof that it works elsewhere.
Please run it on a Mac that has **none or only some** of KiCad, Blender, Java and Homebrew, and send back the results below.

**You need:** an Apple Silicon Mac (M1 or later), an internet connection, about 3 GB free disk space, and 20-30 minutes.

## Steps
1. Get the project (zip or `git clone`), open Terminal in its folder.
2. Run `./install.sh --dry-run`. It should list what would be done and change nothing. Note anything confusing.
3. Run `./install.sh`. Answer the questions. Try the path you expect a normal user to take first.
   - If Homebrew is installed it offers it first; if not, it offers to install Homebrew **or** download from the official sites.
   - It asks where to install KiCad and Blender. `~/Applications` needs no admin password.
   - It offers help adding a free API key (a window asks you to paste it; the key is hidden and never printed).
4. Run `./hw doctor`. All four tools (KiCad 10, Blender 5, Java 25+, Freerouting) should say OK.
5. Run `./hw design "A USB-powered ESP32 desk sensor with a green LED and a button" --auto --gallery quick --out ~/hw-test`
   (about 3-5 minutes; without an API key it says it uses the rule-based mode).
6. Open `~/hw-test/renders/index.html`: you should see 13 finishes with 4 views each.

## Also try (to check the error handling)
- Run `./hw doctor` after temporarily renaming KiCad's folder: it should say KiCad is missing and point to `./hw setup`, with no stack trace.
- Run `./hw design ""`: it should decline politely. Run `./hw design "a 230V mains dimmer"`: it should decline.
- If anything crashes, a window offers an email draft to the maintainer. Choose **Open email draft** once to check that the draft contains no API key, user name or prompt, then send it.

## Please report back
Mac model and macOS version, which tools were already present, which install path you chose, the output of `./hw doctor`,
how long step 5 took, and anything that was confusing, slow or failed (copy the Terminal text).
