# Zulip notifications (integration level 1)

Status: waiting for approval.

## Intent

People who talk in Zulip see what happens in Plane there, as readable messages. Level 1 is one way,
Plane to Zulip. Channel and member sync (level 2) and writing from Zulip (level 3) are not part of it.

## Approaches

- **A. A "plane" integration inside Zulip.** The natural place, but it needs a Zulip fork to maintain and
  deploy, and Zulip only receives ids from Plane (state, project, assignee), so messages stay poor.
- **B. Plane writes the message (recommended).** Zulip already accepts Slack-style messages at
  `/api/v1/external/slack_incoming`. A Plane webhook pointing there gets a readable message instead of the
  JSON payload. Any unchanged Zulip server works, and Plane has the names at hand.
- **C. A small service in between.** Nothing changes in either app, but there is one more thing to run.

## How it is set up

In Zulip an admin makes an incoming-webhook bot. In Plane, workspace settings, Webhooks, they add

`https://<zulip>/api/v1/external/slack_incoming?api_key=<bot key>&stream=<channel>`

and tick the events. The address is how Plane knows to write for Zulip: no new field and no new screen.

## What is sent

| Event                  | Message                                                                      |
| ---------------------- | ---------------------------------------------------------------------------- |
| Work item              | created, deleted, and changes of state, assignees, priority, due date, title |
| Comment                | added                                                                        |
| Project, cycle, module | created, deleted                                                             |

Other changes (description, ordering) send nothing. Each message names who did it and links to the item.

- Topic: the work item (`KEY-12 title`), so its history stays together; the project name otherwise.
- Language: Persian when the person who made the webhook uses Persian, English otherwise.

## Safety

- Work of **private projects is not sent**: everyone in the Zulip channel would read it.
- Text typed by users cannot mention people (`@all`) or change the formatting of the message.
- The bot key is part of the address, which workspace admins can read. It is typed by the user, not stored
  anywhere else.

## Flag

`zulip_notifications`, on for every plan, as the other features. Off means the address gets nothing.

## Testing

Unit tests of the messages and of what is skipped; the off case of the flag. An end-to-end check needs a
Zulip server. Plane refuses private and local addresses unless listed in `WEBHOOK_ALLOWED_HOSTS`.

## Non-goals

Sync of channels and members, replies from Zulip, sign-in, per-project channels, grouping several changes
into one message.
