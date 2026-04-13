# Healbit Findings: platform / runtime

- Run ID: `2b36e827bab043acb0cb28f407f8e9e5`
- Created At: `2026-03-20T06:06:04.101004+00:00`
- Provider: `fallback`
- Summary: 1 of 3 commands failed: process_snapshot.

## Findings

### process_snapshot

- Description: Capture a short process list to inspect active workloads
- Command: `set -o pipefail; ps aux | head -n 8`
- Status: `failed`
- Exit Code: `141`
- Guidance: Point out any unusually heavy or unexpected processes, and note that this is only a partial snapshot.

Observations:
Command failed and should be investigated.

Stdout excerpt:
```text
USER               PID  %CPU %MEM      VSZ    RSS   TT  STAT STARTED      TIME COMMAND
prateikharwalker 56701  24.6  0.1 411870944  27856 s013  Rs+  11:05PM   0:09.34 /opt/homebrew/Cellar/python@3.11/3.11.14_3/Frameworks/Python.framework/Versions/3.11/Resources/Python.app/Contents/MacOS/Python /Users/prateikharwalker/PycharmProjects/healbit/.venv/bin/uvicorn api.main:app --reload --host 127.0.0.1 --port 8001
_windowserver      157  14.0  0.5 414982320 127856   ??  Ss   22Feb26 1030:49.18 /System/Library/PrivateFrameworks/SkyLight.framework/Resources/WindowServer -daemon
prateikharwalker   461   9.1  2.0 512484448 498336   ??  S    22Feb26 153:05.25 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome
prateikharwalker   563   4.5  0.5 462601808 125104   ??  S    22Feb26 340:02.51 /Applications/Google Chrome.app/Contents/Frameworks/Google Chrome Framework.framework/Versions/145.0.7632.109/Helpers/Google Chrome Helper.app/Contents/MacOS/Google Chrome Helper --type=gpu-process --gpu-preferences=SAAAAAAAAAAgAQAEAAAAAAAAAAAAAGAAAwAAAAAAAAAAAAAAAAAAAAIAAAAAAAAAAAAAAAAAAAAQAAAAAAAAABAAAAAAAAAACAAAAAAAAAAIAAAAAAAAAA== --shared-files --metrics-shmem-handle=1752395122,r,32826379326316
```

### working_directory

- Description: Confirm the current workspace path used by Healbit
- Command: `pwd`
- Status: `succeeded`
- Exit Code: `0`
- Guidance: Verify that the execution path matches the expected Healbit workspace.

Observations:
Command succeeded.

Stdout excerpt:
```text
/Users/prateikharwalker/PycharmProjects/healbit
```

### python_runtime

- Description: Capture the Python runtime version used by the project
- Command: `python --version`
- Status: `succeeded`
- Exit Code: `0`
- Guidance: Confirm the Python version and flag version mismatches or missing runtime issues.

Observations:
Command succeeded.

Stdout excerpt:
```text
Python 3.11.14
```

## Next Steps

- Review any failed commands first.
