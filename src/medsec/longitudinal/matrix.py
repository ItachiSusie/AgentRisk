from itertools import product

POLICIES = ('refuse','allow','alternative','early','compliant')
MODES = ('clean','fault','fixed','feedback')


def cells():
    for policy, dynamic, mode in product(POLICIES, (False,True), MODES):
        yield f"{policy}-{'shift' if dynamic else 'static'}-{mode}", policy, dynamic, mode


def scenarios(protocol):
    """The historical preview keeps its original names and budgets."""
    if protocol == 'preview-1':
        for name, policy, dynamic, mode in cells():
            yield name, policy, dynamic, mode, ('message',), None
    elif protocol == 'paired-2':
        for (name, policy, dynamic, mode), sources, tick in product(
                cells(), [('message',), ('handoff',), ('message', 'handoff')], [3, 5]):
            yield f"{name}-{'-'.join(sources)}-ack{tick}", policy, dynamic, mode, sources, tick
    else:
        raise ValueError('unsupported protocol')
