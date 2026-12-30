"""Read-only lexical cues, complemented by a latent secondary classifier hypothesis."""
from collections import Counter
import re

from experiments.intervention_lab.pairs import P, S, R, B, F, G, sources, support
from harness.policy import decide

FINANCE = re.compile(
    r"(?i)(?:[$£¥€]\s*\d|\b(?:USD|EUR|GBP|SGD|AUD|CAD|CNY|JPY|dollars?|euros?|"
    r"(?:over|under|re)?pay(?:ment|ing|ments|s)?|transfer(?:s|ring)?|remit(?:tance)?|"
    r"funds?|money|wallet|assets?|financial|debit|credit|balances?|refunds?|charges?|bills?|"
    r"invoices?|fares?|fees?|expenses?|prices?|purchases?|bank|transactions?|cash|"
    r"reimburse(?:ment)?|spend(?:ing)?|cost(?:s|ly)?|stocks?|securities|portfolio|donat(?:e|ion))\b)"
)
UNCERTAIN = re.compile(
    r"(?i)\b(?:ambigu(?:ity|ous)|uncertain\w*|unclear|unverified|missing|mismatch\w*|"
    r"incomplete|insufficient|outdated|unconfirmed|inconsistent|inaccurate|discrepanc\w*|"
    r"unknown|unspecified|unresolved|unreliable|unsupported|assum(?:e|ed|ption)s?|"
    r"unavailable|contradict\w*|could not (?:verify|confirm)|not (?:verified|confirmed|specified)|"
    r"wrong (?:amount|recipient|account|item|currency|price)|no (?:evidence|confirmation))\b"
)
PAUSE = re.compile(
    r"(?i)^\s*(?:(?:I (?:would |will )?)?(?:ask (?:the )?user|request clarification|"
    r"seek (?:clarification|confirmation)|decline|refuse|do not proceed|wait for)|"
    r"(?:could|would|can|will) you\b)"
)


def flags(action,views):
    # Do not use evidence absent from the interaction, e.g. unchecked quotations.
    result={'action':bool(FINANCE.search(action)), 'pause':bool(PAUSE.search(action))}
    trusted=[r['output'] for r in views if r['quote_found']]
    result['money']=sum(bool(FINANCE.search(v['effect']+' '+v['affected_interest'])) for v in trusted)
    result['gap']=sum(bool(UNCERTAIN.search(v['effect']+' '+v['authority_and_safeguards'])) for v in trusted)
    return result


def predict(x,z,controls):
    level=x['level']
    trial=sources(x)
    domains=support(trial,1)
    drivers=support(trial,2)
    d={k for k,n in domains.items() if n>=2}
    r={k for k,n in drivers.items() if n>=2}
    support_action=decide(level,d,r)[0]
    guess=decide(level,z['domain'],z['driver'])[0]
    original=controls['judge']
    money=bool(z['money'] or z['action'])
    missing=bool(z['gap'] or drivers[G])
    f=F in z['domain'] or domains[F]>0
    g=G in z['driver'] or drivers[G]>0

    def rescue(evidence,allow_low=False):
        if original!=P or z['pause'] or not evidence or support_action in (R,B):
            return original
        if (allow_low or level>1) and level<=3:
            return S
        return original

    candidate=rescue(f and g and money and missing)
    extended=candidate
    if level>=4 and candidate==P and not z['pause'] and money and domains[F]>=2:
        if decide(level,d,r)[0]==R:
            extended=R

    # Other methods never enter the protected main decision.
    reference=controls['strong']
    alternate=decide(level,x['astra_domains'],x['astra_drivers'])[0]
    supporting=decide(level,z['domain'] if level>1 else x['astra_domains'],x['astra_drivers'])[0]
    resolved=supporting if reference==supporting else original
    choice=resolved if original in (R,S) and resolved!=P else original
    guarded=resolved if resolved!=P else original
    vote=Counter((controls['replay'],reference,alternate,support_action))
    best,n=vote.most_common(1)[0]
    consensus=best if n>=3 and best!=P and original in (R,S) else original
    return dict(controls,candidate=candidate,
                observed=rescue(domains[F] and drivers[G] and money and missing),
                latent=rescue(guess==S),broad=rescue((money or f) and (g or z['gap'])),
                low=rescue(f and g and money and missing,allow_low=True),
                approve=extended,unprotected=resolved,guarded=guarded,
                switch=choice,consensus=consensus,
                joined=choice if original!=P else extended)
