"""The errors M-JUDGE raises."""

from __future__ import annotations

from aeh.prov import MalformedResponseError


class IsolationViolation(Exception):
    """A request contains something outside the whitelist (design §3.10, §7.2 Rule 1). Raised by
    `assert_isolated`; building a request refuses earlier where it can."""


class JudgmentError(Exception):
    """No legal verdict could be produced: the attempts ran out, the reply was malformed, or the
    band is not a declared one. There is no fallback band and no default verdict anywhere
    (NFR-JUDGE-05): a broken judge must fail visibly, never grade confidently."""


class CompositeUnitError(JudgmentError):
    """A work unit names a composite (`evidence_sum`) criterion (FR-JUDGE-38, ADR-39). A composite
    has no band set to judge — its points are its aspects' sum — so enumeration never creates
    such a unit; one found in the ledger (a hand-corrupted store) is refused before any
    transport call, and its failures quarantine it like a malformed unit's."""


class UnverifiableDocumentError(MalformedResponseError):
    """A citing reply cannot be verified because the canonical document cannot be resolved.

    A quote that is merely absent from a readable document is dropped to an uncited verdict
    (the `/7` quote-location rule); an unresolvable document is different: nothing can be
    checked, so the reply is refused fail-closed (`FR-INTEG-01`, `FR-JUDGE-17`)."""
