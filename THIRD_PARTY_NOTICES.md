# Third-party notices and redistribution boundaries

- **AnalogGym-Opt** — Computing Intelligent Decision Team, copyright 2026, MIT. URL and pinned SHA in docs/upstream_analysis.md. Full license retained in docs/licenses/AnalogGym-Opt-MIT.txt. Baseline is a separate sibling repository, not relicensed as personal work.
- **AnalogGym** — CODA-Team, copyright 2024, BSD-3-Clause. Upstream circuit topologies and testing methodology derive from this project. Full text retained in docs/licenses/AnalogGym-BSD-3-Clause.txt; exact asset commit/hash in AnalogGym-provenance.json. [License](https://github.com/CODA-Team/AnalogGym/blob/main/LICENSE). No separate full clone was needed.
- **SKY130 models** — SkyWater PDK Authors, copyright 2020, Apache-2.0 headers inspected in transistor/corner/library model files. Bundled source release/PDK Git SHA is not supplied by AnalogGym-Opt; this project identifies the model set by the upstream SHA plus SHA-256 of all .spice paths/bytes. Full Apache text in docs/licenses/Apache-2.0.txt. Do not label this as a fully qualified foundry signoff PDK.
- **ngspice 47** — Berkeley/ngspice copyrights and component-specific notices remain in the portable distribution at ../tools/Spice64. That binary distribution is not vendored into this Git repository.
- **CPython 3.12.10**, **pip**, **7-Zip standalone extractor** and Python libraries remain in a sibling tools directory. Their own licenses apply. Downloads and observed hashes are recorded, not claimed as independently authenticated signatures.
- **Historical analog_performance data** — published under an MIT-root repository but derived from original 22/180 nm MATLAB collections. No separate per-source rights clearance was found during this audit. Large archives are deferred, and no historical rows are redistributed or used as SKY130 labels. Missing paired TD/TBM files are documented upstream.

Paper to cite:

```bibtex
@ARTICLE{AnalogGym-Opt,
  author={Li, Jintao and Zhi, Haochang and Long, Yongji and Liu, Weixuan and Zeng, Yanhan and Zhu, Keren and Yu, Shui and Li, Yun},
  journal={IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems},
  title={AnalogGym-Opt: An LLM-Oriented Optimization Infrastructure for Analog Circuit Sizing with GRPO},
  year={2026}, doi={10.1109/TCAD.2026.3733612}
}
```

Also credit CODA-Team's *AnalogGym: An Open and Practical Testing Suite for Analog Circuit Synthesis*. Exact publication metadata has not been independently verified in this first stage.

- **Qwen/Qwen2.5-1.5B-Instruct** — Apache-2.0, fixed Hugging Face revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306`. Optional local inference only; weights remain in sibling tools/models, with their original LICENSE/README and checked manifest. Official ModelScope weight copy at `a3c2dc17129625b1e51caf21ab486d32d1f12982` matched the pinned LFS SHA-256 exactly. No model fine-tuning or weight redistribution in project Git. Model authorship/tool training is not a personal contribution. [Official model](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct), [alternate download guidance](https://github.com/QwenLM/Qwen/blob/main/recipes/inference/hf_modelscope/README.md).
- **Qwen/Qwen2.5-7B-Instruct** — Apache-2.0, fixed revision `a09a35458c702b33eeacc393d103063234e8bc28`. Four safetensors shards and tokenizer/configuration assets verified against the official pinned manifest, including the same-byte ModelScope distribution. Same local-only storage/license/no-training policy as above. [Official model](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct).
- **bitsandbytes0.45.5** — MIT, optional independent-target Windows CUDA runtime for NF4 local inference. The75,430,204-byte official wheel SHA-256 is `ed1c61b91d989d6a33fd05737d6edbf5086d8ebc89235ee632c7a19144085da2`; the installed mirror artifact matched this published PyPI hash. [Official release](https://pypi.org/project/bitsandbytes/0.45.5/). Quantization is deployment configuration, not model training or an original algorithm contribution.

## Workbench and reserved commercial interfaces

- marked18.4.0 (MIT), DOMPurify3.5.1 (dual Apache-2.0/MPL-2.0, Apache option retained), KaTeX0.19.1 (MIT incl fonts): exact local runtime assets and full licenses underdashboard/workbench/vendor; npmSHA512 acquisition records experiments/ui_redesign/vendor_assets.json. No CDN requests.
- Playwright-core1.65.2 (Apache-2.0) is a test-only siblingtools runtime with its LICENSE/NOTICE; no downloadedbrowser distribution in projectGit. ExistingGoogleChrome was used under its own terms.
- Empyrean/ALPS/Aether/pyAether/AetherWings names belong to their respective owners. Only public product references and an independently written refusal interface are included. No commercial executable, licensed API bindings, manuals, license files, example output or commercial PDK is redistributed; partial-demo availability does not grant a platform license.
