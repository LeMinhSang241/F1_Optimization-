# Remote execution and credentials

The local lab has no endpoint for receiving Kaggle tokens, usernames/passwords
or arbitrary private credential file paths. Never put API keys in setup JSON,
campaign specifications, notebooks, source control, screenshots or result logs.

If a key was pasted into a chat, revoke it in the provider account and generate
a replacement. Configure the replacement using the provider's supported private
credential/environment mechanism outside this repository; do not post it back
into chat. The application does not store or repeat previously exposed secrets.

Campaign preparation produces a data/source/notebook kit, **not a remote job**.
A download or a successful local smoke does not mean any Kaggle kernel is running.
Review the validated case/evaluation/car-step/wall-time budget, account quota and
provider terms before launching any remote workload. Use CPU for the current
NumPy/Python dynamics; allocating a GPU does not accelerate this implementation.

Shards split a declared experiment into deterministic non-overlapping work. They
are not account rotation, a way to bypass weekly/session limits, or permission to
run forever. Use only accounts and compute resources you are authorized to use.
Do not automatically switch to another account when a quota is reached.

Remote collection must verify campaign, source, plan and case fingerprints and
retain unsuccessful/missing trials. A zip/JSON file containing success flags is
not proof of authenticity; only import output produced by your trusted runs.
Bundle export uses an allowlist and excludes .git, .venv, runtime output,
node_modules, local environment files and account credentials. This is an audited
file allowlist, not a universal secret detector: source code and user-entered study
text must be reviewed before export. Remove any secret from an allowed source
file before preparing a kit; a checksum does not make private content safe to share.
