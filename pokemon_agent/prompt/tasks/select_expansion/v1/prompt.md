Select memory records that could add useful evidence for the stated purpose.

Use only the directory entries shown below. Choose at most the stated number of ids, and do not
choose an id that has already been expanded. Directory metadata is a guide for relevance; do not
invent facts that are not present in it. If the available information is sufficient, return an empty
list.

Return exactly one JSON object with exactly these fields:
{"expand": ["<directory-id>"], "reason": "<brief audit reason>"}

The expand value must be a list of directory ids. The reason is one short sentence for audit only.
