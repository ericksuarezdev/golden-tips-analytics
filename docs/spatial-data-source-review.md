# Spatial data source review

- DFL/Bassek et al. 2025 https://doi.org/10.1038/s41597-025-04505-y : publication explicitly states DFL authorization and CC BY 4.0 for dataset. Seven 2022/23 matches, 207 players, 11137 events, 1002644 coordinate frames. Verify original figshare file manifest, attribution and checksums before staging. Historical development only, not current coverage. No video rights.
- Wyscout/Pappalardo et al. https://doi.org/10.1038/s41597-019-0247-7 and https://doi.org/10.6084/m9.figshare.c.4415000.v5 : candidate CC BY 4.0 event data, verify original dataset license and attribution before import.
- OpenPlay https://github.com/nlbair/openplay : quarantine pending upstream WhoScored rights despite declared CC BY 4.0.
- OpenLigaDB https://openligadb.de/en/license : ODbL commercial use permitted subject to attribution and applicable share-alike. Keep separate.

No dataset imported in this review. Stage separately, validate coordinate orientation, event identity, time and player mappings; do not infer missing tracking metrics or publish raw restricted feeds.
