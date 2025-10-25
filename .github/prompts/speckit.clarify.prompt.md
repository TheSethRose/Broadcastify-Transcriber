# Clarify Ambiguous Requirements

## Overview
Ask structured questions to de-risk ambiguous areas and validate assumptions before creating the technical plan.

## Instructions

Use this prompt to ask clarifying questions about:

1. **Scope & Boundaries**
   - What is explicitly NOT included?
   - What are version 1.0 vs future features?
   - What are the integration boundaries?
   - What existing systems must integrate with?

2. **User Experience**
   - Who are the primary users?
   - What are their workflows?
   - What devices/platforms are supported?
   - What accessibility requirements exist?

3. **Performance & Scale**
   - What are performance targets?
   - How many users/concurrent connections?
   - What's the data volume?
   - What's the growth trajectory?

4. **Data & Privacy**
   - What data is collected/stored?
   - What are compliance requirements (GDPR, HIPAA, etc.)?
   - How is data secured?
   - What's the data retention policy?

5. **Technical Constraints**
   - Are there technology mandates?
   - What's the deployment environment?
   - What infrastructure is available?
   - What's the operational model?

6. **Dependencies & Integrations**
   - What external systems must integrate?
   - What third-party services are required?
   - What APIs must be exposed?
   - What's the authentication model?

7. **Success Criteria**
   - How will success be measured?
   - What are the KPIs?
   - What's considered acceptable performance?
   - When is the MVP ready?

## Output
Documents clarifying questions and responses to reduce ambiguity before planning begins.

## Next Steps
After clarification, use responses to inform `/speckit.plan` with greater confidence.

**Optional**: Use before `/speckit.plan` if needed to de-risk ambiguous areas in the specification.
