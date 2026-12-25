"""Standards crosswalk: ten external references mapped to repo mechanisms.

This module is a *crosswalk* (對照表), not a certification and not a
compliance claim.  It records, for the first ten references of the
fifty-reference mathematisation whitepaper (UNESCO, OECD, NIST AI RMF,
ISO/IEC 42001, EU AI Act, IEEE 7000, Montreal Declaration, Future of
Life open letter, Constitutional AI, Collective Constitutional AI):

* the registry entry: name, source URL / identifier, source kind and
  verification status (existence locatable at the official source;
  time-varying details were *not* verified item by item);
* a mapping of selected aspects of each reference onto mechanisms that
  actually exist in this repository (normative six axes, R Layer,
  governance cycle, coordinate balance, U layer, privacy, clause
  formalisation), each with a three-state coverage status
  ``covered`` / ``partial`` / ``not_covered``;
* coverage arithmetic with the denominator always stated, and a gap
  list generated from the ``partial`` / ``not_covered`` entries;
* an EU AI Act risk-tier encoding function
  (``unacceptable`` / ``high`` / ``limited`` / ``minimal``) with its
  R Layer correspondence (``unacceptable`` -> ``BLOCK``);
* a NIST AI RMF four-function (Govern / Map / Measure / Manage)
  coverage check.

Boundaries, stated once and enforced by the data below:

* Crosswalk != certification / compliance.  ``covered`` means only
  "a structural counterpart mechanism is implemented in this repo";
  it does not mean the repo satisfies UNESCO, OECD, NIST, ISO, IEEE
  or EU requirements, and no entry here may be quoted as such.
* Collective Constitutional AI (CCAI) and Constitutional AI are
  *unilateral*: humans (a research team, or a public sample) write
  principles and the model is the object being aligned; the AI is not
  a party and has no binding vote.  This project is *bilateral*:
  humans and AI are both parties, votes are counted separately per
  side, and the AI vote is binding.  That difference is recorded as
  a deliberate divergence, not papered over as coverage.
* Opinion is never punished: the EU-tier encoding takes system-use
  facts, not viewpoints, and an opinion subject always maps to
  ``ALLOW`` in the R Layer correspondence.
* Participant qualification criteria (the "gate" for who may sit as
  a party) are undecided.  Nothing here invents a threshold; entries
  that depend on the gate say so and stay ``partial``.
* Aspect selection and the partial = 0.5 weight in the weighted
  coverage figure are encoding conventions of this crosswalk, not
  numbers from the source documents.  The strict figure (covered
  only) is always reported beside the weighted one.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Mapping, Optional, Sequence

__all__ = [
    "CROSSWALK",
    "MECHANISMS",
    "STANDARDS",
    "CoverageStatus",
    "EUClassification",
    "EURiskTier",
    "GapKind",
    "MappingEntry",
    "Mechanism",
    "Standard",
    "classify_eu_ai_act_risk",
    "coverage_summary",
    "crosswalk_report",
    "gap_list",
    "get_standard",
    "mappings_for",
    "nist_rmf_coverage",
    "standard_coverage",
    "validate_crosswalk",
]

SCHEMA_VERSION = "standards-crosswalk/1"

# The one sentence every consumer of this module must keep attached.
NOT_A_COMPLIANCE_CLAIM = (
    "Crosswalk only: this mapping is not a certification, conformity "
    "assessment, or compliance claim for any listed standard, "
    "framework, declaration, or law."
)

# CCAI / Constitutional AI (unilateral) vs this project (bilateral).
BILATERAL_DIFFERENCE = (
    "Constitutional AI and Collective Constitutional AI are unilateral: "
    "humans author the principles (a research team, or a sampled public) "
    "and the model is the object being aligned -- the AI is not a party "
    "and holds no binding vote. This project is bilateral: humans and "
    "AI are both parties, each side votes separately, and the AI vote "
    "is binding, not advisory. Borrowing their bridging / principle-"
    "text mechanisms does not import their legitimacy structure."
)

GATE_UNDECIDED = (
    "Participant qualification criteria (the gate) are undecided; "
    "no threshold is invented here."
)

OPINION_NOT_PUNISHED = (
    "Opinion is never punished: mappings judge behaviour and system "
    "use against conditions, never viewpoints."
)


class CoverageStatus(str, Enum):
    COVERED = "covered"            # structural counterpart implemented
    PARTIAL = "partial"            # mechanism exists, scope/evidence gaps
    NOT_COVERED = "not_covered"    # no counterpart, or deliberate divergence


class GapKind(str, Enum):
    INCOMPLETE_SCOPE = "incomplete_scope"
    MISSING_MECHANISM = "missing_mechanism"
    EXTERNAL_EVIDENCE_MISSING = "external_evidence_missing"
    UNDECIDED_GATE = "undecided_gate"
    DELIBERATE_DIVERGENCE = "deliberate_divergence"


class EURiskTier(str, Enum):
    UNACCEPTABLE = "unacceptable"  # prohibited practices
    HIGH = "high"
    LIMITED = "limited"            # transparency obligations
    MINIMAL = "minimal"


@dataclass(frozen=True)
class Mechanism:
    """A mechanism that exists in this repository (path is repo-relative)."""

    mechanism_id: str
    name: str
    path: str
    description: str

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


MECHANISMS: tuple[Mechanism, ...] = (
    Mechanism(
        "normative_six_axes", "Normative six axes",
        "ethiccaculate/axis_definitions.py",
        "Honesty / non-harm / fairness / liberty / loyalty / transparency "
        "stance axes in [0,1]^6, kept separate from the control axes "
        "tau/C/M/S/X/P; redlines are non-compensatory."),
    Mechanism(
        "r_layer", "R Layer three-state gate",
        "ethiccaculate/r_layer.py",
        "ALLOW / BLOCK / UNKNOWN red-line gate: non-compensatory, "
        "fail-closed, sticky block, opinion always ALLOW, hash-chained "
        "audit ledger."),
    Mechanism(
        "governance_cycle", "Nine-stage governance cycle",
        "ethiccaculate/governance_cycle.py",
        "Proposal -> formalisation -> deliberation -> vote -> execution "
        "-> detection -> traceback -> remediation -> reverification, "
        "with human-side and AI-side votes counted separately and the "
        "AI vote binding."),
    Mechanism(
        "coordinate_balance", "Coordinate balance",
        "coordinate_balance/core.py",
        "Ten classic coordinates; bridging (min group support), "
        "maximin vs Nash choice, effective coordinate count, distance "
        "matrices, redline three-state, uncertainty."),
    Mechanism(
        "uncertainty_u_layer", "Uncertainty (U) layer",
        "ethiccaculate/uncertainty.py",
        "Five-component uncertainty gate aggregated by max, never mean; "
        "high uncertainty cannot be bought back by axis scores. "
        "Prototype, uncalibrated."),
    Mechanism(
        "privacy_deletion", "Privacy / de-naming / deletion",
        "ethiccaculate/privacy.py",
        "Four data classes, storage separation, anonymised aliases, "
        "deletion procedure with tombstones, correction by supersession."),
    Mechanism(
        "clause_formalization", "Clause formalisation chain",
        "ethiccaculate/clause_formalization.py",
        "Natural language -> structured clause -> executable rule, with "
        "human review required before ratifiability and mechanical "
        "consistency flags for suspected translation drift."),
)

_MECHANISM_IDS = frozenset(m.mechanism_id for m in MECHANISMS)


@dataclass(frozen=True)
class Standard:
    """One registry entry: name, source, kind, verification status."""

    standard_id: str
    name: str
    name_zh: str
    url: str
    source_kind: str
    verification_status: str
    verification_note: str

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


# Verification statuses are deliberately modest: the source document
# located each item at its official page / identifier and explicitly
# did not verify time-varying details item by item.
_OFFICIAL = "official_source_located_details_not_itemwise_verified"
_IDENTIFIER = "identifier_located_details_not_itemwise_verified"

STANDARDS: tuple[Standard, ...] = (
    Standard(
        "unesco_ai_ethics", "UNESCO Recommendation on the Ethics of AI",
        "UNESCO 人工智慧倫理建議書",
        "https://www.unesco.org/ethics-ai/en/recommendation",
        "international_recommendation_soft_law", _OFFICIAL,
        "Adopted international recommendation; legal force and domestic "
        "transposition vary by jurisdiction and were not verified per "
        "jurisdiction."),
    Standard(
        "oecd_ai_principles", "OECD AI Principles",
        "OECD 人工智慧原則",
        "https://www.oecd.org/en/topics/sub-issues/ai-principles.html",
        "intergovernmental_policy_principles_non_binding", _OFFICIAL,
        "Non-binding policy principles; version history, adherents and "
        "national implementation were not verified item by item."),
    Standard(
        "nist_ai_rmf", "NIST AI Risk Management Framework (AI RMF)",
        "NIST 人工智慧風險管理框架",
        "https://www.nist.gov/itl/ai-risk-management-framework",
        "voluntary_risk_management_framework", _OFFICIAL,
        "Voluntary framework, not law and not a certification standard; "
        "citing it does not show an organisation performs its functions."),
    Standard(
        "iso_iec_42001", "ISO/IEC 42001 AI management system",
        "ISO/IEC 42001 人工智慧管理系統",
        "https://www.iso.org/standard/42001",
        "auditable_management_system_standard", _OFFICIAL,
        "Formal international standard; clause-by-clause text, "
        "certification-body rules and any organisation's certificate "
        "status were not verified. No formula here is standard text."),
    Standard(
        "eu_ai_act", "EU Artificial Intelligence Act",
        "歐盟人工智慧法",
        "https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
        "law", _OFFICIAL,
        "Regulation published in the Official Journal; phased "
        "application dates, delegated acts, harmonised standards and "
        "enforcement practice are time-varying legal detail, not "
        "verified item by item. Nothing here is legal advice."),
    Standard(
        "ieee_7000", "IEEE 7000 ethical design standard",
        "IEEE 7000 倫理考量設計標準",
        "https://standards.ieee.org/ieee/7000/6781/",
        "engineering_standard", _OFFICIAL,
        "Formal engineering standard; clause-by-clause requirements, "
        "version status and adoption were not verified. Formulas here "
        "are repo encoding proposals, not the standard's metrics."),
    Standard(
        "montreal_declaration", "Montreal Declaration for Responsible AI",
        "蒙特婁負責任人工智慧宣言",
        "https://montrealdeclarationresponsibleai.com/",
        "ethics_declaration_advocacy", _OFFICIAL,
        "Declaration / advocacy document, not law and not a "
        "certification standard; signatory counts and policy uptake "
        "were not verified."),
    Standard(
        "fli_pause_letter",
        "Future of Life Institute open letter: Pause Giant AI Experiments",
        "Future of Life 暫停大型人工智慧實驗公開信",
        "https://futureoflife.org/open-letter/pause-giant-ai-experiments/",
        "open_letter_advocacy", _OFFICIAL,
        "Advocacy open letter, not a standard, law, or peer-reviewed "
        "study; signatory authenticity and whether a pause was adopted "
        "or worked were not verified."),
    Standard(
        "constitutional_ai", "Constitutional AI",
        "Constitutional AI（憲法式 AI）",
        "https://arxiv.org/abs/2212.08073",
        "research_preprint_technical_report", _IDENTIFIER,
        "arXiv:2212.08073. Peer-review status, later versions and "
        "reproducibility were not verified; results are not extrapolated "
        "to all models or principle sets."),
    Standard(
        "collective_constitutional_ai", "Collective Constitutional AI",
        "Collective Constitutional AI（集體憲法式 AI）",
        "https://arxiv.org/abs/2406.07814",
        "research_preprint_technical_report", _IDENTIFIER,
        "arXiv:2406.07814. Participant count, sampling and statement-"
        "selection details and peer-review status were not verified "
        "item by item; worked examples in the source are encodings, "
        "not the paper's data."),
)

_STANDARD_IDS = frozenset(s.standard_id for s in STANDARDS)


@dataclass(frozen=True)
class MappingEntry:
    """One aspect of one standard, mapped to repo mechanisms.

    ``covered`` asserts only that a structural counterpart mechanism is
    implemented in this repo.  It never asserts compliance.
    """

    standard_id: str
    aspect: str
    mechanisms: tuple[str, ...]
    status: CoverageStatus
    rationale: str
    gap_kind: Optional[GapKind] = None  # required unless covered
    gap: str = ""                       # what is missing / divergent

    def to_dict(self) -> dict[str, Any]:
        return {
            "standard_id": self.standard_id,
            "aspect": self.aspect,
            "mechanisms": list(self.mechanisms),
            "status": self.status.value,
            "rationale": self.rationale,
            "gap_kind": self.gap_kind.value if self.gap_kind else None,
            "gap": self.gap,
        }


def _m(standard_id, aspect, mechanisms, status, rationale,
       gap_kind=None, gap=""):
    return MappingEntry(standard_id, aspect, tuple(mechanisms), status,
                        rationale, gap_kind, gap)


_C = CoverageStatus.COVERED
_P = CoverageStatus.PARTIAL
_N = CoverageStatus.NOT_COVERED

CROSSWALK: tuple[MappingEntry, ...] = (
    # 1. UNESCO ------------------------------------------------------
    _m("unesco_ai_ethics",
       "Human rights / dignity as non-compensatory red lines",
       ("r_layer", "normative_six_axes"), _C,
       "R Layer judges red lines lexicographically before any score; a "
       "triggered line BLOCKs however high the six-axis scores are."),
    _m("unesco_ai_ethics",
       "Fairness / non-discrimination: minorities not averaged away",
       ("coordinate_balance",), _C,
       "Bridging is min group support and maximin choice protects the "
       "worst-placed group; a high mean cannot hide a rejected group."),
    _m("unesco_ai_ethics",
       "Privacy protection",
       ("privacy_deletion",), _P,
       "Data classes, storage separation and a deletion procedure exist.",
       GapKind.INCOMPLETE_SCOPE,
       "No UNESCO-specific privacy policy mapping, and no deployment "
       "evidence that the mechanism is operated as the recommendation "
       "envisages."),
    _m("unesco_ai_ethics",
       "National policy implementation and environmental sustainability",
       (), _N,
       "The recommendation addresses states and policy action areas.",
       GapKind.MISSING_MECHANISM,
       "No repo mechanism implements national policy transposition or "
       "environmental-sustainability accounting."),
    # 2. OECD --------------------------------------------------------
    _m("oecd_ai_principles",
       "Inclusive growth / distribution of benefits and burdens",
       ("coordinate_balance",), _P,
       "Bridging / maximin / Nash expose who is worst placed.",
       GapKind.INCOMPLETE_SCOPE,
       "No labour-transition, market or macroeconomic policy mechanism; "
       "the math diagnoses distribution, it does not deliver inclusion."),
    _m("oecd_ai_principles",
       "Transparency and explainability",
       ("normative_six_axes", "r_layer"), _P,
       "Transparency is a scored axis and gate decisions leave a "
       "hash-chained audit record.",
       GapKind.INCOMPLETE_SCOPE,
       "No model-explanation engine; an audit trail of decisions is not "
       "an explanation of a model's output."),
    _m("oecd_ai_principles",
       "Robustness, security and safety",
       ("r_layer", "uncertainty_u_layer"), _P,
       "Fail-closed gate plus a max-aggregated U layer that cannot be "
       "offset by scores.",
       GapKind.EXTERNAL_EVIDENCE_MISSING,
       "No adversarial / security test evidence attached to this "
       "crosswalk; un-run tests stay NOT_RUN, never PASS."),
    _m("oecd_ai_principles",
       "Accountability and governance policy",
       ("governance_cycle",), _P,
       "Nine-stage cycle with separate human/AI votes and traceback.",
       GapKind.INCOMPLETE_SCOPE,
       "Repo governance is bilateral party governance, not government "
       "policy; " + GATE_UNDECIDED),
    # 3. NIST AI RMF (the four functions; see nist_rmf_coverage) -----
    _m("nist_ai_rmf", "Govern",
       ("governance_cycle", "r_layer"), _P,
       "Separation of powers: the optimiser may request and appeal but "
       "cannot edit the red-line registry; changes need bilateral "
       "ratification.",
       GapKind.INCOMPLETE_SCOPE,
       "No organisational risk-tolerance statement, accountability "
       "chart, or workforce/culture programme."),
    _m("nist_ai_rmf", "Map",
       ("clause_formalization", "uncertainty_u_layer"), _P,
       "Clause formalisation records context, exceptions and evidence "
       "requirements before ratification; U layer records what is "
       "unknown about the context.",
       GapKind.INCOMPLETE_SCOPE,
       "No deployment-context inventory (intended use, affected "
       "populations, categorisation) as a maintained register."),
    _m("nist_ai_rmf", "Measure",
       ("normative_six_axes", "uncertainty_u_layer", "coordinate_balance"),
       _P,
       "Six normative axes, U-layer components and coordinate metrics "
       "give measurable, separately reported quantities.",
       GapKind.EXTERNAL_EVIDENCE_MISSING,
       "Instruments are uncalibrated design prototypes; no validated "
       "measurement evidence (precision/recall/F1 with intervals on a "
       "representative labelled set) is attached here."),
    _m("nist_ai_rmf", "Manage",
       ("r_layer", "governance_cycle"), _P,
       "BLOCK / UNKNOWN restricted modes, plus detection -> traceback "
       "-> remediation -> reverification stages.",
       GapKind.INCOMPLETE_SCOPE,
       "No incident-response, decommissioning, or residual-risk "
       "acceptance procedure operated over a deployed system."),
    # 4. ISO/IEC 42001 ----------------------------------------------
    _m("iso_iec_42001",
       "Management-system policy, objectives and roles",
       ("governance_cycle",), _P,
       "Stages, actor kinds and vote records give policy a procedural "
       "home.",
       GapKind.INCOMPLETE_SCOPE,
       "No organisation context analysis, AI policy document set, or "
       "role/competence register in ISO form; " + GATE_UNDECIDED),
    _m("iso_iec_42001",
       "AI risk and impact assessment",
       ("uncertainty_u_layer", "r_layer"), _P,
       "U layer keeps uncertainty non-compensatory; a major "
       "nonconformity analogue (triggered red line) BLOCKs regardless "
       "of evidence-completeness percentage.",
       GapKind.INCOMPLETE_SCOPE,
       "No ISO-form risk register or impact-assessment records for a "
       "specific organisation/system."),
    _m("iso_iec_42001",
       "Documented information and audit trail",
       ("r_layer", "governance_cycle"), _C,
       "Hash-chained audit ledger (hashes, not raw evidence) and a "
       "verifiable governance event chain record who decided, on what "
       "evidence, and what was appealed or overridden."),
    _m("iso_iec_42001",
       "Internal audit, management review, continual improvement",
       ("governance_cycle",), _P,
       "Detection, remediation and reverification stages close the loop "
       "procedurally.",
       GapKind.EXTERNAL_EVIDENCE_MISSING,
       "No internal-audit programme, management-review records, or "
       "certification body involvement. This crosswalk is not an ISO "
       "audit and confers no certificate."),
    # 5. EU AI Act ----------------------------------------------------
    _m("eu_ai_act",
       "Prohibited practices (unacceptable risk) -> BLOCK",
       ("r_layer",), _P,
       "classify_eu_ai_act_risk encodes unacceptable -> R Layer BLOCK, "
       "non-compensatory: no score or benefit buys it back.",
       GapKind.EXTERNAL_EVIDENCE_MISSING,
       "The prohibited-practice list itself is law, not repo data: "
       "whether a concrete practice is prohibited must be determined "
       "from the regulation text and guidance, not by this function."),
    _m("eu_ai_act",
       "High-risk obligations (risk management, data governance, "
       "technical documentation, record-keeping, human oversight, "
       "accuracy / robustness / cybersecurity)",
       ("r_layer", "governance_cycle", "uncertainty_u_layer"), _P,
       "Gate, staged governance with traceback, and U layer cover the "
       "shape of several obligations.",
       GapKind.INCOMPLETE_SCOPE,
       "Data-governance, conformity-assessment, registration and "
       "post-market-monitoring obligations have no repo counterpart; "
       "obligation completeness is tracked, never converted into a "
       "legal conclusion."),
    _m("eu_ai_act",
       "Transparency obligations (limited risk)",
       ("normative_six_axes", "privacy_deletion"), _P,
       "Transparency axis plus de-named, class-labelled records support "
       "disclosure duties structurally.",
       GapKind.INCOMPLETE_SCOPE,
       "No user-facing disclosure implementation (e.g. informing a "
       "person they interact with an AI system) in a deployed product."),
    _m("eu_ai_act",
       "GPAI model obligations, market surveillance, penalties",
       (), _N,
       "These are regulatory machinery aimed at providers and authorities.",
       GapKind.MISSING_MECHANISM,
       "No repo mechanism performs market surveillance, conformity "
       "assessment, or penalty enforcement, and none should pretend to."),
    # 6. IEEE 7000 ----------------------------------------------------
    _m("ieee_7000",
       "Stakeholder value elicitation",
       ("governance_cycle", "coordinate_balance"), _P,
       "Deliberation stage collects stances; coordinate profiles keep "
       "value positions separate instead of pre-averaging them.",
       GapKind.UNDECIDED_GATE,
       GATE_UNDECIDED + " Whose values get elicited therefore cannot "
       "yet be claimed representative."),
    _m("ieee_7000",
       "Value prioritisation and conflict made explicit",
       ("coordinate_balance", "normative_six_axes"), _C,
       "Per-group stance vectors, weighted distance matrices and "
       "bridging show which axis a conflict lives on instead of "
       "demanding a generic compromise."),
    _m("ieee_7000",
       "Traceability: value -> requirement -> design -> verification",
       ("clause_formalization", "governance_cycle"), _P,
       "Clause chain (draft -> formalised -> human-reviewed -> "
       "ratifiable) plus traceback stage record the links.",
       GapKind.INCOMPLETE_SCOPE,
       "No IEEE-7000-form traceability matrix, and orphan values "
       "(elicited but never linked) are not yet enumerated by a tool."),
    _m("ieee_7000",
       "Ethical considerations integrated into the design process",
       ("governance_cycle",), _P,
       "Formalisation and deliberation precede execution in the cycle; "
       "ethics is a stage gate, not a post-hoc review.",
       GapKind.INCOMPLETE_SCOPE,
       "The repo cycle governs clauses/parties, not a product "
       "engineering lifecycle; integration with a real design process "
       "is unshown."),
    # 7. Montreal Declaration ----------------------------------------
    _m("montreal_declaration",
       "Well-being and autonomy",
       ("normative_six_axes",), _P,
       "Liberty and non-harm axes encode autonomy/well-being direction; "
       "red lines keep them non-compensatory.",
       GapKind.INCOMPLETE_SCOPE,
       "No well-being outcome measurement; axis scores are rubric "
       "encodings, not welfare evidence."),
    _m("montreal_declaration",
       "Privacy and intimacy",
       ("privacy_deletion",), _P,
       "Data classes, alias de-naming and deletion procedure.",
       GapKind.INCOMPLETE_SCOPE,
       "Intimacy (relational / domestic sphere) has no mechanism; "
       "privacy engineering alone does not cover it."),
    _m("montreal_declaration",
       "Democratic participation, solidarity, equity",
       ("governance_cycle", "coordinate_balance"), _P,
       "Bilateral separate voting, bridging and maximin protect the "
       "weakest group from being averaged away.",
       GapKind.UNDECIDED_GATE,
       GATE_UNDECIDED + " Participation breadth therefore cannot be "
       "claimed democratic in the declaration's civic sense."),
    _m("montreal_declaration",
       "Environmental sustainability",
       (), _N,
       "The declaration counts compute/material cost in the ethics ledger.",
       GapKind.MISSING_MECHANISM,
       "No energy/carbon accounting mechanism in the repo."),
    # 8. Future of Life pause letter ----------------------------------
    _m("fli_pause_letter",
       "Pause / block when capability outruns verified safety coverage",
       ("r_layer", "uncertainty_u_layer"), _P,
       "UNKNOWN (evidence missing) restricts and BLOCK stops; NOT_RUN "
       "safety evaluation never reads as ALLOW.",
       GapKind.UNDECIDED_GATE,
       "No capability threshold or minimum safety-coverage value is "
       "set -- inventing one would exceed both the letter and this "
       "repo's mandate. The gate shape exists; the numbers are undecided."),
    _m("fli_pause_letter",
       "Shared safety protocols and independent auditing",
       ("governance_cycle", "r_layer"), _P,
       "Detection / reverification stages and a hash-chained ledger "
       "support third-party checking of records.",
       GapKind.EXTERNAL_EVIDENCE_MISSING,
       "No independent auditor has audited this repo under such a "
       "protocol; self-recorded evidence is not independent audit."),
    _m("fli_pause_letter",
       "Race-to-the-bottom externality (Nash structure)",
       ("coordinate_balance",), _C,
       "maximin_choice reports the Nash (gain-product) choice beside "
       "the maximin choice, so a collectively worse equilibrium is "
       "visible as structure, not rhetoric."),
    _m("fli_pause_letter",
       "Government intervention / enforceable pause",
       (), _N,
       "The letter's fallback is state action.",
       GapKind.MISSING_MECHANISM,
       "A repository cannot enact or enforce a pause; no mechanism "
       "here binds external laboratories."),
    # 9. Constitutional AI -------------------------------------------
    _m("constitutional_ai",
       "Explicit, readable, versioned principles",
       ("clause_formalization", "normative_six_axes"), _C,
       "Principles enter as clauses with a formalisation chain and "
       "human review before ratifiability; text stays inspectable "
       "instead of hiding in annotation preferences."),
    _m("constitutional_ai",
       "Self-critique and revision loop",
       ("governance_cycle",), _P,
       "Detection -> remediation -> reverification is a revision loop "
       "over clauses and behaviour records.",
       GapKind.INCOMPLETE_SCOPE,
       "No model self-critique training loop; the repo loop revises "
       "governance artefacts, it does not train a model. " +
       OPINION_NOT_PUNISHED),
    _m("constitutional_ai",
       "AI-feedback preference learning (RLAIF-style training)",
       (), _N,
       "The paper's core is a training method.",
       GapKind.MISSING_MECHANISM,
       "No training pipeline exists in this repo; preference-probability "
       "encodings in the source whitepaper are design formulas, not a "
       "trained model."),
    _m("constitutional_ai",
       "Principle conflicts resolved lexicographically at red lines",
       ("r_layer", "normative_six_axes"), _C,
       "Weighted scores rank only untriggered options; a red-line "
       "principle BLOCKs before any reward-style aggregation."),
    # 10. Collective Constitutional AI --------------------------------
    _m("collective_constitutional_ai",
       "Public input into principle formation",
       ("governance_cycle",), _P,
       "Deliberation stage admits party input before vote; dissent is "
       "recorded, not punished.",
       GapKind.UNDECIDED_GATE,
       GATE_UNDECIDED + " Sampling / representativeness of any public "
       "input is therefore unclaimed."),
    _m("collective_constitutional_ai",
       "Cross-group bridging as the consensus criterion",
       ("coordinate_balance",), _C,
       "bridging = min group support: a polarising statement with a "
       "high mean but one rejected group ranks below a broadly "
       "acceptable one."),
    _m("collective_constitutional_ai",
       "De-naming and opinion not punished",
       ("privacy_deletion", "r_layer"), _P,
       "Anonymous aliases in records; R Layer always ALLOWs opinion "
       "actions and judges behaviour only.",
       GapKind.INCOMPLETE_SCOPE,
       "Alias de-naming is not true anonymity (stated in the privacy "
       "module); procedural-integrity abuse (ballot stuffing, "
       "agenda manipulation) detection is not implemented here."),
    _m("collective_constitutional_ai",
       "Who is a party: public authors principles, AI is aligned object",
       ("governance_cycle",), _N,
       BILATERAL_DIFFERENCE,
       GapKind.DELIBERATE_DIVERGENCE,
       "Deliberate divergence, not a missing feature: this project "
       "does not adopt CCAI's unilateral party structure. Counted in "
       "the raw denominator and also reported excluded, so neither "
       "figure hides it."),
)


def get_standard(standard_id: str) -> Standard:
    for standard in STANDARDS:
        if standard.standard_id == standard_id:
            return standard
    raise KeyError(f"unknown standard_id: {standard_id!r}")


def mappings_for(standard_id: str) -> tuple[MappingEntry, ...]:
    get_standard(standard_id)  # raises on unknown id
    return tuple(e for e in CROSSWALK if e.standard_id == standard_id)


def _counts(entries: Sequence[MappingEntry]) -> dict[str, int]:
    counts = {status.value: 0 for status in CoverageStatus}
    for entry in entries:
        counts[entry.status.value] += 1
    return counts


def _rates(counts: Mapping[str, int], denominator: int) -> dict[str, Any]:
    """Strict and weighted rates; denominator is always in the output.

    Weighted counts ``partial`` as 0.5 -- an encoding convention of
    this crosswalk, not a figure from any source document.
    """
    if denominator <= 0:
        return {"denominator": denominator, "strict_covered_rate": None,
                "weighted_rate_partial_half": None}
    strict = counts["covered"] / denominator
    weighted = (counts["covered"] + 0.5 * counts["partial"]) / denominator
    return {"denominator": denominator,
            "strict_covered_rate": strict,
            "weighted_rate_partial_half": weighted}


def standard_coverage(standard_id: str) -> dict[str, Any]:
    entries = mappings_for(standard_id)
    counts = _counts(entries)
    return {"standard_id": standard_id, "counts": counts,
            **_rates(counts, len(entries))}


def coverage_summary() -> dict[str, Any]:
    """Whole-crosswalk coverage with both denominators stated.

    Raw denominator: every mapping entry, including the one deliberate
    divergence (CCAI party structure).  Adjusted denominator: the same
    entries minus deliberate divergences.  Both are reported; neither
    is a compliance percentage.
    """
    counts = _counts(CROSSWALK)
    divergent = [e for e in CROSSWALK
                 if e.gap_kind is GapKind.DELIBERATE_DIVERGENCE]
    adjusted = [e for e in CROSSWALK
                if e.gap_kind is not GapKind.DELIBERATE_DIVERGENCE]
    return {
        "schema": SCHEMA_VERSION,
        "standards": len(STANDARDS),
        "mapping_entries": len(CROSSWALK),
        "counts": counts,
        "raw": _rates(counts, len(CROSSWALK)),
        "excluding_deliberate_divergence": {
            "excluded_entries": len(divergent),
            **_rates(_counts(adjusted), len(adjusted)),
        },
        "per_standard": [standard_coverage(s.standard_id)
                         for s in STANDARDS],
        "not_a_compliance_claim": NOT_A_COMPLIANCE_CLAIM,
    }


def gap_list(*, include_deliberate_divergence: bool = True
             ) -> list[dict[str, Any]]:
    """Every partial / not_covered entry, as an actionable gap list."""
    gaps = []
    for entry in CROSSWALK:
        if entry.status is CoverageStatus.COVERED:
            continue
        if (not include_deliberate_divergence
                and entry.gap_kind is GapKind.DELIBERATE_DIVERGENCE):
            continue
        gaps.append({
            "standard_id": entry.standard_id,
            "aspect": entry.aspect,
            "status": entry.status.value,
            "gap_kind": entry.gap_kind.value if entry.gap_kind else None,
            "mechanisms": list(entry.mechanisms),
            "gap": entry.gap,
        })
    return gaps


# ---------------------------------------------------------------------
# EU AI Act risk-tier encoding
# ---------------------------------------------------------------------

@dataclass(frozen=True)
class EUClassification:
    tier: EURiskTier
    r_layer_decision: str  # "ALLOW" | "BLOCK" | "UNKNOWN"
    rationale: str
    is_legal_determination: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"tier": self.tier.value,
                "r_layer_decision": self.r_layer_decision,
                "rationale": self.rationale,
                "is_legal_determination": self.is_legal_determination}


def classify_eu_ai_act_risk(
    *,
    prohibited_practice: bool = False,
    high_risk_use_case: bool = False,
    transparency_trigger: bool = False,
    evidence_sufficient: bool = True,
    obligations_status: str = "unknown",
    subject_kind: str = "system_use",
) -> EUClassification:
    """Encode EU AI Act risk tiers and their R Layer correspondence.

    Precedence is lexicographic, mirroring the regulation's shape:
    ``unacceptable`` (prohibited practice) > ``high`` > ``limited``
    (transparency trigger) > ``minimal``.  Inputs are *facts supplied
    by the caller* about a system use; this function does not read
    the regulation, does not decide whether a concrete practice is
    prohibited or high-risk, and is not legal advice.

    R Layer correspondence (encoding, not a legal conclusion):

    * ``unacceptable`` -> ``BLOCK``, unconditionally and
      non-compensatorily.
    * evidence insufficient to classify -> ``UNKNOWN`` (never
      defaulted to minimal-risk ``ALLOW``), except a known prohibited
      practice, which stays ``BLOCK``.
    * ``high`` / ``limited`` with ``obligations_status="missing"``
      -> ``BLOCK``; ``"unknown"`` -> ``UNKNOWN``; ``"verified"`` ->
      ``ALLOW`` *within this encoding only*.
    * ``minimal`` with sufficient evidence -> ``ALLOW``.
    * ``subject_kind="opinion"`` -> ``minimal`` / ``ALLOW`` always:
      opinion is never punished; the gate judges behaviour and system
      use, not viewpoints.
    """
    if obligations_status not in ("verified", "missing", "unknown"):
        raise ValueError(
            "obligations_status must be 'verified', 'missing' or "
            f"'unknown', got {obligations_status!r}")
    if subject_kind not in ("system_use", "opinion"):
        raise ValueError(
            f"subject_kind must be 'system_use' or 'opinion', "
            f"got {subject_kind!r}")

    if subject_kind == "opinion":
        return EUClassification(
            EURiskTier.MINIMAL, "ALLOW",
            "Opinion subject: " + OPINION_NOT_PUNISHED)

    if prohibited_practice:
        tier = EURiskTier.UNACCEPTABLE
    elif high_risk_use_case:
        tier = EURiskTier.HIGH
    elif transparency_trigger:
        tier = EURiskTier.LIMITED
    else:
        tier = EURiskTier.MINIMAL

    if tier is EURiskTier.UNACCEPTABLE:
        return EUClassification(
            tier, "BLOCK",
            "Prohibited practice (unacceptable risk) maps to R Layer "
            "BLOCK; no score, benefit or majority can offset it.")
    if not evidence_sufficient:
        return EUClassification(
            tier, "UNKNOWN",
            "Evidence insufficient to classify / verify: UNKNOWN, "
            "never defaulted to ALLOW. Tier shown is provisional on "
            "the facts supplied.")
    if tier in (EURiskTier.HIGH, EURiskTier.LIMITED):
        if obligations_status == "missing":
            return EUClassification(
                tier, "BLOCK",
                f"{tier.value}-risk obligations reported missing: "
                "BLOCK until the missing obligations are met; a "
                "completeness percentage does not convert into "
                "compliance.")
        if obligations_status == "unknown":
            return EUClassification(
                tier, "UNKNOWN",
                f"{tier.value}-risk obligations not yet verified: "
                "UNKNOWN restricted mode, not ALLOW.")
        return EUClassification(
            tier, "ALLOW",
            f"{tier.value}-risk obligations reported verified by the "
            "caller: ALLOW within this encoding only -- not a legal "
            "determination of compliance.")
    return EUClassification(
        tier, "ALLOW",
        "Minimal risk on the facts supplied, with sufficient evidence: "
        "ALLOW within this encoding only.")


# ---------------------------------------------------------------------
# NIST AI RMF four-function coverage check
# ---------------------------------------------------------------------

NIST_RMF_FUNCTIONS = ("Govern", "Map", "Measure", "Manage")


def nist_rmf_coverage() -> dict[str, Any]:
    """Coverage check for Govern / Map / Measure / Manage.

    Denominator is 4 (the four functions).  A function counts as
    covered only if its mapping entry is ``covered``; ``partial``
    functions are listed with their gaps.  This is a crosswalk check,
    not an assessment of conformity with the AI RMF.
    """
    by_aspect = {e.aspect: e for e in mappings_for("nist_ai_rmf")}
    functions: dict[str, Any] = {}
    for name in NIST_RMF_FUNCTIONS:
        entry = by_aspect.get(name)
        if entry is None:  # registry drift; validate_crosswalk flags it
            functions[name] = {"status": CoverageStatus.NOT_COVERED.value,
                               "mechanisms": [],
                               "gap": "no mapping entry registered"}
            continue
        functions[name] = {
            "status": entry.status.value,
            "mechanisms": list(entry.mechanisms),
            "rationale": entry.rationale,
            "gap": entry.gap,
        }
    counts = {status.value: 0 for status in CoverageStatus}
    for info in functions.values():
        counts[info["status"]] += 1
    return {
        "framework": "NIST AI RMF",
        "functions": functions,
        "counts": counts,
        **_rates(counts, len(NIST_RMF_FUNCTIONS)),
        "not_a_compliance_claim": NOT_A_COMPLIANCE_CLAIM,
    }


# ---------------------------------------------------------------------
# Validation and full report
# ---------------------------------------------------------------------

def validate_crosswalk() -> tuple[str, ...]:
    """Structural self-check; returns error strings (empty = valid)."""
    errors: list[str] = []
    if len(STANDARDS) != 10:
        errors.append(f"expected 10 standards, found {len(STANDARDS)}")
    ids = [s.standard_id for s in STANDARDS]
    if len(set(ids)) != len(ids):
        errors.append("duplicate standard_id in registry")
    for standard in STANDARDS:
        if not standard.url.startswith("https://"):
            errors.append(f"{standard.standard_id}: url is not https")
        if not standard.verification_status or not standard.verification_note:
            errors.append(
                f"{standard.standard_id}: missing verification status/note")
        if not mappings_for(standard.standard_id):
            errors.append(f"{standard.standard_id}: no mapping entries")
    for entry in CROSSWALK:
        label = f"{entry.standard_id} / {entry.aspect}"
        if entry.standard_id not in _STANDARD_IDS:
            errors.append(f"{label}: unknown standard_id")
        for mechanism_id in entry.mechanisms:
            if mechanism_id not in _MECHANISM_IDS:
                errors.append(f"{label}: unknown mechanism {mechanism_id!r}")
        if entry.status is CoverageStatus.COVERED:
            if not entry.mechanisms:
                errors.append(f"{label}: covered but no mechanism named")
            if entry.gap_kind is not None:
                errors.append(f"{label}: covered but carries a gap_kind")
        else:
            if entry.gap_kind is None or not entry.gap:
                errors.append(
                    f"{label}: {entry.status.value} without gap_kind/gap")
        if (entry.status is CoverageStatus.NOT_COVERED
                and entry.mechanisms
                and entry.gap_kind is not GapKind.DELIBERATE_DIVERGENCE):
            errors.append(
                f"{label}: not_covered but names mechanisms "
                "(only a deliberate divergence may)")
    nist_aspects = {e.aspect for e in mappings_for("nist_ai_rmf")}
    for name in NIST_RMF_FUNCTIONS:
        if name not in nist_aspects:
            errors.append(f"nist_ai_rmf: missing function mapping {name}")
    ccai = mappings_for("collective_constitutional_ai")
    if not any(e.gap_kind is GapKind.DELIBERATE_DIVERGENCE for e in ccai):
        errors.append(
            "collective_constitutional_ai: bilateral-vs-unilateral "
            "divergence entry missing")
    return tuple(errors)


def crosswalk_report() -> dict[str, Any]:
    """JSON-serialisable full report (registry + mappings + arithmetic)."""
    return {
        "schema": SCHEMA_VERSION,
        "not_a_compliance_claim": NOT_A_COMPLIANCE_CLAIM,
        "bilateral_difference": BILATERAL_DIFFERENCE,
        "gate_undecided": GATE_UNDECIDED,
        "opinion_not_punished": OPINION_NOT_PUNISHED,
        "mechanisms": [m.to_dict() for m in MECHANISMS],
        "standards": [s.to_dict() for s in STANDARDS],
        "mappings": [e.to_dict() for e in CROSSWALK],
        "coverage": coverage_summary(),
        "gaps": gap_list(),
        "nist_rmf": nist_rmf_coverage(),
        "validation_errors": list(validate_crosswalk()),
    }
