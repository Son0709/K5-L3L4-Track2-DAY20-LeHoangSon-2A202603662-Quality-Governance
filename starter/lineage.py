from collections import defaultdict, deque
from datetime import datetime, timezone

from lib.runevent import column_lineage_facet, dataset, to_wire
from lib.types import ColumnEdge, ColumnRef, DatasetRef, ImpactResult, RunContext


def reachable(origin: ColumnRef, edges: set[ColumnEdge]) -> dict[ColumnRef, list[ColumnRef]]:
    """Cấp sẵn: duyệt theo chiều rộng, trả {cột tới được: đường đi từ origin}, kể cả origin."""
    neighbors = defaultdict(list)
    for edge in sorted(edges):
        neighbors[edge.source].append(edge.target)
    visited = {origin: [origin]}
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for child in neighbors[node]:
            if child not in visited:
                visited[child] = visited[node] + [child]
                queue.append(child)
    return visited


def build_run_event(context: RunContext, event_type: str, inputs: list[DatasetRef],
                    outputs: list[DatasetRef], column_edges: list[ColumnEdge]) -> dict:
    """Tạo RunEvent; chỉ COMPLETE mới công bố output và column lineage."""
    if event_type not in {"START", "COMPLETE", "FAIL"}:
        raise ValueError("Loại sự kiện lineage chưa được hỗ trợ")

    sources = [dataset(ref) for ref in sorted(inputs)]
    if event_type == "COMPLETE":
        published_outputs = [
            dataset(ref, column_lineage_facet(ref, column_edges))
            for ref in sorted(outputs)
        ]
    else:
        # START chưa có kết quả; FAIL tuyệt đối không được công bố output Gold.
        published_outputs = []

    return to_wire(context, event_type, sources, published_outputs)


def _event_time_key(event: dict) -> datetime:
    """Đưa eventTime RFC3339 về datetime UTC để sắp đúng cả khi có offset."""
    value = event["eventTime"]
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def trace_impact(events: list[dict], origin: ColumnRef, run_ids: set[str],
                 expected_edges: set[ColumnEdge]) -> ImpactResult:
    """Truy tác động theo cạnh quan sát và cạnh kỳ vọng của các run hợp lệ."""
    # Chỉ giữ sự kiện thuộc batch, sau đó gom theo runId.
    by_run = defaultdict(list)
    for event in events:
        run = event.get("run", {})
        run_id = run.get("runId")
        if run_id in run_ids:
            by_run[run_id].append(event)

    observed = set()
    for run_id in sorted(by_run):
        run_events = by_run[run_id]
        # Một run hợp lệ phải có đúng START + COMPLETE; FAIL, sự kiện thừa,
        # thiếu terminal hoặc COMPLETE trùng đều khiến cả run bị loại.
        if len(run_events) != 2:
            continue
        ordered = sorted(run_events, key=_event_time_key)
        start, complete = ordered
        if start.get("eventType") != "START" or complete.get("eventType") != "COMPLETE":
            continue

        start_job = start.get("job", {})
        complete_job = complete.get("job", {})
        if (start_job.get("namespace"), start_job.get("name")) != (
            complete_job.get("namespace"), complete_job.get("name")
        ):
            continue

        # Chỉ output của COMPLETE hợp lệ mới tạo cạnh lineage quan sát.
        for output in complete.get("outputs", []):
            output_namespace = output.get("namespace")
            output_name = output.get("name")
            fields = output.get("facets", {}).get("columnLineage", {}).get("fields", {})
            for target_field, field_info in fields.items():
                target = ColumnRef(output_namespace, output_name, target_field)
                for input_field in field_info.get("inputFields", []):
                    source = ColumnRef(
                        input_field["namespace"],
                        input_field["name"],
                        input_field["field"],
                    )
                    observed.add(ColumnEdge(source, target))

    observed_edges = sorted(observed)
    expected = set(expected_edges)
    coverage = f"{len(observed & expected)}/{len(expected)}"

    confirmed = reachable(origin, observed)
    possible = reachable(origin, observed | expected)

    impacts = {}
    paths = {}
    for column in sorted(possible):
        if column == origin:
            continue
        key = f"{column.name}/{column.field}"
        if column in confirmed:
            impacts[key] = "CONFIRMED_IMPACT"
            paths[key] = confirmed[column]
        else:
            impacts[key] = "POSSIBLE_IMPACT"
            paths[key] = possible[column]

    return ImpactResult(
        coverage=coverage,
        observed_edges=observed_edges,
        impacts=impacts,
        paths=paths,
    )
