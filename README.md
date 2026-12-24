# Conductor demos

Self-contained examples built on [Orkes Conductor](https://orkes.io). Each folder is standalone, with its own README,
workflow definitions, workers and scripts.

| Folder | What it shows |
|---|---|
| [`dispute_demo/`](dispute_demo/) | A card issuer's dispute process. One dispute fans out to one case per charge, and the dispute closes only after its last case. Decision-table triage, automatic retries with an operations queue, merchant and cardholder waits, analyst review with a question-and-answer loop, and charges added to an open dispute. Includes a one-screen web console. Runs on Orkes Conductor and on Conductor OSS 3.34+. |
| [`convo-agent/`](convo-agent/) | A wealth-advisor assistant built in five versions, each adding one capability: a terminal chat with memory, the same chat as a web page with no backend of its own (API Gateway), portfolio lookups with live prices, the workflows as tools for Claude Desktop and other AI clients (MCP), and an AI agent in three frameworks that acts with human approvals. Every version stays in the tree and runs on its own. Runs on Orkes Conductor. |
| [`audit_file_demo/`](audit_file_demo/) | A software company's audit notification file. A shared-folder watcher starts the process; a reviewer chooses the month to process and enriches the staged file (Human tasks, from a web page or the Orkes Task Inbox); validation sends it back until it passes; the final file lands in an outbox. Local folders only. Runs on Orkes Conductor. |
| [`robo_trader/`](robo_trader/) | Robo Stock Exchange: several AI models (Claude, GPT, and Kimi and Amazon Ergo on AWS Bedrock) each run a fund at real market prices for months, with the same cash and the same goal in plain words. The model decides when to check the market, what to trade and its own policy, and writes a review of its day after every close. Each fund is one long-running workflow, and each check is an AI agent with HTTP research tools, so there are no workers. A dashboard compares returns against the S&P 500 and NASDAQ, trading behavior and research. Runs on Orkes Conductor with a Neon Postgres database. |
| [`launch_control/`](launch_control/) | A rocket launch you can sabotage. The launch pad comes from live weather, eight trajectories are flown in parallel, every station votes go or no-go, and you say when to launch. A crew of six runs as separate processes: kill the one flying the rocket and another carries on from the last recorded state, to the last digit. A failed engine can be fixed and the count started again. Real flight physics, no AI. Runs on Orkes Conductor. |
| [`labs/`](labs/) | Small single-file worker exercises. |

## Quick start

```bash
git clone https://github.com/mangatrai/conductor-demos.git
cd conductor-demos
cp .env.example .env      # set CONDUCTOR_FLAVOR, the server URL and (for Orkes) the access key
./dispute_demo/start.sh   # or run it as a container; see the demo's README
```

All examples share one `.env` at the repository root (git-ignored) and, by default, one Python virtualenv at `.venv`.
See each folder's README for prerequisites and an end-to-end walkthrough.
