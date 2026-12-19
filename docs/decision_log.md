# Decision log · 2026-12-19 UTC

* Restrict ingestion to five byte-pinned control products. Review indicates
  overlap with existing surveys and insufficient evidence for discovery yield.
  The [feasibility report](../research/feasibility_report.md) prioritizes
  an adjacent-sector experiment. No discovery campaign has approval.
* Use CPython 3.12, uv.lock, a single CPU worker, stdlib sqlite3 and local
  immutable files on this M2. Five runs used about 26 MiB of live storage.
  No evidence supports a GPU purchase, PostgreSQL, distributed orchestration
  or an ORM at this scale. FITS preserves raw data. Small numeric arrays fit
  NPZ without pickle. Revisit PyArrow/Parquet, Polars or Pandas for large
  table scans. Avoid Numba until profiling indicates a bottleneck.
* Use requests with explicit byte, timeout, identity and redirect checks for
  the narrow CAOM and file endpoints. Re-evaluate Astroquery and Lightkurve
  for product diversity. Use NumPy, SciPy, Astropy BLS and Matplotlib for
  reproducible low-dependency descriptions. Reserve TLS, emcee or PyMC for
  controlled comparisons and physical fits. BATMAN is used only in isolated
  injection experiments. A read-only FastAPI view and simple HTML are adequate
  to review development results. Plotly and human curation remain later work.
* A guessed Sector 1 WASP-18 product returned NoSuchKey. Verified the sector
  lists before pinning real files. The ordinary Astropy 8.0.3 HDU verifier
  returned zero on the extensions without DATASUM. Source inspection showed
  the missing data sum was treated as zero. Full-block checks passed, and a
  single-bit data corruption was detected in testing.
* The initial exploratory diagnostic used depth_half, which evaluates a
  half-period model. The installed documentation specifies depth_phased for
  half-phase eclipses. Corrected before the stored control runs and added a
  regression on an isolated box. Do not infer an EB solely from a secondary.
* An editable install disappeared from Python's path when .pth files became
  hidden. A concurrent environment sync also interrupted report generation.
  Use a non-editable wheel, rebuild explicitly and avoid sync during a run.
  BATMAN imported distutils on Python 3.12. Setuptools supplies it.
* Do not change cuts after viewing injections. Two accurate joint peaks
  failed coverage and weaker signals competed with a residual harmonic.
  Keep these failures in the record and test masking separately.
