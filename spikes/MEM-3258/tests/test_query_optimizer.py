from query_optimizer import optimize_query


def test_optimize_query_returns_list():
    result = optimize_query("What solutions help with banking?", use_llm=False)
    assert isinstance(result, list)
    assert len(result) >= 1
    assert "banking" in result[0].lower()


def test_optimize_query_strips_noise():
    result = optimize_query(
        "I'm meeting a client next week and I really need to figure out what we can pitch them about supply chain",
        use_llm=False,
    )
    assert isinstance(result, list)
    assert len(result) >= 1
