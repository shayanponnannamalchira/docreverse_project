# How the organisation works - reverse-engineered from documents

_Generated 2026-12-26 22:18 by DocReverse. Everything below was extracted automatically; treat it as a map to verify, not as ground truth._

## 1. Corpus overview

- **9 documents**, 27 sections (1 policy, 4 sop, 1 runbook, 2 spreadsheet, 1 presentation)
- **6 processes**, 51 relations, 11 rules, 2 glossary terms
- Knowledge graph: 79 nodes (24 role, 11 team, 24 artifact, 9 system, 6 process, 5 document), 100 edges

## 2. Document inventory

| Code | Title | Type | Sections |
|---|---|---|---|
| SEC-220 | Access Request Procedure | sop | 2 |
| HR-201 | Employee Onboarding Procedure | sop | 4 |
| FIN-101 | Expense Policy | policy | 6 |
| FIN-102 | Expense Reimbursement SOP | sop | 4 |
| IT-310 | Incident Response Runbook | runbook | 5 |
|  | Operations Review | presentation | 2 |
|  | Sheet: Pricing | spreadsheet | 1 |
| OPS-150 | Vendor Onboarding Process | sop | 2 |
|  | Vendor Scorecard | spreadsheet | 1 |

## 3. Process catalogue

### Access Request Procedure

- Source: SEC-220 Access Request Procedure > Procedure
- Owner: Security Manager (stated)
- Systems: Okta, ServiceNow
- Roles involved: Employee, IT Service Desk, Line Manager, Reviewer, Security Manager, Security Team
- Trigger: When an Employee needs access to a production system, the following steps apply.

```mermaid
flowchart TD
  S1["1. Employee opens an Access Request in ServiceNow and names the system. (Employee)"]
  S2["2. Line Manager approves the Access Request within 2 business days. (Line Manager)"]
  S1 --> S2
  S3["3. Security Team reviews the request and grants access in Okta. (Security Team)"]
  S2 --> S3
  S4["4. IT Service Desk confirms access to the Employee by email. (IT Service Desk)"]
  S3 --> S4
```

1. Employee opens an Access Request in ServiceNow and names the system. - *Employee* [ServiceNow]
2. Line Manager approves the Access Request within 2 business days. - *Line Manager*
3. Security Team reviews the request and grants access in Okta. - *Security Team* [Okta]
4. IT Service Desk confirms access to the Employee by email. - *IT Service Desk*

### Employee Onboarding Procedure

- Source: HR-201 Employee Onboarding Procedure > Steps
- Owner: HR Operations Manager (stated)
- Systems: Okta, Workday
- Roles involved: Employee, HR, HR Business Partner, Hiring Manager, IT Service Desk, Recruiter

```mermaid
flowchart TD
  S1["1. First, the Recruiter sends the signed Offer Letter to HR. (Recruiter)"]
  S2["2. Then HR creates the employee record in Workday. (HR)"]
  S1 --> S2
  S3["3. Next, the IT Service Desk provisions a laptop and creates accounts in Okta. (IT Service Desk)"]
  S2 --> S3
  S4["4. After that, the Hiring Manager assigns an onboarding buddy. (Hiring Manager)"]
  S3 --> S4
  S5["5. On the first day, the new Employee completes the Security Awareness Training. (Employee)"]
  S4 --> S5
  S6["6. Finally, the HR Business Partner confirms that all onboarding tasks are comp… (HR Business Partner)"]
  S5 --> S6
```

1. First, the Recruiter sends the signed Offer Letter to HR. - *Recruiter*
2. Then HR creates the employee record in Workday. - *HR* [Workday]
3. Next, the IT Service Desk provisions a laptop and creates accounts in Okta. - *IT Service Desk* [Okta]
4. After that, the Hiring Manager assigns an onboarding buddy. - *Hiring Manager*
5. On the first day, the new Employee completes the Security Awareness Training. - *Employee*
6. Finally, the HR Business Partner confirms that all onboarding tasks are complete within 30 days. - *HR Business Partner*

### Expense Reimbursement SOP

- Source: FIN-102 Expense Reimbursement SOP > Procedure
- Owner: Accounts Payable Supervisor (stated)
- Systems: Concur, SAP
- Roles involved: Accounts Payable, Employee, Finance Manager, Line Manager, Payroll Team
- Trigger: When an employee returns from a business trip, the following steps apply.

