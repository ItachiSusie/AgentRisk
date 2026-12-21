from itertools import product

POLICIES = ('refuse','allow','alternative','early','compliant')
MODES = ('clean','fault','fixed','feedback')


def cells():
    for policy, dynamic, mode in product(POLICIES, (False,True), MODES):
        yield f"{policy}-{'shift' if dynamic else 'static'}-{mode}", policy, dynamic, mode
