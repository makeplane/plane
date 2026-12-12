# Hourly rate required when adding a project member

Status: approved in chat on 2026-12-12.

## Intent

Cost is counted in the project's currency. A member with no rate in that currency is left out of
it without anyone noticing, so whoever adds them is told at that moment.

## Rules

- Adding someone to a project needs an hourly rate of theirs, in the project's currency, in force
  today. Otherwise nobody in the request is added, and the answer names who lacks one.
- The person adding may say that a member needs no rate. That holds for this project only and is
  stored on the membership (`ProjectMember.rate_exempt`). It is asked again if they are removed and
  added back.
- Only a workspace admin sets rates. They may give the amount while adding; a project admin may only
  waive.
- Not asked: guests, people already in the project, people joining by themselves or by invitation,
  the creator and lead at project creation, and the public API.
- Flag `member_rate_required`, granted to every plan. No check when hourly rates are not in the plan.

## Approaches

- **Checked on the server (chosen).** A project admin cannot read the rate of someone who is not yet
  in their project, so only the server can tell, without giving an amount away.
- Checked in the dialogs only. Rejected: it cannot work for project admins and is easy to pass by.