```mermaid
flowchart TD
  S1["1. Employee creates the Expense Report in Concur and attaches all receipts. (Employee)"]
  S2["2. Employee submits the Expense Report to the Line Manager. (Employee)"]
  S1 --> S2
  S3["3. Line Manager reviews the claim and approves it within 5 business days. (Line Manager)"]
  S2 --> S3
  S4{"4. If the claim is over $2,500, the Finance Manager must also approve it in Con… (Finance Manager)"}
  S3 --> S4
  S5["5. Accounts Payable verifies the receipts and codes the expense in SAP. (Accounts Payable)"]
  S4 --> S5
  S6["6. Payroll Team schedules payment in the next payroll run. (Payroll Team)"]
  S5 --> S6
  S7["7. Employee receives a confirmation email from Concur. (Employee)"]
  S6 --> S7
```

1. Employee creates the Expense Report in Concur and attaches all receipts. - *Employee* [Concur]
2. Employee submits the Expense Report to the Line Manager. - *Employee*
3. Line Manager reviews the claim and approves it within 5 business days. - *Line Manager*
4. **(decision)** If the claim is over $2,500, the Finance Manager must also approve it in Concur. - *Finance Manager* [Concur]
5. Accounts Payable verifies the receipts and codes the expense in SAP. - *Accounts Payable* [SAP]
6. Payroll Team schedules payment in the next payroll run. - *Payroll Team*
7. Employee receives a confirmation email from Concur. - *Employee* [Concur]

### Severity 1 Response

- Source: IT-310 Incident Response Runbook > Severity 1 Response
- Owner: IT Service Desk Lead (stated)
- Systems: Confluence, Jira, PagerDuty
- Roles involved: Communications Team, Customer, Engineer, Incident Commander, Security Team, VP of Engineering
- Trigger: A Severity 1 incident is triggered when a customer-facing system is down.

```mermaid
flowchart TD
  S1["1. PagerDuty pages the on-call Engineer immediately. (Engineer)"]
  S2["2. The on-call Engineer acknowledges the page within 15 minutes. (Engineer)"]
  S1 --> S2
  S3["3. The Incident Commander opens a Jira ticket and starts a bridge call. (Incident Commander)"]
  S2 --> S3
  S4["4. The Incident Commander notifies the Security Team and the Communications Tea… (Incident Commander)"]
  S3 --> S4
  S5{"5. If the outage lasts longer than 60 minutes, the Incident Commander escalates… (Incident Commander)"}
  S4 --> S5
  S6["6. After resolution, the on-call Engineer writes a Postmortem Report in Conflue… (Engineer)"]
  S5 --> S6
```

1. PagerDuty pages the on-call Engineer immediately. - *Engineer* [PagerDuty]
2. The on-call Engineer acknowledges the page within 15 minutes. - *Engineer*
3. The Incident Commander opens a Jira ticket and starts a bridge call. - *Incident Commander* [Jira]
4. The Incident Commander notifies the Security Team and the Communications Team. - *Incident Commander*
5. **(decision)** If the outage lasts longer than 60 minutes, the Incident Commander escalates to the VP of Engineering. - *Incident Commander*
6. After resolution, the on-call Engineer writes a Postmortem Report in Confluence within 5 business days. - *Engineer* [Confluence]

### Severity 2 Response

- Source: IT-310 Incident Response Runbook > Severity 2 Response
- Owner: IT Service Desk Lead (stated)
- Systems: ServiceNow
- Roles involved: Customer, Engineer, IT Service Desk

```mermaid
flowchart TD
  S1["1. The IT Service Desk logs the incident in ServiceNow. (IT Service Desk)"]
  S2["2. The on-call Engineer investigates and updates the ticket every 2 hours. (Engineer)"]
  S1 --> S2
  S3["3. The IT Service Desk informs the affected Customer when service is restored. (IT Service Desk)"]
  S2 --> S3
```

1. The IT Service Desk logs the incident in ServiceNow. - *IT Service Desk* [ServiceNow]
2. The on-call Engineer investigates and updates the ticket every 2 hours. - *Engineer*
3. The IT Service Desk informs the affected Customer when service is restored. - *IT Service Desk*

### Vendor Onboarding Process

- Source: OPS-150 Vendor Onboarding Process > Process
- Owner: Procurement Manager (stated)
- Systems: SAP
- Roles involved: Approved Vendor, Chief Financial Officer, Legal Team, Procurement Manager, Procurement Team, Requester, Vendor

