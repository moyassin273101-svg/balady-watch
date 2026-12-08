"""The case engine on Temporal (DESIGN §2, §7, P2.4): one workflow per renewal case.

  types.py       inputs/outputs shared by the workflow and its activities (no DB imports)
  settings.py    TEMPORAL_ADDRESS, TEMPORAL_NAMESPACE, task queue, timers
  case.py        CaseWorkflow: step the case, run the agent check, wait for a change
  activities.py  thin activities over app.services.engine and agents.renewal.run_check
  relay.py       case_events outbox → "changed" signals (signal-with-start)
  worker.py      the worker process: `python cli.py worker`
"""
