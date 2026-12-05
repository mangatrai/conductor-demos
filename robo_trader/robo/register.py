"""Register the Robo Trader workflows, prompt and agents on Orkes.

    python -m robo.register              # everything
    python -m robo.register workflows    # workflows only
    python -m robo.register agents       # prompt (only if missing) + agents

The prompt is managed in the Orkes UI once created: this script only creates it when it
does not exist yet, and never writes to it afterwards (its text and model associations are
edited in the UI).
"""
import pathlib
import sys

from . import agents, config, orkes, workflows

PROMPTS_DIR = pathlib.Path(__file__).resolve().parents[1] / "prompts"
PROMPTS = {
    config.PROMPT_NAME: "Robo Trader: rules and the layout of each market check (shared by every model).",
    config.REVIEW_PROMPT_NAME: "Robo Trader: the end-of-day review each model writes for the fund's owner.",
}


def register_workflows() -> None:
    if not config.NEON_SQL_URL:
        raise SystemExit("ROBO_NEON_URL is not set in .env")
    defs = workflows.all_workflows()
    orkes.register_workflows(defs)
    for d in defs:
        print(f"workflow {d['name']} registered")


def ensure_prompts() -> None:
    for name, description in PROMPTS.items():
        r = orkes.api("GET", f"/prompts/{name}")
        if r.status_code == 200:
            # (the GET response does not list model associations; check them in the UI)
            print(f"prompt {name} exists (managed in the Orkes UI; left as is)")
            continue
        if r.status_code not in (403, 404):   # not found (or not visible to this app yet): create it
            raise SystemExit(f"cannot read prompt {name}: HTTP {r.status_code} {r.text[:200]}")
        from conductor.client.configuration.configuration import Configuration
        from conductor.client.orkes_clients import OrkesClients
        OrkesClients(Configuration()).get_prompt_client().save_prompt(
            name, description, (PROMPTS_DIR / f"{name}.txt").read_text(), models=[])
        print(f"prompt {name} saved from prompts/{name}.txt")
        print("  -> in the Orkes UI, associate it with: " + ", ".join(
            f["model"].replace("/", ":") for f in config.FUNDS))


def deploy_agents() -> None:
    from conductor.ai.agents import AgentRuntime
    with AgentRuntime() as rt:
        for a in agents.all_agents():
            plan = rt.plan(a)
            plan = plan if isinstance(plan, dict) else plan.__dict__
            if plan.get("requiredWorkers"):
                raise SystemExit(f"{a.name} needs workers {plan['requiredWorkers']}; expected none")
            wf = plan["workflowDef"]
            patched = _use_saved_prompt(wf)
            wf.setdefault("ownerEmail", workflows.OWNER)
            r = orkes.api("PUT", "/metadata/workflow", [wf])
            if r.status_code == 403 and "already exists" in r.text:
                # a definition created earlier with AgentRuntime.deploy(): replace it
                orkes.ok(orkes.api("DELETE", f"/agent/{a.name}"), f"delete agent {a.name}")
                r = orkes.api("PUT", "/metadata/workflow", [wf])
            orkes.ok(r, f"register agent {a.name}")
            print(f"agent {a.name} registered ({a.model}); saved prompt wired into {patched} LLM step(s)")


def _use_saved_prompt(wf: dict) -> int:
    """Point the agent's LLM step at the saved Orkes AI Prompt: `instructions` names the prompt,
    `promptVariables` fills its ${...} variables."""
    count = 0

    def walk(tasks):
        nonlocal count
        for t in tasks or []:
            ip = t.get("inputParameters") or {}
            if t.get("type") == "LLM_CHAT_COMPLETE" and "instructionsTemplate" in ip:
                ip["instructions"] = ip.pop("instructionsTemplate")
                ip["promptVariables"] = ip.pop("templateVariables", {})
                count += 1
            walk(t.get("loopOver"))
            walk(t.get("defaultCase"))
            for case in (t.get("decisionCases") or {}).values():
                walk(case)
            for branch in t.get("forkTasks") or []:
                walk(branch)

    walk(wf["tasks"])
    return count


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("all", "workflows"):
        register_workflows()
    if what in ("all", "agents", "prompt"):
        ensure_prompts()
    if what in ("all", "agents"):
        deploy_agents()
