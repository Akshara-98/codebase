import os
from typing import Dict, List, Tuple
import networkx as nx


def _build_lookup_index(file_records: List[dict]) -> Tuple[Dict[str, dict], Dict[str, dict]]:
    by_path = {f["file_path"]: f for f in file_records}
    by_stem: Dict[str, dict] = {}
    for f in file_records:
        path = f["file_path"]
        stem, _ = os.path.splitext(path)
        by_stem[stem] = f
        if stem.endswith("/__init__"):
            by_stem[stem[: -len("/__init__")]] = f
        if stem.endswith("/index"):
            by_stem[stem[: -len("/index")]] = f
    return by_path, by_stem


def resolve_import_target(source_path: str, imp_module: str, by_path: dict, by_stem: dict) -> Tuple[str, dict]:
    """
    Attempt to resolve an import module name to a local file in the repository.
    Returns (resolution_status, target_file_or_None).
    """
    if not imp_module:
        return "unresolved", None

    source_dir = os.path.dirname(source_path).replace("\\", "/")

    # Python relative imports (e.g. ".models" or "..utils")
    if imp_module.startswith("."):
        stripped = imp_module.lstrip(".")
        dots = len(imp_module) - len(stripped)
        base_dir = source_dir
        for _ in range(max(0, dots - 1)):
            base_dir = os.path.dirname(base_dir)
        if "/" in stripped or "\\" in stripped:
            rel_candidate = os.path.normpath(os.path.join(base_dir, stripped)).replace("\\", "/")
        else:
            rel_candidate = os.path.normpath(os.path.join(base_dir, stripped.replace(".", "/"))).replace("\\", "/")

        for ext in ("", ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"):
            cand = rel_candidate + ext
            if cand in by_path:
                return "resolved", by_path[cand]
            if cand in by_stem:
                return "resolved", by_stem[cand]
        return "unresolved", None

    # Dotted module path (Python, Java) or slash path (JS/Go/C++)
    normalized = imp_module.replace(".", "/").replace("::", "/").lstrip("/")
    candidates = [normalized, imp_module.lstrip("/")]
    for cand in candidates:
        if cand in by_path:
            return "resolved", by_path[cand]
        if cand in by_stem:
            return "resolved", by_stem[cand]
        # Suffix match for Java/Go package imports if unambiguous
        if source_dir:
            joined = f"{source_dir}/{cand}"
            if joined in by_stem:
                return "resolved", by_stem[joined]

    return "external", None


def build_dependency_graph(file_records: List[dict], dependencies: List[dict]) -> dict:
    """Build a directed NetworkX dependency graph and export Cytoscape-ready JSON."""
    G = nx.DiGraph()

    for f in file_records:
        G.add_node(
            f["file_path"],
            id=f["file_path"],
            label=f["file_name"],
            language=f["language"],
            folder=f["folder_path"],
            is_entry_point=bool(f.get("is_entry_point")),
            parse_status=f.get("parse_status", "parsed"),
            line_count=f.get("line_count", 0),
        )

    confirmed_edges = set()
    for dep in dependencies:
        if dep.get("resolution_status") == "resolved" and dep.get("target_path"):
            src = dep["source_path"]
            tgt = dep["target_path"]
            if src != tgt and src in G and tgt in G:
                confirmed_edges.add((src, tgt))
                G.add_edge(src, tgt, dependency_name=dep["dependency_name"])

    # Detect circular dependencies using strongly connected components
    cycles = [sorted(list(scc)) for scc in nx.strongly_connected_components(G) if len(scc) > 1]
    cycle_nodes = {n for comp in cycles for n in comp}

    nodes_out = []
    for node_id, data in G.nodes(data=True):
        in_deg = G.in_degree(node_id)
        out_deg = G.out_degree(node_id)
        nodes_out.append({
            "id": node_id,
            "label": data["label"],
            "language": data["language"],
            "folder": data["folder"],
            "is_entry_point": data["is_entry_point"],
            "parse_status": data["parse_status"],
            "line_count": data["line_count"],
            "in_degree": in_deg,
            "out_degree": out_deg,
            "in_cycle": node_id in cycle_nodes,
            "is_hub": (in_deg + out_deg) >= 3,
        })

    edges_out = [
        {"source": u, "target": v, "label": G.edges[u, v].get("dependency_name", "")}
        for u, v in confirmed_edges
    ]

    return {
        "nodes": nodes_out,
        "edges": edges_out,
        "cycles": cycles,
        "metrics": {
            "node_count": G.number_of_nodes(),
            "edge_count": G.number_of_edges(),
            "cycle_group_count": len(cycles),
            "isolated_files": sum(1 for n in G.nodes() if G.degree(n) == 0),
        },
    }
