# AI assistance log

Tool: Claude (Anthropic) wrote the starter and the first full build.
Tool: Antigravity (Gemini) verified the suite locally, pinned the Docker base image digest, and audited the submission docs.

## Real defects found in AI-written code
1. Starter Aadhaar regex matched the first 12 digits of a 16-digit card number and labelled it Aadhaar.
   Found by probing the starter with a card number. Fix: take whole digit runs, classify by length plus Luhn.
2. Starter returned PASS for "Pay now or we will break your legs". It had no abuse/threat layer.
   Fix: text classifier with a review band.
3. Starter returned PASS for a Devanagari debt statement it could not read.
   Fix: unsupported scripts go to NEEDS_REVIEW.
4. First full store ranked every row in the database on each single-call lookup (frequency cap query),
   so API latency would grow with history. Found in code review before benchmarking.
   Fix: restrict the ranking to the customers of the requested call.
