# Problems in the AI Interview Simulator v1 spec

## Contradictions
1. **Delivery feedback.** The problem statement faults voice modes for saying nothing about delivery, yet v1 excludes "feedback on vocal tone and delivery".
2. **Delete doesn't delete.** A button called Delete only hides the interview; the team keeps the audio. It should be called "Remove from my history", or really erase.
3. **"Not used for anything else" (P4).** The same spec has staff listen to recordings, export every interview and use them to evaluate the product.
4. **When a turn ends.** I2 says only Done answering ends a turn; I6 ends it automatically at 3:00.
5. **Phones.** The spec supports only laptop and desktop browsers, but the class grades phone usability.
6. **"Every check passes on the live site."** Check 14 searches the repository, which is not the live site.

## Implausible or badly designed measures
7. **Filler list.** "like", "kind of", "sort of", "I mean" and "basically" are often ordinary words. Counting them reliably needs judgment, not a count.
8. **Transcripts and "um".** Speech-to-text tends to clean up hesitations, and the spec never says how they will be kept. Check 6 allows 4-6 for five "um"s, and other fillers in the same answer would break it.
9. **Under 30 seconds is flagged.** A good answer to a narrow follow-up is often shorter.
10. **"Never reaches a result" is rambling.** Follow-up answers often need no result, and a missing result is not the same as rambling.
11. **Time to start over 10 s.** The product promises room to think, then penalizes thinking. The thresholds (5 per minute, 2 minutes, 10 s) come with no source.
12. **"Short" and "Standard" count questions, not time.** With 1-2 follow-ups and 3 minutes per answer, Standard could reach 45 minutes.

## Gaps
13. **"Calendar day" has no time zone**, so the reset time is undefined.
14. **The daily cap is easy to bypass.** Any Google account may sign in, so it doesn't control cost.
15. **The consent notice omits outside processors.** It names the team and instructor, not the AI company receiving the audio.
16. **No "in progress" status.** Only completed, ended early and failed exist.
17. **Live transcript (I5)** is required with no method given; answers are otherwise processed only after Done.
18. **Cost per interview (T3)** must be estimated from hard-coded prices, which go stale.
19. **No help screen** among the six, although documentation is graded.

## Reads like AI wrote it
20. **"There is no passcode."** It denies a feature nobody had mentioned, probably left over from an earlier draft or chat.
21. **Scope inflation.** It is "based on" an MVP of setup, interview and report, then adds Google sign-in, three roles, history, a team view, export and cost logging, all called v1.
22. **Sweeping, unsupported claim** that there is "no realistic way" to practice alone and that today's voice modes all behave the same way.
