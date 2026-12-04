# Audit file processing (Acme Software)

Acme Software sends its customers audit notifications. Each audit notification file goes through the same steps:

1. The file lands in a **shared folder** and is copied to **input**.
2. A reviewer **chooses the month** to process.
3. That month's records are written to a new file in **staging**.
4. The reviewer **enriches the staged file**: they add the auditor and audit type, then mark the task complete.
5. The file is **validated**. If it fails, it goes back to the reviewer with the list of problems.
6. It is **enriched automatically**: due date, priority and batch details are added.
7. The final file is published to the **outbox**, and the original is archived.

Orkes Conductor runs the process. The two reviewer steps are **Human tasks**. They can be done from the demo's web page or claimed in the **Orkes Task Inbox**. Both use the same task and the same form.


## Run it

Prerequisites:
- Python 3.10+
- An Orkes Conductor cluster with Human Tasks enabled
- An application key with the Worker and Metadata API roles, plus permission to manage user forms

```bash
cp .env.example .env              # at the repository root: CONDUCTOR_SERVER_URL, CONDUCTOR_AUTH_KEY, CONDUCTOR_AUTH_SECRET
./audit_file_demo/start.sh        # sets up, registers in Orkes, starts the app and workers
```

Open <http://localhost:8010>. Stop it with Ctrl+C. `./start.sh --keep` keeps earlier runs and files, and `PORT=9010 ./start.sh` uses another port.

## End-to-end walkthrough

| Try it | What happens | In Orkes |
|---|---|---|
| Click **New audit file** | A new CSV (about 40–80 notices, with audit dates from 6 months back to 6 months ahead) is dropped into `data/shared_drop/`. The folder watcher picks it up, copies it to `input/` and reads it. | A new `acme_audit_file_processing` execution. `copy_to_input` and `read_audit_file` are complete, and `choose_month` is waiting. |
| In **My tasks**, pick a month and click **Stage these records** | Only that month's records are written to `staging/acme_audit_<month>_<id>.csv`, with two empty columns: `assigned_auditor` and `audit_type`. | `check_month` confirms the month exists in the file. If it doesn't, the task comes back with the months that do. |
| On the **Enrich staged file** task, click **Open file** | The staged file opens in your spreadsheet app. Fill in both columns, save the file where it is, then click **Mark complete**. | `enrich_file` completes and `validate_staged_file` runs. |
| Try **Mark complete** without filling everything in | The task comes back with the problems listed. | A second iteration of the `enrich_loop`. |
| Fix the file and complete again | The file passes validation and gets `notice_due_date`, `priority`, `batch_id` and `processed_at`. It moves to `outbox/`, and the original moves to `archive/`. | The execution completes. Its output has the outbox file, batch ID and priority counts. |

**Doing the tasks in Orkes instead:** open **Task Inbox** in Orkes, claim the task and fill in the form.
- **Choose audit month:** type a month as `YYYY-MM`. The form lists the months found in the file.
- **Enrich staged file:** the form shows the file location and an *Open file* link served by the demo app. Edit the file, tick *The file is enriched and saved in staging*, and submit.

The web page updates as you go.

### The file

| Column | Example |
|---|---|
| `notice_id` | AN-261203-0007 |
| `customer_id` | CUST-10333 |
| `customer_name` | Woodgrove Financial |
| `product` | Acme Data Vault |
| `license_count` | 400 |
| `region` | EMEA |
| `account_manager` | Priya Shah |
| `audit_date` | 2027-02-14 |

### Validation rules

- Every record has an `assigned_auditor`.
- `audit_type` is Remote or Onsite (case doesn't matter).
- No duplicate `notice_id`.
- The record count matches what was staged.
- Every `audit_date` is in the chosen month.

### Automatic enrichment

| Column | Value |
|---|---|
| `notice_due_date` | Audit date minus 30 days |
| `priority` | High (500+ licenses), Medium (100–499) or Low |
| `batch_id` | `ACME-<YYYYMM>-<run id>` |
| `processed_at` | UTC timestamp |

## How it's built

```
audit_file_demo/
├── start.sh, run.py                 setup + start; run.py starts the web app and the workers
├── workflows/
│   ├── acme_audit_file_processing.json   the workflow (two DO_WHILE loops around the Human tasks)
│   └── task_defs.json
├── forms/                           user forms for the two Human tasks (Orkes Task Inbox)
├── workers/
│   ├── audit_workers.py             one worker per step
│   ├── filestore.py                 folders, file generation, filter/validate/enrich logic
│   └── run_workers.py
├── app/
│   ├── main.py, demo.py             web API, folder watcher, task actions
│   ├── orkes.py                     small REST client for Orkes
│   └── static/index.html            the web page
├── scripts/
│   ├── check_setup.py, register.py, reset_demo.py
│   └── smoke_test.py                full run twice: once through the page, once the way the Task Inbox does it
└── data/                            the folders (created on first run, not in git)
```

- **Starting a run.** The app's folder watcher checks `data/shared_drop/` every 2 seconds and starts one execution per new file. Any CSV with the same columns that you copy into that folder is processed too. In production, a storage event or a message queue would start the workflow instead, and the workflow itself would stay the same.
- **Files stay out of the workflow.** Executions pass file paths, not file contents, so large files don't change anything in Orkes.
- **Reviewer identity.** The web page completes tasks as Jamie Chen. Tasks are assigned to the `acme-audit-ops` group.

`python scripts/smoke_test.py` runs against the running app. It checks the whole process twice: wrong month, failed validation, then success.
