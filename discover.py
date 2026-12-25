"""Weak points in a research project, from its own links, without AI: recorded contradictions, hypotheses with no
evidence linked or with evidence both ways, assumptions that other items rest on but nothing supports, refuted items
still relied on, open questions nothing answers, results tied to no hypothesis, items linked to nothing. They state
facts about what the user recorded, so they cannot be wrong about it. (The model's suggestions that used to sit beside
them went with the Agent in 0.50.)"""

OWN = ("question", "hypothesis", "claim", "result", "method", "assumption", "concept", "equation")



def observations(con, pid):
    items = {r["id"]: dict(r) for r in con.execute("SELECT * FROM rp_items WHERE project=?", (pid,))}
    links = [dict(r) for r in con.execute("SELECT * FROM rp_links WHERE project=?", (pid,))]
    inc = lambda iid, *rels: [l for l in links if l["dst"] == iid and l["rel"] in rels]
    out_ = lambda iid, *rels: [l for l in links if l["src"] == iid and l["rel"] in rels]
    t = lambda iid: "“%s”" % items[iid]["title"]
    obs = []

    def add(kind, level, title, detail, ids):
        obs.append({"kind": kind, "level": level, "title": title, "detail": detail, "items": ids})

    for l in links:
        if l["rel"] == "contradicts" and l["src"] in items and l["dst"] in items:
            a, b = items[l["src"]], items[l["dst"]]
            if "refuted" not in (a["status"], b["status"]):
                add("contradiction", "high", "%s contradicts %s" % (t(a["id"]), t(b["id"])),
                    "Recorded as a contradiction and not yet settled: neither side is marked refuted.", [a["id"], b["id"]])
    for i in items.values():
        iid, k, st = i["id"], i["kind"], i["status"]
        pro, con_ = inc(iid, "supports"), inc(iid, "contradicts")
        if k in ("hypothesis", "claim"):
            if pro and con_:
                add("mixed", "high", "Evidence both ways on %s" % t(iid), "%d item%s support%s it and %d contradict%s it."
                    % (len(pro), "s" if len(pro) > 1 else "", "" if len(pro) > 1 else "s", len(con_), "" if len(con_) > 1 else "s"),
                    [iid] + [l["src"] for l in pro + con_])
            elif st == "supported" and not pro:
                add("status", "medium", "%s is marked supported, with no evidence linked" % t(iid),
                    "Link the result or paper that supports it, so the reason is kept.", [iid])
            elif st == "refuted" and not con_:
                add("status", "medium", "%s is marked refuted, with no evidence linked" % t(iid),
                    "Link what contradicts it, so the reason is kept.", [iid])
            elif k == "hypothesis" and st in ("", "open", "unsure") and not pro and not con_ and not inc(iid, "tests"):
                add("untested", "medium", "Nothing tests or supports %s yet" % t(iid),
                    "No result, method or paper is linked to it as support, contradiction or test.", [iid])
        if k == "assumption" and st != "supported" and not pro:
            rest = [l["src"] for l in inc(iid, "assumes", "uses")]
            if rest:
                add("assumption", "high" if len(rest) > 1 else "medium",
                    "%d item%s rest%s on an unsupported assumption: %s" % (len(rest), "s" if len(rest) > 1 else "", "" if len(rest) > 1 else "s", t(iid)),
                    "Nothing in the project supports it. If it fails, so may they.", [iid] + rest)
        if st == "refuted":
            rest = [l["src"] for l in inc(iid, "assumes", "uses", "derived_from") if items.get(l["src"], {}).get("status") != "refuted"]
            if rest:
                add("refuted", "high", "%s is refuted, but %d item%s still rel%s on it" % (t(iid), len(rest), "s" if len(rest) > 1 else "", "y" if len(rest) > 1 else "ies"),
                    "Revisit them: " + ", ".join(t(x) for x in rest[:4]) + ".", [iid] + rest)
        if k == "question" and st != "answered" and not inc(iid, "answers"):
            add("question", "low", "Open question: %s" % t(iid), "Nothing in the project answers it yet.", [iid])
        if k == "result" and not out_(iid, "supports", "contradicts", "answers", "tests"):
            add("loose", "low", "%s is not tied to any hypothesis, claim or question" % t(iid),
                "Link what it supports, contradicts or answers, or it will not count as evidence on the map.", [iid])
        if k in OWN and not any(l["src"] == iid or l["dst"] == iid for l in links):
            add("orphan", "low", "%s is linked to nothing" % t(iid), "", [iid])
    order = {"high": 0, "medium": 1, "low": 2}
    obs.sort(key=lambda o: order[o["level"]])
    seen, uniq = set(), []
    for o in obs:  # an orphan that is also an open question or loose result is said once
        key = tuple(o["items"][:1]) if o["kind"] in ("orphan",) else None
        if key and any(key[0] in x["items"] for x in uniq):
            continue
        if (o["kind"], tuple(o["items"])) not in seen:
            seen.add((o["kind"], tuple(o["items"])))
            uniq.append(o)
    return uniq


# ---------------------------------------------------------------- with AI: suggestions, then checked
