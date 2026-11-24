# Project documentation

- [README / installation and local launcher](README.md)
- [Approved implementation plan and checkpoints](implementation_plan.md)
- [Mathematics integration audit](docs/model_audit.md)
- [Physical model, mapping and limits](docs/physics_model.md)
- [Experiment protocol, uncertainty and repeatability](docs/experiment_protocol.md)
- [Optional real-data loader and legacy simulator bridge](docs/data_sources.md)
- [Full campaign, Kaggle kit and strict collection](docs/kaggle_campaigns.md)
- [Credential and remote execution safety](docs/credential_safety.md)
- [API / integration contracts](docs/integration_contract.md)
- [Third-party licenses and provenance](THIRD_PARTY_NOTICES.md)

The checkout contains the analytical reference, physical Ghost/Arena engine,
40-map offline catalog, batch runner/persistence/plots, local API and React
replay/results dashboard. Scientific limitations and incomplete extensions are
listed explicitly in the plan checkpoint and physical-model document; estimated
physics is not a calibrated F1 race predictor.

Launch from this repository with `.venv/bin/python scripts/run_lab.py --build`.
Default URL is `http://127.0.0.1:8000`; use `--port 8001` if occupied. This is
separate from the DeepSeek Harness GUI. Runtime results are ignored under `output/`.
