---
description: Run every check this project requires before a change can be called done
---
Run the project's checks and report the result of each one. Do not fix anything until you have reported.

1. From `Backend/`: `python -m pytest tests -q`
2. From `Frontend/`: `npm run lint`, then `npm run build`
3. `git status` and `git diff --stat`, so I can see exactly what changed

Report as a short list: check, pass or fail, and for a failure the first error line only.
If the change touched `Backend/utils/llm.py`, `config.py`, `pdfParser.py` or `vectorStore.py`, say so and
remind me that `python -m evals.smoke` and the evals still have to be run by me, because they cost money.