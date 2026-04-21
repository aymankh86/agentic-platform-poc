#!/usr/bin/env python3
"""
Cluster Doctor — Agentic Platform Engineering POC
Demonstrates Act 3 from the blog: autonomous diagnosis of Kubernetes failures.

The agent:
  1. Receives a degraded app/namespace (via args or env)
  2. Uses Claude claude-opus-4-6 with tool use to investigate the cluster
  3. Proposes a fix (YAML patch) for human review — never applies it automatically

Usage:
    python doctor.py --namespace demo-app --app demo-app
"""
import argparse
import json
import os
import sys

import anthropic

from tools import TOOL_DEFINITIONS, dispatch

MODEL = "claude-opus-4-6"

SYSTEM_PROMPT = """You are the Cluster Doctor, an expert Kubernetes SRE agent.

Your job is to diagnose why a workload is degraded and propose a fix.

Rules:
- Investigate systematically: check pod states → events → logs → deployment spec
- Be concise in your thinking; be thorough in your diagnostics
- ALWAYS call propose_fix at the end with a concrete YAML patch
- NEVER apply changes directly — only propose them for human review
- If you cannot determine the root cause, say so clearly in the fix explanation

Start by listing pods in the affected namespace, then dig into failures.
"""


def run_doctor(namespace: str, app_name: str, verbose: bool = False):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY environment variable not set.")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    user_message = (
        f"The application '{app_name}' in namespace '{namespace}' is degraded. "
        f"Diagnose the root cause and propose a fix."
    )

    print(f"\n[Cluster Doctor] Starting diagnosis for {app_name}/{namespace}")
    print(f"[Cluster Doctor] Using model: {MODEL}\n")

    messages = [{"role": "user", "content": user_message}]

    # Agentic loop — keep going until Claude stops calling tools
    while True:
        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            tools=TOOL_DEFINITIONS,
            messages=messages,
        )

        if verbose:
            print(f"[Agent] stop_reason={response.stop_reason}")

        # Collect text output from this turn
        for block in response.content:
            if hasattr(block, "text"):
                print(f"[Agent] {block.text}")

        # If Claude is done (no more tool calls), exit the loop
        if response.stop_reason == "end_turn":
            break

        # Process tool calls
        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue

            print(f"[Tool] Calling: {block.name}({json.dumps(block.input, default=str)})")
            result_str = dispatch(block.name, block.input)

            if verbose:
                print(f"[Tool] Result: {result_str[:500]}")

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result_str,
            })

        if not tool_results:
            # Claude didn't call any tools but also didn't end — safety exit
            break

        # Append assistant turn and tool results, then continue the loop
        messages.append({"role": "assistant", "content": response.content})
        messages.append({"role": "user", "content": tool_results})

    print("\n[Cluster Doctor] Diagnosis complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cluster Doctor — autonomous K8s diagnostics")
    parser.add_argument("--namespace", required=True, help="Kubernetes namespace to investigate")
    parser.add_argument("--app", required=True, help="Application/deployment name")
    parser.add_argument("--verbose", action="store_true", help="Show raw tool results")
    args = parser.parse_args()

    run_doctor(args.namespace, args.app, args.verbose)
