# RouteFinder development

Use the smallest complete implementation. Preserve public interfaces; avoid new dependencies unless necessary. Never commit credentials or private map data. Test with python -m unittest discover -s tests -v. Keep provider normalization separate from routing. Authorization must be enforced by a trusted caller before private edges are exposed. Do not claim live integration until tested on Alliance Auth.

2026-12-14: Wanderer owns connection expiry. Never infer wormhole spawn time from map insertion time or impose a local age cutoff. Preserve map authorization, status and ship-size checks, explicit provider expiry, and live-map removal. Regression: the two home exits at 12.20 and 12.75 hours were incorrectly filtered by the old 12-hour cutoff.
