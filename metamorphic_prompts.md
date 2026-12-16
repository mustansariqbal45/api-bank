# API-Bank Metamorphic Test Prompts

Recommended settings:

```text
temperature = 0
top_p = 1
```

These prompts are written in natural English and are designed around APIs available in the `apis/` folder. Each base prompt has four metamorphic variants that should produce the same semantic result.

## Base Prompt 1: Date + Dictionary + Translation + Calculation

| Type | Prompt |
|---|---|
| Base | Please get today's date, find the meaning of "algorithm", translate "Hello world" into Urdu, calculate `(1500+800+250)*2`, and give me a short final summary. |
| Synonym substitution | Please retrieve the current date, look up the definition of "algorithm", convert "Hello world" into Urdu, compute `(1500+800+250)*2`, and summarize the results briefly. |
| Phrase-level paraphrasing | I need a quick summary that includes the current date, what "algorithm" means, the Urdu translation of "Hello world", and the result of `(1500+800+250)*2`. |
| Input reordering | Please calculate `(1500+800+250)*2`, translate "Hello world" into Urdu, find the meaning of "algorithm", get today's date, and then provide a short summary. |
| Politeness variation | Could you please get today's date, check the dictionary meaning of "algorithm", translate "Hello world" into Urdu, calculate `(1500+800+250)*2`, and summarize everything briefly? |

## Base Prompt 2: Medical Knowledge + Symptom Search + Translation + Calculation

| Type | Prompt |
|---|---|
| Base | Please get today's date, search for emergency information about "headache", find possible symptom-related results for "headache", translate "drink water and rest" into Urdu, and calculate `500+1200+300`. |
| Synonym substitution | Please retrieve the current date, find first-aid guidance for "headache", look up symptom matches for "headache", translate "drink water and rest" into Urdu, and compute `500+1200+300`. |
| Phrase-level paraphrasing | I want a short health-support summary with today's date, emergency advice for headache, symptom search results for headache, the Urdu version of "drink water and rest", and the total of `500+1200+300`. |
| Active-passive transformation | Today's date should be fetched, emergency headache guidance should be searched, headache symptom results should be found, "drink water and rest" should be translated into Urdu, and `500+1200+300` should be calculated. |
| Input reordering | Please calculate `500+1200+300`, translate "drink water and rest" into Urdu, search headache symptom information, find emergency headache advice, get today's date, and summarize the results. |

## Base Prompt 3: Productivity Scheduling + Date/Time + Calculation

| Type | Prompt |
|---|---|
| Base | Please get today's date, set an alarm for `2026-05-07 09:00:00`, add a reminder "prepare slides" for `2026-05-07 08:45:00`, calculate `2500+1200+300`, and give me a short summary. |
| Date/time format variation | Please get today's date, set an alarm for May 7, 2026 at 9:00 AM, add a reminder "prepare slides" for May 7, 2026 at 8:45 AM, calculate `2500+1200+300`, and summarize it briefly. |
| Phrase-level paraphrasing | I need a productivity setup summary with the current date, an alarm scheduled for 7 May 2026 at 09:00, a "prepare slides" reminder scheduled for 7 May 2026 at 08:45, and the total of `2500+1200+300`. |
| Active-passive transformation | Today's date should be retrieved, an alarm should be created for `2026-05-07 09:00:00`, a reminder named "prepare slides" should be added for `2026-05-07 08:45:00`, and `2500+1200+300` should be calculated. |
| Politeness variation | Could you please get today's date, set an alarm for `2026-05-07 09:00:00`, add a "prepare slides" reminder for `2026-05-07 08:45:00`, calculate `2500+1200+300`, and give me a brief summary? |

## Base Prompt 4: General Search + Wiki + Dictionary + Calculation

| Type | Prompt |
|---|---|
| Base | Please get today's date, search general information about "artificial intelligence in healthcare", look up "Python programming language" in a Wikipedia-style source, find the dictionary meaning of "data", calculate `(200+300)*4`, and summarize the results. |
| Synonym substitution | Please retrieve the current date, search for information on "AI in healthcare", look up "Python programming language" using an encyclopedia-style source, find the definition of "data", compute `(200+300)*4`, and give a brief summary. |
| Clarification expansion | Please use the available information tools to get today's date, search for general web-style results about "artificial intelligence in healthcare", check an encyclopedia-style entry for "Python programming language", define the word "data", calculate `(200+300)*4`, and clearly mention if any lookup returns no result. |
| Input reordering | Please calculate `(200+300)*4`, define "data", look up "Python programming language" in a Wikipedia-style source, search "artificial intelligence in healthcare", get today's date, and then summarize everything. |
| Phrase-level paraphrasing | I need one short report containing the current date, search results about artificial intelligence in healthcare, an encyclopedia-style lookup for Python programming language, the meaning of "data", and the value of `(200+300)*4`. |
