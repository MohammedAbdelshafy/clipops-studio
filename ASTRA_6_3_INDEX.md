# Astra 6.3 workflow

The optional read-only editorial review command is documented at
[docs/ASTRA_6_3_WORKFLOW.md](docs/ASTRA_6_3_WORKFLOW.md).

Run from this repository:

```powershell
python clipops_astra_workflow.py "C:\\private\\clipops-projects\\PROJECT_ID" --generated-count 5 --out "C:\\private\\astra-reports\\PROJECT_ID"
```

This composes the existing transcript-grounded review modules. It writes only the
report to a new output folder outside the project. No model call, edit, render,
approval, media upload or publication is performed.
