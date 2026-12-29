from typing import List


def generate_reading_order(file_records: List[dict], graph_data: dict) -> List[dict]:
    """
    Generate an intelligent reading order based on entry points, dependency centrality,
    and conventional architectural roles.
    """
    node_map = {n["id"]: n for n in graph_data.get("nodes", [])}

    scored = []
    for f in file_records:
        path = f["file_path"]
        lower = path.lower()
        name_lower = f["file_name"].lower()
        node = node_map.get(path, {})
        in_deg = node.get("in_degree", 0)
        out_deg = node.get("out_degree", 0)

        score = 10
        reasons = []

        if f.get("is_entry_point"):
            score += 50
            reasons.append("Detected application entry point")
        if name_lower in ("readme.md", "readme.rst"):
            score += 45
            reasons.append("Project documentation overview")
        if any(k in name_lower for k in ("config", "settings")):
            score += 30
            reasons.append("Configuration module")
        if any(k in lower for k in ("/models/", "models.py", "schema")):
            score += 25
            reasons.append("Core data models / schema")
        if any(k in lower for k in ("/routes/", "/controllers/", "/api/", "views.py")):
            score += 22
            reasons.append("API routes / request handling")
        if any(k in lower for k in ("/services/", "/core/")):
            score += 20
            reasons.append("Core business logic / service layer")
        if any(k in lower for k in ("/utils/", "/helpers/")):
            score += 5
            reasons.append("Utility / helper module")
        if any(k in lower for k in ("/tests/", "test_", "_test.")):
            score -= 20
            reasons.append("Test suite (read after core code)")

        if in_deg > 0:
            score += min(in_deg * 4, 20)
            reasons.append(f"Imported by {in_deg} local file(s)")
        if out_deg > 0:
            score += min(out_deg * 2, 10)
            reasons.append(f"Depends on {out_deg} local file(s)")

        if not reasons:
            reasons.append("Supporting repository file")

        scored.append({
            "file_path": path,
            "file_name": f["file_name"],
            "language": f["language"],
            "score": score,
            "reason": "; ".join(reasons),
            "in_degree": in_deg,
            "out_degree": out_deg,
            "is_entry_point": bool(f.get("is_entry_point")),
        })

    scored.sort(key=lambda x: (-x["score"], x["file_path"]))

    result = []
    for idx, item in enumerate(scored[:40], start=1):
        result.append({
            "priority": idx,
            **item,
        })
    return result
