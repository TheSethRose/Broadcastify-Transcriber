# Analyze Cross-Artifact Consistency

## Overview
Perform a comprehensive cross-artifact consistency and alignment review of your specification, plan, and tasks to identify gaps, conflicts, and risks before implementation.

## Instructions

Analyze the following dimensions:

1. **Requirements Coverage**
   - Are all requirements from the specification covered in the plan?
   - Do all tasks map back to requirements?
   - Are there tasks without corresponding requirements?
   - Are acceptance criteria clear and measurable?

2. **Consistency & Conflicts**
   - Do plan assumptions align with spec?
   - Are there conflicting priorities or approaches?
   - Is terminology consistent across artifacts?
   - Are dependencies properly reflected?

3. **Completeness**
   - Are all components of the architecture addressed?
   - Is testing coverage complete?
   - Are deployment and operational concerns covered?
   - Is documentation accounted for?

4. **Risk Assessment**
   - What are the highest-risk areas?
   - Are mitigations planned?
   - Are external dependencies clear?
   - Are edge cases handled?

5. **Feasibility & Sequencing**
   - Can tasks be executed as sequenced?
   - Are there hidden dependencies?
   - Is the timeline realistic?
   - Are resource requirements clear?

6. **Quality Alignment**
   - Does plan align with constitution?
   - Are quality standards definable?
   - Is testing strategy adequate?
   - Are non-functional requirements traceable?

## Output
Creates `.specify/memory/analysis.md` with a detailed consistency report, identifying:
- Gaps and missing items
- Conflicts and ambiguities
- Risks and mitigations
- Recommendations for refinement

## Next Steps
Address findings from the analysis, then proceed to `/speckit.implement` to begin building.
