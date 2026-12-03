# RosterDesk — Smart Roster Management System

A local, browser-based workforce scheduling prototype built with Python Flask, SQLite, HTML, CSS and vanilla JavaScript. It is designed as a practical internship-assessment project: explainable scheduling rules, clear coverage warnings and a usable interface rather than a complicated UI.

## What is included

- Dashboard counts for employees, brands, processes and coverage gaps.
- Employee directory: add and edit employees, assign a pod, configure skills, weekly off and preferred shift.
- 30 sample employees, 3 pods, 10 sample brands and 30 processes on first run.
- Two sample resources assigned to each process so that a weekly off does not automatically create a gap.
- Three sample shift windows: Morning (06:00–14:00), General (14:00–22:00) and Night (22:00–06:00).
- Operating calendars: every day, Sundays off, or weekdays only.
- Leave and comp-off recording, with approval status field in the data model.
- Public holiday calendar.
- Monthly roster generation with weekly-off, approved time-off, holiday, minimum staffing, preferred shift, skill and overlapping-shift checks.
- Backup employee recommendations when coverage is short. Suggestions are advisory; the manager must make and review any assignment change.
- Company, pod-wise, brand-wise and employee-wise roster views.
- Manual roster status changes by clicking a roster cell.
- CSV export and a basic activity/audit history.
- SQLite database auto-created in `data/roster.db`.
- Startup migration for the original assessment prototype database. Older single-resource sample processes are upgraded with a second sample assignment and staggered shifts.

## Requirements

- Windows 10/11, macOS or Linux
- Python 3.10 or newer
- VS Code (recommended, not mandatory)
- No MongoDB installation is needed. SQLite is included with Python.

## Run in VS Code on Windows

1. Extract the ZIP file to a normal folder, for example `C:\Users\YourName\Desktop\smart_roster_management`.
2. Open that folder in VS Code (`File` → `Open Folder`).
3. Open `Terminal` → `New Terminal`.
4. Create a virtual environment:

   ```powershell
   py -3 -m venv .venv
   ```

5. Activate it in PowerShell:

   ```powershell
   .venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation, select **Command Prompt** as the VS Code terminal and run:

   ```cmd
   .venv\Scripts\activate.bat
   ```

6. Install the dependency:

   ```powershell
   python -m pip install -r requirements.txt
   ```

7. Start the app:

   ```powershell
   python app.py
   ```

8. Open `http://127.0.0.1:5000` in your browser.

The `data` directory and `roster.db` file are created automatically. Keep the terminal open while using the app. Press `Ctrl+C` in the terminal to stop it.

## First-use walkthrough

1. Review the dashboard counts and sample employee directory.
2. Add a test employee with a unique email, select a pod, choose a weekly off, and enter skills as comma-separated process names.
3. Record a planned leave or comp-off date.
4. Add a public holiday if it applies to your sample month.
5. Click **Generate roster**.
6. Review coverage gaps and suggested backup employees. A suggestion does not automatically assign the person.
7. Switch between Company, Pod-wise, Brand-wise and Employee-wise views.
8. Click a roster entry to manually change its status. Re-generate after changing availability or assignment data.
9. Export the month as CSV and review the Activity section.

## Scheduling assumptions

- Each employee has one configured weekly-off weekday (Monday=0 through Sunday=6).
- Approved leave and comp-off make an employee unavailable for that date. A pending time-off request is not treated as approved.
- The `365` calendar runs every day and ignores the public holiday list. `no_holidays` closes Sundays and configured public holidays. `weekdays` closes Saturdays, Sundays and configured public holidays.
- The generator only schedules employees already assigned to the process. Backup recommendations search active employees whose skills include the process name, whose preferred shift matches (or is `Any`), and who are not already booked on an overlapping shift.
- Overnight shift overlap is considered when checking conflicts.
- Minimum staffing defaults to one. The demo process configuration can be adjusted directly in SQLite for assessment demonstrations; a process configuration screen is a sensible next enhancement.
- Roster generation is deterministic and rule-based. It is not an AI optimizer and does not guarantee globally optimal fairness.

## Database

SQLite is used to keep setup simple. The database is stored at `data/roster.db` and is initialized automatically. To reset the demo data, stop the server and delete `data/roster.db`; start the app again to seed fresh sample records. **This deletes local changes.**

## Important limitations before a real production deployment

This is a substantial working prototype, not a fully hardened production workforce platform. Before using it with real employee data, add proper authentication and role-based authorization, CSRF protection, stronger server-side validation, secure secret management, a PostgreSQL deployment database, automated backups, tests, deployment monitoring, privacy controls and an approval workflow. The current demo has no login screen; the `users` table is reserved for a future authentication implementation. CSV export is included; Excel/PDF export and notifications can be added later. Managers should review all generated schedules and backup recommendations before publishing them.

## Suggested assessment demonstration

- Explain the relational data model: employees, pods, brands, processes, assignments, time off, holidays and roster entries.
- Demonstrate that a weekly off or approved leave makes an employee unavailable.
- Generate a month and explain the coverage warning and replacement recommendation.
- Show an overlapping shift conflict and why the employee is not counted as available.
- Demonstrate manual status changes, CSV export and audit history.
- Discuss the assumptions and production-hardening work honestly.
