# Voice-over script (the demo video uses a synthetic voice; record your own over a screen capture if you prefer)

**Slide 1**
Idea to Hardware Agent. A language model agent that turns a plain language product idea into a checked schematic, a routed circuit board, a three D printable enclosure, and product renders. By Abhay Pratap Singh Tomar and Asmitha M.

**Slide 2**
Building a first hardware prototype takes weeks and needs four separate expert tools. Prompt to three D tools make shapes, not electrically checked products. Our agent covers the whole path, autonomously, or with confirmation checkpoints.

**Slide 3**
The key decision: the language model only chooses blocks from a fixed catalog, as JSON. Deterministic tools do the wiring, placement, routing and CAD, and every stage is checked by a tool: electrical rules for the schematic, design rules for the board, and a solid geometry fit check for the enclosure. Guardrails wrap the model, and a rule based fallback runs if no model is reachable.

**Slide 4**
Here is a real run, without a model key, so the rule based architect is used. One prompt, six stages, no manual steps. It produced a design with zero electrical and design rule errors, and an enclosure that fits the board.

**Slide 5**
The schematic is real KiCad, generated from the design rather than drawn. Every connection is a net that the electrical rules checker verifies.

**Slide 6**
The board is placed by an optimizer that keeps connected parts together, with the antenna and the USB connector at the edges. Freerouting routes it, with a ground pour, and the design rules checker must pass.

**Slide 7**
The enclosure is built from the real board outline, with a USB opening at the actual connector position. When the prompt names no look, the agent renders glass, frosted, aluminium and plastic, in several colours, from every corner, side, top and bottom.

**Slide 8**
Guardrails. Mains voltage, medical and weapons requests are declined before any model call, and empty or oversized prompts are rejected. In this run no model is reachable, so it falls back to the rule based architect, which still declines a request that is not hardware. Model output can only select whitelisted blocks, and every string written into a file is sanitised.

**Slide 9**
We evaluated on a labelled test set of 42 cases: normal, edge, failure, adversarial and paraphrase. The rule based baseline never built an unsafe request, and all 12 distinct designs passed the electrical, design rule and fit checks. It scores only 22 percent on paraphrased prompts, which is the headroom for a language model. The evaluation also found real bugs: an intermittent router crash, thin tracks, and a dense board that failed to route. After fixing them, the sweep of 26 boards is 100 percent design rule clean.

**Slide 10**
What is not done. The language model itself was not evaluated, because no paid key was available. The harness is ready, and a free tier key fills that column. The board has never been fabricated, so passing the checks is not proof that it works, and the catalog covers one ESP32 family. Thank you.