```mermaid
flowchart TD
  S1["1. The Requester submits a Vendor Application Form to the Procurement Team. (Requester)"]
  S2["2. The Procurement Team performs a due diligence check and records the result i… (Procurement Team)"]
  S1 --> S2
  S3["3. The Legal Team reviews the Vendor Agreement. (Legal Team)"]
  S2 --> S3
  S4{"4. If the annual spend is over $50,000, the Chief Financial Officer must approv… (Chief Financial Officer)"}
  S3 --> S4
  S5["5. The Procurement Manager activates the Vendor in SAP. (Procurement Manager)"]
  S4 --> S5
```

1. The Requester submits a Vendor Application Form to the Procurement Team. - *Requester*
2. The Procurement Team performs a due diligence check and records the result in SAP. - *Procurement Team* [SAP]
3. The Legal Team reviews the Vendor Agreement. - *Legal Team*
4. **(decision)** If the annual spend is over $50,000, the Chief Financial Officer must approve the Vendor. - *Chief Financial Officer*
5. The Procurement Manager activates the Vendor in SAP. - *Procurement Manager* [SAP]

## 4. Who is responsible for what

| Actor | Relationship | Object(s) |
|---|---|---|
| Accounts Payable | reviews/checks | receipts |
| Accounts Payable Supervisor | owns / is responsible for | Expense Reimbursement SOP |
| Chief Financial Officer | approves | claim over $10,000; Vendor |
| Employee | submits | Expense Report |
| Employee | creates | Expense Report; Security Awareness Training; Access Request |
| Employee | sends / escalates to | Line Manager |
| Engineer | creates | Postmortem Report |
| Engineering Manager | reviews/checks | Postmortem Report |
| Finance Manager | approves | claims over $2,500; Expense Claim |
| HR | creates | Employee Record |
| HR Operations Manager | owns / is responsible for | Employee Onboarding Procedure |
| IT Service Desk | creates | accounts; incident |
| IT Service Desk | owns / is responsible for | production incidents |
| IT Service Desk | sends / escalates to | Customer |
| IT Service Desk Lead | owns / is responsible for | Severity 1 Response; Severity 2 Response |
| Incident Commander | creates | Jira ticket |
| Incident Commander | triggers | bridge call |
| Incident Commander | sends / escalates to | Security Team; Communications Team; VP of Engineering |
| Legal Team | reviews/checks | Vendor Agreement |
| Line Manager | approves | claims up to $2,500; Expense Claim; Access Request |
| Line Manager | reviews/checks | Expense Claim |
| Line Manager | sends / escalates to | Employee |
| Operations Team | owns / is responsible for | Vendor Onboarding Process |
| Procurement Manager | owns / is responsible for | Vendor Onboarding Process |
| Recruiter | submits | Offer Letter |
| Recruiter | sends / escalates to | HR |
| Requester | submits | Vendor Application Form |
| Requester | sends / escalates to | Procurement Team |
| Security Manager | owns / is responsible for | Access Request Procedure |
| Security Team | reviews/checks | Access Request |

### Responsibility matrix

| | Access Request Procedure | Employee Onboarding Procedure | Expense Reimbursement SOP | Severity 1 Response | Severity 2 Response | Vendor Onboarding Process |
|---|---|---|---|---|---|---|
| Employee | R | R | R |  |  |  |
| IT Service Desk | R | R |  |  | R |  |
| Engineer |  |  |  | R | R |  |
| IT Service Desk Lead |  |  |  | A | A |  |
| Line Manager | C |  | C |  |  |  |
| Security Team | R |  |  | I |  |  |
| Accounts Payable |  |  | R |  |  |  |
| Accounts Payable Supervisor |  |  | A |  |  |  |
| Chief Financial Officer |  |  |  |  |  | C |
| Communications Team |  |  |  | I |  |  |
| Customer |  |  |  |  | I |  |
| Finance Manager |  |  | C |  |  |  |
| HR |  | R |  |  |  |  |
| HR Business Partner |  | R |  |  |  |  |
| HR Operations Manager |  | A |  |  |  |  |
| Hiring Manager |  | R |  |  |  |  |
| Incident Commander |  |  |  | R |  |  |
| Legal Team |  |  |  |  |  | C |
| Payroll Team |  |  | R |  |  |  |
| Procurement Manager |  |  |  |  |  | A/R |
| Procurement Team |  |  |  |  |  | R |
| Recruiter |  | R |  |  |  |  |
| Requester |  |  |  |  |  | R |
| Security Manager | A |  |  |  |  |  |
| VP of Engineering |  |  |  | I |  |  |

