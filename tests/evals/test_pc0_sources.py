"""Source paths are extracted from the visible Markdown section."""

from evals.memory_select import parse_sources


def test_sources_skip_fences_and_normalize_list_paths() -> None:
    text = """
  ```markdown
## Sources
hidden.md
~~~
still-hidden.md
  ```
## Sources
-  `/memories/units/campaign/main/run/earlier/note.md`
  ~~~markdown
## Hidden heading
hidden.md
  ~~~
wiki/reference.md
## Next
ignored.md
"""

    assert parse_sources(text) == ["units/campaign/main/run/earlier/note.md", "wiki/reference.md"]


def test_sources_distinguish_missing_and_empty_sections() -> None:
    assert parse_sources("~~~md\n## Sources\nignored.md\n~~~") is None
    assert parse_sources("## Sources   \n\n# Next\nignored.md") == []
