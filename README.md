# SD Rescue

Recover zero-byte and deleted files from your SD card.

SD Rescue is an agent skill for diagnosing damaged memory-card files, recovering photos whose data remains available, and verifying the recovered results. It focuses on JPEG and camera RAW, with workflows for Windows, WSL, Linux, and macOS.

**Author:** [CatREFuse](https://github.com/CatREFuse) · **Version:** 0.1.0

## Workflow

1. **Overview scan** — List files, sizes, dates, zero-byte entries, and read errors without treating unverified files as healthy.
2. **Detailed scan** — Check file structure and full-image decoding, inspect deleted records, and search disk images for recoverable data.
3. **Choose a backup location** — Use your chosen folder, or the Windows desktop / macOS Downloads default. Copy the results, verify their hashes and dates, and list anything still unresolved.

WSL uses the Windows host's desktop when accessible. Linux uses its configured Downloads folder. Original names and creation dates are preserved when recoverable and supported by the destination filesystem; any limitations remain explicit in the report.

## Install

Place this repository's contents in an `sd-rescue` folder under your agent's skills directory. The entry point is [SKILL.md](SKILL.md).

For Codex with its default configuration:

**macOS / Linux / WSL**

```sh
git clone https://github.com/CatREFuse/sd-rescue.git "$HOME/.codex/skills/sd-rescue"
```

**Windows PowerShell**

```powershell
git clone https://github.com/CatREFuse/sd-rescue.git "$env:USERPROFILE\.codex\skills\sd-rescue"
```

If `CODEX_HOME` is configured, use its `skills` directory. For other agents, use their documented skill installation path. Start a new task after installation. An existing installation should be updated in place instead of cloned over.

Invoke the skill with your actual source and desired destination:

```text
Use $sd-rescue to inspect my SD card, list its files, recover damaged or deleted photos, and verify the results before backing them up.
```

The agent selects the required tools for the case. The included helpers use Python 3.10+; image decoding needs Pillow/rawpy, and strict JPEG checking uses libjpeg-turbo's `djpeg`. Imaging and filesystem recovery use separately installed tools such as GNU ddrescue, TestDisk/PhotoRec, or The Sleuth Kit. Dependencies and platform details are in [tools](references/tools.md) and [platforms](references/platforms.md).

## Included helpers

| Helper | Purpose |
|---|---|
| `scripts/recovery_audit.py` | Inventory exported files, record timestamps and hashes, and run isolated full-pixel decoding |
| `scripts/scan_fragments.py` | Search regular disk images for known byte fragments, with checkpointed coverage and explicit resume |

These helpers process ordinary files and images; they do not acquire physical devices or automatically reconstruct every damaged format. Source-card preservation and format-specific recovery are part of the agent workflow.

## Validation and recovery limits

macOS arm64 has been tested with synthetic JPEG, DNG, multi-frame images, cross-block fragment searches, and an actual deleted-file recovery exercise using TSK on a generated FAT16 image. Windows, WSL, and Linux workflows are documented and the Python helpers are portable, but those operating systems have not yet been tested directly.

Full decoding is one part of verification. A preview, a recognized header, or a successful decode alone does not prove a complete original. MPO files require strict checking of every JPEG frame. Partial recovery and unresolved files are reported separately. Data that has truly been overwritten cannot be reconstructed uniquely from the current bytes alone.

See the [validation record](references/validation.md) for the tested versions and remaining coverage.

## Tests

In a Python virtual environment, install the fixture dependencies and run the tests:

```sh
python -m pip install Pillow rawpy numpy tifffile
python -m unittest discover -s tests -v
```

The separate deleted-photo integration test requires `fls`, `icat`, and `djpeg` on PATH and creates its own synthetic image:

```sh
python tests/exercise_deleted_fat16.py --output test-output
```

Use a new output directory for each run. No real card or user photograph is required. Test dependencies that are unavailable are reported as skipped or missing, not passed.

## Project documents

- [Fixed workflow](references/workflow.md)
- [Recovery methods](references/recovery.md)
- [Tool research](references/tools.md)
- [Development specification](docs/spec.md)

## License

Original project source code and documentation are licensed under [MITNC-1.0](LICENSE). Third-party tools retain their own licenses and are not bundled with this repository.
