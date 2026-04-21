"""
Kubernetes diagnostic tools exposed to the Cluster Doctor agent.
Each function maps to a tool definition that Claude can call.
"""
import json
import subprocess
from kubernetes import client, config

try:
    config.load_incluster_config()
except config.ConfigException:
    config.load_kube_config()

_core = client.CoreV1Api()
_apps = client.AppsV1Api()
_events = client.CoreV1Api()


# ---------- Tool definitions (schema) ----------

TOOL_DEFINITIONS = [
    {
        "name": "list_namespaces",
        "description": "List all Kubernetes namespaces in the cluster.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_pods",
        "description": "Get all pods in a namespace with their status and restart counts.",
        "input_schema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string", "description": "Kubernetes namespace"},
            },
            "required": ["namespace"],
        },
    },
    {
        "name": "get_pod_logs",
        "description": "Fetch the last N lines of logs from a specific pod container.",
        "input_schema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "pod_name": {"type": "string"},
                "container": {"type": "string", "description": "Container name (optional)"},
                "tail_lines": {"type": "integer", "default": 50},
            },
            "required": ["namespace", "pod_name"],
        },
    },
    {
        "name": "get_deployment",
        "description": "Get details of a deployment including replicas, conditions, and events.",
        "input_schema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["namespace", "name"],
        },
    },
    {
        "name": "get_events",
        "description": "Get recent Kubernetes events for a namespace, filtered by resource name.",
        "input_schema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "resource_name": {"type": "string", "description": "Optional: filter by involved object name"},
            },
            "required": ["namespace"],
        },
    },
    {
        "name": "describe_pod",
        "description": "Run kubectl describe pod to get full pod details including conditions and events.",
        "input_schema": {
            "type": "object",
            "properties": {
                "namespace": {"type": "string"},
                "pod_name": {"type": "string"},
            },
            "required": ["namespace", "pod_name"],
        },
    },
    {
        "name": "propose_fix",
        "description": (
            "Propose a fix as a YAML patch for the failing resource. "
            "This does NOT apply the fix — it creates a pull request for human review."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "resource_type": {"type": "string", "description": "e.g. Deployment, ConfigMap"},
                "resource_name": {"type": "string"},
                "namespace": {"type": "string"},
                "issue_summary": {"type": "string"},
                "yaml_patch": {"type": "string", "description": "The YAML patch to apply"},
                "explanation": {"type": "string", "description": "Human-readable explanation of the fix"},
            },
            "required": ["resource_type", "resource_name", "namespace", "issue_summary", "yaml_patch", "explanation"],
        },
    },
]


# ---------- Tool implementations ----------

def list_namespaces() -> dict:
    ns_list = _core.list_namespace()
    return {"namespaces": [ns.metadata.name for ns in ns_list.items]}


def get_pods(namespace: str) -> dict:
    pods = _core.list_namespaced_pod(namespace=namespace)
    result = []
    for pod in pods.items:
        containers = pod.status.container_statuses or []
        result.append({
            "name": pod.metadata.name,
            "phase": pod.status.phase,
            "conditions": [
                {"type": c.type, "status": c.status}
                for c in (pod.status.conditions or [])
            ],
            "containers": [
                {
                    "name": cs.name,
                    "ready": cs.ready,
                    "restart_count": cs.restart_count,
                    "state": _container_state(cs.state),
                }
                for cs in containers
            ],
        })
    return {"pods": result}


def _container_state(state) -> dict:
    if state.running:
        return {"running": True}
    if state.waiting:
        return {"waiting": {"reason": state.waiting.reason, "message": state.waiting.message}}
    if state.terminated:
        return {"terminated": {"reason": state.terminated.reason, "exit_code": state.terminated.exit_code}}
    return {}


def get_pod_logs(namespace: str, pod_name: str, container: str = None, tail_lines: int = 50) -> dict:
    try:
        kwargs = {"namespace": namespace, "name": pod_name, "tail_lines": tail_lines}
        if container:
            kwargs["container"] = container
        logs = _core.read_namespaced_pod_log(**kwargs)
        return {"logs": logs}
    except Exception as e:
        return {"error": str(e)}


def get_deployment(namespace: str, name: str) -> dict:
    try:
        dep = _apps.read_namespaced_deployment(name=name, namespace=namespace)
        return {
            "name": dep.metadata.name,
            "replicas": dep.spec.replicas,
            "ready_replicas": dep.status.ready_replicas,
            "available_replicas": dep.status.available_replicas,
            "conditions": [
                {"type": c.type, "status": c.status, "reason": c.reason, "message": c.message}
                for c in (dep.status.conditions or [])
            ],
            "containers": [
                {"name": c.name, "image": c.image, "resources": str(c.resources)}
                for c in dep.spec.template.spec.containers
            ],
        }
    except Exception as e:
        return {"error": str(e)}


def get_events(namespace: str, resource_name: str = None) -> dict:
    events = _core.list_namespaced_event(namespace=namespace)
    result = []
    for e in events.items:
        if resource_name and resource_name not in e.involved_object.name:
            continue
        result.append({
            "type": e.type,
            "reason": e.reason,
            "message": e.message,
            "object": f"{e.involved_object.kind}/{e.involved_object.name}",
            "count": e.count,
            "last_time": str(e.last_timestamp),
        })
    result.sort(key=lambda x: x["last_time"], reverse=True)
    return {"events": result[:30]}


def describe_pod(namespace: str, pod_name: str) -> dict:
    result = subprocess.run(
        ["kubectl", "describe", "pod", pod_name, "-n", namespace],
        capture_output=True, text=True, timeout=30,
    )
    return {"output": result.stdout, "error": result.stderr}


def propose_fix(
    resource_type: str,
    resource_name: str,
    namespace: str,
    issue_summary: str,
    yaml_patch: str,
    explanation: str,
) -> dict:
    # In a real system this would open a GitHub PR.
    # For the POC, we write the proposed fix to disk and print it.
    fix = {
        "resource_type": resource_type,
        "resource_name": resource_name,
        "namespace": namespace,
        "issue_summary": issue_summary,
        "yaml_patch": yaml_patch,
        "explanation": explanation,
    }
    output_path = f"/tmp/proposed_fix_{resource_name}.json"
    with open(output_path, "w") as f:
        json.dump(fix, f, indent=2)
    print(f"\n{'='*60}")
    print("PROPOSED FIX (requires human approval before applying)")
    print(f"{'='*60}")
    print(f"Issue: {issue_summary}")
    print(f"\nExplanation: {explanation}")
    print(f"\nYAML Patch:\n{yaml_patch}")
    print(f"\nFix written to: {output_path}")
    print(f"{'='*60}\n")
    return {"status": "fix_proposed", "output_path": output_path}


# ---------- Dispatcher ----------

TOOL_MAP = {
    "list_namespaces": list_namespaces,
    "get_pods": get_pods,
    "get_pod_logs": get_pod_logs,
    "get_deployment": get_deployment,
    "get_events": get_events,
    "describe_pod": describe_pod,
    "propose_fix": propose_fix,
}


def dispatch(tool_name: str, tool_input: dict) -> str:
    fn = TOOL_MAP.get(tool_name)
    if not fn:
        return json.dumps({"error": f"Unknown tool: {tool_name}"})
    try:
        result = fn(**tool_input)
        return json.dumps(result, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})
