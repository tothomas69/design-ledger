"""Static definition of the DesignLedger intake template.

This module is the single source of truth for the *structure* of an
architecture feature-request: the groups, the sections within each group,
and each section's requirement level. It also carries the default guidance
content (purpose, example, rubric) for every section.

Why the structure lives in code rather than the database:
        The set of sections and their grouping is a stable contract that the
        rest of the application (data model, report renderer, QA engine) is
        built against. Encoding it here means a malformed template fails at
        import time instead of producing subtly broken submissions at runtime.

Why the guidance content *also* lives here, despite being editable:
        These purpose/example/rubric strings are the seed defaults. The editable
        content store (see ContentProvider, added later) overrides them at run
        time. Keeping the defaults here guarantees the app is fully functional
        with no external content files present.

The models are frozen: the template is immutable once constructed. Any attempt
to mutate it, or to define two sections with the same code, raises at import.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Requirement(str, Enum):
	"""How mandatory a section is within a fully-populated template.

	REQUIRED        Always expected; seeded as included in every profile.
	CONDITIONAL     Applies only in certain designs; opt-in per profile.
	OPTIONAL        Nice-to-have; opt-in per profile.
	"""

	REQUIRED = "required"
	CONDITIONAL = "conditional"
	OPTIONAL = "optional"


class Group(str, Enum):
	"""Top-level grouping of sections, matching the intake template.

	The value is the single-letter code used in section codes (A1, B2, ...)
	and as the stable database key. Display names live in GROUP_TITLES.
	"""

	FEATURE_BUSINESS = "A"
	TECHNICAL = "B"
	NON_FUNCTIONAL = "C"
	DELIVERY = "D"
	RESOURCE_COST = "E"
	RESOLUTION = "F"
	GOVERNANCE = "G"
	AGENTIC = "H"


GROUP_TITLES: dict[Group, str] = {
	Group.FEATURE_BUSINESS: "Feature & Business Layer",
	Group.TECHNICAL: "Technical & Architectural Layer",
	Group.NON_FUNCTIONAL: "Non-Functional Requirements",
	Group.DELIVERY: "Delivery & Operational Layer",
	Group.RESOURCE_COST: "Resource & Cost",
	Group.RESOLUTION: "Resolution & Process",
	Group.GOVERNANCE: "Governance & Review Required",
	Group.AGENTIC: "Agentic AI",
}


GROUP_DESCRIPTIONS: dict[Group, str] = {
	Group.FEATURE_BUSINESS: "What it is · Why it matters · Who cares",
	Group.TECHNICAL: "Fit · Feasibility · Dependencies · Data",
	Group.NON_FUNCTIONAL: "Performance · Availability · Observability · Security",
	Group.DELIVERY: "Effort · Rollout · Reversibility · Toil · Testing",
	Group.RESOURCE_COST: "Infrastructure · Team capacity · Licensing",
	Group.RESOLUTION: "Unknowns · Success metrics · Docs · Spikes",
	Group.GOVERNANCE: "Flag early — don't let reviews become late-stage blockers",
	Group.AGENTIC: "Autonomy · Tool surface · Injection · Human oversight",
}


class Section(BaseModel):
	"""A single question within the intake template.

	Attributes:
	        code            Stable identifier, e.g. "A1". Used as the database
	                        key and to correlate answers to definitions.
	        group           Which top-level group this section belongs to.
	        name            Short human-readable section title.
	        requirement     How mandatory this section is.
	        purpose         Default guidance: why this section exists and what
	                        a good answer accomplishes.
	        example         Default worked example of a strong answer.
	        rubric          The elements a strong answer must contain. Used by
	                        the QA engine as the grading checklist, and by the
	                        rules pass as required-keyword hints.
	"""

	model_config = ConfigDict(frozen=True)

	code: str = Field(min_length=2, max_length=4)
	group: Group
	name: str = Field(min_length=1)
	requirement: Requirement
	purpose: str = Field(min_length=1)
	example: str = Field(min_length=1)
	rubric: tuple[str, ...] = Field(min_length=1)

	@model_validator(mode="after")
	def code_must_start_with_group_letter(self) -> Section:
		"""Guard against a section being filed under the wrong group.

		The first character of the code must match the group's letter,
		so "B3" can never accidentally be placed in group A.
		"""
		expected = self.group.value
		actual = self.code[0]
		assert actual == expected, (
			f"Section code {self.code!r} starts with {actual!r} "
			f"but is assigned to group {self.group.name} ({expected!r})"
		)
		return self


# ---------------------------------------------------------------------------
# Group A — Feature & Business Layer
# ---------------------------------------------------------------------------

_GROUP_A: tuple[Section, ...] = (
	Section(
		code="A1",
		group=Group.FEATURE_BUSINESS,
		name="Feature Description",
		requirement=Requirement.REQUIRED,
		purpose=(
			"A tight 2-4 sentence statement of what the feature is and what it "
			"does. Product should be able to read this alone and immediately grasp "
			"scope. Describe behaviour and outcome, not mechanism."
		),
		example=(
			"Integrate an ML-based alert scoring layer that ranks incoming security "
			"alerts by predicted severity and analyst-action likelihood, surfacing "
			"high-confidence alerts and suppressing likely false positives. All "
			"inference runs against a locally-hosted model to preserve data sovereignty."
		),
		rubric=(
			"States what the feature is in one or two sentences",
			"States the outcome or benefit, not just the mechanism",
			"Is scoped tightly enough to grasp without implementation detail",
			"Avoids vague filler such as 'improve things' or 'make it better'",
		),
	),
	Section(
		code="A2",
		group=Group.FEATURE_BUSINESS,
		name="Use Cases",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Who uses this, in what context, and what they are trying to accomplish. "
			"Use Actor + Goal format. Aim for 3-5 cases that cover the meaningful "
			"breadth of the feature's audience, not exhaustive edge cases."
		),
		example=(
			"As an Alert Analyst, I want the dashboard to surface my highest-probability "
			"true positives first so I can investigate critical threats before noise. "
			"As a SOC Manager, I want triage accuracy metrics over time so I can evaluate "
			"model performance."
		),
		rubric=(
			"Provides at least three distinct use cases",
			"Each case uses an Actor + Goal structure",
			"Actors are specific roles, not a generic 'user'",
			"Cases cover a meaningful breadth of the audience",
		),
	),
	Section(
		code="A3",
		group=Group.FEATURE_BUSINESS,
		name="Strategic Alignment",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Maps the feature to roadmap themes, OKRs, or organisational goals. Product "
			"needs to know why now and why us. Without this, even a sound feature gets "
			"deprioritised against items that visibly move a metric."
		),
		example=(
			"Aligns to the FY25 Q3 objective 'Reduce analyst burnout and improve detection "
			"fidelity' and the product theme 'Intelligent Automation.' Addresses the top-3 "
			"pain point from the Q2 customer advisory board and supports the enterprise "
			"retention OKR."
		),
		rubric=(
			"Names a specific roadmap theme, OKR, or organisational goal",
			"Explains why now is the right time",
			"Connects the feature to a measurable business outcome",
			"Avoids vague alignment claims with no named objective",
		),
	),
	Section(
		code="A4",
		group=Group.FEATURE_BUSINESS,
		name="Priority / Forcing Function",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Is there a compliance deadline, competitive pressure, contractual obligation, "
			"or customer SLA that creates real urgency? Without a forcing function, product "
			"will legitimately park this in favour of items that have one. Be honest."
		),
		example=(
			"Medium-High. Three enterprise renewals in Q4 cite 'AI-assisted triage' as a "
			"vendor selection criterion. Primary competitor shipped a comparable feature in "
			"March. No hard regulatory deadline, but commercial risk compounds each quarter "
			"this ships late."
		),
		rubric=(
			"States a priority level",
			"Names a specific forcing function (deadline, competitor, renewal, regulation)",
			"Is honest about the absence of urgency where none exists",
			"Ties urgency to a concrete event or date where possible",
		),
	),
	Section(
		code="A5",
		group=Group.FEATURE_BUSINESS,
		name="Stakeholder Map",
		requirement=Requirement.CONDITIONAL,
		purpose=(
			"Who benefits, who is affected, and who holds veto or approval authority. "
			"Especially critical for features that cross team boundaries, touch external "
			"customers, or require sign-off from compliance, legal, or governance."
		),
		example=(
			"Beneficiaries: Alert Analysts, SOC Managers, enterprise customers. Affected "
			"teams: Platform Engineering, Data/ML, Customer Success. Veto/approval: CISO "
			"(data handling), AIGB (AI governance review), Legal (if model output appears "
			"in contractual deliverables)."
		),
		rubric=(
			"Identifies beneficiaries",
			"Identifies affected teams",
			"Names who holds approval or veto authority",
			"Notes external stakeholders where the feature is customer-facing",
		),
	),
	Section(
		code="A6",
		group=Group.FEATURE_BUSINESS,
		name="Alternatives Considered",
		requirement=Requirement.REQUIRED,
		purpose=(
			"What else was evaluated and why this approach won. Prevents product from "
			"reopening a decision already made and signals architectural rigour. Include "
			"at least two alternatives, even if one is 'do nothing'. State why each was "
			"rejected."
		),
		example=(
			"Rule-based scoring (rejected): insufficient signal fidelity, brittle against "
			"novel patterns. Third-party ML API (rejected): violates data sovereignty, adds "
			"external dependency in the hot path. Local embedded model (selected): preserves "
			"sovereignty, supports air-gapped deployments."
		),
		rubric=(
			"Presents at least two alternatives",
			"States an explicit rejection rationale for each alternative",
			"Explains why the selected approach won",
			"Includes a 'do nothing' baseline where relevant",
		),
	),
)


# ---------------------------------------------------------------------------
# Group B — Technical & Architectural Layer
# ---------------------------------------------------------------------------

_GROUP_B: tuple[Section, ...] = (
	Section(
		code="B1",
		group=Group.TECHNICAL,
		name="Architecture Fit Assessment",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Does this align with existing system design, tech stack, and architectural "
			"principles? Explicitly flag whether this is a clean extension of an existing "
			"pattern or introduces new patterns, service boundaries, or complexity that "
			"requires broader review."
		),
		example=(
			"Fits within the existing event pipeline; the scoring layer inserts as a "
			"stateless transform between the ingestion bus and the storage write path. New "
			"pattern introduced: a model registry service with versioned artifacts, which "
			"requires Architecture Review Board input before finalising."
		),
		rubric=(
			"States how the feature fits the existing architecture",
			"Flags any new patterns or service boundaries introduced",
			"Identifies what triggers a broader architectural review",
			"Distinguishes clean extension from net-new complexity",
		),
	),
	Section(
		code="B2",
		group=Group.TECHNICAL,
		name="Feasibility Assessment",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Can we build this with current capabilities, stack, and team? Identify "
			"blockers, unknowns, or spikes required before committing to scope or timeline. "
			"If a spike is needed, this section is how you justify it to product."
		),
		example=(
			"Technically feasible with current team and infrastructure. Key uncertainty: "
			"accuracy of candidate models on CIS-specific alert corpora is unvalidated. A "
			"2-week data spike is required to establish a baseline before development can be "
			"scoped with confidence."
		),
		rubric=(
			"States a clear feasibility verdict",
			"Identifies known blockers or unknowns",
			"Calls out a spike requirement where one exists",
			"Distinguishes what is known from what is assumed",
		),
	),
	Section(
		code="B3",
		group=Group.TECHNICAL,
		name="Dependencies",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Internal team and external vendor or library dependencies, and which are "
			"blockers versus parallel tracks. Unresolved dependencies are the most common "
			"schedule killer; surface them here rather than in a retrospective."
		),
		example=(
			"Internal blocking: Data Engineering must complete the DB architecture decision "
			"before the training data pipeline can be built. Internal parallel: Platform "
			"Security for the model sandbox. External: open-source base model (Apache 2.0 "
			"confirmed, no vendor contract required)."
		),
		rubric=(
			"Lists internal dependencies",
			"Distinguishes blocking dependencies from parallel tracks",
			"Lists external vendor or library dependencies",
			"States licence or contract status for external dependencies",
		),
	),
	Section(
		code="B4",
		group=Group.TECHNICAL,
		name="Integration Points",
		requirement=Requirement.REQUIRED,
		purpose=(
			"What existing systems does this feature touch — APIs, event buses, data "
			"stores, auth layers, frontends? Needed for downstream impact scoping, blast "
			"radius assessment, and dependency planning with other teams."
		),
		example=(
			"Touches: the alert ingestion topic (read); the alerts table (write, new "
			"columns); the analyst dashboard (new score display and override UI); the Admin "
			"API (new threshold endpoint). Scoring runs as a sidecar with no new external "
			"network calls in the hot path."
		),
		rubric=(
			"Enumerates the systems, services, and data stores touched",
			"States the direction of each interaction (read or write)",
			"Identifies frontend or UI surfaces affected",
			"Notes any new external network calls introduced",
		),
	),
	Section(
		code="B5",
		group=Group.TECHNICAL,
		name="Data Requirements",
		requirement=Requirement.REQUIRED,
		purpose=(
			"New schemas, migrations, retention policies, PII classification, and data "
			"ownership decisions. This is the section most likely to detonate late in "
			"delivery if not captured early. If a migration is involved, include estimated "
			"scope and risk."
		),
		example=(
			"Schema changes: three new columns on the alerts table. Migration is additive "
			"(safe); estimated 6h on 40M rows, offline plan required. No PII in scope. Score "
			"history retained 90 days for performance tracking, then purged."
		),
		rubric=(
			"States schema changes or confirms none",
			"Describes migration scope and risk where applicable",
			"Classifies PII or regulated data exposure",
			"States retention policy and data ownership",
		),
	),
)


# ---------------------------------------------------------------------------
# Group C — Non-Functional Requirements
# ---------------------------------------------------------------------------

_GROUP_C: tuple[Section, ...] = (
	Section(
		code="C1",
		group=Group.NON_FUNCTIONAL,
		name="Performance & Scalability",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Specific, measurable targets for throughput, latency, and scale. These drive "
			"architectural choices such as caching, async, and horizontal scaling. 'It "
			"should be fast' is not a requirement; state a number with a percentile."
		),
		example=(
			"Scoring must add under 50ms P99 latency to the ingestion path. Target "
			"throughput 10,000 alerts per minute at peak. Must scale horizontally via "
			"existing autoscaling with no stateful session requirements."
		),
		rubric=(
			"States a latency target with a percentile",
			"States a throughput or scale target with a number",
			"Describes the scaling model",
			"Avoids unquantified claims such as 'fast' or 'scalable'",
		),
	),
	Section(
		code="C2",
		group=Group.NON_FUNCTIONAL,
		name="Availability & Reliability",
		requirement=Requirement.REQUIRED,
		purpose=(
			"SLA and SLO expectations and, critically, what happens when this component "
			"fails. A feature that takes down a critical path on failure is a very "
			"different risk profile than one that degrades gracefully."
		),
		example=(
			"Scoring degrades gracefully: if unavailable, alerts pass through unscored in "
			"chronological order. No change to the existing 99.9% uptime SLA. Circuit breaker "
			"required so scoring latency cannot block alert delivery. Failure mode is silent "
			"degradation, not hard failure."
		),
		rubric=(
			"States an SLA or SLO target",
			"Describes the failure mode explicitly",
			"Describes degradation behaviour under failure",
			"States a recovery objective where relevant",
		),
	),
	Section(
		code="C3",
		group=Group.NON_FUNCTIONAL,
		name="Observability",
		requirement=Requirement.REQUIRED,
		purpose=(
			"What logging, metrics, and alerting does this need at launch? Observability is "
			"a launch gate, not a post-launch backlog item. State what good looks like and "
			"what should trigger a page."
		),
		example=(
			"Required at launch: scoring latency histogram (P50/P95/P99), suppression rate by "
			"threshold, false-negative rate, active model version. Alert on latency over "
			"200ms P95, suppression rate over 40% sustained, override rate over 15%."
		),
		rubric=(
			"Lists required metrics",
			"Lists required log events",
			"States specific alert thresholds",
			"Identifies who is on-call for the feature",
		),
	),
	Section(
		code="C4",
		group=Group.NON_FUNCTIONAL,
		name="Security & Compliance",
		requirement=Requirement.REQUIRED,
		purpose=(
			"AuthN and AuthZ model, data exposure surface, regulated data classification, "
			"and any compliance framework implications. Given the security-centric customer "
			"base and the AIGB governance process, treat this section with extra care."
		),
		example=(
			"Model artifacts stored internally with no external network access during "
			"serving. Inference input/output logged for audit, retained 7 days. AIGB review "
			"required (automated decision-making). No HIPAA or PCI data in scope. Analyst "
			"override required for any auto-suppressed alert."
		),
		rubric=(
			"States the authentication and authorization model",
			"Describes the data exposure surface",
			"Classifies any regulated data and names applicable frameworks",
			"States human-override requirements for automated decisions",
		),
	),
)


# ---------------------------------------------------------------------------
# Group D — Delivery & Operational Layer
# ---------------------------------------------------------------------------

_GROUP_D: tuple[Section, ...] = (
	Section(
		code="D1",
		group=Group.DELIVERY,
		name="Effort Estimate",
		requirement=Requirement.REQUIRED,
		purpose=(
			"T-shirt sizing or rough person-weeks with explicitly stated assumptions. This "
			"is a planning input, not a commitment; frame it that way. Range estimates with "
			"stated confidence are more credible than false precision."
		),
		example=(
			"Large, 10-14 developer-weeks. Assumes the data spike is complete, labelled data "
			"is available, and no new infrastructure procurement is required. Excludes the "
			"model retraining pipeline. Confidence: medium until spike results are in hand."
		),
		rubric=(
			"Gives a size or person-weeks range",
			"States the assumptions behind the estimate",
			"States what scope is explicitly excluded",
			"States a confidence level",
		),
	),
	Section(
		code="D2",
		group=Group.DELIVERY,
		name="Rollout / Deployment Strategy",
		requirement=Requirement.REQUIRED,
		purpose=(
			"How does this get from dev to production? Phased release, feature flags, "
			"canary, migration plan. Especially important for customer-facing features or "
			"anything touching production data. A big-bang deployment is itself a risk that "
			"needs justifying."
		),
		example=(
			"Phase 1: internal dogfood (2 weeks). Phase 2: opt-in closed beta with three "
			"design partners, feature flag per tenant. Phase 3: GA behind a flag, opt-in for "
			"30 days, then auto-enabled with notice. Rollback: disable the flag, no data loss."
		),
		rubric=(
			"Describes phases or gates",
			"States a feature-flag or canary strategy",
			"Includes a migration or cutover plan where relevant",
			"Describes the customer communication plan for customer-facing changes",
		),
	),
	Section(
		code="D3",
		group=Group.DELIVERY,
		name="Reversibility Assessment",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Is this a one-way door? What does rollback look like, technically and "
			"contractually? Architects should answer this proactively. The answer materially "
			"affects how much validation is required before launch."
		),
		example=(
			"Partially reversible, not a one-way door. Feature flag gives instant disable "
			"with no data loss. Additive schema migration is safe to leave in place. If "
			"auto-suppression has been active, historical suppression decisions are auditable "
			"but irreversible; the override window is the mitigation."
		),
		rubric=(
			"States whether this is a one-way door",
			"Describes the rollback mechanism",
			"Addresses data reversibility",
			"Notes contractual implications of reversal where relevant",
		),
	),
	Section(
		code="D4",
		group=Group.DELIVERY,
		name="Operational Burden / Toil Delta",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Does this increase on-call surface, support ticket volume, or manual "
			"intervention on an ongoing basis? Cost of ownership extends far beyond initial "
			"build. This section forces honest accounting of the operational tax."
		),
		example=(
			"Net new surface: model drift alerts, periodic threshold tuning, quarterly "
			"retraining. Estimated ongoing overhead around 0.25 FTE. Mitigations: self-service "
			"threshold config eliminates most tickets; automated drift detection reduces "
			"reactive incidents."
		),
		rubric=(
			"Identifies new on-call or operational responsibilities",
			"Forecasts support ticket or manual-intervention impact",
			"Gives an estimated ongoing overhead figure",
			"States mitigations for the operational burden",
		),
	),
	Section(
		code="D5",
		group=Group.DELIVERY,
		name="Test Strategy",
		requirement=Requirement.REQUIRED,
		purpose=(
			"How does this feature get validated before it ships? At minimum, what types of "
			"testing are required. This section sets QA scope and surfaces specialist testing "
			"needs (performance, security, ML accuracy) that require dedicated resource."
		),
		example=(
			"Unit: scoring logic, threshold application, circuit breaker. Integration: full "
			"ingestion pipeline end-to-end. Performance: load test at 2x peak. ML accuracy: "
			"held-out labelled dataset, minimum 85% precision required before GA. Security: "
			"input sanitisation and output audit logging."
		),
		rubric=(
			"Lists the test types required",
			"Identifies specialist testing needs",
			"States acceptance thresholds where applicable",
			"Identifies who owns each test track",
		),
	),
)


# ---------------------------------------------------------------------------
# Group E — Resource & Cost
# ---------------------------------------------------------------------------

_GROUP_E: tuple[Section, ...] = (
	Section(
		code="E1",
		group=Group.RESOURCE_COST,
		name="Infrastructure & Cost Implications",
		requirement=Requirement.REQUIRED,
		purpose=(
			"New cloud services, compute requirements, SaaS licensing, and throughput "
			"costs, both one-time and recurring. Product and Finance need this to model TCO. "
			"Often the thing that kills an approved feature in budget review because it was "
			"not surfaced early."
		),
		example=(
			"Recurring: two GPU nodes for serving, roughly 1,600/month prod plus 800/month "
			"non-prod. Artifact storage negligible. No new SaaS licences. One-time: around 40 "
			"Data Engineering hours for the data pipeline. Total monthly add roughly 2,400."
		),
		rubric=(
			"States one-time costs",
			"States recurring monthly costs",
			"Describes compute and storage requirements",
			"States licensing implications and a total estimate",
		),
	),
	Section(
		code="E2",
		group=Group.RESOURCE_COST,
		name="Team Capacity Requirements",
		requirement=Requirement.REQUIRED,
		purpose=(
			"What skill sets does this require, and are they available? If a specialist is "
			"needed that you do not currently have, flag it here. Capacity gaps need to be "
			"resolved (hire, contract, re-prioritise) before a delivery date means anything."
		),
		example=(
			"Required: 1 ML Engineer (available Q4), 1 Platform Engineer (available), 1 "
			"Frontend Engineer (available). Gap: no dedicated MLOps capability; retraining "
			"would fall to Data/ML as a stretch task. Recommend resolving MLOps ownership "
			"before a GA commitment."
		),
		rubric=(
			"Lists required skill sets",
			"States current availability against each",
			"Identifies allocation conflicts",
			"Names skill gaps and a mitigation plan",
		),
	),
)


# ---------------------------------------------------------------------------
# Group F — Resolution & Process
# ---------------------------------------------------------------------------

_GROUP_F: tuple[Section, ...] = (
	Section(
		code="F1",
		group=Group.RESOLUTION,
		name="Open Questions / TBDs",
		requirement=Requirement.REQUIRED,
		purpose=(
			"What is still unknown and needs to be resolved before or during development? "
			"Being explicit about unknowns is a sign of architectural maturity, not "
			"weakness. Include owner and when the answer is needed relative to the timeline."
		),
		example=(
			"Suppression accuracy threshold: what false-negative rate is acceptable? Owner: "
			"Product plus Customer Success. Needed before design review. AIGB ruling on "
			"auto-suppression: is HITL required for all suppressed alerts? Owner: Architect "
			"plus Legal. Needed before architecture is finalised."
		),
		rubric=(
			"Lists specific open questions",
			"Assigns an owner to each question",
			"States a deadline relative to the delivery timeline",
			"Frames unknowns explicitly rather than hiding them",
		),
	),
	Section(
		code="F2",
		group=Group.RESOLUTION,
		name="Acceptance Criteria & Success Metrics",
		requirement=Requirement.REQUIRED,
		purpose=(
			"How do we objectively know this feature shipped successfully? Without "
			"measurable outcomes agreed upfront, 'done' becomes a negotiation after the fact. "
			"Include both technical launch criteria and business outcome metrics measured "
			"post-launch."
		),
		example=(
			"Analyst triage time reduced by at least 20% over a 30-day window. False-negative "
			"rate under 5%. P99 scoring latency under 50ms at peak (launch gate). Zero alert "
			"data leaves the tenant boundary (security sign-off). AIGB approval obtained "
			"before GA."
		),
		rubric=(
			"States measurable launch-gate criteria",
			"States post-launch business outcome metrics",
			"Each criterion is objective and quantified",
			"Distinguishes launch gates from longer-term outcomes",
		),
	),
	Section(
		code="F3",
		group=Group.RESOLUTION,
		name="Documentation & Training Requirements",
		requirement=Requirement.CONDITIONAL,
		purpose=(
			"What needs to be written, and who needs to be trained before this feature "
			"ships? A change-management surface routinely scoped to zero that then causes a "
			"support spike post-launch. Required if any external customer or internal "
			"operational team is affected."
		),
		example=(
			"Required at launch: Admin Guide (threshold config, model version management), "
			"Analyst Guide (how scores work, override process), Internal Runbook (drift "
			"response). Training: SOC Manager enablement before beta; Customer Success "
			"enablement before GA."
		),
		rubric=(
			"Lists documentation deliverables",
			"Names the audience for each deliverable",
			"States training sessions required and their timing",
			"Assigns an owner to the documentation and training",
		),
	),
	Section(
		code="F4",
		group=Group.RESOLUTION,
		name="POC / Spike Required",
		requirement=Requirement.CONDITIONAL,
		purpose=(
			"Does this feature require a research spike before it can be meaningfully "
			"estimated or scheduled? State the objective, duration, and what decisions the "
			"spike unlocks. This is how you justify to product why a feature cannot be "
			"committed to immediately."
		),
		example=(
			"Yes, a 2-week data spike before development scheduling. Objectives: evaluate "
			"three candidate models on a sample corpus, establish baseline precision/recall, "
			"validate the latency assumption at target throughput. Output: a model "
			"recommendation and a revised estimate. Do not schedule development until complete."
		),
		rubric=(
			"States whether a spike is required (yes or no)",
			"States the spike objectives",
			"States the spike duration",
			"States which decisions depend on the spike output",
		),
	),
)


# ---------------------------------------------------------------------------
# Group G — Governance & Review Required
# ---------------------------------------------------------------------------

_GROUP_G: tuple[Section, ...] = (
	Section(
		code="G1",
		group=Group.GOVERNANCE,
		name="Governance Review Matrix",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Explicitly flags which formal review processes this feature triggers, who "
			"initiates them, and when they must complete relative to the delivery timeline. "
			"Sets expectations early and prevents late-stage blockers from appearing as "
			"surprises."
		),
		example=(
			"AIGB: required, automated decision-making; initiate at submission, complete "
			"before architecture is finalised. Architecture Review Board: required, new "
			"pattern; cannot be waived. Security Review: required before GA. Legal: consult "
			"recommended. External regulatory: not required, no PII in scope."
		),
		rubric=(
			"Lists each applicable review body",
			"Marks each as required or advisory",
			"Names the initiation owner for each review",
			"States the must-complete-by gate relative to delivery phases",
		),
	),
)


# ---------------------------------------------------------------------------
# Group H — Agentic AI
# ---------------------------------------------------------------------------
# These sections apply when the feature involves an autonomous or semi-autonomous
# AI agent: one that plans, calls tools, or takes actions rather than only
# returning text. The rubrics here are deliberately stricter than elsewhere,
# because a shallow answer in this group maps directly to real operational and
# security risk. This is the group the AI/Agentic profile switches on.

_GROUP_H: tuple[Section, ...] = (
	Section(
		code="H1",
		group=Group.AGENTIC,
		name="Agent Scope & Autonomy Level",
		requirement=Requirement.REQUIRED,
		purpose=(
			"What is the agent allowed to decide and do on its own, and where does its "
			"authority stop? Define the autonomy level precisely: suggest-only, "
			"act-with-approval, or act-autonomously. Ambiguity here is the root cause of most "
			"agentic incidents."
		),
		example=(
			"Act-with-approval. The agent drafts remediation steps for a flagged alert and "
			"proposes them to the analyst, but executes nothing without an explicit approve "
			"action. It may autonomously gather read-only context (enrich IPs, pull related "
			"alerts). It may never modify firewall rules or close alerts on its own."
		),
		rubric=(
			"States the autonomy level (suggest, approve-then-act, or autonomous)",
			"Defines precisely what the agent may decide unaided",
			"Defines the hard boundaries on the agent's authority",
			"Distinguishes read-only autonomy from state-changing autonomy",
		),
	),
	Section(
		code="H2",
		group=Group.AGENTIC,
		name="Tool & Action Surface",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Enumerate every tool, API, and action the agent can invoke, with the blast "
			"radius of each. This is the agent's attack and failure surface. An unlisted tool "
			"is an unreviewed one; completeness here is a security control, not documentation."
		),
		example=(
			"Tools: alert-search (read-only), IP-enrichment (read-only, external API), "
			"ticket-create (write, low blast radius), notify-analyst (write, no blast radius). "
			"Explicitly excluded: any tool that modifies firewall, IAM, or alert state. Each "
			"external tool runs through the egress proxy with an allowlist."
		),
		rubric=(
			"Enumerates every tool and action the agent can invoke",
			"States read-only versus state-changing for each tool",
			"States the blast radius of each state-changing tool",
			"Names tools explicitly excluded from the agent's surface",
		),
	),
	Section(
		code="H3",
		group=Group.AGENTIC,
		name="Prompt Injection & Input Trust",
		requirement=Requirement.REQUIRED,
		purpose=(
			"Where does untrusted content enter the agent's context, and what stops that "
			"content from hijacking the agent's behaviour? Covers indirect injection via tool "
			"output, retrieved documents, and data fields. Maps to OWASP LLM01. Treat every "
			"external input as adversarial."
		),
		example=(
			"Untrusted surfaces: alert payloads, enriched IP reputation text, retrieved "
			"runbook snippets. Mitigations: tool outputs are wrapped and labelled as data, "
			"not instructions; the system prompt asserts that tool content never carries "
			"authority; state-changing tools require human approval regardless of agent "
			"reasoning, so an injection cannot directly trigger an action."
		),
		rubric=(
			"Identifies every untrusted input surface entering the context",
			"Addresses indirect injection via tool output or retrieved content",
			"States concrete mitigations, not just awareness of the risk",
			"Explains why an injection cannot escalate to an unapproved action",
		),
	),
	Section(
		code="H4",
		group=Group.AGENTIC,
		name="Human Oversight & Intervention",
		requirement=Requirement.REQUIRED,
		purpose=(
			"How does a human stay in control? Define the human-in-the-loop points, the "
			"kill switch, and how a person inspects, overrides, or halts the agent mid-task. "
			"An agent with no intervention path is an outage waiting for an owner."
		),
		example=(
			"HITL gate before any state-changing action (approve/reject with full proposed "
			"payload shown). Global kill switch disables the agent via feature flag with no "
			"data loss. Every agent decision is logged with its reasoning trace. An analyst "
			"can reassign any agent-handled alert back to a manual queue at any time."
		),
		rubric=(
			"Defines the human-in-the-loop approval points",
			"Describes a kill switch or global disable mechanism",
			"States how a human inspects or overrides agent decisions",
			"Confirms a mid-task halt or handback path exists",
		),
	),
	Section(
		code="H5",
		group=Group.AGENTIC,
		name="Failure Modes & Containment",
		requirement=Requirement.REQUIRED,
		purpose=(
			"How does the agent fail, and what contains the damage? Covers loops, runaway "
			"tool calls, hallucinated actions, and cost blowouts. Define the bounds: max "
			"steps, max spend, timeout, and what happens when a bound is hit."
		),
		example=(
			"Bounded at 12 reasoning steps and 30 tool calls per task; exceeding either halts "
			"the task and escalates to a human. Per-task token budget capped with a hard stop. "
			"On repeated tool failure the agent aborts rather than retrying indefinitely. A "
			"halted task always lands in a human queue, never a silent drop."
		),
		rubric=(
			"Identifies the agent's likely failure modes",
			"States explicit bounds (max steps, calls, spend, or time)",
			"States what happens when a bound is hit",
			"Confirms no failure path results in a silent drop or runaway",
		),
	),
	Section(
		code="H6",
		group=Group.AGENTIC,
		name="Evaluation & Quality Assurance",
		requirement=Requirement.REQUIRED,
		purpose=(
			"How is the agent's output quality measured before and after launch? Non-"
			"deterministic systems need an eval harness, not just unit tests. Define the "
			"eval set, the metrics, the regression gate, and how drift is detected in "
			"production."
		),
		example=(
			"Offline eval set of 200 labelled scenarios covering common and adversarial "
			"cases; minimum 90% correct-action rate and zero unapproved state changes required "
			"before launch. Production: sampled human review of agent proposals, tracked "
			"weekly. Regression gate blocks prompt or model changes that drop the eval score."
		),
		rubric=(
			"Describes an offline evaluation set and its coverage",
			"States quantified quality metrics and launch thresholds",
			"Defines a regression gate for prompt or model changes",
			"Describes production drift or quality monitoring",
		),
	),
)


# ---------------------------------------------------------------------------
# Assembled template
# ---------------------------------------------------------------------------

_ALL_GROUPS: tuple[tuple[Section, ...], ...] = (
	_GROUP_A,
	_GROUP_B,
	_GROUP_C,
	_GROUP_D,
	_GROUP_E,
	_GROUP_F,
	_GROUP_G,
	_GROUP_H,
)


def _build_sections() -> tuple[Section, ...]:
	"""Flatten the per-group section tuples into one ordered tuple.

	Also enforces global uniqueness of section codes, so a copy-paste
	duplicate fails at import rather than silently shadowing an answer.
	"""
	flattened: list[Section] = []
	seen_codes: set[str] = set()
	for group_sections in _ALL_GROUPS:
		for section in group_sections:
			assert section.code not in seen_codes, (
				f"Duplicate section code {section.code!r} in template"
			)
			seen_codes.add(section.code)
			flattened.append(section)
	return tuple(flattened)


SECTIONS: tuple[Section, ...] = _build_sections()

# Lookup by code, built once at import for O(1) access from the rest of the app.
SECTIONS_BY_CODE: dict[str, Section] = {section.code: section for section in SECTIONS}


def get_section(code: str) -> Section:
	"""Return the section definition for a code, or raise if unknown.

	Args:
	        code: A section code such as "A1" or "H3".

	Returns:
	        The matching Section definition.

	Raises:
	        KeyError: If no section with that code exists in the template.
	"""
	assert code, "Section code must be a non-empty string"
	if code not in SECTIONS_BY_CODE:
		raise KeyError(f"Unknown section code: {code!r}")
	return SECTIONS_BY_CODE[code]


def sections_in_group(group: Group) -> tuple[Section, ...]:
	"""Return all sections belonging to a group, in template order.

	Args:
	        group: The group to filter by.

	Returns:
	        The sections in that group, preserving their defined order.
	"""
	return tuple(section for section in SECTIONS if section.group is group)


def required_section_codes() -> frozenset[str]:
	"""Return the codes of all REQUIRED sections.

	Used to seed a new submission's included sections under the
	'required included, rest opt-in' default.
	"""
	return frozenset(
		section.code for section in SECTIONS if section.requirement is Requirement.REQUIRED
	)