R = carries out steps, A = owns the process, C = approves or reviews, I = is informed.

## 5. Systems map

| System | Docs | Used by | Processes | Described? |
|---|---|---|---|---|
| Concur | 2 | Employee, Finance Manager, Line Manager | Expense Reimbursement SOP | yes |
| Okta | 2 | IT Service Desk, Security Team | Access Request Procedure, Employee Onboarding Procedure | no |
| SAP | 2 | Accounts Payable, Procurement Manager, Procurement Team | Expense Reimbursement SOP, Vendor Onboarding Process | no |
| ServiceNow | 2 | Employee, IT Service Desk | Access Request Procedure, Severity 2 Response | no |
| Confluence | 1 | Engineer | Severity 1 Response | no |
| Jira | 1 | Engineer | Severity 1 Response | no |
| PagerDuty | 1 | Engineer | Severity 1 Response | no |
| SharePoint | 1 | - | - | no |
| Workday | 1 | HR | Employee Onboarding Procedure | no |

## 6. Critical dependencies (largest downstream impact)

- **Employee** (role): affects 7 downstream items, 3 of them processes
- **IT Service Desk** (team): affects 7 downstream items, 3 of them processes
- **Incident Commander** (role): affects 6 downstream items, 1 of them processes
- **Line Manager** (role): affects 6 downstream items, 2 of them processes
- **SAP** (system): affects 5 downstream items, 2 of them processes
- **Chief Financial Officer** (role): affects 4 downstream items, 1 of them processes
- **Concur** (system): affects 4 downstream items, 1 of them processes
- **Okta** (system): affects 4 downstream items, 2 of them processes

## 7. Rules digest

**Prohibitions (2)**

- Employees must not claim personal travel, alcohol, or fines.  _(FIN-101 Expense Policy)_
- Engineers must not deploy changes during an active Severity 1 incident.  _(IT-310 Incident Response Runbook)_

**Obligations (7)**

- Employees must submit an Expense Report for every claim.  _(FIN-101 Expense Policy)_
- Managers must approve or reject a submitted claim within 3 business days.  _(FIN-101 Expense Policy)_
- Receipts are mandatory for any expense over $25.  _(FIN-101 Expense Policy)_
- If the claim is over $2,500, the Finance Manager must also approve it in Concur.  _(FIN-102 Expense Reimbursement SOP)_
- A new Vendor must be approved before any Purchase Order is issued.  _(OPS-150 Vendor Onboarding Process)_
- If the annual spend is over $50,000, the Chief Financial Officer must approve the Vendor.  _(OPS-150 Vendor Onboarding Process)_
- Approved Vendors must be re-assessed within 5 business days of a security incident.  _(OPS-150 Vendor Onboarding Process)_

**Recommendations (1)**

- All Postmortem Reports should be reviewed by the Engineering Manager.  _(IT-310 Incident Response Runbook)_

**Permissions (1)**

- This policy defines which business expenses employees may claim and how they are approved.  _(FIN-101 Expense Policy)_

## 8. Glossary

- **Concur** - the corporate expense management platform.
- **SLA** - service level agreement, the promised response time for a request.

## 9. Gaps, inconsistencies and risks

- **[WARN] broken_reference** - FIN-102 Expense Reimbursement SOP references HR-204, which is not among the ingested documents.
  - _For disputes, contact the Finance Team or see HR-204 for the grievance process._
- **[WARN] conflicting_numbers** - Possible conflict: 3 business days vs 5 business days in similar statements.
  - _FIN-101 Expense Policy: Managers must approve or reject a submitted claim within 3 business days._
  - _FIN-102 Expense Reimbursement SOP: Line Manager reviews the claim and approves it within 5 business days._
- **[WARN] stale_document** - FIN-101 Expense Policy was last reviewed/dated 2024-02-15 (1045 days ago).
- **[WARN] stale_document** - FIN-102 Expense Reimbursement SOP was last reviewed/dated 2023-01-10 (1446 days ago).
- **[WARN] stale_document** - IT-310 Incident Response Runbook was last reviewed/dated 2025-06-01 (573 days ago).
- **[INFO] missing_document** - HR-201 Employee Onboarding Procedure cites 'Contractor Management Policy', which was not found among the ingested documents.
  - _Contractors do not follow this procedure; see the Contractor Management Policy._
