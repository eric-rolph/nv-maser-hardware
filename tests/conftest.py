"""The pytest gate of this repository.

``hwcheck.pytest_plugin`` turns every hwcheck case into one test and marks
the cases listed in ``tests/known_defects.yaml`` as strict expected failures.
See docs/VERIFICATION.md. ``pytester`` is used by the self-tests of that
plugin in ``tests/harness``.
"""

pytest_plugins = ["hwcheck.pytest_plugin", "pytester"]
