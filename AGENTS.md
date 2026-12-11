# RouteFinder development

Use the smallest complete implementation. Preserve public interfaces; avoid new dependencies unless necessary. Never commit credentials or private map data. Test with python -m unittest discover -s tests -v. Keep provider normalization separate from routing. Authorization must be enforced by a trusted caller before private edges are exposed. Do not claim live integration until tested on Alliance Auth.
