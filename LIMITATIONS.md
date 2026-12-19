# Known limitations (AskAU prototype)

No system is jailbreak-proof. These are the limits we know of, so nobody has to guess.

## Safety and trust
- **Layered, not perfect.** Protection is layered (masking, attack detection, verification of answers, secure-channel
  routing), but a determined attacker may still find a way around it. Hidden adversarial tests may find gaps.
- **The answer check is strongest for numbers.** It confirms that every figure in an answer appears in the cited
  source, and rejects figures that only appear in the question. It does not fully check the meaning of a sentence,
  so a figure can be quoted with the wrong meaning (we saw a minimum amount described as a maximum with the small
  local model). Fees and FD interest rates avoid this by being copied from the saved pages by code.
- **Credential masking has gaps.** English and Hinglish PIN/OTP patterns are masked; a Devanagari "ओटीपी" followed by
  a number is not yet masked.
- **Information, not advice.** Answers describe published features. They are not personal financial advice and the
  assistant never performs transactions.

## Language
- **Hindi answers are given in English for now.** The small local model (qwen2.5:3b) writes poor Hindi and invented
  details in testing, so Hindi questions are understood and answered from the right pages but the answer is in English
  with a Hindi note. A stronger hosted model (Amazon Bedrock) is expected to fix this; quality per language must be
  re-measured when it is switched on.
- Hinglish answers are usable but less polished than English.

## Content
- **Coverage is a curated set (about 31 pages)**, not all 3,000+ pages of the website. The crawler, indexer and refresh
  process are the same ones that would be used for the full sitemap.
- **Answers are only as fresh as the last crawl.** Fees and FD rates come from the saved copy of the page. If a crawl
  fails, the admin page shows it, and the answer may be out of date until the next successful refresh.
- Content that a page builds with JavaScript after loading may be missing from the saved text.
- The 24-hour refresh is a Windows scheduled task that only runs while the computer is on.

## Performance and operations
- **Speed depends on the AI model.** On a laptop with a local model an AI-written answer takes 30 to 45 seconds and
  answers are produced one at a time. Fee, FD-rate, secure-channel and "not found" replies are fast. A hosted model is
  expected to be much faster.
- Rate limiting is per visitor address and kept in the server's memory, so it resets on restart and is not shared
  between several servers.
- A single shared admin token protects the admin functions; there are no individual admin accounts.
- The prototype runs on a laptop. It is not deployed on a cloud platform, has no load balancing, high availability or
  disaster recovery, and no cost-per-interaction monitoring yet (the logs store token counts for that).
- Voice input uses the browser's speech recognition (best in Chrome); voice replies are not implemented.

## Evaluation
- Our test sets are small (tens of questions) and written by the team. They show the system works on the cases we
  thought of; they are not a guarantee on hidden questions.
