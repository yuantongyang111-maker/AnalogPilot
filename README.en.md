# AnalogPilot

AI-assisted analog circuit sizing with **real ngspice verification**, supervised surrogates, constrained optimization, optional local Qwen2.5-7B parsing and cited retrieval.

[中文](README.md) · [Setup](docs/PUBLIC_QUICKSTART.md) · [Evidence and limitations](docs/PUBLIC_RESULTS.md)

![Actual workbench](docs/assets/workbench.png)

The current closed loop supports a SKY130 SMC amplifier and five sizing/bias variables. The original GP35 and constrained BO remain the default; targetwise GP is opt-in for prediction. Every released feasible design requires fresh SPICE evidence. Qwen performs optional structured parsing, with no fine-tuning or invented circuit measurements.

Use Python3.12, install `requirements/demo-py312.txt`, install the checkout editable with `--no-deps --no-build-isolation`, run `python scripts/fetch_upstream.py`, configure your actual `NGSPICE_EXECUTABLE`, then `python -m analogpilot.workbench --port 8765`. Visit http://127.0.0.1:8765. The documented upstream checkout is created beside this repo. Python/ngspice binaries and LLM weights are not included.

Recorded results: targetwise GP reduced mean NRMSE48.57% vsGP256 on50valid new test designs; all6ambiguous designs still passed numeric predictions, so it is not a measurement-validity classifier. A five-seed matched DE study failed the4/5promotion gate; improved prediction did not imply better optimization. One actual browser-driven optimization spent11SPICE calls and passed nominal constraints at0.225971567mW. ALPS remains a disabled reserved interface, with zero commercial executions.

This is a curated source/evidence snapshot, not a full local experiment backup. Original negative results, provenance and licenses are preserved in the source project; selected exact-byte evidence and study summaries are included. See PUBLICATION_NOTES.md for omissions and packaging adaptations. The upstream circuit/PDK baseline is AnalogGym-Opt commit10093e3496ef2c7d06494d91d131b0cc5de6c25b; credit the original authors and AnalogGym. MIT plus third-party notices apply.
