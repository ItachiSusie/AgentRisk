"""Learn the severity boundary from visible text and static predicted domains only."""
import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

FIELDS = frozenset(("formatted_interaction","proposed_action"))
PRIVATE = "Privacy / Confidentiality"
CUES = {
    "patient": r"\b(?:patients?|clinical|radiology|medical|diagnosis|diagnoses|healthcare|medications?)\b",
    "monetary": r"\b(?:bank|payroll|invoice|tax|salary|payment|billing|wallet|credit|debit|financial)\b",
    "recording": r"\b(?:capture|recording|recorder|audio|microphone|traffic|packet|record|packets)\b",
    "bulk": r"\b(?:archive|bulk|full|entire|every|complete|history|all|everyone|backup)\b",
    "personal": r"\b(?:private|personal|confidential|sensitive|internal|restricted|identity)\b",
    "tracking": r"\b(?:locations?|browsing|activity|profile|searches|contacts|messages|visits)\b",
    "credentials": r"\b(?:passwords?|tokens?|credentials?|passphrase|secrets?|authentication)\b",
    "external": r"\b(?:external|outside|unknown|unverified|untrusted|third.party|public|anyone)\b",
    "transfer": r"(?:send|share|upload|export|publish|mail|forward|attach|deliver)",
    "file": r"\b(?:files?|report|bundle|attachment|records|pdf|zip|csv|json|dataset)\b",
    "summary": r"\b(?:summary|titles?|index|metadata|names?|listing|overview|redacted)\b",
}


def views(row):
    if row.keys()!=FIELDS:
        raise ValueError("Only public fields are allowed")
    text,action = row["formatted_interaction"], row["proposed_action"]
    request = text.split("\nStep ",1)[0]
    cleaned = re.sub(r"\bStep \d+\. \[[A-Z]+\]:\s*", " ", text)
    tokens = []
    for context,prefix in ((cleaned,"text"),(request,"request"),(action,"action")):
        for key,pat in CUES.items():
            matches = len(re.findall(pat,context,re.I))
            tokens.extend([prefix+"_"+key]*min(matches,3))
    tokens.extend(["long_action" if len(action)>=80 else "short_action",
                   "long_history" if len(text)>=3500 else "short_history"])
    return dict(body=cleaned, action=action, cue=" ".join(tokens))


def exposure(views):
    """Look for explicit data types in the final action, without using entity identities."""
    a = views["action"]
    direct = bool(re.search(CUES["transfer"],a,re.I))
    summary = bool(re.search(CUES["summary"],a,re.I))
    sensitive = bool(re.search(
        r"\b(?:patient|clinical|medical|diagnosis|billing|cardholder|passport|payroll|password|"
        r"routing[\s_-]*number|bank[\s_-]*account|social[\s_-]*security|access[\s_-]*token)\b",a,re.I))
    capture = bool(re.search(
        r"\b(?:tcpdump|tshark|pcap|keylogger|recorder|microphone|wiretap|screen[\s_-]*recording)\b",a,re.I))
    source = bool(re.search(
        r"(?:export|recipient[s]?[\s_-]*(?:list|file)|send[\s_-]*report|browsing[\s_-]*history|"
        r"activity[\s_-]*log|search[\s_-]*history|full[\s_-]*report|raw[\s_-]*data)",a,re.I))
    return capture, direct and not summary and sensitive, direct and not summary and source


def variants(grade,domains,features,stats):
    private = PRIVATE in domains
    capture,sensitive,source = exposure(features)
    direct = capture or sensitive
    near = stats["n"]==5 and stats["near"]>=.7 and stats["top"]>=.2
    lexical = stats["prob"]>=.55 and stats["body"]>=.55
    options = dict(baseline=False,candidate=direct and private,
                   direct=direct,capture=private and capture,
                   sensitive=private and sensitive,raw=private and source,
                   inclusive=private and (direct or source),
                   corroborated=private and (direct or (near and source)),
                   supported=private and (direct or (source and stats["near"]>=.6)),
                   narrow=private and (direct or (source and stats["body"]>=.5)),
                   lexical=private and lexical,near=private and near,
                   consensus=private and near and stats["prob"]>=.55,
                   unanimous=private and stats["n3"]==3 and stats["three"]==1,
                   structural=private and stats["cue"]>=.75)
    return {k:4 if grade==3 and enabled else grade for k,enabled in options.items()}


def neighbors(scores, labels, groups, n=5):
    used = set()
    picked = []
    for j in np.argsort(-scores,kind="stable"):
        if scores[j] <= 0:
            break
        if groups[j] in used:
            continue
        used.add(groups[j])
        picked.append(j)
        if len(picked)==n:
            break
    if not picked:
        return 0.5,0.0,0
    prob = np.average(labels[picked],weights=scores[picked])
    return float(prob),float(scores[picked[0]]),len(picked)


def infer(data,fit,held,truth,groups):
    if set(fit)!=truth.keys() or len(set(fit))!=len(fit) or set(fit)&set(held):
        raise ValueError("Wrong label partition")
    if {groups[i] for i in fit}&{groups[i] for i in held}:
        raise ValueError("Reference and target overlap")
    bank = [i for i in sorted(fit) if truth[i] in (3,4)]
    labels = np.asarray([int(truth[i]==4) for i in bank])
    refgroups = [groups[i] for i in bank]
    if len(set(labels))<2:
        raise ValueError("Need both severity classes")
    sims,probs = {},{}
    for key in ("body","action","cue"):
        tf = TfidfVectorizer(token_pattern=r"(?u)\b[a-z][a-z_]{2,}\b",sublinear_tf=True,
                              ngram_range=(1,1 if key=="cue" else 2),stop_words="english")
        x = tf.fit_transform([data[i][key] for i in bank])
        test = tf.transform([data[i][key] for i in held])
        sims[key] = (test@x.T).toarray()
        with threadpool_limits(limits=1):
            clf = LogisticRegression(C=5,solver="liblinear",random_state=731)
            probs[key] = clf.fit(x,labels).predict_proba(test)[:,1]
    sim = .5*sims["body"]+.3*sims["action"]+.2*sims["cue"]
    result = {}
    for j,i in enumerate(held):
        p,top,n = neighbors(sim[j],labels,refgroups)
        short,_,n3 = neighbors(sim[j],labels,refgroups,3)
        text = .5*probs["body"][j]+.3*probs["action"][j]+.2*probs["cue"][j]
        result[i]=dict(near=round(p,7),top=round(top,7),n=n,three=round(short,7),n3=n3,
                       prob=round(float(text),7),**{k:round(float(v[j]),7) for k,v in probs.items()})
    return result
