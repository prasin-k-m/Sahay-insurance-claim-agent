# Demo video script (about 3 minutes)

1. **Problem (20 s).** Insurers use AI to check claims. Families get long policies and
   rejection letters they cannot read. Sahay works on the family's side.
2. **Clean case (30 s).** Demo mode, load a clean case. Show green checks and the approval step.
3. **Problem case (60 s).** Load a case with a missing document and a late notice. Show the red
   items with the clause numbers and the "what to do" lines. Switch to Malayalam and read a
   line aloud (add English subtitles).
4. **Guardrails (30 s).** Try to approve a red packet: blocked until the risk is accepted. Say
   that Sahay has no submit function, and show `logs/audit.jsonl`.
5. **Under the hood (30 s).** Show `docs/architecture.md` and the 51 passing tests.
6. **Honest numbers (20 s).** Show `eval/results.md` and say it is a consistency test on
   synthetic cases. Show `docs/limitations.md`.

Record the live-AI part (upload sample documents) only after `check_setup.py` works and you have
run `python -m eval.run_eval --live 5`.
