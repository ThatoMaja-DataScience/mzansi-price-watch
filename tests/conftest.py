from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def takealot_page() -> dict:
    """A trimmed Takealot search response. The structure matches a real
    api.takealot.com/rest/v-1-12-0/searches/products response; values are edited."""
    return json.loads((FIXTURES / "takealot_search_page.json").read_text())


@pytest.fixture
def search_terms_file(tmp_path: Path) -> Path:
    p = tmp_path / "terms.yml"
    p.write_text(
        "source: takealot\nmax_pages_per_term: 2\nterms:\n"
        "  - { term: 'air fryer', category: 'Small Appliances' }\n"
        "  - { term: 'kettle', category: 'Small Appliances' }\n"
        "  - { term: 'laptop', category: 'Computers' }\n"
    )
    return p
