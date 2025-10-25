# Create Task Breakdown

## Overview
Break down the implementation plan into actionable, prioritized tasks that developers can execute.

## Instructions

Generate a comprehensive task list that includes:

1. **Task Organization**
   - Group related tasks into sprints or phases
   - Define task dependencies and ordering
   - Identify critical path items
   - Include setup and infrastructure tasks

2. **Task Details**
   For each task, specify:
   - Clear, descriptive title
   - Detailed description of work
   - Acceptance criteria
   - Estimated complexity/points
   - Dependencies on other tasks
   - Files or components affected
   - Testing requirements

3. **Priority & Sequencing**
   - Mark critical path tasks
   - Identify tasks that enable others
   - Consider parallelizable work
   - Balance risk and value

4. **Task Categories**
   - Setup and infrastructure
   - Core feature implementation
   - Integration and API work
   - Testing and quality assurance
   - Documentation
   - Deployment and operations

5. **Implementation Guidance**
   - Key technical considerations
   - Common pitfalls to avoid
   - Links to relevant documentation
   - Code review checklist items

## Validation
- Ensure all requirements from spec are covered
- Verify alignment with technical plan
- Check that tasks are actionable by developers
- Confirm dependencies make sense

## Output
Creates `.specify/memory/tasks.md` with the actionable task list.

## Next Steps
Optionally run `/speckit.analyze` to cross-validate artifacts, then `/speckit.implement` to begin implementation.
