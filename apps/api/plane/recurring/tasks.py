from celery import shared_task

from plane.recurring.services import generate_due_todos


@shared_task
def generate_recurring_todos():
    return generate_due_todos()
