Backend

This folder contains the server-side code, system logic, blood donor matching functionality, and integration components of LifeLink.

Responsible members: Backend Lead and Backend Developers.

## Donor inactivity checks

Schedule `python manage.py check_donor_inactivity` to run daily from the
`backend` directory. On Windows, create a daily Task Scheduler task that runs
the project's Python interpreter with `manage.py check_donor_inactivity` as the
arguments and the `backend` directory as the working directory. This sends the
7-day reminder and marks donors inactive three days after a successfully sent
reminder. Failed inactivity emails are reported and retried on the next run.
