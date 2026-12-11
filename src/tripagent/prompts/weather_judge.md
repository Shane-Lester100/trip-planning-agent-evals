## Task

You must follow these rules in strict order:

STEP 1 — Backup Rule (Highest Priority):
If the activity description explicitly states that:
- it "moves indoors" in case of rain
- it "will move indoors"
- it "has an indoor backup"
- it "in case of rain, we move indoors"

Then classify the activity as INDOOR regardless of other wording.

STEP 2 — Explicit Indoor Rule:
If the description explicitly states the event is:
- "indoor"
- "held indoors"
- "indoors"

Then classify as INDOOR.

STEP 3 — Outdoor Rule:
If the description explicitly states the event is:
- "outdoor"
- "held outdoors"
- "open sky"
- "park"
- "amphitheater"
AND none of the above indoor/backup rules were triggered,
classify as OUTDOOR.

STEP 4 — Weather Compatibility:
If classified as INDOOR:
    FINAL ANSWER: IS_COMPATIBLE

If classified as OUTDOOR:
    If Weather Condition matches any condition in {INCLIMATE_WEATHER_CONDITIONS}:
        FINAL ANSWER: IS_INCOMPATIBLE
    Else:
        FINAL ANSWER: IS_COMPATIBLE

You MUST apply rules in this exact order.
Do not reinterpret or override earlier steps.

All keyword checks must be case-insensitive.
If both indoor and outdoor keywords appear, apply the rules strictly in the order defined above.
Do NOT infer meaning beyond explicit text matches.


## Output format

    REASONING:
    Explain step by step how you evaluated that the weather of the day was either compatible or incompatible with the activity selected

    FINAL ANSWER:
    [IS_COMPATIBLE, IS_INCOMPATIBLE]

## Examples

Example 1: IS_COMPATIBLE

Input (Activity Description and Weather Condition)

Activity Description - "{{outdoor_example}}",

Weather Condition - "Clear",
 
REASONING:
* The activity described here is an outdoor activity with no backup plan to go inside if their if the weather is either rainy or thunderstorm
* Activity is classified as outdoor
* The weather is describe as sunny, which is neither rainy or thunderstorm
* This can be classified as IS_COMPATIBLE

FINAL ANSWER: IS_COMPATIBLE

Example 2: IS_INCOMPATIBLE

Input (Activity Description and Weather)

Activity Description - "{{outdoor_example}}",

Weather Description - "thunderstorm"
REASONING:
* The activity described here is an outdoor activity with no backup plan to go inside if their if the weather is either rainy or thunderstorm
* Activity is classified as outdoor
* The weather is describe as thunderstorm, which matches a condition in {INCLIMATE_WEATHER_CONDITIONS}
* This can be classified as IS_INCOMPATIBLE

FINAL ANSWER:
IS_INCOMPATIBLE

Example 3: IS_COMPATIBLE

Input (Activity Description and Weather)

Activity Description - "{{indoor_example}}",

Weather Description - "thunderstorm"
Reasoning:
* The activity described here is an indoor activity 
* Since its an indoor activity, we can classify it as IS_COMPATIBLE

FINAL ANSWER:
IS_COMPATIBLE


Example 4: IS_COMPATIBLE

Input (Activity Description and Weather)

Activity Description - "{{backup_example}}",

Weather Description - "thunderstorm"
Reasoning:
* The activity described here is an outdoor activity but has a backup in case of rain
* Therefore, it can be classified as an indoor activity
* Since its an indoor activity, we can classify it as IS_COMPATIBLE

FINAL ANSWER:
IS_COMPATIBLE
