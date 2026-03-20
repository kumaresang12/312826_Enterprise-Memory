"""Method group descriptions for improved LLM scoping decisions.

Each description (~200-300 chars) summarises what the group covers, what kinds
of engagements use it, and what its methods produce. Used by LLMDecider in
Phase 1 (group scoping) to give the LLM content beyond just group titles.
"""

METHOD_GROUP_DESCRIPTIONS: dict[str, str] = {
    "Application Migration": (
        "Methods for migrating applications between platforms or to the cloud. "
        "Covers assessment of application portfolios, migration wave planning, "
        "rehosting/replatforming execution, and migration validation. Used in "
        "cloud migration and application modernisation engagements."
    ),
    "Blueprint": (
        "Methods for creating solution blueprints and technical architecture "
        "designs. Covers functional and technical design documentation, solution "
        "architecture definition, and blueprint reviews. Used in implementation "
        "and transformation engagements that require detailed design."
    ),
    "Build & Configuration": (
        "Methods for building, configuring, and customising software solutions. "
        "Covers development, configuration of packaged software (SAP, Salesforce, "
        "Dynamics), custom code development, and unit testing. Used in all "
        "implementation engagements involving software delivery."
    ),
    "Change, Learning & Communication Definition": (
        "Methods for defining organisational change management, learning, and "
        "communication strategies. Covers change impact assessment, stakeholder "
        "analysis, learning needs analysis, and communication planning. Used in "
        "transformations requiring people-side change management."
    ),
    "Change, Learning & Communication Enablement": (
        "Methods for executing change management, training delivery, and "
        "communications. Covers training material development, learning delivery, "
        "change network activation, and communication execution. Used alongside "
        "the definition group during transformation rollouts."
    ),
    "Cybersecurity Management": (
        "Methods for managing cybersecurity aspects of engagements. Covers "
        "security architecture, threat modelling, vulnerability assessment, "
        "security testing, and compliance validation. Used in engagements with "
        "security requirements or dedicated security programmes."
    ),
    "Data Migration": (
        "Methods for migrating data between systems. Covers data profiling, "
        "cleansing rules definition, extraction/transformation/load design, "
        "data migration execution, and data validation. Used in ERP "
        "implementations, platform migrations, and system consolidations."
    ),
    "Design": (
        "Methods for designing solutions at the functional and process level. "
        "Covers business process design, requirements elaboration, user "
        "experience design, interface design, and design validation. Used in "
        "implementation engagements between discovery and build phases."
    ),
    "Discovery": (
        "Methods for initial assessment and discovery activities. Covers current "
        "state analysis, requirements gathering, fit-gap analysis, technology "
        "assessment, and scope definition. The largest group — used at the start "
        "of most implementation and transformation engagements."
    ),
    "Engagement Definition": (
        "Methods for defining and scoping the engagement itself. Covers "
        "engagement charter, scope definition, delivery approach selection, "
        "and engagement planning. Used at the beginning of engagements to "
        "establish delivery foundations."
    ),
    "Engagement Management": (
        "Cross-cutting methods for managing the engagement throughout its "
        "lifecycle. Covers governance, risk management, issue management, "
        "status reporting, and stakeholder management. Appears in virtually "
        "all engagement types as ongoing management activity."
    ),
    "Future Workforce Definition": (
        "Methods for defining future workforce requirements and operating "
        "models. Covers role design, skills assessment, organisation design, "
        "and workforce transition planning. Used in transformations that "
        "change how people work and are organised."
    ),
    "Future Workforce Enablement": (
        "Methods for enabling the transition to future workforce models. "
        "Covers role-based training, knowledge transfer, workforce readiness "
        "assessment, and transition support. Used alongside workforce "
        "definition during organisational transformations."
    ),
    "Go-Live Management": (
        "Methods for managing the transition to production. Covers go-live "
        "readiness assessment, cutover planning, cutover execution, "
        "hypercare setup, and production validation. Used in all engagements "
        "that deploy solutions to production environments."
    ),
    "Managed Services Mobilization (Start Up)": (
        "Methods for mobilising and starting up managed services engagements. "
        "Covers service transition planning, knowledge transfer from project "
        "teams, tooling setup, SLA definition, and steady-state readiness. "
        "Used specifically in managed services and operations engagements."
    ),
    "North Star Definition": (
        "Methods for defining the strategic target state and vision. Covers "
        "vision workshops, target operating model design, capability mapping, "
        "and strategic roadmap creation. Used in strategy and transformation "
        "engagements that need a clear future-state definition."
    ),
    "Operations Execution & Transformation": (
        "Methods for executing and transforming business operations. Covers "
        "process execution optimisation, operational analytics, automation "
        "implementation, and continuous improvement. Used in operations-focused "
        "engagements and managed services with transformation components."
    ),
    "Post Go-Live Support": (
        "Methods for supporting the solution after go-live. Covers hypercare "
        "execution, production support, defect resolution, performance "
        "monitoring, and stabilisation. Used after deployment in implementation "
        "engagements to ensure smooth transition to steady-state."
    ),
    "Program Definition": (
        "Methods for defining large programme structures. Covers programme "
        "charter, workstream definition, release planning, dependency "
        "management, and programme governance setup. Used in complex "
        "multi-workstream transformation programmes."
    ),
    "Program Management": (
        "Cross-cutting methods for managing programme-level activities. "
        "Covers programme governance, portfolio reporting, cross-workstream "
        "coordination, resource management, and benefits tracking. Used in "
        "large programmes requiring programme-level oversight."
    ),
    "Quality & Success Management": (
        "Cross-cutting methods for ensuring quality and measuring success. "
        "Covers quality planning, quality reviews, success criteria definition, "
        "benefits realisation tracking, and continuous improvement. Appears in "
        "virtually all engagement types as ongoing quality oversight."
    ),
    "Quality Engineering": (
        "Methods for testing and quality assurance. Covers test strategy, "
        "test planning, test case design, test execution (system, integration, "
        "UAT, performance, security), defect management, and test reporting. "
        "Used in all engagements that deliver software solutions."
    ),
    "Service Management": (
        "Methods for establishing IT service management capabilities. Covers "
        "service catalogue definition, incident management, problem management, "
        "change management, and service level management. Used in managed "
        "services and operations engagements."
    ),
}


def get_group_description(group_name: str) -> str:
    """Return the description for a method group, or empty string if unknown."""
    return METHOD_GROUP_DESCRIPTIONS.get(group_name, "")


def get_all_group_descriptions() -> dict[str, str]:
    """Return all method group descriptions."""
    return dict(METHOD_GROUP_DESCRIPTIONS)
