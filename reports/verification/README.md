# Software verification reports

Files in this directory are immutable software/numerical verification artifacts. They are necessary engineering evidence, not scientific Gate decisions or paper evidence.

The required provenance sequence is:

1. commit the source, configuration, and tests;
2. start from that clean commit;
3. generate the report once with the versioned runner;
4. verify source hashes and absence of local absolute paths or credentials;
5. add the report in a separate evidence commit without rewriting its recorded source commit.

`PASSED_WITH_BLOCKED_SCOPE` means every implemented required check passed while an explicitly excluded scope remains blocked. It must not be shortened to `PASSED`, and it cannot transition G3 automatically.
