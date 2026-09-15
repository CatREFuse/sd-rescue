# SD Rescue specification

## Purpose

Help an agent recover damaged, zero-byte, truncated, or deleted-but-not-overwritten files from memory cards and disk images, with JPEG and camera RAW as the primary formats.

## User workflow

1. Produce an overview file list using directory metadata, with explicit zero-byte and read-error states.
2. Perform detailed integrity checks and evidence-based recovery analysis, recording scan coverage and unfinished candidates.
3. Resolve the final backup location, copy the results, verify the copies, and deliver an unresolved-file table.

An explicitly provided destination persists across stages. Defaults are the actual Windows desktop, macOS Downloads, the accessible Windows host desktop for WSL, and XDG Downloads or `~/Downloads` for Linux. Scan images and intermediate evidence use a healthy, persistent work location while the final destination is being decided.

## Components

- `SKILL.md`: agent entry point, workflow, preservation requirements, and acceptance criteria.
- `references/`: platform, tooling, recovery, verification, and case-specific guidance.
- `scripts/recovery_audit.py`: inventory and isolated decoder checks of exported regular files. A `decode_pass` is not a final whole-file recovery verdict.
- `scripts/scan_fragments.py`: read-only exact-byte searches of regular disk images, with atomic checkpoints, boundary overlap, explicit resume, and input identity checks.
- `tests/`: synthetic regression fixtures and a separate TSK FAT16 deletion-recovery exercise.

## Evidence and outputs

Preserve original names and filesystem creation/modification dates when recoverable and representable. Store unavailable values and preservation limitations explicitly. Record candidate segment provenance, output hashes, decoder results, expected dimensions, warnings, and missing ranges. Partial, unsupported, and unverified results remain distinct from complete recovery.

The source card is not repaired in place. Physical imaging and filesystem recovery use external tools; the included scripts accept ordinary files only. A stable source image and its read-error map precede repeated analysis of unstable media.

## Validation

The regression suite contains nine tests. The optional integration exercise uses real TSK extraction from a generated FAT16 image and verifies the restored JPEG against its known original bytes. Platform execution and tested library versions are recorded in [references/validation.md](../references/validation.md).

Known limitations include manual strict per-frame MPO validation, format-specific RAW support, destination filesystem timestamp constraints, and no guarantee of recovery after actual overwriting. Windows, WSL, and Linux have not yet received native execution validation.

## Publication metadata

The initial version is 0.1.0, authored under the CatREFuse account, with the canonical repository at https://github.com/CatREFuse/sd-rescue. No project license has been selected. Third-party dependencies remain separately licensed and distributed.
