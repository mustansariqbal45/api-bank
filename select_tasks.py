"""Pre-registered, seeded selection of new tasks from the API-Bank gold dialogues.

Strata are fixed BEFORE any new run, so tasks cannot be cherry-picked after seeing failures.
Gold API calls in the dialogues are the independent ground truth (written by the benchmark authors).
Run: python select_tasks.py  -> prints strata sizes and the selected sample (seed=7).
"""
import glob, json, os, random, collections

SEED = 7
ROOT = "lv1-lv2-samples/level-1-given-desc"
USED = {"GetToday", "Calculator", "Wiki", "SearchEngine", "Dictionary", "Translate", "SymptomSearch", "EmergencyKnowledge"}
# stratum -> number of tasks to draw (total 20)
QUOTA = {"S1_one_call": 3, "S2_token_dependency_2": 6, "S3_two_independent": 3,
         "S4_three_calls": 4, "S5_four_plus": 2}


def load(path):
    rows = [json.loads(l) for l in open(path)]
    return [r for r in rows if r["role"] == "API"], [r["text"] for r in rows if r["role"] == "User"]


def stratum(calls):
    names = [c["api_name"] for c in calls]
    n = len(names)
    if n == 1: return "S1_one_call"
    if n == 2: return "S2_token_dependency_2" if names[0] == "GetUserToken" else "S3_two_independent"
    if n == 3: return "S4_three_calls"
    if n >= 4: return "S5_four_plus"


def pool():
    out = collections.defaultdict(list)
    for f in sorted(glob.glob(f"{ROOT}/*.jsonl")):
        calls, users = load(f)
        if not calls or any(c["result"].get("exception") for c in calls):
            continue  # gold sample must be a clean run; error tasks are handled separately
        if len({c["api_name"] for c in calls}) != len(calls):
            continue  # skip repeated identical tool (keeps expected_tools a set)
        s = stratum(calls)
        if s: out[s].append((os.path.basename(f), [c["api_name"] for c in calls]))
    for s in out:  # keep one dialogue per distinct tool set so no two tasks are near-duplicates
        seen, uniq = set(), []
        for f, names in out[s]:
            if frozenset(names) not in seen:
                seen.add(frozenset(names)); uniq.append((f, names))
        out[s] = uniq
    return out


if __name__ == "__main__":
    P = pool(); rng = random.Random(SEED); draft = []
    for s, k in QUOTA.items():
        print(f"{s}: pool={len(P[s])}, draw={k}")
        for f, names in sorted(rng.sample(P[s], k)):
            print("   ", f, names)
            calls, users = load(f"{ROOT}/{f}")
            draft.append({"task_id": f.replace(".jsonl", ""), "stratum": s, "source_sample": f"{ROOT}/{f}",
                          "gold_user_turns": users,  # raw benchmark dialogue; single-turn prompt still to be written
                          "expected_tools": [c["api_name"] for c in calls],
                          "expected_args": {c["api_name"]: c["param_dict"] for c in calls},
                          "gold_outputs": {c["api_name"]: c["result"].get("output") for c in calls},
                          "enforce_order": False})  # order enforced only where a true data dependency exists (set by reviewer)
    json.dump(draft, open("new_tasks_oracle_draft.json", "w"), indent=1, default=str)
