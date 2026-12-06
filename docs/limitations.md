# Limitations (please read before judging or quoting numbers)

- **The 100% result is a consistency test.** The generator that plants defects and the rules
  that find them were written together. It shows the code does what it was designed to do. It
  does not show accuracy on real policies, which are longer and messier.
- **AI reading is measured separately.** Automated tests use a scripted stand-in for Gemini.
  Real extraction accuracy is measured with `python -m eval.run_eval --live N`. Quote only
  numbers from `eval/results_live.md` after you have run it yourself.
- **Simplified policies.** Real policies have co-payment, sub-limits, proportional deductions,
  bonuses, renewals with continuity credit and portability. Waiting periods here count from the
  policy start date only.
- **Simple exclusion matching.** A diagnosis is matched to an exclusion by text. Anything near
  an exclusion is sent to a person ("please confirm"). Sahay does not decide exclusions.
- **Document tags are trusted.** The person tags each upload (bill, discharge summary...). Sahay
  does not verify the content matches the tag.
- **Text or text-PDF only.** No OCR for scans or handwriting.
- **Translation is guarded, not verified.** Numbers must survive translation, but meaning is not
  checked automatically. Have a fluent speaker review samples.
- **Free-tier privacy.** Google may use free-tier prompts to improve its products. Use synthetic
  data only.
- **Health insurance only.** Vehicle and other types are not implemented.
- **No submission, no login.** The packet is a draft for the person to submit themselves.
- **Not insurance, legal or financial advice.** Sahay never predicts approval or rejection.