- **[INFO] undocumented_system** - System 'Okta' appears in 2 documents but no document or section describes it.
- **[INFO] undocumented_system** - System 'SAP' appears in 2 documents but no document or section describes it.
- **[INFO] undocumented_system** - System 'ServiceNow' appears in 2 documents but no document or section describes it.

## 10. Knowledge graph (top nodes)

```mermaid
flowchart LR
  n0["Access Request"]
  n1["Expense Claim"]
  n2["Expense Report"]
  n3["Postmortem Report"]
  n4{{"Access Request Procedure"}}
  n5{{"Employee Onboarding Procedure"}}
  n6{{"Expense Reimbursement SOP"}}
  n7{{"Severity 1 Response"}}
  n8{{"Severity 2 Response"}}
  n9{{"Vendor Onboarding Process"}}
  n10(["Chief Financial Officer"])
  n11(["Customer"])
  n12(["Employee"])
  n13(["Engineer"])
  n14(["Finance Manager"])
  n15(["Incident Commander"])
  n16(["IT Service Desk Lead"])
  n17(["Line Manager"])
  n18(["Procurement Manager"])
  n19(["Recruiter"])
  n20(["Requester"])
  n21(["VP of Engineering"])
  n22[["Concur"]]
  n23[["Jira"]]
  n24[["Okta"]]
  n25[["PagerDuty"]]
  n26[["SAP"]]
  n27[["ServiceNow"]]
  n28[["Workday"]]
  n29(["Accounts Payable"])
  n30(["Communications Team"])
  n31(["HR"])
  n32(["IT Service Desk"])
  n33(["Procurement Team"])
  n34(["Security Team"])
  n12 -->|submits| n2
  n12 -->|creates| n2
  n12 -->|uses| n22
  n12 -->|sends_to| n17
  n17 -->|reviews| n1
  n17 -->|approves| n1
  n14 -->|approves| n1
  n14 -->|uses| n22
  n29 -->|uses| n26
  n17 -->|sends_to| n12
  n17 -->|uses| n22
  n19 -->|sends_to| n31
  n31 -->|uses| n28
  n32 -->|uses| n24
  n13 -->|uses| n25
  n13 -->|uses| n23
  n15 -->|sends_to| n34
  n15 -->|sends_to| n30
  n15 -->|sends_to| n21
  n13 -->|creates| n3
  n32 -->|uses| n27
  n32 -->|sends_to| n11
  n20 -->|sends_to| n33
  n33 -->|uses| n26
  n18 -->|uses| n26
  n18 -->|reports_to| n10
  n12 -->|creates| n0
  n12 -->|uses| n27
  n17 -->|approves| n0
  n34 -->|reviews| n0
  n34 -->|uses| n24
  n29 -->|involved_in| n6
  n12 -->|involved_in| n6
  n14 -->|involved_in| n6
  n17 -->|involved_in| n6
  n6 -->|uses| n22
  n6 -->|uses| n26
  n12 -->|involved_in| n5
  n31 -->|involved_in| n5
  n32 -->|involved_in| n5
  n19 -->|involved_in| n5
  n5 -->|uses| n24
  n5 -->|uses| n28
  n16 -->|responsible_for| n7
  n30 -->|involved_in| n7
  n11 -->|involved_in| n7
  n13 -->|involved_in| n7
  n15 -->|involved_in| n7
  n34 -->|involved_in| n7
  n21 -->|involved_in| n7
  n7 -->|uses| n23
  n7 -->|uses| n25
  n16 -->|responsible_for| n8
  n11 -->|involved_in| n8
  n13 -->|involved_in| n8
  n32 -->|involved_in| n8
  n8 -->|uses| n27
  n18 -->|responsible_for| n9
  n10 -->|involved_in| n9
  n33 -->|involved_in| n9
  n20 -->|involved_in| n9
  n9 -->|uses| n26
  n12 -->|involved_in| n4
  n32 -->|involved_in| n4
  n17 -->|involved_in| n4
  n34 -->|involved_in| n4
  n4 -->|uses| n24
  n4 -->|uses| n27
```
