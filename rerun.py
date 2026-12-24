"""Rerun the analyzer on an exported file after changing the prompt in ai.py.
   Usage: python rerun.py interviews.json > comparison.json"""
import json, sys
import ai

out = []
for i in json.load(open(sys.argv[1])):
    answers = [{"number": n, "question": t["question"], "transcript": t["transcript"]}
               for n, t in enumerate((t for t in i["turns"] if t["transcript"]), 1)]
    if answers:
        out.append({"id": i["id"], "old": i["report"],
                    "new": ai.report("offline", i["target_role"], answers)})
print(json.dumps(out, indent=2))
