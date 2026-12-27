# Contributing

**A problem.** Open an issue with the command, what `synthlete doctor` prints, and the `settings.yaml` of the clip.

**A change.**

```bash
pip install -e ".[generate,dev]"
pytest -q                               # tests that need the models are skipped without `synthlete setup`
python tools/readme_settings.py         # after changing a setting: writes docs/settings.md
python tools/check_truth.py             # after touching the body or OpenSim: imposed angle against measured angle
```

**A new movement** needs three things: a file in `src/synthlete/motion` that returns the poses and its own checks, default
values in `defaults.py`, and a settings file in `src/synthlete/configs`. Nothing recorded from a person goes in this repository.

The pictures of the documentation are made again with `python tools/readme_pictures.py work_folder`.
