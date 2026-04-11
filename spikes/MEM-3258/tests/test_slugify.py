from slugify import slugify


def test_basic_slugify():
    assert slugify("Energy Enterprise Transformation on SAP Technologies") == "energy-enterprise-transformation-on-sap-technologies"


def test_special_characters():
    assert slugify("Generative AI (Greater China)") == "generative-ai-greater-china"


def test_leading_trailing_hyphens():
    assert slugify("  --Hello World--  ") == "hello-world"


def test_consecutive_special_chars():
    assert slugify("AI & ML / Data Science") == "ai-ml-data-science"
