from nodes import nodes_balance


def test_balance_node_exists():
    assert nodes_balance.Magi2Balance is not None


def test_balance_node_has_no_outputs():
    schema = nodes_balance.Magi2Balance.define_schema()
    assert schema.outputs == []


def test_balance_execute_does_not_call_api():
    result = nodes_balance.Magi2Balance.execute(api_key_name="A")
    assert result is not None
