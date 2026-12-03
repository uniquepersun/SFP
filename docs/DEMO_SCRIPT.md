# Demo script (about 4 minutes)

1. **Open:** `./sfp` (the browser opens on "What shall we build?").
2. **Vague start:** type `hi`. SFP asks three questions with tappable answers: pick or type. Mention that it asks first, then builds.
3. **Watch it build:** seven stages light up on the right. Point at: architecture sentence in the chat, schematic tab, PCB tab, **3D board** (rotate it), the enclosure, the cost tab, and the **Renders** tab filling in one by one (filter by glass / frosted / aluminium / plastic, click one for the lightbox).
4. **Safety:** in a new run type `a 230V mains dimmer`: it declines with a reason. Say it never builds unsafe designs and the model cannot touch files or commands.
5. **Terminal:** in another window `./sfp design`, to show the verbose progress bars, then answer "Open the results?" with yes: the same results open in the web app.
6. **Numbers:** README "Results" table: 93% pass, 0% unsafe builds, 26 of 26 boards clean.
