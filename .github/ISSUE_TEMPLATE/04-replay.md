---
name: Reproduction report
about: Document an independent replay of a published control or processing checkpoint
title: "Replay of "
labels: reproducibility
---

<!-- Use documented controls only. Omit machine names, local paths, raw logs,
private case histories, credentials and attachments containing observations. -->

### Reference

Link to the original report or protocol and identify the release or Git commit.
For a TESS control, include the TIC and sectors.

### Environment and inputs

List the platform, Python version, lockfile revision, product checksums and
random seed where relevant. State which optional supplements were present.

### Replay steps

Include the commands and any deviations from the documented procedure.

### Comparison

Which outputs agreed? Include units, the comparison tolerance, mismatches
and skipped checks. Distinguish a byte-identical replay from a scientific
result that agrees within the expected uncertainty.
