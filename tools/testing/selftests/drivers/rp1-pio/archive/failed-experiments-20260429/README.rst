.. SPDX-License-Identifier: GPL-2.0

RP1 HUB75 archived experiments
==============================

This archive holds historical RP1 HUB75 assembly candidates, tuning notes and
the research log that were useful for timing exploration but are no longer part
of the active selftest manifest.

The selftest root keeps the launch helpers, the promoted, addrsetup, and
frontier candidates covered by ``rp1_hub75_static_audit.py``, and the shared
``state32`` source used by the offline audit.  Everything else in ``asm/`` is
retained as reference material only.

Additional speed probes and loose experiment notes that did not become promoted
candidates should be moved here with their descriptive filenames intact.  The
active selftest manifest should not include one-off timing probes unless they
are promoted into ``rp1_hub75_static_audit.py``.

The active manifest and runner no longer include these failed 2026-04-29 probes:
``datasetup``, ``datasetupnop1``, ``splithead1 clkfast datasetup``,
``addrnop0 preclk0 postcopy1``, ``addrnop0 preclk1 postcopy0``,
``addrnop4 preclk0 postcopy1`` and ``preclk0 clksetnop1``.
