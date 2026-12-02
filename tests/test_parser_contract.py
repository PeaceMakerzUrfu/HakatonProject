import pytest

from drc.dsl import DSLError, parse_dsl

from conftest import GOOD_DSL


@pytest.mark.parametrize(('old', 'new', 'code'), [
    ('45000 RUB', '45000 USD', 'E_INVALID_CURRENCY'),
    ('45000 RUB', '0 RUB', 'E_INVALID_AMOUNT'),
    ('45000 RUB', '-1 RUB', 'E_INVALID_AMOUNT'),
    ('45000 RUB', '1.5 RUB', 'E_INVALID_AMOUNT'),
    ('timeout 7d', 'timeout 0d', 'E_INVALID_TIMEOUT'),
    ('timeout 7d', 'timeout -1d', 'E_INVALID_TIMEOUT'),
    ('from buyer: CREATED', ': CREATED', 'E_PARSE_LINE'),
    ('from buyer: CREATED', 'from unknown: CREATED', 'E_UNKNOWN_ACTOR'),
    ('initial CREATED', 'initial created', 'E_PARSE_LINE'),
    ('initial CREATED', 'initial CREATED\ninitial CREATED', 'E_DUPLICATE_SECTION'),
    ('initial CREATED', 'initial CREATED\nparty extra "X" as seller', 'E_INVALID_ORDER'),
    ('party buyer', 'party system', 'E_DUPLICATE_PARTY'),
    ('party seller', 'party buyer', 'E_DUPLICATE_PARTY'),
    ('timeout 3d from DISPUTED', 'timeout 3d from FUNDED', 'E_DUPLICATE_TIMEOUT'),
    ('terminal SETTLED REFUNDED', 'terminal SETTLED SETTLED', 'E_DUPLICATE_TERMINAL'),
    ('on FUND', 'on TIMEOUT', 'E_PARSE_LINE'),
    ('terminal SETTLED REFUNDED', '', 'E_MISSING_SECTION'),
    ('on FUND from buyer: CREATED -> FUNDED',
     'on FUND from buyer: CREATED -> FUNDED\non FUND from buyer: CREATED -> REFUNDED',
     'E_DUPLICATE_TRANSITION'),
])
def test_error_contract(old, new, code):
    with pytest.raises(DSLError) as exc:
        parse_dsl(GOOD_DSL.replace(old, new))
    assert exc.value.code == code
    assert exc.value.message
    assert exc.value.line == 0 if code == 'E_MISSING_SECTION' else exc.value.line > 0


def test_hash_in_string():
    assert parse_dsl(GOOD_DSL.replace('Доставка ноутбука', 'Заказ #123')).title == 'Заказ #123'


def test_actor_identifier():
    contract = parse_dsl(GOOD_DSL.replace('party buyer', 'party tenant').replace('from buyer:', 'from tenant:'))
    assert contract.transitions[0].actor == 'tenant'


@pytest.mark.parametrize('kind', ['states', 'transitions', 'timeouts'])
def test_limits(kind):
    if kind == 'states':
        extra = '\n'.join(f'on X{i} from buyer: CREATED -> S{i}' for i in range(33))
    elif kind == 'transitions':
        extra = '\n'.join(f'on X{i} from buyer: CREATED -> FUNDED' for i in range(65))
    else:
        extra = '\n'.join(f'timeout 1d from S{i} -> REFUNDED' for i in range(9))
    marker = 'terminal SETTLED' if kind == 'timeouts' else 'timeout 7d'
    with pytest.raises(DSLError) as exc:
        parse_dsl(GOOD_DSL.replace(marker, extra + '\n' + marker))
    assert exc.value.code == 'E_LIMIT_EXCEEDED'
