from data_loader import load_all_data


def test_load_all_data_returns_expected_keys():
    data = load_all_data()
    assert "master_solutions" in data
    assert "satellites" in data
    assert "asset_details" in data
    assert "solution_components" in data
    assert "featured_assets" in data
    assert "asset_extract" in data
    assert "offerings" in data


def test_master_solutions_count():
    data = load_all_data()
    assert len(data["master_solutions"]) == 147


def test_satellites_has_expected_keys():
    data = load_all_data()
    sats = data["satellites"]
    assert "narrative" in sats
    assert "csuite" in sats
    assert "usp" in sats
    assert "components" in sats
    assert "ecosystem" in sats
    assert "sustainability" in sats
    assert "st360" in sats
    assert "client_stories" in sats
    assert "thought_leadership" in sats
    assert "bpm" in sats
    assert "client_journey" in sats
    assert "custom" in sats
    assert "experts" in sats


def test_satellites_keyed_by_uid():
    data = load_all_data()
    narrative = data["satellites"]["narrative"]
    for key in list(narrative.keys())[:3]:
        assert len(key) > 10


def test_asset_details_structure():
    data = load_all_data()
    details = data["asset_details"]
    assert len(details) > 0
    sample_key = next(iter(details))
    assert isinstance(sample_key, tuple)
    assert len(sample_key) == 2


def test_solution_components_keyed_by_solution():
    data = load_all_data()
    components = data["solution_components"]
    assert len(components) > 100


def test_asset_extract_has_assets():
    data = load_all_data()
    extract = data["asset_extract"]
    assert len(extract) > 1000
