# IT-520 Change Management

Owner: Platform Engineering
Last reviewed: 2025-11-20

## Overview

Every change to production goes through this process. Standard changes follow a shorter path described in IT-521.

## Process

1. The Change Requester raises a Change Request in ServiceNow.
2. The Release Manager reviews the Change Request and the rollback plan.
3. High-risk changes are approved by the Change Advisory Board.
4. The Release Manager schedules the change in the Release Calendar.
5. The Platform Engineer deploys the change using GitHub Actions.
6. The Platform Engineer updates the Change Request in ServiceNow when the deployment finishes.

## Escalation

If a deployment fails, the Platform Engineer escalates to the On-Call Engineer.
The Release Manager reports to the Head of Engineering.
ServiceNow integrates with Jira so that each Change Request links to its ticket.
