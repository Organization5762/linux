.. SPDX-License-Identifier: GPL-2.0

RP1 HUB75 archived experiments, 2026-04-30
==========================================

This archive preserves the detailed HUB75 tuning chronology that used to live
in the active selftest root.  The active ``HUB75_TUNING.md`` file is now a
short current-state snapshot so the selftest directory stays focused on the
promoted candidates, tools and runnable manifests.

Use ``rp1-hub75-tuning.md`` when historical bench context or failed branch
details are needed.  New active guidance should go in the snapshot first, with
long-form experiment logs archived here after the result is understood.

The active manifest no longer includes the ``addrprime`` and
``addrprime+rgbsetup1`` row-boundary variants.  They were measured as negatives
against the plain ``rowpad1+addrsetup12`` speed frontier and are retained here
only as reference payloads.

The offline static audit treats those demoted payloads as archived candidates:
they must remain here, and they must not reappear in the active selftest
``TEST_FILES`` list, runner cases or measurement-suite profiles.

``rp1-hub75-branch-synthesis.md``, ``rp1-hub75-current-synthesis.md``,
``rp1-hub75-external-synthesis.md``, ``rp1-hub75-research-round7.md`` and
``rp1-hub75-research-round8.md`` are the archived loose top-level research
notes from the same consolidation line.  The active guidance remains
``../../HUB75_TUNING.md``.

``rp1-hub75-reconstructed-log.md`` is the stale root-level reconstruction of
the early 2026-04-30 experiment notes.  It is preserved here so the repository
root stays clear while the shorter active snapshot remains the tuning
entrypoint.

``rp1-hub75-root-note-20260430.md`` is the later lightweight root note from the
same tuning pass.  Its active guidance has been folded into
``../../HUB75_TUNING.md``; the archived copy is retained only for provenance.

``rp1-hub75-root-tuning-snapshot.md`` is the stale root-level long-form tuning
snapshot that still pointed at the 2026-04-29 archive.  The current active
entrypoint remains ``../../HUB75_TUNING.md``.

``rp1-hub75-root-background-delta-20260430.md`` is the last loose repo-root
background note.  It is archived here so the repository root stays clear; new
active tuning decisions should continue to land in ``../../HUB75_TUNING.md``.
