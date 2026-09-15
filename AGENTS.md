# SD Rescue development

- The project specification is [docs/spec.md](docs/spec.md). Update it when changing behavior or supported workflows.
- The installable skill entry point is [SKILL.md](SKILL.md). Keep its metadata version and the README version aligned.
- Work within the requested change. Preserve the distinction between a decode check and a verified complete recovery.
- Use synthetic fixtures for development. The regression command is `python -m unittest discover -s tests -v`; the optional FAT16 integration command is documented in the README.
- Report the operating systems and tests actually executed. Keep OS adaptation separate from physical-device and native-platform validation.
