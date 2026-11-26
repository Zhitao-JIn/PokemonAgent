"""Treatment hashes identify exact trees and validation permits only additive wiki changes."""

from hashlib import sha256

import pytest

from evals.memory_select import InvalidTreatment, tree_hash, verify_treatment, wiki_hash

UNIT = "units/campaign/main/run/earlier/note.md"
PAGE = "wiki/route.md"


def test_treatment_hashes_cover_the_expected_paths_and_contents() -> None:
    base = {UNIT: "Town", "index.md": "Before"}
    treatment = {**base, PAGE: "路线", "wiki/shop.md": "Shop", "index.md": "After"}
    reordered = dict(reversed(list(treatment.items())))
    expected_page = sha256("路线".encode()).hexdigest()
    expected_shop = sha256(b"Shop").hexdigest()
    expected_wiki = sha256(
        f"{PAGE}\n{expected_page}\nwiki/shop.md\n{expected_shop}\n".encode()
    ).hexdigest()

    assert wiki_hash(base) == "none"
    assert wiki_hash(treatment) == wiki_hash(reordered) == expected_wiki
    assert tree_hash(treatment) == tree_hash(reordered)
    assert tree_hash(treatment) != tree_hash({**treatment, "index.md": "Before"})
    assert wiki_hash(treatment) == wiki_hash({**treatment, "index.md": "Before"})
    assert wiki_hash(treatment) != wiki_hash({**treatment, PAGE: "Elsewhere"})


def test_treatment_accepts_index_regeneration_and_a_new_wiki_page() -> None:
    base = {UNIT: "Town", "index.md": "Before", "wiki/base.md": "Existing"}

    verify_treatment(base, {**base, PAGE: "Route", "index.md": "After"})
    verify_treatment(base, base)


@pytest.mark.parametrize(
    ("path", "replacement"),
    [(UNIT, "Changed"), (UNIT, None), ("knowledge/new.md", "New"), (PAGE, "Changed"), (PAGE, None)],
)
def test_treatment_rejects_changes_outside_the_treatment(
    path: str, replacement: str | None
) -> None:
    base = {UNIT: "Town", "index.md": "Before", PAGE: "Existing"}
    treatment = dict(base)
    if replacement is None:
        treatment.pop(path)
    else:
        treatment[path] = replacement

    with pytest.raises(InvalidTreatment) as error:
        verify_treatment(base, treatment)

    assert path in str(error.value)
